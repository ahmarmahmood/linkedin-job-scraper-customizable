# LinkedIn Job Scraper — Customizable

A Python-based LinkedIn job automation tool that finds and applies to relevant jobs using Playwright browser automation. Supports three modes: manual tab-opening, full auto-apply, and dry-run testing.

---

## Features

- **Smart CV matching** — automatically selects the most relevant resume based on job title and description keywords
- **Duplicate prevention** — tracks all processed jobs in a CSV log so you never apply to the same role twice
- **Three run modes** — open tabs manually, auto-submit Easy Apply forms, or dry-run without submissions
- **Multi-country search** — configurable per-session limits across United States, Canada, Pakistan (or any LinkedIn geo)
- **Session persistence** — saves LinkedIn cookies so you skip login on subsequent runs
- **Title & description filters** — include/exclude keywords keep applications targeted to your actual skillset

---

## How It Works

1. Logs into LinkedIn (restores saved session if available)
2. Searches across configurable queries (e.g. "data engineer", "power bi", "etl developer")
3. **Pass 1** — scrolls search results and collects all matching job cards
4. **Pass 2** — opens each job, reads the full description, checks hard-reject rules, selects the best CV, and either opens a tab or submits Easy Apply
5. Logs every outcome to `applied_jobs.csv`

---

## Project Structure

```
├── main.py                  # CLI entry point
├── linkedin_scraper.py      # Playwright automation core
├── cv_matcher.py            # CV selection + title/description filtering
├── tracker.py               # CSV application log
├── run.sh                   # Interactive bash wrapper
├── requirements.txt
├── CVs/                     # Your resume .docx files (excluded from repo)
└── applied_jobs.csv         # Auto-generated application history (excluded)
```

---

## Setup

**Requirements:** Python 3.10+, Google Chrome/Chromium

```bash
# 1. Clone the repo
git clone https://github.com/ahmarmahmood/linkedin-job-scraper-customizable.git
cd linkedin-job-scraper-customizable

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
playwright install chromium

# 4. Add your credentials
cp .env.example .env
# Edit .env and fill in your LinkedIn email and password
```

**.env format:**
```
linkedinusername=your@email.com
linkedinpass=yourpassword
```

---

## Running

```bash
# Interactive menu (recommended)
./run.sh

# Or directly
python3 main.py --mode tabs       # Find jobs, open each in a browser tab
python3 main.py --mode apply      # Auto-submit Easy Apply forms
python3 main.py --mode dry-run    # Test without submitting anything
```

---

## Customization

### 1. Set your job targets per country

Edit `COUNTRIES` in `linkedin_scraper.py`:

```python
COUNTRIES = [
    ('United States', '103644278', 10),   # (name, LinkedIn geo ID, session limit)
    ('Canada',        '101174742', 10),
    ('Pakistan',      '100391691',  4),
]
```

Find a country's geo ID by searching on LinkedIn Jobs and copying the `geoId=` value from the URL.

### 2. Add or change search queries

Edit `SEARCH_QUERIES` in `linkedin_scraper.py`:

```python
SEARCH_QUERIES = [
    'data engineer',
    'data analyst power bi',
    'azure data engineer',
    # add your own...
]
```

### 3. Configure your CVs

Place your resume `.docx` files in the `CVs/` folder. Then edit `CV_PROFILES` in `cv_matcher.py` — each entry maps a filename to a list of keywords:

```python
CV_PROFILES = {
    'MyCV_DataEngineer.docx': [
        'data engineer', 'databricks', 'spark', 'etl', 'azure', 'dbt',
    ],
    'MyCV_Analyst.docx': [
        'data analyst', 'power bi', 'tableau', 'business intelligence',
    ],
}

DEFAULT_CV = 'MyCV_DataEngineer.docx'   # fallback when no keywords match
```

The scraper scores each CV against the job title + description and uploads the highest-scoring one.

### 4. Tune title filters

Edit `RELEVANT_TITLE_KEYWORDS` and `EXCLUDE_TITLE_KEYWORDS` in `cv_matcher.py` to control which job titles are considered at all:

```python
RELEVANT_TITLE_KEYWORDS = ['data engineer', 'analytics engineer', ...]
EXCLUDE_TITLE_KEYWORDS  = ['intern', 'director', 'machine learning engineer', ...]
```

### 5. Add description hard-rejects

Edit `DESCRIPTION_HARD_REJECT` in `linkedin_scraper.py` to skip jobs whose descriptions contain certain phrases:

```python
DESCRIPTION_HARD_REJECT = [
    'must be a us citizen',
    'security clearance required',
    # add your own...
]
```

---

## Application Log

Every processed job is written to `applied_jobs.csv`:

| Field | Description |
|---|---|
| `job_id` | LinkedIn job ID |
| `title` | Job title |
| `company` | Company name |
| `url` | Job URL |
| `cv_used` | Resume filename that was uploaded |
| `applied_at` | ISO timestamp |
| `status` | `applied` / `dry_run` / `failed` / `skipped_restricted` / `opened` |
| `country` | Country the job was found in |

Jobs already in this file are skipped on future runs, preventing duplicate applications.

---

## Tips

- **First run:** LinkedIn may require CAPTCHA or 2FA — complete it in the browser window, then press **Enter** in the terminal to continue.
- **Session reuse:** `.linkedin_session` stores cookies after login. Delete it to force a fresh login.
- **Rate limiting:** Random delays (0.8–4s) are built in. Don't reduce them aggressively or LinkedIn may flag the account.
- **Dry-run first:** Always test with `--mode dry-run` after changing filters or CVs to verify behavior before live submissions.

---

## Tech Stack

- [Playwright](https://playwright.dev/python/) — browser automation
- [python-dotenv](https://pypi.org/project/python-dotenv/) — credential loading
- [python-docx](https://pypi.org/project/python-docx/) — CV file handling

---

## License

MIT
