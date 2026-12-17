#!/usr/bin/env python3
"""Convert the 'Performance' sheet of My_Performance.xlsx into data/activities.js.

Usage (any one of):
    python scripts/import_activities.py path/to/My_Performance.xlsx
    python scripts/import_activities.py path/to/Performance.csv
    python scripts/import_activities.py "https://docs.google.com/spreadsheets/d/e/.../pub?gid=0&single=true&output=csv"
    PERFORMANCE_CSV_URL=... python scripts/import_activities.py      (what the nightly job does)

Re-run whenever you add rows to the spreadsheet, then commit data/activities.*.

What is left out on purpose:
  * 'Publication' rows    -> the Publications tab is built from OpenAlex/Scopus instead
  * 'Personal docs scan'  -> never read
  * 'Proposal submitted'  -> unfunded proposals and budgets stay private
  * manuscript titles on reviewer rows (peer review is confidential); only the journal is shown
Extra items that are not in the spreadsheet go in data/activities_extra.json.
"""
import datetime as dt
import json
import os
import re
import sys

import csv
import io
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

# Spreadsheet EVENT value (lower-case, trimmed) -> tab id
CATEGORY = {
    "fdp": "fdp", "fdtp (organized)": "talks",
    "stp": "courses", "course": "courses", "nptel": "courses",
    "conference": "conferences", "conference  publication": "conferences",
    "workshop": "workshops", "seminar": "workshops", "webinar": "workshops",
    "reviewer": "reviewer", "reviewer reports": "reviewer",
    "patent": "patents",
    "book chapter": "books", "book": "books",
    "membership": "memberships",
    "organized": "talks", "jury paper presentation": "talks",
    "competion": "other", "competition": "other", "iv": "other",
}
SKIP = re.compile(r"publication|proposal", re.I)
# Spelling fixes applied to every text field (add more as needed)
FIXES = {
    "Elevier": "Elsevier", "elsevier": "Elsevier", "Elsevier- DIB": "Elsevier", "E;seveir": "Elsevier",
    "Visuvalization": "Visualization", "Curriculam": "Curriculum", "Hydrabad": "Hyderabad",
    "Mangement": "Management", "Vehcile": "Vehicle", "materilas": "materials", "Mutidisciplinary": "Multidisciplinary",
    "manuafacturer": "manufacturer", "manufactruing": "manufacturing", "perfromance": "performance",
    "machinig": "machining", "Applicaions": "Applications", "physcis": "Physics", "Manufacutring": "Manufacturing",
    "Warrangal": "Warangal", "Kharagupur": "Kharagpur", "Lisban": "Lisbon", "Chandigar": "Chandigarh",
    "Chandigarhh": "Chandigarh", "Andra pradesh": "Andhra Pradesh", "Chpater": "Chapter", "KLEFF": "KLEF",
    "bullet in electrical": "Bulletin of Electrical", "methy ester": "methyl ester",
    "expert system with application": "Expert Systems with Applications", "Scientific Report": "Scientific Reports",
    "Scientific Reportss": "Scientific Reports",
}
PUBLISHERS = ("wiley", "elsevier", "springer", "scopus", "ieee", "taylor")
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def clean(v):
    if v is None:
        return ""
    s = re.sub(r"\s+", " ", str(v)).strip().strip('"“”')
    if s.lower() in ("none", "nan"):
        return ""
    for a, b in FIXES.items():
        s = s.replace(a, b)
    letters = [c for c in s if c.isalpha()]
    if len(letters) > 12 and sum(c.isupper() for c in letters) / len(letters) > 0.8:  # SHOUTING -> Title Case
        small = {"and", "or", "of", "for", "the", "in", "on", "with", "from", "to", "a", "an", "by"}
        keep = {"AI", "ML", "IOT", "NPTEL", "AICTE", "QIP", "PG", "CFD", "EV", "IIT", "NIT", "FDP", "SAE", "IPR", "3D", "CSE", "AIML", "EEC"}
        words = []
        for i, w in enumerate(s.split()):
            core = re.sub(r"[^A-Za-z0-9]", "", w).upper()
            if core in keep or "," in w and any(p.upper() in keep for p in w.split(",")) or any(ch.isdigit() for ch in w):
                words.append(w.upper() if core in keep or "," in w else w)
            elif i and w.lower() in small:
                words.append(w.lower())
            else:
                words.append(w[:1].upper() + w[1:].lower())
        s = " ".join(words)
    return s


def parse_date(v):
    """Return (iso_date or '', year or None, display text) from the messy DATE column."""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d"), v.year, v.strftime("%d %b %Y")
    s = clean(v)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T]00:00:00)?", s)
    if m:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return d.isoformat(), d.year, d.strftime("%d %b %Y")
    for fmt in ("%d-%b-%y", "%d-%b-%Y", "%d %b %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d.%m.%y", "%d %B %Y", "%B %d, %Y", "%d-%B-%Y", "%d%B%Y", "%d-%B-%y", "%B %Y", "%b %Y"):
        try:
            d = dt.datetime.strptime(s, fmt).date()
            return d.isoformat(), d.year, d.strftime("%d %b %Y")
        except ValueError:
            pass
    if not s or re.fullmatch(r"\d+(\.0)?", s) and len(s.split(".")[0]) > 4:  # stray number (e.g. member id)
        return "", None, ""
    y = re.findall(r"(20\d\d)", s)
    if y:
        year = int(y[0])
    elif re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-\s]+(\d{2})\b", s, re.I):
        year = 2000 + int(re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-\s]+(\d{2})\b", s, re.I).group(2))
    else:  # dd.mm.yy style
        m = re.search(r"\d{1,2}[./-]\d{1,2}[./-](\d{2})\b", s)
        year = 2000 + int(m.group(1)) if m else None
    iso = ""
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", s)
    if m and year:
        d, mo = int(m.group(1)), int(m.group(2))
        if mo > 12:
            d, mo = mo, d
        try:
            iso = dt.date(year, mo, d).isoformat()
        except ValueError:
            iso = ""
    if not iso and year:
        mm = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", s, re.I)
        iso = f"{year}-{MONTHS[mm.group(1).lower()]:02d}-01" if mm else f"{year}-01-01"
    return iso, year, s


def read_rows(src):
    """Rows of the Performance sheet (header skipped) from .xlsx, .csv or a published-CSV URL."""
    if src.lower().startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "research-dashboard"})
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8-sig")
        return list(csv.reader(io.StringIO(text)))
    if src.lower().endswith(".csv"):
        with open(src, newline="", encoding="utf-8-sig") as f:
            return list(csv.reader(f))
    import openpyxl  # only needed for .xlsx
    ws = openpyxl.load_workbook(src, data_only=True)["Performance"]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def to_num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


# Category names used in the cleaned sheet (column "Category") -> site tab
NEW_CATEGORY = {
    "fdp": "fdp", "nptel": "courses", "course": "courses", "short-term course": "courses",
    "conference": "conferences", "workshop": "workshops", "seminar": "workshops", "webinar": "workshops",
    "reviewer": "reviewer", "patent": "patents", "book": "books", "book chapter": "books",
    "membership": "memberships", "organised": "talks", "organized": "talks", "jury": "talks", "invited talk": "talks",
    "competition": "other", "industrial visit": "other",
}


def date_cell(v):
    iso, year, text = parse_date(v)
    return iso, year, text


def main_by_header(rows):
    """Cleaned layout: columns are found by their header names."""
    head = [clean(h).lower() for h in rows[0]]
    col = lambda name: head.index(name) if name in head else None
    c = {k: col(k) for k in ("start date", "end date", "days", "category", "programme / event", "topic / paper title",
                             "organiser / venue", "role", "certificate link", "doi / url", "remarks")}
    get = lambda r, k: clean(r[c[k]]) if c[k] is not None and c[k] < len(r) else ""
    items = []
    for r in rows[1:]:
        cat_raw = get(r, "category")
        cat = NEW_CATEGORY.get(cat_raw.lower())
        if not cat:
            if cat_raw and cat_raw.lower() not in ("publication", "proposal"):
                print("  ! category not mapped to a tab:", cat_raw, file=sys.stderr)
            continue
        event, topic = get(r, "programme / event"), get(r, "topic / paper title")
        if cat in ("reviewer", "patents", "memberships", "other", "talks", "conferences") or not topic:
            title, subtitle = event or topic, (topic if event else "")
        else:
            title, subtitle = topic, event
        iso, year, text = date_cell(r[c["start date"]] if c["start date"] is not None else "")
        eiso, _, etext = date_cell(r[c["end date"]] if c["end date"] is not None else "")
        if etext and etext != text:
            text = f"{text} – {etext}"
        days = to_num(get(r, "days"))
        link, url = get(r, "certificate link"), get(r, "doi / url")
        items.append({
            "category": cat, "event_type": cat_raw, "title": title, "subtitle": subtitle,
            "venue": get(r, "organiser / venue"), "date": iso, "year": year, "date_text": text,
            "days": int(days) if days and 0 < days < 400 else None, "role": get(r, "role"),
            "link": link if link.lower().startswith("http") else "", "url": url if url.lower().startswith("http") else "",
            "remarks": get(r, "remarks"),
        })
    return items


def main(src):
    rows = read_rows(src)
    head = [clean(h).lower() for h in rows[0]] if rows else []
    if "start date" in head and "category" in head:
        write(main_by_header(rows))
        return
    items = []
    dois, titles = set(), []
    for row in rows[1:]:
        row = list(row) + [None] * 8
        event = clean(row[3])
        if re.search(r"publication|book", event, re.I):   # collect DOIs (or titles) of papers typed in the sheet
            found = False
            for cell in row[4:8]:
                for m in re.finditer(r"10\.\d{4,9}/[^\s,;\"]+", str(cell or "")):
                    dois.add(m.group(0).rstrip(".").lower())
                    found = True
            title = re.sub(r"\s+", " ", str(row[5] or "")).strip()
            if not found and len(title) > 20:
                titles.append(title)
        if not event or SKIP.search(event):
            continue
        cat = CATEGORY.get(event.lower())
        if cat is None:
            print("  ! unknown EVENT type, put in 'other':", event, file=sys.stderr)
            cat = "other"
        iso, year, date_text = parse_date(row[1])
        name, topic, venue, link = clean(row[4]), clean(row[5]), clean(row[6]), clean(row[7])
        if link and not link.lower().startswith("http"):
            link = ""   # e.g. a bare file name instead of a shareable link
        doi = ""
        for fld in ("venue", "topic", "name"):
            val = locals()[fld]
            m = re.search(r"https?://\S+", val)
            if m:
                url = m.group(0)
                if "doi.org" in url or "amazon." in url:
                    doi = url
                elif not link:
                    link = url
                val = val.replace(url, "").strip(" ,;-")
                if fld == "venue": venue = val
                elif fld == "topic": topic = val
                else: name = val
        days = to_num(row[2])
        days = int(days) if days and 0 < days < 400 else None

        if cat == "reviewer":
            # Journal name only; never the manuscript title.
            cands = [x for x in (name, topic) if x and x.lower() not in ("reviewer", "none") and len(x) < 70
                     and x.lower() not in PUBLISHERS]
            journal = cands[0] if cands else "Consolidated reviewer report"
            if event.lower() == "reviewer reports":
                journal = "Consolidated reviewer certificate"
            title, subtitle = journal, ""
            if venue.lower() in ("reviewer", "scopus"):
                venue = ""
            topic = ""
        elif cat == "patents":
            title, subtitle = topic or name, name
        elif cat in ("books",):
            title, subtitle = topic or name, (name if topic else "")
        elif re.sub(r"\s*\(fdp\)", "", name.lower()) in ("faculty development program", "faculty development programme", "fdp", "online faculty development programme",
                              "one week faculty development program", "aicte recognized faculty development programme",
                              "international faculty development program", "five days faculty development program,", "certification - course", "international conference",
                              "national conference", "paper presentation", "webinar", "nptel"):
            title, subtitle = topic or name, name
        else:
            title, subtitle = name or topic, (topic if name else "")
        if subtitle.lower() in ("participation", "reviewer", title.lower()):
            subtitle = ""
        role = "Organised" if "organized" in (topic + event).lower() else ""

        items.append({
            "category": cat, "event_type": event.title() if len(event) > 4 else event.upper(),
            "title": title, "subtitle": subtitle, "venue": venue,
            "date": iso, "year": year, "date_text": date_text, "days": days,
            "role": role, "link": link, "url": doi,
        })

    with open(os.path.join(DATA, "performance_titles.txt"), "w", encoding="utf-8") as f:
        f.write("# Paper titles in the Performance tab that have no DOI; update.py looks them up. Do not edit.\n")
        f.write("\n".join(titles) + ("\n" if titles else ""))
    if dois:
        with open(os.path.join(DATA, "performance_dois.txt"), "w", encoding="utf-8") as f:
            f.write("# Written by import_activities.py from DOIs in the Performance tab. Do not edit.\n")
            f.write("\n".join(sorted(dois)) + "\n")
    write(items)


def write(items):
    extra_path = os.path.join(DATA, "activities_extra.json")
    if os.path.exists(extra_path):
        with open(extra_path, encoding="utf-8") as f:
            items += [i for i in json.load(f)["items"]]

    items.sort(key=lambda i: (i.get("date") or ""), reverse=True)
    out = {"generated": dt.date.today().isoformat(), "items": items}
    with open(os.path.join(DATA, "activities.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    with open(os.path.join(DATA, "activities.js"), "w", encoding="utf-8") as f:
        f.write("window.ACTIVITIES_DATA = ")
        json.dump(out, f, ensure_ascii=False)
        f.write(";\n")
    counts = {}
    for i in items:
        counts[i["category"]] = counts.get(i["category"], 0) + 1
    print(f"Wrote {len(items)} activities: {counts}")


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PERFORMANCE_CSV_URL", "").strip()
    if not src:
        cfg = os.path.join(DATA, "sources.json")
        if os.path.exists(cfg):
            with open(cfg, encoding="utf-8") as f:
                src = json.load(f).get("performance_csv_url", "").strip()
    if not src:
        print("No PERFORMANCE_CSV_URL set; keeping existing data/activities.js.")
        sys.exit(0)
    main(src)
