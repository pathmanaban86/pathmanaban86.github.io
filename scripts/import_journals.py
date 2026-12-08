#!/usr/bin/env python3
"""Update data/journals.csv (quartile, impact factor, indexing, publisher) from the
'Publication details' sheet of My_Performance.

Usage (any one of):
    python scripts/import_journals.py path/to/My_Performance.xlsx
    python scripts/import_journals.py path/to/Publication_details.csv
    PUBLICATIONS_CSV_URL=... python scripts/import_journals.py      (what the nightly job does)

Existing journals keep their ISSNs; their quartile / IF / indexing / publisher are replaced by the
sheet's latest values. Journals that are new in the sheet are added by name (the site matches them
to papers by name). Book chapters and conference papers are skipped.
"""
import csv
import difflib
import io
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "journals.csv")
FIELDS = ["journal", "issn_l", "issn_alt", "publisher", "quartile", "impact_factor", "indexing", "jcr_year"]
PUBLISHER_FIX = {"degryuter": "De Gruyter", "others": "", "aip": "AIP Publishing", "iop": "IOP Publishing"}


def norm(name):
    s = (name or "").lower().replace("&", " and ")
    s = re.sub(r"proc(eedings)?\.? of the institution of mechanical engineers|proc\.? imeche", "imeche", s)
    s = re.sub(r"\b(the|journal|of|j)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def read_rows(src):
    if src.lower().startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "research-dashboard"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return list(csv.reader(io.StringIO(r.read().decode("utf-8-sig"))))
    if src.lower().endswith(".csv"):
        with open(src, newline="", encoding="utf-8-sig") as f:
            return list(csv.reader(f))
    import openpyxl
    ws = openpyxl.load_workbook(src, data_only=True)["Publication details"]
    return [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]


def num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def parse(rows):
    """Yield dicts from the sheet. Handles rows that have authors/title and rows that skip them."""
    head = [str(h).strip().lower() for h in (rows[0] if rows else [])]
    if "journal / source" in head:   # cleaned layout: read by header name
        ix = {h: i for i, h in enumerate(head)}
        for r in rows[1:]:
            g = lambda k: str(r[ix[k]]).strip() if k in ix and ix[k] < len(r) and r[ix[k]] is not None else ""
            if not g("journal / source") or re.search(r"book|conference", g("document type"), re.I):
                continue
            yield {"journal": g("journal / source"), "impact_factor": g("impact factor") if num(g("impact factor")) is not None else "",
                   "quartile": g("quartile").upper() if re.fullmatch(r"q[1-4]", g("quartile"), re.I) else "",
                   "indexing": g("indexing"), "publisher": g("publisher"), "doi": g("doi")}
        return
    for r in rows:
        r = [str(v).strip() if v is not None else "" for v in list(r)[:11]]
        # find the year cell (first value that is a plausible year)
        yi = next((i for i, v in enumerate(r[:5]) if num(v) and 1990 <= num(v) <= 2100), None)
        if yi is None:
            continue
        rest = r[yi + 1:]
        if not rest:
            continue
        source = rest[0]
        k = 1
        if k < len(rest) and (rest[k] == "" or num(rest[k]) is not None):
            k += 1  # skip the 'Cited by' column (may be blank)
        vals = rest[k:] + [""] * 5
        doc_type, impact, quart, index, pub = vals[:5]
        if re.search(r"book|conference", doc_type, re.I) or not source:
            continue
        yield {"journal": source, "impact_factor": impact if num(impact) is not None else "",
               "quartile": quart.upper() if re.fullmatch(r"q[1-4]", quart, re.I) else "",
               "indexing": index, "publisher": pub}


def main(src):
    with open(PATH, newline="", encoding="utf-8") as f:
        existing = list(csv.DictReader(f))
    by_norm = {norm(r["journal"]): r for r in existing}
    changed, added = 0, 0
    parsed = list(parse(read_rows(src)))
    dois = sorted({re.sub(r"^https?://(dx\.)?doi\.org/", "", x.get("doi", ""), flags=re.I).lower()
                   for x in parsed if x.get("doi")})
    if dois:   # the nightly updater adds these papers even if ORCID/OpenAlex has not linked them yet
        with open(os.path.join(ROOT, "data", "sheet_dois.txt"), "w", encoding="utf-8") as f:
            f.write("# Written by import_journals.py from the DOI column of Publication details. Do not edit.\n")
            f.write("\n".join(dois) + "\n")
    for s in parsed:
        key = norm(s["journal"])
        match = by_norm.get(key)
        if match is None:
            close = difflib.get_close_matches(key, by_norm.keys(), n=1, cutoff=0.82)
            match = by_norm[close[0]] if close else None
        idx = s["indexing"].upper().replace("ESCIE", "ESCI")
        indexing = idx if idx in ("", "SCOPUS") else f"{idx}; Scopus"
        indexing = "Scopus" if idx == "SCOPUS" else indexing
        pub = PUBLISHER_FIX.get(s["publisher"].lower(), s["publisher"])
        new = {"quartile": s["quartile"], "impact_factor": s["impact_factor"], "indexing": indexing}
        if match is None:
            row = {k: "" for k in FIELDS}
            row.update(journal=s["journal"], publisher=pub, jcr_year="", **new)
            existing.append(row)
            by_norm[key] = row
            added += 1
        elif any((match.get(k) or "") != v for k, v in new.items() if v):
            for k, v in new.items():
                if v:
                    match[k] = v
            if pub and not match.get("publisher"):
                match["publisher"] = pub
            changed += 1
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in existing:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    print(f"journals.csv: {changed} updated, {added} added, {len(existing)} total.")


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PUBLICATIONS_CSV_URL", "").strip()
    if not src:
        import json
        cfg = os.path.join(ROOT, "data", "sources.json")
        if os.path.exists(cfg):
            with open(cfg, encoding="utf-8") as f:
                src = json.load(f).get("publications_csv_url", "").strip()
    if not src:
        print("No PUBLICATIONS_CSV_URL set; keeping existing data/journals.csv.")
        sys.exit(0)
    main(src)
