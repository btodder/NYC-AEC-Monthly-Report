import argparse
import os
import glob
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

# One page per city. 'region' is the ABI region the city belongs to.
CITIES = {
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

def city_of_report(file_path):
    """Atlanta if the file name or the report's first line says so, otherwise New York."""
    with open(file_path, 'r', encoding='utf-8') as f:
        first_line = f.readline()
    if 'atlanta' in (os.path.basename(file_path) + first_line).lower():
        return 'Atlanta'
    return 'New York'

def get_latest_reports():
    """Return the newest pending report for each city, as {city name: file path}."""
    latest = {}
    for path in sorted(glob.glob(os.path.join(INCOMING_DIR, '*.txt')), key=os.path.getmtime):
        latest[city_of_report(path)] = path
    return latest

def parse_report(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    sections = {}
    
    # Headers regex patterns
    # Support both [HEADER] and **Header** formats
    h_filings = r'(?:\[FILINGS\]|\*\*Filings & Permits\*\*)'
    h_abi = r'(?:\[ABI\]|\*\*ABI \((?:Northeast|South)\)\*\*)'
    h_rates = r'(?:\[RATES\]|\*\*Rates & Incentives\*\*)'
    h_takeaways = r'(?:\[TAKEAWAYS\]|\*\*Key Takeaways\*\*)'
    
    # Lookahead for any header or end of string
    any_header = f'(?:{h_filings}|{h_abi}|{h_rates}|{h_takeaways}|$)'

    filings_match = re.search(rf'{h_filings}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    abi_match = re.search(rf'{h_abi}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    rates_match = re.search(rf'{h_rates}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)
    takeaways_match = re.search(rf'{h_takeaways}\s*(.*?)\s*(?={any_header})', content, re.DOTALL | re.IGNORECASE)

    sections['filings'] = filings_match.group(1).strip() if filings_match else "No data provided."
    sections['abi'] = abi_match.group(1).strip() if abi_match else "No data provided."
    sections['rates'] = rates_match.group(1).strip() if rates_match else "No data provided."
    sections['takeaways'] = takeaways_match.group(1).strip() if takeaways_match else "No data provided."
    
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
            clean_line = re.sub(r'(ABI (?:Northeast|South) — \d+\.\d+)', r'<strong>\1</strong>', clean_line)
            html_lines.append(f'<li>{clean_line}</li>')
        else:
            if in_list:
                html_lines.append('</ul>')
                in_list = False
            html_lines.append(f'<p>{line}</p>')
            
    if in_list:
        html_lines.append('</ul>')
        
    return '\n'.join(html_lines)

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

def last_months(history, count=12):
    """Return the last `count` calendar months; a month with no reading has value None."""
    if not history:
        return []
    by_month = {month_index(e): e for e in history}
    end = max(by_month)
    return [
        by_month.get(i, {"month": MONTHS[i % 12], "year": str(i // 12), "value": None})
        for i in range(end - count + 1, end + 1)
    ]

def load_abi_history(history_file):
    if not os.path.exists(history_file):
        return []
    with open(history_file, 'r') as f:
        return json.load(f)

def generate_abi_chart_html(history):
    if not history:
        return ""

    # Chart Configuration
    # Centered on 50. Widens past 40-60 when a reading would not fit.
    max_diff = max((abs(e['value'] - 50) for e in history if e['value'] is not None), default=0)
    half_range = max(10, math.ceil(max_diff * 1.25 / 5) * 5)
    min_y = 50 - half_range
    max_y = 50 + half_range
    range_y = max_y - min_y
    baseline_y = 50
    # Calculate baseline position percentage (from bottom)
    baseline_pct = ((baseline_y - min_y) / range_y) * 100

    html_parts = ['<div class="abi-chart-container">']
    html_parts.append(f'<div class="chart-baseline" style="bottom: {baseline_pct}%;"></div>')

    for i, entry in enumerate(history):
        val = entry['value']
        # Use 'month' for the chart label,fallback to 'date' for backward compatibility if needed (though we migrated)
        label = entry.get('month', entry.get('date', ''))
        # Show the year above the first month and above each January
        if i == 0 or label == 'JAN':
            label = f"{entry['year']}<br>{label}"
        
        if val is None:
            html_parts.append(f'''
        <div class="chart-column">
            <div class="chart-value" style="bottom: 50%; margin-bottom: 5px;">N/A</div>
            <div class="chart-label">{label}</div>
        </div>
        ''')
            continue

        # Calculate height and position
        is_positive = val >= baseline_y
        
        # Distance from baseline
        diff = abs(val - baseline_y)
        height_pct = (diff / range_y) * 100
        
        # If positive, bottom is baseline. If negative, top is baseline (bottom is baseline - height)
        # Actually easier: use bottom position relative to scale
        
        if is_positive:
            bottom_pos = baseline_pct
            bar_class = "hatch-green"
            val_pos_style = f"bottom: {height_pct + 5}%;"
        else:
            bottom_pos = baseline_pct - height_pct
            bar_class = "hatch-red"
            val_pos_style = f"top: {height_pct + 5}%;" # Inside/below bar? 
            # For negative bars growing down, let's position:
            # bottom = (val - min_y) / range * 100
            
        # Simplified positioning:
        bar_bottom_pct = ((val - min_y) / range_y) * 100
        bar_height_pct = height_pct
        
        # Correct logic for absolute bars:
        # If val > 50: bottom = 50%, height = (val-50)%
        # If val < 50: top = 50% (from bottom), or bottom = val%, height = (50-val)%
        
        if is_positive:
            style = f"bottom: {baseline_pct}%; height: {height_pct}%;"
            val_html = f'<div class="chart-value" style="bottom: 100%; margin-bottom: 5px;">{val}</div>'
        else:
             # For negative, bar starts at val and goes up to baseline
             style = f"bottom: {((val - min_y)/range_y)*100}%; height: {height_pct}%;"
             val_html = f'<div class="chart-value" style="top: 100%; margin-top: 5px;">{val}</div>'

        col_html = f'''
        <div class="chart-column">
            <div class="chart-bar {bar_class}" style="{style}">
                {val_html}
            </div>
            <div class="chart-label">{label}</div>
        </div>
        '''
        html_parts.append(col_html)

    html_parts.append('</div>')
    return "".join(html_parts)

def update_html(sections, city, report_date_str=None):
    region = city['region']
    with open(city['page'], 'r', encoding='utf-8') as f:
        html = f.read()

    # ABI Chart Injection
    abi_history = update_abi_history(sections['abi'], city)
    
    # Visualize only the last 12 months from the full history
    chart_html = generate_abi_chart_html(last_months(abi_history))
    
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
    full_abi_content += f'<p class="chart-explainer">{explainer_text}</p>'
    
    # Construct Full ABI Section HTML
    abi_section_html = f'''
        <!-- Section 2: ABI ({region}) -->
        <section class="abi">
            <h2>02. ABI ({region})</h2>
            <div id="abi-content" class="content-block">{full_abi_content}</div>
        </section>
        '''

    # Function to replace content inside a div with specific ID
    def replace_section(html_content, section_id, new_html):
        pattern = f'(<div id="{section_id}"[^>]*>)(.*?)(</div>)'
        replacement = f'\\1{new_html}\\3'
        return re.sub(pattern, replacement, html_content, flags=re.DOTALL)

    html = replace_section(html, 'filings-content', format_content_to_html(sections['filings']))
    
    # Robust Replacement for ABI Section
    # Matches everything from <!-- Section 2: ... --> to just before <!-- Section 3: ... -->
    # This ensures we replace the ENTIRE block structure, avoiding nested div issues
    abi_pattern = rf'(<!-- Section 2: ABI \({region}\) -->.*?)(?=<!-- Section 3:)'
    html = re.sub(abi_pattern, abi_section_html.strip() + '\n\n        ', html, flags=re.DOTALL)
    
    html = replace_section(html, 'rates-content', format_content_to_html(sections['rates']))
    html = replace_section(html, 'takeaways-content', format_content_to_html(sections['takeaways']))
    
    html = replace_section(html, 'rates-content', format_content_to_html(sections['rates']))
    html = replace_section(html, 'takeaways-content', format_content_to_html(sections['takeaways']))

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
    parser = argparse.ArgumentParser(description="Publish the newest report for each city in incoming_reports/.")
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
        
        # Git operations: one commit covers every city updated above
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
