import argparse
import os
import glob
import html as html_lib
import re
import shutil
import subprocess
from datetime import datetime
import json
import math
import gui_utils

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INCOMING_DIR = os.path.join(BASE_DIR, 'incoming_reports')
ARCHIVE_DIR = os.path.join(BASE_DIR, 'archive')

# One page per tab. 'region' is the ABI region the page reports.
# National comes first so its new score is saved before the city charts draw it.
CITIES = {
    'National': {
        'page': os.path.join(BASE_DIR, 'national.html'),
        'abi_history': os.path.join(BASE_DIR, 'abi_history_national.json'),
        'region': 'National',
    },
    'New York': {
        'page': os.path.join(BASE_DIR, 'index.html'),
        'abi_history': os.path.join(BASE_DIR, 'abi_history.json'),
        'region': 'Northeast',
    },
    'Atlanta': {
        'page': os.path.join(BASE_DIR, 'atlanta.html'),
        'abi_history': os.path.join(BASE_DIR, 'abi_history_atlanta.json'),
        'region': 'South',
    },
}

REGIONS = '|'.join(city['region'] for city in CITIES.values())

def city_of_report(file_path):
    """Atlanta or National if the file name or the report's first line says so, otherwise New York."""
    with open(file_path, 'r', encoding='utf-8') as f:
        first_line = f.readline()
    name = f'{os.path.basename(file_path)} {first_line}'.lower()
    if 'atlanta' in name:
        return 'Atlanta'
    if re.search(r'(?<![a-z])(?:national|nationwide)', name):
        return 'National'
    return 'New York'

def get_latest_reports():
    """Return the newest pending report for each page, as {city name: file path}."""
    latest = {}
    for path in sorted(glob.glob(os.path.join(INCOMING_DIR, '*.txt')), key=os.path.getmtime):
        latest[city_of_report(path)] = path
    return {name: latest[name] for name in CITIES if name in latest}

def parse_report(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    sections = {}
    
    # Headers regex patterns
    # Support both [HEADER] and **Header** formats
    h_filings = r'(?:\[FILINGS\]|\*\*Filings & Permits\*\*)'
    h_abi = rf'(?:\[ABI\]|\*\*ABI \((?:{REGIONS})\)\*\*)'
    h_rates = r'(?:\[RATES\]|\*\*Rates & Incentives\*\*)'
    h_takeaways = r'(?:\[TAKEAWAYS\]|\*\*Key Takeaways\*\*)'
    h_sources = r'(?:\[SOURCES\]|\*\*Sources\*\*)'
    
    # Lookahead for any header or end of string
    any_header = f'(?:{h_filings}|{h_abi}|{h_rates}|{h_takeaways}|{h_sources}|$)'

    filings_match = re.search(rf'{h_filings}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    abi_match = re.search(rf'{h_abi}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    rates_match = re.search(rf'{h_rates}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    takeaways_match = re.search(rf'{h_takeaways}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)

    sources_match = re.search(rf'{h_sources}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)

    sections['filings'] = filings_match.group(1).strip() if filings_match else "No data provided."
    sections['abi'] = abi_match.group(1).strip() if abi_match else "No data provided."
    sections['rates'] = rates_match.group(1).strip() if rates_match else "No data provided."
    sections['takeaways'] = takeaways_match.group(1).strip() if takeaways_match else "No data provided."
    sections['sources'] = sources_match.group(1).strip() if sources_match else "No sources listed for this report."
    
    # Extract Title (First line)
    title_match = re.search(r'^(.*)', content)
    sections['title'] = title_match.group(1) if title_match else "NYC AEC Monthly Report"
    
    return sections

def format_content_to_html(text):
    # Convert bullet points
    lines = text.split('\n')
    html_lines = []
    
    # Simple list detection
    in_list = False
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
            
        if line.startswith('•') or line.startswith('-'):
            if not in_list:
                html_lines.append('<ul>')
                in_list = True
            clean_line = line.lstrip('•- ').strip()
            # Bolt specific key phrases
            clean_line = re.sub(rf'(ABI (?:{REGIONS}) — \d+\.\d+)', r'<strong>\1</strong>', clean_line)
            html_lines.append(f'<li>{clean_line}</li>')
        else:
            if in_list:
                html_lines.append('</ul>')
                in_list = False
            html_lines.append(f'<p>{line}</p>')
            
    if in_list:
        html_lines.append('</ul>')
        
    return '\n'.join(html_lines)

def format_sources_to_html(text):
    """Like the other sections, but [title](https://...) becomes a link and all other text is escaped."""
    escaped = html_lib.escape(text)
    linked = re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)', r'<a href="\2">\1</a>', escaped)
    return format_content_to_html(linked)

MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']

def month_index(entry):
    """Count months from year 0, so consecutive months differ by exactly 1."""
    return int(entry['year']) * 12 + MONTHS.index(entry['month'])

def update_abi_history(abi_section_text, city):
    """
    Reads "ABI <region> — 47.5 (Nov 2026)" from the report, saves the value under
    the month it measures (not the month of the report), and returns the history.
    """
    region = city['region']
    history = load_abi_history(city['abi_history'])

    match = re.search(rf'ABI {region} — (\d+(?:\.\d+)?)\s*\(([A-Za-z]{{3}})[a-z]*\.? (\d{{4}})\)', abi_section_text)
    if not match or match.group(2).upper() not in MONTHS:
        print(f'Warning: No "ABI {region} — <value> (<Mon YYYY>)" line found. ABI history left unchanged.')
        return history

    new_entry = {
        "month": match.group(2).upper(),
        "year": match.group(3),
        "value": float(match.group(1))
    }

    # Replace any earlier value for the same month, then keep the list in date order
    history = [e for e in history if month_index(e) != month_index(new_entry)]
    history.append(new_entry)
    history.sort(key=month_index)

    with open(city['abi_history'], 'w') as f:
        json.dump(history, f, indent=4)

    return history

def last_months(history, count=12, through=0):
    """
    Return the last `count` calendar months, ending at the newest reading or at
    month index `through` if that is later. A month with no reading has value None.
    """
    if not history:
        return []
    by_month = {month_index(e): e for e in history}
    end = max(max(by_month), through)
    return [
        by_month.get(i, {"month": MONTHS[i % 12], "year": str(i // 12), "value": None})
        for i in range(end - count + 1, end + 1)
    ]

def load_abi_history(history_file):
    if not os.path.exists(history_file):
        return []
    with open(history_file, 'r') as f:
        return json.load(f)

def line_html(months, scores, y_pct, name, style='', years_back=0):
    """
    Draw national scores over the bars as a line. The SVG covers the columns exactly:
    each month is 1 unit wide and the height is 100 units. With `years_back`, each
    column shows the same month that many years earlier. A month with no reading
    leaves a gap in the line.
    """
    path, dots, readings = [], [], []
    pen = 'M'
    for i, month in enumerate(months):
        value = scores.get(month_index(month) - 12 * years_back)
        if value is None:
            pen = 'M'
            continue
        x, y = i + 0.5, round(100 - y_pct(value), 2)
        path.append(f'{pen}{x} {y}')
        pen = 'L'
        reading = f"{month['month']} {int(month['year']) - years_back}: {value}"
        readings.append(reading)
        dots.append(f'<path class="national-dot" d="M{x} {y}h0"><title>National, {reading}</title></path>')
    if not readings:
        return ''
    return (f'<svg class="{f"national-line {style}".strip()}" viewBox="0 0 {len(months)} 100" preserveAspectRatio="none" '
            f'role="img" aria-label="{name}. {", ".join(readings)}">'
            f'<path d="{" ".join(path)}"/>{"".join(dots)}</svg>')

def year_range(months, years_back=0):
    """Name the period the chart covers, such as "Dec 2025 – Nov 2026"."""
    first, last = (f"{m['month'].title()} {int(m['year']) - years_back}" for m in (months[0], months[-1]))
    return f'{first} – {last}'

def generate_abi_chart_html(city):
    """
    Bars for the page's own region. The city pages add a line for the national score;
    the nationwide page adds a line for each of the previous two years.
    """
    is_national = city is CITIES['National']
    national = {month_index(e): e['value'] for e in load_abi_history(CITIES['National']['abi_history'])}
    years_back = [1, 2] if is_national else [0]

    # Run through the newest national month, even if the region has no reading for it yet
    months = last_months(load_abi_history(city['abi_history']), through=max(national, default=0))
    if not months:
        return ""

    # Centered on 50. Widens past 40-60 when a reading would not fit.
    def line_values(entry):
        return [national.get(month_index(entry) - 12 * n) for n in years_back]

    values = [v for e in months for v in [e['value'], *line_values(e)]]
    max_diff = max(abs(v - 50) for v in values if v is not None)
    half_range = max(10, math.ceil(max_diff * 1.25 / 5) * 5)

    def y_pct(value):
        """Height of a score in the chart, as a percentage from the bottom."""
        return round((value - 50 + half_range) / (2 * half_range) * 100, 2)

    html_parts = ['<div class="abi-chart-container"><div class="chart-baseline" style="bottom: 50%;"></div>']

    for i, entry in enumerate(months):
        val = entry['value']
        label = entry['month']
        # Show the year above the first month and above each January
        if i == 0 or label == 'JAN':
            label = f"{entry['year']}<br>{label}"

        # Scores sit above the bar and the lines
        top = max(y_pct(v) for v in (val, 50, *line_values(entry)) if v is not None)

        if val is None:
            mark = f'<div class="chart-value" style="bottom: {top}%;">N/A</div>'
        else:
            # Bars grow from the 50 line
            bar_class = 'hatch-green' if val >= 50 else 'hatch-red'
            height = round(abs(y_pct(val) - 50), 2)
            mark = f'''<div class="chart-bar {bar_class}" style="bottom: {min(y_pct(val), 50)}%; height: {height}%;"></div>
            <div class="chart-value" style="bottom: {top}%;">{val}</div>'''

        html_parts.append(f'''
        <div class="chart-column">
            {mark}
            <div class="chart-label">{label}</div>
        </div>''')

    if is_national:
        bar_name = year_range(months)
        # Oldest first, so the more recent year is drawn on top
        lines = [
            (line_html(months, national, y_pct, f'National score, {year_range(months, n)}', f'years-back-{n}', n),
             f'years-back-{n}', year_range(months, n))
            for n in reversed(years_back)
        ]
    else:
        bar_name = f"{city['region']}, 3-month average"
        lines = [(line_html(months, national, y_pct, 'National score'), '', 'National, single month')]
    lines = [line for line in lines if line[0]]

    html_parts.append(f'{"".join(svg for svg, _, _ in lines)}</div>')
    if lines:
        # Legend runs from the newest period to the oldest
        entries = ''.join(f'''
            <span><i class="{f"legend-line {style}".strip()}"></i>{name}</span>''' for _, style, name in reversed(lines))
        html_parts.append(f'''
        <div class="chart-legend">
            <span><i class="legend-bar"></i>{bar_name}</span>{entries}
        </div>''')
    return f'<!-- ABI chart -->{"".join(html_parts)}<!-- End ABI chart -->'

def redraw_chart(city):
    """Redraw a page's chart from the saved scores, leaving the rest of the page alone."""
    with open(city['page'], 'r', encoding='utf-8') as f:
        html = f.read()
    chart_html = generate_abi_chart_html(city)
    html = re.sub(r'<!-- ABI chart -->.*?<!-- End ABI chart -->', lambda _: chart_html, html, flags=re.DOTALL)
    with open(city['page'], 'w', encoding='utf-8') as f:
        f.write(html)

def update_html(sections, city, report_date_str=None):
    region = city['region']
    with open(city['page'], 'r', encoding='utf-8') as f:
        html = f.read()

    # ABI Chart Injection
    abi_history = update_abi_history(sections['abi'], city)
    
    # Visualize only the last 12 months from the full history
    chart_html = generate_abi_chart_html(city)
    
    # Clean ABI text - Remove the specific data line that is now in the chart
    # Matches any line containing "ABI <region>" and a number
    cleaned_abi_text = re.sub(rf'(?m)^.*?ABI {region}.*?\d+.*(?:\r?\n)?', '', sections['abi'], flags=re.IGNORECASE)
    
    # Remove existing manual Trend line to replace with verified calculation
    cleaned_abi_text = re.sub(r'(?m)^.*?Trend.*(?:\r?\n)?', '', cleaned_abi_text, flags=re.IGNORECASE)
    
    # Generate Verified Trend Bullet
    trend_bullet = ""
    if len(abi_history) >= 2:
        curr = abi_history[-1]
        prev = abi_history[-2]
        diff = curr['value'] - prev['value']
        
        direction = "STABLE"
        if diff > 0.05: direction = "UP"
        elif diff < -0.05: direction = "DOWN"
        
        trend_bullet = f"Trend — {direction} ({diff:+.1f} pts from {prev['month']} {prev['year']})"
        
        # Prepend verified trend to text
        cleaned_abi_text = f"• {trend_bullet}\n" + cleaned_abi_text.strip()
    
    # Prepend chart to ABI content if it exists
    full_abi_content = chart_html + format_content_to_html(cleaned_abi_text)

    # Append Chart Explainer
    explainer_text = "Note: ABI is a diffusion index where 50 indicates stable conditions, >50 indicates growth, and <50 indicates contraction."
    if city is CITIES['National']:
        explainer_text += " The lines show the same months one and two years earlier. AIA sometimes revises past scores, and later revisions are not shown."
    else:
        explainer_text += " AIA publishes regional scores as three-month averages and the national score for a single month, so the national line moves more."
    full_abi_content += f'<p class="chart-explainer">{explainer_text}</p>'
    
    # Construct Full ABI Section HTML
    abi_section_html = f'''
        <!-- Section 3: ABI ({region}) -->
        <section class="abi">
            <h2>03. ABI ({region})</h2>
            <div id="abi-content" class="content-block">{full_abi_content}</div>
        </section>
        '''

    # Function to replace content inside a div with specific ID
    def replace_section(html_content, section_id, new_html):
        pattern = f'(<div id="{section_id}"[^>]*>)(.*?)(</div>)'
        # A function, so backslashes in the new text are kept as they are
        return re.sub(pattern, lambda m: m.group(1) + new_html + m.group(3), html_content, flags=re.DOTALL)

    html = replace_section(html, 'filings-content', format_content_to_html(sections['filings']))
    
    # Robust Replacement for ABI Section
    # Matches everything from <!-- Section 3: ... --> to just before <!-- Section 4: ... -->
    # This ensures we replace the ENTIRE block structure, avoiding nested div issues
    abi_pattern = rf'(<!-- Section 3: ABI \({region}\) -->.*?)(?=<!-- Section 4:)'
    html = re.sub(abi_pattern, abi_section_html.strip() + '\n\n        ', html, flags=re.DOTALL)
    
    html = replace_section(html, 'rates-content', format_content_to_html(sections['rates']))
    html = replace_section(html, 'takeaways-content', format_content_to_html(sections['takeaways']))
    
    html = replace_section(html, 'rates-content', format_content_to_html(sections['rates']))
    html = replace_section(html, 'takeaways-content', format_content_to_html(sections['takeaways']))
    html = replace_section(html, 'sources-content', format_sources_to_html(sections['sources']))

    # Update Timestamp
    timestamp = datetime.now().strftime("%m-%d-%y")
    html = re.sub(r'(<div id="last-updated">).*?(</div>)', f'\\1Last Updated {timestamp}\\2', html, flags=re.DOTALL)

    # Update Report Month if provided
    if report_date_str:
         html = re.sub(r'(<div id="report-month">).*?(</div>)', f'\\1{report_date_str}\\2', html, flags=re.DOTALL)

    with open(city['page'], 'w', encoding='utf-8') as f:
        f.write(html)
    
    print(f"Updated {os.path.basename(city['page'])} with new content at {timestamp}")

def git_deploy():
    try:
        print("Starting Git deployment...")
        
        # Human Approval Step
        default_msg = "Weekly Update via Automation Script"
        approved, final_msg = gui_utils.get_user_approval(default_msg)
        
        if not approved:
            print("Deployment ABORTED by user.")
            print("File preserved in incoming_reports for later processing.")
            return False # Signal abort
            
        subprocess.run(["git", "add", "."], cwd=BASE_DIR, check=True)
        subprocess.run(["git", "commit", "-m", final_msg], cwd=BASE_DIR, check=True)
        
        # Set bypass flag to avoid double popup from pre-push hook
        env = os.environ.copy()
        env['BYPASS_HOOK'] = '1'
        subprocess.run(["git", "push"], cwd=BASE_DIR, check=True, env=env)
        print("Git push successful.")
        return True # Signal success
        
    except Exception as e:
        print(f"Git operation failed: {e}")
        # Even if git fails, we might want to continue or stop. 
        # Typically if git fails we might NOT want to archive the file? 
        # Let's assume we proceed to archive only if success or handled elsewhere.
        # But per original logic, it continued. Let's return False to prevent archiving if that was the intent,
        # but to match previous behavior (continue with archive), we can return True or handle differently.
        # The user said "If Cancel, abort immediately and NOT push or archive".
        return False


def archive_report(report_file):
    filename = os.path.basename(report_file)
    shutil.move(report_file, os.path.join(ARCHIVE_DIR, filename))
    print(f"Moved {filename} to archive/.")

def main():
    parser = argparse.ArgumentParser(description="Publish the newest report for each page in incoming_reports/.")
    parser.add_argument('--no-push', action='store_true',
                        help="update the pages and archive the reports, but leave git alone")
    args = parser.parse_args()

    print("Checking for new reports...")
    latest_files = get_latest_reports()
    
    if not latest_files:
        print("No new reports found in incoming_reports/.")
        return

    try:
        for city_name, report_file in latest_files.items():
            print(f"Processing {city_name} report: {report_file}")
            sections = parse_report(report_file)
            
            # Extract date from filename
            basename = os.path.basename(report_file)
            report_date_str = None
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', basename)
            if date_match:
                try:
                    dt = datetime.strptime(date_match.group(1), '%Y-%m-%d')
                    report_date_str = f"{dt.strftime('%b').upper()}<br>{dt.strftime('%Y')}"
                except ValueError:
                    pass

            update_html(sections, CITIES[city_name], report_date_str)

        # A new national score also belongs on the charts of cities with no new report
        if 'National' in latest_files:
            for city_name, city in CITIES.items():
                if city_name not in latest_files:
                    redraw_chart(city)
        
        # Git operations: one commit covers every page updated above
        if args.no_push or git_deploy():
            # Archive files ONLY if deployment succeeded (or was skipped on purpose)
            for report_file in latest_files.values():
                archive_report(report_file)
        else:
            print("Skipping archive step due to deployment abort/failure.")
        
    except Exception as e:
        print(f"Error processing file: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
