#!/usr/bin/env python3
"""Nightly updater for the research dashboard.

Collects PUBLISHED works only (journal articles, reviews, conference papers,
book chapters) from:
  1. OpenAlex, by ORCID                      (always; free)
  2. data/my_dois.txt, looked up in OpenAlex (always; free); DOIs that OpenAlex
     has not indexed yet (new papers, often for a week or two) come from Crossref
  3. Scopus Search + Author Retrieval        (only if SCOPUS_API_KEY is set)

Joins each paper's journal to data/journals.csv (quartile, impact factor,
indexing), which you maintain by hand, and writes:
  data/dashboard.json   machine-readable
  data/dashboard.js     same data as `window.DASHBOARD_DATA = {...}` for index.html

Environment variables (set as GitHub Actions secrets, never in code):
  OPENALEX_API_KEY   optional, free key from openalex.org/settings/api
  SCOPUS_API_KEY     optional, from dev.elsevier.com
  SCOPUS_INSTTOKEN   optional, institutional token from your librarian
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ORCID = "0000-0002-0371-2586"
SCOPUS_AUTHOR_ID = "57211391793"
CONTACT_EMAIL = "pathmanaban.p@eec.srmrmp.edu.in"   # OpenAlex polite-pool contact

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

PUBLISHED_TYPES = {"article", "review", "conference-paper", "book-chapter", "data-paper", "letter", "editorial"}
EXCLUDED_SOURCES = re.compile(r"ssrn|zenodo|arxiv|research square|preprints\.org|biorxiv|medrxiv|techrxiv", re.I)

OA_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
SC_KEY = os.environ.get("SCOPUS_API_KEY", "").strip()
SC_TOKEN = os.environ.get("SCOPUS_INSTTOKEN", "").strip()


def log(*a):
    print(*a, file=sys.stderr)


def get_json(url, headers=None, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": f"research-dashboard (mailto:{CONTACT_EMAIL})", **(headers or {})})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                return None
            log(f"  HTTP {e.code} on {url[:90]} (try {i + 1})")
        except Exception as e:  # network hiccup
            log(f"  {e} on {url[:90]} (try {i + 1})")
        time.sleep(2 * (i + 1))
    return None


def oa_url(path, **params):
    if OA_KEY:
        params["api_key"] = OA_KEY
    else:
        params["mailto"] = CONTACT_EMAIL
    return "https://api.openalex.org/" + path + "?" + urllib.parse.urlencode(params)


SELECT = "id,doi,title,publication_year,publication_date,type,cited_by_count,primary_location,counts_by_year,authorships"


def norm_doi(d):
    if not d:
        return ""
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", d.strip(), flags=re.I).lower()


def norm_issn(s):
    return (s or "").replace(" ", "").upper()


# ---------------------------------------------------------------- collection
def openalex_by_orcid():
    out, cursor = [], "*"
    while cursor:
        js = get_json(oa_url("works", filter=f"author.orcid:{ORCID}", per_page=200, cursor=cursor, select=SELECT))
        if not js:
            break
        out += js["results"]
        cursor = js["meta"].get("next_cursor")
        if not js["results"]:
            break
    return out


def openalex_by_dois(dois):
    out = []
    for i in range(0, len(dois), 40):
        chunk = "|".join("https://doi.org/" + d for d in dois[i:i + 40])
        js = get_json(oa_url("works", filter=f"doi:{chunk}", per_page=50, select=SELECT))
        if js:
            out += js["results"]
    got = {norm_doi(w.get("doi")) for w in out}
    for d in dois:  # one-by-one fallback for DOIs the batch filter missed
        if d not in got:
            w = get_json(oa_url(f"works/doi:{d}", select=SELECT))
            if w:
                out.append(w)
    return out


CROSSREF_TYPES = {"journal-article": "article", "proceedings-article": "conference-paper", "book-chapter": "book-chapter"}


def crossref_work(doi):
    """Build an OpenAlex-shaped record from Crossref, for a DOI that OpenAlex has not indexed yet.
    Once OpenAlex indexes the paper, its own record is used instead."""
    js = get_json("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))
    m = (js or {}).get("message") or {}
    typ = CROSSREF_TYPES.get(m.get("type"))
    if not m or not typ:
        return None
    parts = None
    for k in ("published-online", "published-print", "issued"):
        dp = ((m.get(k) or {}).get("date-parts") or [[None]])[0]
        if dp and dp[0]:
            parts = dp
            break
    parts = (parts or []) + [None, None, None]
    year = parts[0]
    date = f"{parts[0]:04d}-{parts[1] or 1:02d}-{parts[2] or 1:02d}" if year else None
    clean = lambda t: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t or "")).replace("\u2010", "-").strip()
    issns = [i.get("value") for i in m.get("issn-type", []) if i.get("value")] or m.get("ISSN", [])
    authors = [{"author": {"display_name": clean(" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", ""))}}
               for a in m.get("author", [])]
    is_oa = any("creativecommons.org" in (l.get("URL") or "") for l in m.get("license", []))
    return {
        "doi": "https://doi.org/" + doi,
        "title": clean((m.get("title") or [""])[0]),
        "publication_year": year,
        "publication_date": date,
        "type": typ,
        "cited_by_count": m.get("is-referenced-by-count", 0) or 0,
        "counts_by_year": [],
        "authorships": authors,
        "primary_location": {
            "is_oa": is_oa,
            "source": {
                "display_name": clean((m.get("container-title") or [""])[0]),
                "issn_l": issns[0] if issns else None,
                "issn": issns,
                "host_organization_name": m.get("publisher", ""),
            },
        },
    }


def doi_from_title(title):
    """Find the DOI of one of the author's papers from its title (OpenAlex search; strict match)."""
    import difflib
    js = get_json(oa_url("works", search=title[:250], per_page=5, select="doi,title,authorships"))
    for w in (js or {}).get("results", []):
        t = (w.get("title") or "").lower()
        ratio = difflib.SequenceMatcher(None, re.sub(r"\W+", " ", t), re.sub(r"\W+", " ", title.lower())).ratio()
        mine = any(ORCID in ((a.get("author") or {}).get("orcid") or "") or
                   re.search(r"pathmanab|pugazhendi", (a.get("author") or {}).get("display_name") or "", re.I)
                   for a in w.get("authorships", []))
        if ratio >= 0.9 and mine and w.get("doi"):
            return norm_doi(w["doi"])
    return None


def openalex_author():
    return get_json(oa_url(f"authors/orcid:{ORCID}"))


def scopus_headers():
    h = {"X-ELS-APIKey": SC_KEY, "Accept": "application/json"}
    if SC_TOKEN:
        h["X-ELS-Insttoken"] = SC_TOKEN
    return h


def scopus_author_metrics():
    """Author Retrieval API: document count, citation count, h-index."""
    js = get_json(f"https://api.elsevier.com/content/author/author_id/{SCOPUS_AUTHOR_ID}?view=METRICS", scopus_headers())
    try:
        prof = js["author-retrieval-response"][0]
        core = prof.get("coredata", {})
        return {
            "documents": int(core.get("document-count", 0)),
            "citations": int(core.get("citation-count", 0)),
            "cited_by": int(core.get("cited-by-count", 0)),
            "h_index": int(prof.get("h-index", 0)),
        }
    except Exception:
        log("  Scopus author metrics unavailable (check key / institutional token).")
        return None


def scopus_documents():
    """Scopus Search API: DOI + citation count for every document of the author."""
    docs, start = [], 0
    while True:
        q = urllib.parse.urlencode({"query": f"AU-ID({SCOPUS_AUTHOR_ID})", "start": start, "count": 25,
                                    "field": "doi,citedby-count,prism:publicationName,prism:coverDate,subtypeDescription,dc:title"})
        js = get_json("https://api.elsevier.com/content/search/scopus?" + q, scopus_headers())
        try:
            entries = js["search-results"].get("entry", [])
            total = int(js["search-results"]["opensearch:totalResults"])
        except Exception:
            log("  Scopus search unavailable (check key / institutional token).")
            return []
        for e in entries:
            if "error" in e:
                continue
            docs.append({"doi": norm_doi(e.get("prism:doi")), "citations": int(e.get("citedby-count", 0) or 0),
                         "journal": e.get("prism:publicationName"), "date": e.get("prism:coverDate"),
                         "subtype": e.get("subtypeDescription"), "title": e.get("dc:title")})
        start += 25
        if start >= total or not entries:
            break
    return docs


# ---------------------------------------------------------------- journals
def load_journals():
    path = os.path.join(DATA, "journals.csv")
    by_issn, by_name = {}, {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row = {k: (v or "").strip() for k, v in row.items()}
            for k in ("issn_l", "issn_alt"):
                for s in row.get(k, "").split(";"):
                    if s.strip():
                        by_issn[norm_issn(s)] = row
            by_name[norm_name(row["journal"])] = row
    return by_issn, by_name


def norm_name(name):
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"proc(eedings)?\.? of the institution of mechanical engineers|proc\.? imeche", "imeche", s)
    s = re.sub(r"\b(the|journal|of|j)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def h_index(cites):
    c = sorted(cites, reverse=True)
    return sum(1 for i, x in enumerate(c, 1) if x >= i)


# ---------------------------------------------------------------- main
def main():
    log("OpenAlex: works by ORCID ...")
    works = openalex_by_orcid()
    log(f"  {len(works)} records")

    dois = []
    for name in ("my_dois.txt", "sheet_dois.txt", "performance_dois.txt"):
        path = os.path.join(DATA, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    dois.append(norm_doi(line))

    tpath = os.path.join(DATA, "performance_titles.txt")
    if os.path.exists(tpath):
        with open(tpath, encoding="utf-8") as f:
            titles = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        if titles:
            log(f"OpenAlex: looking up {len(titles)} paper titles from the sheet ...")
        for t in titles:
            d = doi_from_title(t)
            if d:
                dois.append(d)
                log(f"  found {d} for: {t[:60]}")

    scopus_docs, scopus_metrics = [], None
    if SC_KEY:
        log("Scopus: author metrics and documents ...")
        scopus_metrics = scopus_author_metrics()
        scopus_docs = scopus_documents()
        log(f"  {len(scopus_docs)} Scopus documents")
        dois += [d["doi"] for d in scopus_docs if d["doi"]]

    have = {norm_doi(w.get("doi")) for w in works}
    missing = sorted({d for d in dois if d and d not in have})
    if missing:
        log(f"OpenAlex: looking up {len(missing)} extra DOIs ...")
        works += openalex_by_dois(missing)
        got = {norm_doi(w.get("doi")) for w in works}
        for d in missing:
            if d not in got and not EXCLUDED_SOURCES.search(d):
                w = crossref_work(d)
                if w:
                    works.append(w)
                    log(f"  {d}: not in OpenAlex yet, taken from Crossref")

    scopus_cites = {d["doi"]: d["citations"] for d in scopus_docs if d["doi"]}
    by_issn, by_name = load_journals()

    pubs, seen, not_found = [], set(), []
    for w in works:
        doi = norm_doi(w.get("doi"))
        src = (w.get("primary_location") or {}).get("source") or {}
        sname = src.get("display_name") or ""
        if w.get("type") not in PUBLISHED_TYPES or EXCLUDED_SOURCES.search(sname) or EXCLUDED_SOURCES.search(doi):
            continue
        key = doi or (w.get("title") or "").lower()
        if key in seen:
            continue
        seen.add(key)

        j = None
        for s in [src.get("issn_l")] + (src.get("issn") or []):
            if s and norm_issn(s) in by_issn:
                j = by_issn[norm_issn(s)]
                break
        if j is None:
            key = norm_name(sname)
            j = by_name.get(key)
            if j is None and key:
                import difflib
                close = difflib.get_close_matches(key, by_name.keys(), n=1, cutoff=0.82)
                j = by_name[close[0]] if close else None
        if j is None and w.get("type") != "book-chapter":
            not_found.append(f"{sname} (ISSN {src.get('issn_l')})")

        authors = [a["author"]["display_name"] for a in w.get("authorships", [])]
        oa_c = w.get("cited_by_count", 0) or 0
        pubs.append({
            "title": re.sub(r"\s+", " ", (w.get("title") or "").strip()),
            "year": w.get("publication_year"),
            "date": w.get("publication_date"),
            "type": w.get("type"),
            "doi": doi,
            "journal": (j or {}).get("journal") or sname,
            "publisher": (j or {}).get("publisher") or src.get("host_organization_name") or "",
            "quartile": (j or {}).get("quartile", ""),
            "impact_factor": (j or {}).get("impact_factor", ""),
            "indexing": (j or {}).get("indexing", ""),
            "citations": max(oa_c, scopus_cites.get(doi, 0)),
            "citations_by_year": {str(c["year"]): c["cited_by_count"] for c in w.get("counts_by_year", [])},
            "n_authors": len(authors),
            "authors": authors[:12],
            "open_access": bool(((w.get("primary_location") or {}).get("is_oa"))),
        })

    pubs.sort(key=lambda p: (p["year"] or 0, p["date"] or ""), reverse=True)

    found = {p["doi"] for p in pubs}
    unresolved = [d for d in dict.fromkeys(dois) if d not in found and not EXCLUDED_SOURCES.search(d)]

    cites = [p["citations"] for p in pubs]
    cites_by_year = {}
    for p in pubs:
        for y, c in p["citations_by_year"].items():
            cites_by_year[y] = cites_by_year.get(y, 0) + c

    author = openalex_author() or {}
    summary = {
        "publications": len(pubs),
        "citations": sum(cites),
        "h_index": h_index(cites),
        "i10_index": sum(1 for c in cites if c >= 10),
        "q1": sum(1 for p in pubs if p["quartile"] == "Q1"),
        "sci_indexed": sum(1 for p in pubs if "SCIE" in p["indexing"].upper()),
        "source": "OpenAlex" + (" + Scopus" if scopus_docs else ""),
    }

    out = {
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "profile": {
            "name": "Dr. Pathmanaban Pugazhendi",
            "orcid": ORCID,
            "scopus_author_id": SCOPUS_AUTHOR_ID,
            "openalex_id": author.get("id", ""),
        },
        "summary": summary,
        "scopus_metrics": scopus_metrics,
        "citations_by_year": dict(sorted(cites_by_year.items())),
        "publications": pubs,
    }

    with open(os.path.join(DATA, "dashboard.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    with open(os.path.join(DATA, "dashboard.js"), "w", encoding="utf-8") as f:
        f.write("window.DASHBOARD_DATA = ")
        json.dump(out, f, ensure_ascii=False)
        f.write(";\n")

    log(f"\nWrote {len(pubs)} published works; {summary['citations']} citations; h-index {summary['h_index']}.")
    if not_found:
        log("\nJournals missing from data/journals.csv (add quartile / IF):")
        for n in sorted(set(not_found)):
            log("  - " + n)
    if unresolved:
        log("\nDOIs in my_dois.txt not found in OpenAlex (check spelling or wait for indexing):")
        for d in unresolved:
            log("  - " + d)


if __name__ == "__main__":
    main()
