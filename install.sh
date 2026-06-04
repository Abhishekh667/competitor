#!/usr/bin/env bash
# One-shot install for the competitor-research automation.
# app-store-scraper hard-pins requests==2.23.0 (very old), so it must be
# installed with --no-deps. We install modern requests separately.

set -e
pip install -r requirements.txt
pip install --no-deps app-store-scraper==0.3.5
echo
echo "Install complete. Try:"
echo "  python competitor_research.py           # terminal version"
echo "  streamlit run app.py                     # web UI version"
