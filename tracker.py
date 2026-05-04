import csv
import os
from datetime import date, datetime
from pathlib import Path

TRACKER_FILE = Path(__file__).parent / 'applied_jobs.csv'
FIELDNAMES = ['job_id', 'title', 'company', 'url', 'cv_used', 'applied_at', 'status', 'country']


def load_applied() -> set:
    if not TRACKER_FILE.exists():
        return set()
    with open(TRACKER_FILE, newline='', encoding='utf-8') as f:
        return {row['job_id'] for row in csv.DictReader(f)}


def count_applied_today(country: str) -> int:
    """Count successful applications for a country made today (not dry_run, not failed/skipped)."""
    if not TRACKER_FILE.exists():
        return 0
    today = date.today().isoformat()
    count = 0
    with open(TRACKER_FILE, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if (
                row.get('country', '') == country
                and row.get('applied_at', '').startswith(today)
                and row.get('status') == 'applied'
            ):
                count += 1
    return count


def log_application(
    job_id: str, title: str, company: str, url: str,
    cv_path: str, status: str = 'applied', country: str = '',
):
    file_exists = TRACKER_FILE.exists()
    with open(TRACKER_FILE, 'a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            'job_id': job_id,
            'title': title,
            'company': company,
            'url': url,
            'cv_used': os.path.basename(cv_path),
            'applied_at': datetime.now().isoformat(timespec='seconds'),
            'status': status,
            'country': country,
        })
