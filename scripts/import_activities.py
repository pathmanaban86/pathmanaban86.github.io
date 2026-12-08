#!/usr/bin/env python3
"""Convert the 'Performance' sheet of My_Performance.xlsx into data/activities.js.

Usage:
    pip install openpyxl
    python scripts/import_activities.py path/to/My_Performance.xlsx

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

import openpyxl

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


def main(path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Performance"]
    items = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        row = list(row) + [None] * 8
        event = clean(row[3])
        if not event or SKIP.search(event):
            continue
        cat = CATEGORY.get(event.lower())
        if cat is None:
            print("  ! unknown EVENT type, put in 'other':", event, file=sys.stderr)
            cat = "other"
        iso, year, date_text = parse_date(row[1])
        name, topic, venue, link = clean(row[4]), clean(row[5]), clean(row[6]), clean(row[7])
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
        days = row[2] if isinstance(row[2], (int, float)) and 0 < row[2] < 400 else None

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
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
