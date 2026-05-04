#!/bin/bash
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

source "$DIR/.venv/bin/activate"

echo "================================"
echo "  LinkedIn Job Scraper"
echo "================================"
echo ""
echo "Modes:"
echo "  1) Open tabs  — finds 24 jobs (10 US · 10 Canada · 4 Pakistan), opens each in a tab"
echo "  2) Auto-apply — submits Easy Apply to up to 24 jobs automatically"
echo "  3) Dry run    — test scraping only, no submissions"
echo ""
read -rp "Choose [1/2/3]: " choice

case "$choice" in
  1)
    echo ""
    echo "Opening job tabs: 10 US · 10 Canada · 4 Pakistan..."
    python3 main.py --mode tabs
    ;;
  2)
    echo ""
    read -rp "Max jobs per search query [default 20]: " maxjobs
    maxjobs="${maxjobs:-20}"
    echo "Auto-applying to jobs..."
    python3 main.py --mode apply --max-jobs "$maxjobs"
    ;;
  3)
    echo ""
    echo "Running dry-run (3 jobs per query, no submissions)..."
    python3 main.py --mode dry-run
    ;;
  *)
    echo "Invalid choice."
    exit 1
    ;;
esac
