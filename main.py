import argparse
import asyncio
import os
from dotenv import load_dotenv

from linkedin_scraper import run, run_tabs_mode

# Load .env from current directory
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))


def main():
    parser = argparse.ArgumentParser(description='LinkedIn Job Scraper')
    parser.add_argument(
        '--mode', choices=['tabs', 'apply', 'dry-run'], default='tabs',
        help='tabs = open jobs in browser tabs (default) | apply = auto-submit | dry-run = test only',
    )
    parser.add_argument('--max-jobs', type=int, default=20,
                        help='Max jobs per search query in apply/dry-run mode (default: 20)')
    args = parser.parse_args()

    email = os.getenv('linkedinusername', '').strip()
    password = os.getenv('linkedinpass', '').strip()

    if not email or not password:
        print('Error: set linkedinusername and linkedinpass in .env')
        return

    if args.mode == 'tabs':
        asyncio.run(run_tabs_mode(email, password))
    elif args.mode == 'apply':
        asyncio.run(run(email, password, max_jobs=args.max_jobs, dry_run=False))
    elif args.mode == 'dry-run':
        asyncio.run(run(email, password, max_jobs=3, dry_run=True))


if __name__ == '__main__':
    main()
