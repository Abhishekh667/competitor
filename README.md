# Competitor Research Automation

A small Python automation that, given **one app link** and a **short description**, identifies the competitor with the highest recent download momentum and downloads its Play Store / App Store listing assets (app icon + all screenshots).

## What you get back

For the winning competitor:
- `screenshots/icon.png` — the app icon
- `screenshots/screenshot_01.png`, `screenshot_02.png`, … — every listing screenshot
- `report.md` — a human-readable summary + full ranking table
- `report.json` — the same data, structured

## Install

Requires Python 3.10+.

```bash
./install.sh
```

…or manually:

```bash
pip install -r requirements.txt
pip install --no-deps app-store-scraper==0.3.5    # see note below
```

> **Why `--no-deps`?** `app-store-scraper` hard-pins `requests==2.23.0` (very old), which conflicts with most modern Python environments. Installing it without dependencies and using a current `requests` from `requirements.txt` works fine in practice.

## Run

Interactively (the script will prompt you):

```bash
python competitor_research.py
```

Or with flags:

```bash
python competitor_research.py \
  --app-link "https://play.google.com/store/apps/details?id=com.spotify.music" \
  --description "Music streaming app with podcasts" \
  --output ./output \
  --max-competitors 10
```

App Store works too:

```bash
python competitor_research.py \
  --app-link "https://apps.apple.com/us/app/spotify/id324684580" \
  --description "Music streaming"
```

## How "last month downloads" is estimated

**Read this — it matters.** The Play Store and App Store do **not publish exact monthly download counts** to the public. Google only shows install ranges (`1M+`, `10M+`, …) and Apple shows nothing at all. Real numbers come from paid intelligence providers (Sensor Tower, data.ai, Similarweb), which require subscriptions and API keys.

So this tool computes a **momentum score** that approximates last-month activity using two public signals:

1. **Install floor** — the lower bound of the Play Store install range (long-term popularity).
2. **30-day review velocity** — how many reviews the app received in the last 30 days (short-term momentum). Reviews-per-day is a well-established proxy for active install velocity; on average roughly 1–5% of users leave a review.

The score is:

```
score = recent_reviews_30d * 50  +  installs_min * 0.001
```

Recent reviews are weighted heavily because the question is specifically about "last month." If you have access to Sensor Tower / data.ai, you can swap in real numbers — the `momentum_score()` method is the only place to change.

## Cross-store note

If you give it a Play Store link, it ranks Play Store competitors (where install ranges are public). If you give it an App Store link, it ranks App Store competitors using rating count + review velocity only (Apple hides installs).

## Files

```
competitor_research.py    # the script
requirements.txt
README.md
output/                   # created on first run
  ├── report.md
  ├── report.json
  └── screenshots/
      ├── icon.png
      ├── screenshot_01.png
      └── ...
```
