# NYC AEC Monthly Report

A static news site summarizing the architecture, engineering, and construction (AEC) market in New York City, Atlanta, the United States as a whole, and the world each month. Each has its own page, linked by the tabs at the top (New York, Atlanta, Nationwide, Global). A Python script turns a plain-text report into site content, updates the trend chart, and publishes the result to GitHub Pages.

**Live:** https://btodder.github.io/NYC-AEC-Monthly-Report/

## Report sections

Each page shows five sections, in this order:

- **Key Takeaways**
- **Filings & Permits**: new-building filings, proposed units, and completions for New York; Census Bureau housing permits for metro Atlanta; Census Bureau housing permits and construction spending nationwide
- **ABI (Northeast)**, **ABI (South)**, or **ABI (National)**: the AIA Architecture Billings Index for the page's region, tracked in that page's history file and charted on the site. The script calculates the "Trend" bullet itself.
- **Rates & Incentives**: financing rates and incentive programs: 485-x for New York, tax allocation districts for Atlanta, federal programs nationwide
- **Sources**: a link to the source behind each figure on the page

### The Global page

Three sections differ on the Global page, because the data the other pages use is not published for the whole world:

- **Construction Activity** replaces Filings & Permits. No worldwide permit count exists, so it gives the latest official figure for each of four large markets: the European Union, China, Japan, and the United States.
- **Construction Sentiment** replaces the ABI. It charts the last twelve quarters of the Construction Sentiment Index from the [RICS Global Construction Monitor](https://www.rics.org/news-insights/market-surveys/global-construction-monitor). The index centers on 0, not 50, so its scores cannot be compared with ABI scores. The scores are in `rics_history_global.json`, as first published, each with a `source` link.
- **Interest Rates** replaces Rates & Incentives, and covers the central banks of the same four markets.

RICS publishes once a quarter, so the chart stays the same in months with no new survey.

### The national line

The New York and Atlanta charts show the national ABI score as a blue line over the region's bars. It is read from `abi_history_national.json`, so it needs no extra text in the city reports. A month with no national score leaves a gap in the line.

AIA publishes regional scores as three-month averages and the national score for a single month. The line therefore moves more than the bars, and a note under each chart says so.

### The previous two years

The Nationwide chart compares each month with the same month one year earlier (solid blue line) and two years earlier (dashed brown line). Both are read from `abi_history_national.json` and move forward on their own as new scores are added. A month with no score leaves a gap.

Scores for Dec 2023 to Nov 2025 are the ones AIA first published, and each has a `source` link in that file. AIA sometimes revises past scores, and later revisions are not shown.

## Report format

A report goes to the Atlanta page if its file name or first line contains "Atlanta", such as `atlanta_aec_report_2026-12-22.txt`. It goes to the Nationwide page if either contains "National" or "Nationwide", such as `national_aec_report_2026-12-22.txt`, and to the Global page if either contains "Global", such as `global_aec_report_2026-12-24.txt`. Any other report goes to the New York page. Sections can use either bracket tags or bold headings:

```text
NYC AEC Monthly Activity Report — Feb 2026

[FILINGS]            (or **Filings & Permits**)
- bullet or paragraph text

[ABI]                (or **ABI (Northeast)**)
- ABI Northeast — 45.1 (Jan 2026)

[RATES]              (or **Rates & Incentives**)
...

[TAKEAWAYS]          (or **Key Takeaways**)
...

[SOURCES]            (or **Sources**)
- Filings — [Report title](https://example.com/report) (Publisher)
```

In place of `ABI Northeast`, write `ABI South` for Atlanta and `ABI National` for the nationwide report.

The Global report uses `[ACTIVITY]` in place of `[FILINGS]` and `[SENTIMENT]` in place of `[ABI]`. Its score line names the quarter the survey covers, with a plus or minus sign: `- RICS Global — +4 (Q3 2026)`. When a new quarter is added, give its entry in `rics_history_global.json` a `source` link too.

The ABI line must name the month the reading covers, which is usually the month before the report. The chart and trend use that month.

In the Sources section, `[title](https://...)` becomes a link. Links work only in that section. Prefer a link to the specific release over a page that changes each month. If the main data source changes, update the credit in the page's footer too.

Lines starting with `-` or `•` become bullet lists. The sections can come in any order in the file; the page order is fixed. A missing section shows "No data provided.", or "No sources listed for this report." for Sources. Past reports in `archive/` are working examples.

## Publishing a new report

1. Create an `incoming_reports/` folder if it doesn't exist, and put the new `.txt` reports in it, one per page. You can publish any of them without the others.
2. Run:
   ```sh
   python update_site.py
   ```
3. The script:
   - picks the newest `.txt` for each page in `incoming_reports/` and parses it
   - updates the matching sections in `index.html`, `atlanta.html`, `national.html`, or `global.html` and the "Last Updated" date
   - adds the ABI value to that page's history file and redraws the chart with the last twelve months (a month with no reading shows N/A) and the change since the previous reading; the Global page does the same with the RICS score and the last twelve quarters
   - redraws the national line on the city charts whenever there is a new nationwide report, even if a city has no new report (the region's bar for that month shows N/A until its score is added)
   - opens an approval dialog where you can edit the commit message, then commits and pushes. **Cancel** aborts without pushing.
   - moves the reports to `archive/`, but only if the push succeeded

To update the pages and archive the reports without committing or pushing, run `python update_site.py --no-push`. The monthly automation uses this, then opens a pull request; merging it publishes the report.

`verify_push.py` shows the same approval dialog for a manual `git push`. It can be wired up as a pre-push hook.

## Project structure

```
index.html, atlanta.html, national.html, global.html   The New York, Atlanta, Nationwide, and Global pages
style.css, abi_chart.css               Styles
update_site.py                         Parse → update HTML → commit/push → archive
gui_utils.py                           Approval dialog (customtkinter, follows the Windows light/dark theme)
verify_push.py                         Push confirmation dialog
abi_history.json                       ABI Northeast readings by month
abi_history_atlanta.json               ABI South readings by month
abi_history_national.json              ABI National readings by month, also drawn as the lines on all three ABI charts
rics_history_global.json               RICS Construction Sentiment Index readings by quarter
archive/                               Processed reports
```

## Requirements

- Python 3.10+
- `customtkinter` for the approval dialog (`pip install -r requirements.txt`, which installs it on Windows). The dialog is tuned for Windows (DPI scaling, theme detection).
- Git with push access to this repo

> **Note:** If `tkinter`/`customtkinter` can't be imported (headless machines, Codespaces), the approval step **auto-approves** and pushes without asking.
