# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

LinkedIn Job Scraper — automated application to data/engineering jobs on LinkedIn. Uses Playwright for browser automation with three operational modes:
- **Tabs mode**: Finds relevant jobs and opens each in a browser tab (user applies manually)
- **Auto-apply mode**: Automatically submits Easy Apply forms
- **Dry-run mode**: Tests scraping logic without submissions

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# Create .env with LinkedIn credentials
echo "linkedinusername=your@email.com" > .env
echo "linkedinpass=yourpassword" >> .env
```

## Running the Scraper

```bash
# Interactive CLI (activates venv automatically)
./run.sh

# Direct Python
python3 main.py --mode tabs        # open jobs in browser tabs
python3 main.py --mode apply       # auto-submit Easy Apply
python3 main.py --mode apply --max-jobs 20
python3 main.py --mode dry-run     # test without submitting
```

## Architecture

**Core modules:**
- [linkedin_scraper.py](linkedin_scraper.py) — Playwright automation: login, job search, Easy Apply form handling, session persistence
- [main.py](main.py) — CLI entry point; reads `.env` credentials, dispatches to `run()` or `run_tabs_mode()`
- [cv_matcher.py](cv_matcher.py) — keyword-based CV selection; also owns `RELEVANT_TITLE_KEYWORDS` / `EXCLUDE_TITLE_KEYWORDS` for title filtering
- [tracker.py](tracker.py) — CSV-based application log (`applied_jobs.csv`); `load_applied()` returns a set of already-processed job IDs to prevent duplicates

**Other files:**
- `CVs/` — resume `.docx` files named by specialization (CV1_PowerBI, CV2_DataEngineer, CV3_AI_Automation, CV4_SolutionsArchitect, DB_Developer)
- `Workflow 1 - Job Scraper FINAL.json` — n8n automation workflow (companion to the Python scraper)
- `.linkedin_session` — persisted browser cookies (auto-created; skips login on subsequent runs)
- `applied_jobs.csv` — append-only log; status values: `applied`, `dry_run`, `failed`, `skipped_restricted`, `opened`

## Session Limits & Configuration

Per-session job targets are defined in `COUNTRIES` at [linkedin_scraper.py:17](linkedin_scraper.py#L17):

```python
COUNTRIES = [
    ('United States', '103644278', 10),
    ('Canada',        '101174742', 10),
    ('Pakistan',      '100391691',  4),
]
```

Limits are **per script execution**, not per calendar day. `tracker.py` contains `count_applied_today()` but it is not currently wired into the main flow.

## Job Filtering

Two-layer filter before any application attempt:

1. **Title filter** ([cv_matcher.py:64](cv_matcher.py#L64)): title must match `RELEVANT_TITLE_KEYWORDS` and must not match `EXCLUDE_TITLE_KEYWORDS` (wrong domain, too junior/senior)
2. **Description hard-reject** ([linkedin_scraper.py:37](linkedin_scraper.py#L37)): skips jobs requiring US/UK citizenship, security clearance, or casino/gambling roles

## CV Matching Logic

`match_cv(job_title, job_description)` in [cv_matcher.py:115](cv_matcher.py#L115) scores each CV profile by keyword hit count against `title + description`. Highest score wins; falls back to `DEFAULT_CV` (CV1_PowerBI) on zero matches.

To add a new CV:
1. Place `.docx` file in `CVs/`
2. Add an entry to `CV_PROFILES` with keywords drawn from the resume content
3. Add matching keywords to `RELEVANT_TITLE_KEYWORDS` if needed

## Two-Pass Job Processing (auto-apply mode)

`process_search_page()` in [linkedin_scraper.py:393](linkedin_scraper.py#L393):
- **Pass 1**: scrolls the results list (6 rounds) and collects `job_id`, `title`, `company` for all visible jobs that pass the title filter and aren't already in `applied`
- **Pass 2**: reloads the search page for each collected job, clicks the card to open the right panel, reads the full description, runs the hard-reject check, selects CV, then calls `handle_easy_apply()`

The search URL always filters for: remote work (`f_WT=2`), Easy Apply only (`f_AL=true`), sorted by date (`sortBy=DD`).

## Easy Apply Form Handling

`handle_easy_apply()` in [linkedin_scraper.py:291](linkedin_scraper.py#L291) steps through the modal up to 10 times:
- Uploads the selected CV via hidden `input[type="file"]`
- Auto-selects first radio option in any unanswered radio group
- Picks the second `<option>` in any empty required `<select>` (skips placeholder)
- Clicks Submit/Continue/Review buttons by `aria-label` first, then falls back to the primary blue button

## Diagnostics

If fewer jobs are applied than expected:
1. Check `applied_jobs.csv` — jobs already logged as `applied`, `failed`, or `skipped_restricted` are permanently skipped
2. Verify `.env` credentials
3. Watch the browser window — LinkedIn may show CAPTCHA or redirect to auth wall; press Enter in the terminal to resume after completing manual verification
4. Check title filters in `cv_matcher.py` — relevant keywords or exclusions may need tuning
