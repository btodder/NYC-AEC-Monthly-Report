# NYC AEC Monthly Report

A static news site summarizing the architecture, engineering, and construction (AEC) market in New York City and Atlanta each month. Each city has its own page, linked by the tabs at the top. A Python script turns a plain-text report into site content, updates the ABI trend chart, and publishes the result to GitHub Pages.

**Live:** https://btodder.github.io/NYC-AEC-Monthly-Report/

## Report sections

Each page shows four sections, in this order:

- **Key Takeaways**
- **Filings & Permits**: new-building filings, proposed units, and completions for New York; Census Bureau housing permits for metro Atlanta
- **ABI (Northeast)** or **ABI (South)**: the AIA Architecture Billings Index for the city's region, tracked in `abi_history.json` (New York) or `abi_history_atlanta.json` and charted on the site. The script calculates the trend line itself.
- **Rates & Incentives**: financing rates and incentive programs

## Report format

A report goes to the Atlanta page if its file name or first line contains "Atlanta", such as `atlanta_aec_report_2026-12-22.txt`. Any other report goes to the New York page. Sections can use either bracket tags or bold headings:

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
```

For Atlanta, write `ABI South` in place of `ABI Northeast`.

The ABI line must name the month the reading covers, which is usually the month before the report. The chart and trend use that month.

Lines starting with `-` or `•` become bullet lists. The sections can come in any order in the file; the page order is fixed. A missing section shows "No data provided." Past reports in `archive/` are working examples.

## Publishing a new report

1. Create an `incoming_reports/` folder if it doesn't exist, and put the new `.txt` reports in it, one per city. You can publish one city without the other.
2. Run:
   ```sh
   python update_site.py
   ```
3. The script:
   - picks the newest `.txt` for each city in `incoming_reports/` and parses it
   - updates the matching sections in `index.html` or `atlanta.html` and the "Last Updated" date
   - adds the ABI value to that city's history file and redraws the chart with the last twelve months (a month with no reading shows N/A) and the change since the previous reading
   - opens an approval dialog where you can edit the commit message, then commits and pushes. **Cancel** aborts without pushing.
   - moves the reports to `archive/`, but only if the push succeeded

To update the pages and archive the reports without committing or pushing, run `python update_site.py --no-push`. The monthly automation uses this, then opens a pull request; merging it publishes the report.

`verify_push.py` shows the same approval dialog for a manual `git push`. It can be wired up as a pre-push hook.

## Project structure

```
index.html, atlanta.html               The New York and Atlanta pages
style.css, abi_chart.css               Styles
update_site.py                         Parse → update HTML → commit/push → archive
gui_utils.py                           Approval dialog (customtkinter, follows the Windows light/dark theme)
verify_push.py                         Push confirmation dialog
abi_history.json                       ABI Northeast readings by month
abi_history_atlanta.json               ABI South readings by month
archive/                               Processed reports
```

## Requirements

- Python 3.10+
- `customtkinter` (`pip install customtkinter`) for the approval dialog. The dialog is tuned for Windows (DPI scaling, theme detection).
- Git with push access to this repo

> **Note:** If `tkinter`/`customtkinter` can't be imported (headless machines, Codespaces), the approval step **auto-approves** and pushes without asking.
