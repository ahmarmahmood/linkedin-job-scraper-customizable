import asyncio
import json
import random
import re
from pathlib import Path

from playwright.async_api import async_playwright, Page, BrowserContext, TimeoutError as PWTimeout
from playwright._impl._errors import TargetClosedError

from cv_matcher import match_cv, is_relevant_job
from tracker import load_applied, log_application, count_applied_today

SESSION_FILE = Path(__file__).parent / '.linkedin_session'

# (country_name, linkedin_geo_id, daily_limit)
# Proportion 5:3:2 scaled to 20 total per day
COUNTRIES = [
    ('United States', '103644278', 10),
    ('Canada',        '101174742',  10),
    ('Pakistan',      '100391691',  4),
]

SEARCH_QUERIES = [
    'data engineer',
    'data analyst power bi',
    'azure data engineer',
    'analytics engineer',
    'etl developer',
    'data visualization',
    'sql developer data warehouse',
    'solutions architect data',
    'automation engineer python',
    'data architect',
    'data warehouse engineer',
]

# Hard-reject if description contains these phrases
DESCRIPTION_HARD_REJECT = [
    'must be a us citizen', 'us citizenship required', 'active secret clearance',
    'must be uk citizen', 'security clearance required',
    'casino management', 'gambling operations',
]


async def delay(lo=0.8, hi=2.0):
    await asyncio.sleep(random.uniform(lo, hi))


# ── Session ───────────────────────────────────────────────────────────────────

async def save_session(ctx: BrowserContext):
    try:
        state = await ctx.storage_state()
        SESSION_FILE.write_text(json.dumps(state))
    except Exception:
        pass


async def restore_session(ctx: BrowserContext) -> bool:
    if not SESSION_FILE.exists():
        return False
    try:
        state = json.loads(SESSION_FILE.read_text())
        await ctx.add_cookies(state.get('cookies', []))
        return True
    except Exception:
        return False


# ── Login ─────────────────────────────────────────────────────────────────────

async def login(page: Page, ctx: BrowserContext, email: str, password: str):
    print('Checking saved session...')
    if await restore_session(ctx):
        await page.goto('https://www.linkedin.com/feed/', wait_until='domcontentloaded')
        await delay(2, 3)
        if 'feed' in page.url or 'jobs' in page.url:
            print('✓ Session restored — skipping login.')
            return

    print('Starting login process...')
    await page.goto('https://www.linkedin.com/login', wait_until='domcontentloaded')
    await delay(3, 4)

    # Wait for username field
    try:
        await page.wait_for_selector('#username', timeout=15_000)
        print('✓ Login form loaded.')
    except PWTimeout:
        print('⚠️  Timeout waiting for login form. Checking page...')
        current_url = page.url
        print(f'Current URL: {current_url}')
        if 'feed' in current_url or 'jobs' in current_url:
            print('✓ Already logged in!')
            await save_session(ctx)
            return
        raise Exception('Could not load login form')

    # Fill and submit login form
    print('Filling credentials...')
    try:
        await page.fill('#username', email)
        await delay(0.8, 1.2)
        await page.fill('#password', password)
        await delay(0.8, 1.2)
        print('✓ Credentials entered. Submitting...')
        await page.click('button[type="submit"]')
        await delay(2, 3)
    except Exception as e:
        print(f'✗ Error: {e}')
        raise

    # Wait for successful login
    print('Waiting for authentication...')
    try:
        await page.wait_for_url(lambda url: 'feed' in url or 'jobs' in url or 'mynetwork' in url, timeout=20_000)
        print('✓ Login successful!')
    except PWTimeout:
        # Check if we're actually logged in despite timeout
        await delay(2, 2)
        if 'login' not in page.url.lower():
            print('✓ Login completed (manual check).')
        else:
            print('⚠️  Please complete verification in browser and press Enter...')
            input()

    await save_session(ctx)
    print('✓ Session saved.')


def _is_still_logged_in(url: str) -> bool:
    return 'authwall' not in url and 'login' not in url and 'signup' not in url


# ── Right-panel description ───────────────────────────────────────────────────

async def get_right_panel_description(page: Page) -> str:
    """Read the full job description from the right panel of the search results page."""
    # Scroll the right panel (details pane) to load lazy content
    try:
        panel = await page.query_selector(
            '.jobs-search__job-details--container, '
            '.jobs-details, '
            '[data-view-name="job-details"]'
        )
        if panel:
            await panel.evaluate('el => el.scrollTo(0, el.scrollHeight)')
            await delay(0.8, 1.2)
    except Exception:
        pass

    # Expand "Show more" in description
    for btn_text in ['Show more', 'See more', 'See full description']:
        try:
            btn = await page.query_selector(f'button:has-text("{btn_text}")')
            if btn and await btn.is_visible():
                await btn.click()
                await delay(0.4, 0.7)
        except Exception:
            pass

    # Scroll back to top of panel so Easy Apply is visible
    try:
        panel = await page.query_selector(
            '.jobs-search__job-details--container, .jobs-details'
        )
        if panel:
            await panel.evaluate('el => el.scrollTo(0, 0)')
            await delay(0.3, 0.5)
    except Exception:
        pass

    # Read description text
    for sel in [
        '#job-details',
        '.jobs-description__content',
        '.jobs-description-content__text',
        '.jobs-box__html-content',
        '.jobs-description',
    ]:
        try:
            el = await page.query_selector(sel)
            if el:
                text = (await el.inner_text()).strip()
                if len(text) > 80:
                    return text[:3000]
        except Exception:
            continue
    return ''


# ── Modal navigation ──────────────────────────────────────────────────────────

MODAL_SELECTORS = [
    '.artdeco-modal',
    '[aria-modal="true"]',
    '[role="dialog"]',
    '.jobs-easy-apply-modal',
]

MODAL_WAIT = ', '.join(MODAL_SELECTORS)


async def _click_next(page: Page) -> str:
    """Click the Easy Apply modal's action button.
    Returns 'submitted', 'next', or 'none'.
    """
    # aria-label (most precise, works regardless of modal container)
    for label in ['Submit application', 'Review your application', 'Continue to next step']:
        btn = await page.query_selector(f'button[aria-label="{label}"]')
        if btn and await btn.is_visible():
            await btn.click()
            return 'submitted' if 'Submit' in label else 'next'

    # Primary (blue) button inside the modal
    for modal_sel in MODAL_SELECTORS:
        primary = await page.query_selector(
            f'{modal_sel} button.artdeco-button--primary'
        )
        if primary and await primary.is_visible():
            text = (await primary.inner_text()).strip().lower()
            await primary.click()
            return 'submitted' if 'submit' in text else 'next'

    return 'none'


# ── Easy Apply ────────────────────────────────────────────────────────────────

async def _find_easy_apply_button(page: Page):
    """Find the job's Easy Apply button — NOT the search filter toggle.
    The real apply button has aria-label="Easy Apply to {title} at {company}".
    The filter toggle just says "Easy Apply" with no 'to' in aria-label.
    """
    # Most reliable: aria-label contains "Easy Apply to" (job-specific button)
    for sel in [
        'button[aria-label*="Easy Apply to"]',
        '.jobs-unified-top-card button[aria-label*="Easy Apply"]',
        '.jobs-details__main-content button[aria-label*="Easy Apply"]',
        '.jobs-s-apply button',
        '.jobs-apply-button',
    ]:
        try:
            el = await page.query_selector(sel)
            if el and await el.is_visible():
                return el
        except Exception:
            pass

    # Fallback: all buttons with "Easy Apply" text — pick the one NOT in the filter bar
    try:
        all_btns = await page.query_selector_all('button[aria-label*="Easy Apply"], button:has-text("Easy Apply")')
        for btn in all_btns:
            label = (await btn.get_attribute('aria-label') or '').lower()
            # Filter toggle aria-label is just "easy apply" with no "to "
            if 'easy apply to ' in label or 'easy apply' in label:
                in_filter = await btn.evaluate(
                    'el => !!el.closest(".search-reusables__filter-binary-toggle, '
                    '.jobs-search-results-filter-list, .artdeco-pill")'
                )
                if not in_filter and await btn.is_visible():
                    return btn
    except Exception:
        pass

    return None


async def _close_modal(page: Page):
    """Close the Easy Apply modal and handle the 'Save this application?' confirmation."""
    try:
        # Click the X / Dismiss button
        dismiss = await page.query_selector(
            'button[aria-label="Dismiss"], '
            'button[aria-label="Cancel"], '
            'button:has-text("✕")'
        )
        if dismiss and await dismiss.is_visible():
            await dismiss.click()
            await delay(0.5, 1.0)

        # Handle "Save this application?" → click Discard
        discard = await page.query_selector('button:has-text("Discard")')
        if discard and await discard.is_visible():
            await discard.click()
            await delay(0.5, 0.8)
    except Exception:
        pass


async def handle_easy_apply(page: Page, cv_path: str, dry_run: bool) -> bool:
    btn = await _find_easy_apply_button(page)
    if not btn:
        # Wait a bit more then retry
        await delay(2, 3)
        btn = await _find_easy_apply_button(page)

    if not btn:
        print('    Easy Apply button not found — job may not support it or already applied.')
        return False

    try:
        await btn.scroll_into_view_if_needed()
        await btn.click()
        await delay(1.0, 1.8)
    except Exception as e:
        print(f'    Could not click Easy Apply: {e}')
        return False

    # Check modal opened
    try:
        await page.wait_for_selector(MODAL_WAIT, timeout=5_000)
    except PWTimeout:
        print('    Modal did not open after clicking Easy Apply.')
        return False

    if dry_run:
        await _close_modal(page)
        return True

    for step in range(10):
        await delay(0.5, 1.0)

        # Upload CV — works on hidden inputs too (LinkedIn hides the file input)
        file_input = await page.query_selector('input[type="file"]')
        if file_input:
            await file_input.set_input_files(cv_path)
            print(f'    Uploaded: {Path(cv_path).name}')
            await delay(1.0, 1.5)

        # Radio groups — select first if none selected
        for fieldset in await page.query_selector_all('fieldset'):
            radios = await fieldset.query_selector_all('input[type="radio"]')
            if radios and not any([await r.is_checked() for r in radios]):
                await radios[0].click()
                await delay(0.2, 0.4)

        # Empty required selects → pick second option (skip placeholder)
        for sel in await page.query_selector_all('select[required], select[aria-required="true"]'):
            if not await sel.input_value():
                options = await sel.query_selector_all('option')
                if len(options) > 1:
                    await sel.select_option(index=1)
                    await delay(0.2, 0.4)

        result = await _click_next(page)
        print(f'    Step {step + 1}: {result}')

        if result == 'submitted':
            await delay(1.5, 2.0)
            return True
        if result == 'none':
            # Debug: show what's in the modal
            try:
                modal = await page.query_selector('[role="dialog"]')
                if modal:
                    modal_btns = await modal.query_selector_all('button')
                    modal_btn_texts = [(await b.inner_text()).strip()[:30] for b in modal_btns]
                    print(f'    Modal buttons: {modal_btn_texts}')
            except Exception:
                pass
            print('    No navigation button found — aborting.')
            break

    await _close_modal(page)
    return False


# ── Search page processor ─────────────────────────────────────────────────────

async def _close_verification_modal(page: Page):
    """Close LinkedIn's 'Sign in to view more' verification modal."""
    try:
        # Try to find and close the modal
        for selector in [
            'button[aria-label="Dismiss"]',
            'button:has-text("✕")',
            '[data-test-id="modal-close-button"]',
        ]:
            try:
                btn = await page.query_selector(selector)
                if btn and await btn.is_visible():
                    await btn.click()
                    await delay(0.5, 1.0)
                    print('  Closed verification modal.')
                    return
            except Exception:
                pass
    except Exception:
        pass


async def process_search_page(
    page: Page,
    query: str,
    geo_id: str,
    country_name: str,
    applied: set,
    remaining: int,
    dry_run: bool,
) -> int:
    """Collect all job info first, then process each one by one with progress tracking.
    Returns number of successful applications.
    """
    encoded = query.replace(' ', '%20')
    url = (
        f'https://www.linkedin.com/jobs/search/'
        f'?keywords={encoded}&f_WT=2&f_AL=true&geoId={geo_id}&sortBy=DD'
    )
    await page.goto(url, wait_until='domcontentloaded')
    await delay(2, 3)

    # Close any verification modals that LinkedIn shows
    await _close_verification_modal(page)

    if not _is_still_logged_in(page.url):
        print('  Session expired mid-run.')
        return 0

    # First pass: collect all job info (title, company, job_id)
    jobs_to_process = []
    seen: set[str] = set()

    print(f'  Loading jobs from "{query}"...')

    for scroll_round in range(6):
        cards = await page.query_selector_all(
            '.job-card-container, .jobs-search-results__list-item'
        )

        for card in cards:
            job_id = await card.get_attribute('data-job-id') or ''
            if not job_id:
                link = await card.query_selector('a[href*="/jobs/view/"]')
                if link:
                    href = await link.get_attribute('href') or ''
                    m = re.search(r'/jobs/view/(\d+)', href)
                    job_id = m.group(1) if m else ''

            if not job_id or job_id in seen or job_id in applied:
                continue
            seen.add(job_id)

            # Get title
            title = ''
            for title_sel in ['.job-card-list__title', '.job-card-container__link', 'a[href*="/jobs/view/"]']:
                el = await card.query_selector(title_sel)
                if el:
                    title = (await el.inner_text()).strip().split('\n')[0].strip()
                    if title:
                        break

            if not title or not is_relevant_job(title):
                continue

            # Get company
            company = ''
            for co_sel in ['.job-card-container__company-name', '.artdeco-entity-lockup__subtitle span', '.job-card-container__primary-description']:
                el = await card.query_selector(co_sel)
                if el:
                    company = (await el.inner_text()).strip().split('\n')[0]
                    if company:
                        break

            jobs_to_process.append({
                'job_id': job_id,
                'title': title,
                'company': company,
                'url': f'https://www.linkedin.com/jobs/view/{job_id}/',
            })

        # Scroll to load more cards
        await page.evaluate('window.scrollBy(0, 600)')
        await delay(1.2, 2.0)

    print(f'  Found {len(jobs_to_process)} new jobs to process\n')

    # Second pass: process each job
    applied_this_query = 0

    for job_idx, job_info in enumerate(jobs_to_process, 1):
        if applied_this_query >= remaining:
            break

        job_id = job_info['job_id']
        title = job_info['title']
        company = job_info['company']
        job_url = job_info['url']

        print(f'  [{job_idx}/{len(jobs_to_process)}] {title} @ {company}')

        # Click the card to load right panel
        try:
            await page.goto(url, wait_until='domcontentloaded')
            await delay(0.3, 0.6)
            cards = await page.query_selector_all('.job-card-container, .jobs-search-results__list-item')
            for card in cards:
                card_job_id = await card.get_attribute('data-job-id') or ''
                if not card_job_id:
                    link = await card.query_selector('a[href*="/jobs/view/"]')
                    if link:
                        href = await link.get_attribute('href') or ''
                        m = re.search(r'/jobs/view/(\d+)', href)
                        card_job_id = m.group(1) if m else ''
                if card_job_id == job_id:
                    await card.click()
                    break
        except Exception:
            try:
                await page.goto(job_url, wait_until='domcontentloaded')
                await delay(1, 1.5)
            except Exception:
                print('    → SKIP (could not load job)')
                applied.add(job_id)
                continue

        # Wait for right panel to show job content
        try:
            await page.wait_for_selector(
                '#job-details, .jobs-description__content, '
                '.jobs-unified-top-card__job-title, .jobs-details',
                timeout=10_000,
            )
        except PWTimeout:
            print('    → SKIP (right panel did not load)')
            applied.add(job_id)
            continue

        await delay(1.0, 1.5)

        desc = await get_right_panel_description(page)
        preview = desc[:280].replace('\n', ' ').strip() if desc else '[not loaded]'
        print(f'    DESC: {preview}')

        # Hard-reject only for explicit citizenship/clearance blocks
        if desc and any(kw in desc.lower() for kw in DESCRIPTION_HARD_REJECT):
            print('    → SKIP (citizenship/clearance required)')
            log_application(job_id, title, company, job_url, 'N/A', 'skipped_restricted', country_name)
            applied.add(job_id)
            continue

        cv_path = match_cv(title, desc)
        print(f'    CV: {Path(cv_path).name}')

        success = await handle_easy_apply(page, cv_path, dry_run)
        status = ('dry_run' if dry_run else 'applied') if success else 'failed'
        print(f'    → {status}')

        log_application(job_id, title, company, job_url, cv_path, status, country_name)
        applied.add(job_id)

        if success and not dry_run:
            applied_this_query += 1

        await delay(2, 4)

    return applied_this_query


# ── Tabs mode ─────────────────────────────────────────────────────────────────

async def collect_jobs_for_tabs(
    search_page: Page,
    geo_id: str,
    country_name: str,
    applied: set,
    target: int,
) -> list[dict]:
    """Collect up to `target` new relevant jobs for this country."""
    jobs = []
    seen: set[str] = set()
    query_count = 0

    for query in SEARCH_QUERIES:
        if len(jobs) >= target:
            break

        query_count += 1
        encoded = query.replace(' ', '%20')
        url = (
            f'https://www.linkedin.com/jobs/search/'
            f'?keywords={encoded}&f_WT=2&f_AL=true&geoId={geo_id}&sortBy=DD'
        )
        try:
            print(f'  [Search {query_count}] "{query}"...')
            await search_page.goto(url, wait_until='domcontentloaded')
            await delay(1.5, 2.5)
            await _close_verification_modal(search_page)
        except TargetClosedError:
            break

        for scroll_round in range(5):
            if len(jobs) >= target:
                break

            links = await search_page.query_selector_all('a[href*="/jobs/view/"]')
            for link in links:
                if len(jobs) >= target:
                    break

                href = await link.get_attribute('href') or ''
                m = re.search(r'/jobs/view/(\d+)', href)
                if not m:
                    continue
                job_id = m.group(1)
                if job_id in seen or job_id in applied:
                    continue
                seen.add(job_id)

                title = (await link.inner_text()).strip().split('\n')[0].strip()
                if not title or not is_relevant_job(title):
                    continue

                company = ''
                try:
                    card = await link.evaluate_handle(
                        'el => el.closest(".job-card-container, .jobs-search-results__list-item")'
                    )
                    co = await card.query_selector(
                        '.job-card-container__company-name, .artdeco-entity-lockup__subtitle span'
                    )
                    if co:
                        company = (await co.inner_text()).strip().split('\n')[0]
                except Exception:
                    pass

                cv_path = match_cv(title)
                jobs.append({
                    'job_id': job_id,
                    'title': title,
                    'company': company,
                    'url': f'https://www.linkedin.com/jobs/view/{job_id}/',
                    'cv': Path(cv_path).name,
                    'cv_path': cv_path,
                    'country': country_name,
                })
                print(f'    [{len(jobs)}/{target}] {title} @ {company}')

            await search_page.evaluate('window.scrollBy(0, 600)')
            await delay(1.0, 1.8)

    return jobs


async def run_tabs_mode(email: str, password: str):
    """Collect 20 jobs (10 US / 6 CA / 4 PK), open each in its own tab.
    Keeps browser open so you can apply manually.
    """
    applied = load_applied()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=20)
        ctx = await browser.new_context(
            viewport={'width': 1440, 'height': 900},
            user_agent=(
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/122.0.0.0 Safari/537.36'
            ),
        )
        search_page = await ctx.new_page()

        try:
            await login(search_page, ctx, email, password)

            all_tabs: list[dict] = []

            for country_name, geo_id, session_limit in COUNTRIES:
                print(f'\n{"="*55}')
                print(f'  Collecting {session_limit} jobs from {country_name}...')
                print(f'{"="*55}')

                jobs = await collect_jobs_for_tabs(
                    search_page, geo_id, country_name, applied, session_limit
                )
                print(f'  Found {len(jobs)} new jobs.')
                all_tabs.extend(jobs)

            if not all_tabs:
                print('\nNo new jobs found.')
                return

            # Open each job in its own tab
            print(f'\nOpening {len(all_tabs)} tabs...\n')
            for i, job in enumerate(all_tabs, 1):
                try:
                    tab = await ctx.new_page()
                    await tab.goto(job['url'], wait_until='domcontentloaded')
                    await delay(0.8, 1.5)
                    print(f'  Tab {i:>2}: [{job["country"]}] {job["title"]} @ {job["company"]}')
                    print(f'         Use CV: {job["cv"]}')
                    log_application(
                        job['job_id'], job['title'], job['company'],
                        job['url'], job['cv_path'], 'opened', job['country'],
                    )
                    applied.add(job['job_id'])
                except TargetClosedError:
                    print('  Browser closed.')
                    break

            await save_session(ctx)
            print(f'\n{"="*55}')
            print(f'  {len(all_tabs)} tabs ready. Apply at your own pace.')
            print(f'  Close the browser when done.')
            print(f'{"="*55}')

            # Keep browser alive until user closes it
            while True:
                try:
                    await asyncio.sleep(5)
                    # Check if browser is still open
                    if not ctx.pages:
                        break
                except TargetClosedError:
                    break

        except TargetClosedError:
            print('\nBrowser closed.')
        except KeyboardInterrupt:
            print('\nStopped.')
        finally:
            try:
                await save_session(ctx)
            except Exception:
                pass


# ── Main runner (auto-apply mode) ─────────────────────────────────────────────

async def run(email: str, password: str, max_jobs: int = 20, dry_run: bool = False):
    applied = load_applied()
    total = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=20)
        ctx = await browser.new_context(
            viewport={'width': 1440, 'height': 900},
            user_agent=(
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/122.0.0.0 Safari/537.36'
            ),
        )
        page = await ctx.new_page()

        try:
            await login(page, ctx, email, password)

            for country_name, geo_id, session_limit in COUNTRIES:
                print(f'\n{"="*55}')
                print(f'  {country_name}  |  session limit: {session_limit}')
                print(f'{"="*55}')

                country_applied = 0

                for query in SEARCH_QUERIES:
                    if country_applied >= session_limit:
                        break

                    print(f'\n  [SEARCH] "{query}" · {country_name}')
                    try:
                        n = await process_search_page(
                            page, query, geo_id, country_name,
                            applied, session_limit - country_applied, dry_run,
                        )
                        country_applied += n
                    except TargetClosedError:
                        print('  Browser closed — stopping.')
                        return
                    except Exception as e:
                        print(f'  Search error: {e}')
                        continue

                    total += country_applied

                print(f'\n  {country_name}: {country_applied} applied this session.')

        except TargetClosedError:
            print('\nBrowser closed — saving session.')
        finally:
            try:
                await save_session(ctx)
                await browser.close()
            except Exception:
                pass

    print(f'\n{"[DRY RUN] " if dry_run else ""}Done. Total applied: {total}')
