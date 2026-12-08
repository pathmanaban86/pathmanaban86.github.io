# Research profile — Dr. Pathmanaban Pugazhendi

Live site: **https://pathmanaban86.github.io**

A one-page academic profile with tabs for Publications, FDPs, Courses & NPTEL, Conferences,
Workshops & Seminars, Reviewer, Patents, Books & Chapters, Memberships, Talks & Organised.
Every item opens a detail view and has its own link (for example `#publications/3`).

## What updates by itself
Every night a GitHub Action (`.github/workflows/update.yml`) runs `scripts/update.py`, which
fetches your published papers and citation counts from OpenAlex (and Scopus, once a key is added)
and commits `data/dashboard.js`. Click **Actions → Update research data → Run workflow** to update now.

## Your Google Sheet feeds the site automatically
The nightly job reads two tabs of the **My Performance** Google Sheet, published to the web as CSV:

| Tab | Repository variable | Feeds |
|---|---|---|
| Performance | `PERFORMANCE_CSV_URL` | All activity tabs (FDPs, reviewer, patents, …) |
| Publication details | `PUBLICATIONS_CSV_URL` | Quartile, impact factor, indexing in `data/journals.csv` |

One-time setup:
1. In the Google Sheet: **File → Share → Publish to web**. Under *Link*, choose the **Performance** tab and
   **Comma-separated values (.csv)**, tick *Automatically republish when changes are made*, click **Publish**, copy the URL.
   Repeat for the **Publication details** tab. Never publish the *Personal docs scan* tab or the entire document.
2. In this repository: **Settings → Secrets and variables → Actions → Variables → New repository variable**.
   Add `PERFORMANCE_CSV_URL` and `PUBLICATIONS_CSV_URL` with the two URLs.
3. **Actions → Update research data → Run workflow** to test.

From then on, add rows to the sheet as usual; the site picks them up overnight (or straight away with *Run workflow*).
Keep the column order of both tabs the same.

## What you edit by hand

| When | Edit this file | How |
|---|---|---|
| A new paper is published | `data/my_dois.txt` | Add its DOI on a new line. |
| New JCR release, new journal | The *Publication details* tab | Updated automatically (or edit `data/journals.csv` directly). |
| New FDP, review, patent, talk… | The *Performance* tab | Updated automatically. |
| Something not in the Excel | `data/activities_extra.json` | Copy an existing item and change it. |
| Profile photo | `assets/photo.jpg` | Open the `assets` folder → **Add file → Upload files** → a square photo named exactly `photo.jpg`. |

You can edit any of these directly on github.com: open the file, click the pencil icon, then **Commit changes**.
The site refreshes within a minute or two.

## Optional keys (Settings → Secrets and variables → Actions → New repository secret)
- `OPENALEX_API_KEY` — free, from https://openalex.org/settings/api (raises the daily allowance)
- `SCOPUS_API_KEY` — from https://dev.elsevier.com
- `SCOPUS_INSTTOKEN` — institutional token, requested through your college librarian

Keys are only read by the nightly job; they never appear on the website.

## Embedding in Google Sites
Insert → Embed → By URL → `https://pathmanaban86.github.io/?embed=1` (hides the header and tab bar).
Add `#publications` or `#fdp` to the URL to embed a single tab.

## Privacy choices
- The importer skips the "Personal docs scan" sheet, unfunded proposals and budgets, and the titles of
  manuscripts you reviewed (only the journal name is shown).
- Certificate links from the Excel file are shown as "View certificate". To hide them, delete the
  `link` values, or ask for a setting to turn them off.
