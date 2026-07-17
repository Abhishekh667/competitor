#!/usr/bin/env python3
"""
Competitor Research Automation
--------------------------------
Given an app link (Google Play or App Store) and a short description,
this script:
  1. Fetches the app's full listing (title, category, description, developer)
  2. Extracts keywords from the full description + category + title + developer
  3. Searches for competitor apps using multiple targeted queries
  4. Scores each competitor by description-keyword overlap (relevancy)
     and recent download momentum
        - Google Play: install range + recent review velocity (last ~30 days)
        - App Store:   rating count + recent review velocity
  5. Filters out irrelevant apps (low keyword overlap with the seed app)
  6. Ranks by combined score: relevancy (60%) + momentum (40%)
  7. Creates an auto-incrementing `research_N/` folder for each run
  8. Inside it, a per-app folder for each of the top 10 competitors
  9. Downloads each app's icon (10 total) and 3-8 screenshots per competitor
 10. Writes a comprehensive report.json + report.md with:
        - Your app info
        - Top 10 competitors ranking table
        - Per-app asset summary (icon + screenshot count)

Usage:
    python competitor_research.py
        --app-link "https://play.google.com/store/apps/details?id=com.spotify.music"
        --description "Music streaming app"
        [--output ./output]
        [--max-competitors 15]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, parse_qs

import requests

try:
    from google_play_scraper import app as gp_app, search as gp_search, reviews as gp_reviews, Sort
    HAS_GP = True
except ImportError:
    HAS_GP = False

try:
    from app_store_scraper import AppStore
    HAS_AS = True
except ImportError:
    HAS_AS = False


# ---------- data classes ----------

@dataclass
class AppInfo:
    store: str               # "play" or "appstore"
    app_id: str              # package name for play, numeric id for appstore
    title: str
    developer: str
    category: str
    description: str
    icon_url: str
    screenshots: list[str] = field(default_factory=list)
    rating: Optional[float] = None
    rating_count: Optional[int] = None
    installs_text: Optional[str] = None       # e.g. "1,000,000+"
    installs_min: Optional[int] = None        # parsed lower bound
    price: Optional[float] = None             # app price (0.0 = free)
    offers_iap: bool = False                  # in-app purchases available
    recent_reviews_30d: Optional[int] = None  # proxy for momentum
    relevancy_score: float = 0.0              # keyword overlap with seed app (0-1)
    url: str = ""

    def momentum_score(self) -> float:
        """A rough 'last month downloads' proxy.

        We don't have real monthly download numbers from the public stores,
        so we combine:
            - install floor (long-term popularity)
            - 30-day review count (short-term momentum) -- weighted higher
        Reviews-per-day is a well-established proxy for active install velocity.
        """
        installs = self.installs_min or 0
        recent = self.recent_reviews_30d or 0
        # Reviews are roughly 1-5% of downloads on average, so multiply.
        # Weight recent activity heavily; that's what "last month" cares about.
        return recent * 50 + installs * 0.001


# ---------- URL parsing ----------

def parse_app_link(link: str) -> tuple[str, str, Optional[str]]:
    """Return (store, app_id, country) from a Play or App Store URL."""
    u = urlparse(link.strip())
    host = u.netloc.lower()

    if "play.google.com" in host:
        qs = parse_qs(u.query)
        app_id = (qs.get("id") or [None])[0]
        if not app_id:
            raise ValueError(f"Could not find ?id= in Play Store URL: {link}")
        # Prefer gl (country), then extract region from hl (e.g. en_IN → in),
        # then fall back to us.
        raw = (qs.get("gl") or qs.get("hl") or ["us"])[0]
        country = raw.lower()
        if "_" in country:
            country = country.split("_")[1]
        if len(country) != 2 or not country.isalpha():
            country = "us"
        return "play", app_id, country

    if "apps.apple.com" in host or "itunes.apple.com" in host:
        # https://apps.apple.com/us/app/spotify-music-and-podcasts/id324684580
        m = re.search(r"/id(\d+)", u.path)
        if not m:
            raise ValueError(f"Could not find /id<digits> in App Store URL: {link}")
        country_m = re.match(r"/([a-z]{2})/", u.path)
        country = country_m.group(1) if country_m else "us"
        return "appstore", m.group(1), country

    raise ValueError(
        "Unrecognized app link. Expected play.google.com or apps.apple.com URL."
    )


# ---------- install range parsing ----------

_INSTALL_RE = re.compile(r"([\d,]+)\s*\+?")

def parse_installs(text: Optional[str]) -> Optional[int]:
    if not text:
        return None
    m = _INSTALL_RE.search(text)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


# ---------- review velocity ----------

def play_recent_reviews(app_id: str, country: str, days: int = 30) -> int:
    """Count Play Store reviews in the last `days` days. ~200 newest is plenty."""
    if not HAS_GP:
        return 0
    try:
        result, _ = gp_reviews(
            app_id,
            lang="en",
            country=country,
            sort=Sort.NEWEST,
            count=200,
        )
    except Exception as e:
        print(f"  (review fetch failed for {app_id}: {e})", file=sys.stderr)
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    n = 0
    for r in result:
        at = r.get("at")
        if at is None:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if at >= cutoff:
            n += 1
    return n


def appstore_recent_reviews(app_id: str, country: str, app_name: str, days: int = 30) -> int:
    """Count App Store reviews in the last `days` days."""
    if not HAS_AS:
        return 0
    try:
        a = AppStore(country=country, app_name=app_name, app_id=int(app_id))
        a.review(how_many=200)
    except Exception as e:
        print(f"  (appstore review fetch failed for {app_id}: {e})", file=sys.stderr)
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    n = 0
    for r in a.reviews or []:
        d = r.get("date")
        if not d:
            continue
        if isinstance(d, str):
            try:
                d = datetime.fromisoformat(d.replace("Z", "+00:00"))
            except ValueError:
                continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        if d >= cutoff:
            n += 1
    return n


# ---------- fetchers ----------

def fetch_play_app(app_id: str, country: str = "us") -> AppInfo:
    if not HAS_GP:
        raise RuntimeError("google_play_scraper is not installed")
    try:
        data = gp_app(app_id, lang="en", country=country)
    except Exception:
        if country == "us":
            raise
        print(f"  (country '{country}' failed, retrying with 'us')", file=sys.stderr)
        data = gp_app(app_id, lang="en", country="us")
    installs_text = data.get("installs")
    info = AppInfo(
        store="play",
        app_id=app_id,
        title=data.get("title", ""),
        developer=data.get("developer", ""),
        category=data.get("genre", ""),
        description=(data.get("description") or "")[:1500],
        icon_url=data.get("icon", ""),
        screenshots=list(data.get("screenshots") or []),
        rating=data.get("score"),
        rating_count=data.get("ratings"),
        installs_text=installs_text,
        installs_min=parse_installs(installs_text),
        price=data.get("price"),
        offers_iap=bool(data.get("offersIAP", False)),
        url=data.get("url") or f"https://play.google.com/store/apps/details?id={app_id}",
    )
    return info


def fetch_appstore_app(app_id: str, country: str = "us") -> AppInfo:
    """Use the public iTunes Lookup API (no key needed)."""
    r = requests.get(
        "https://itunes.apple.com/lookup",
        params={"id": app_id, "country": country},
        timeout=20,
    )
    r.raise_for_status()
    payload = r.json()
    if not payload.get("results"):
        raise ValueError(f"App Store ID {app_id} returned no results")
    d = payload["results"][0]
    return AppInfo(
        store="appstore",
        app_id=str(app_id),
        title=d.get("trackName", ""),
        developer=d.get("artistName", ""),
        category=d.get("primaryGenreName", ""),
        description=(d.get("description") or "")[:1500],
        icon_url=d.get("artworkUrl512") or d.get("artworkUrl100", ""),
        screenshots=list(d.get("screenshotUrls") or []) + list(d.get("ipadScreenshotUrls") or []),
        rating=d.get("averageUserRating"),
        rating_count=d.get("userRatingCount"),
        installs_text=None,    # not exposed by Apple
        installs_min=None,
        price=d.get("price"),
        offers_iap=False,      # App Store API doesn't expose IAP flag simply
        url=d.get("trackViewUrl") or f"https://apps.apple.com/{country}/app/id{app_id}",
    )


# ---------- keyword extraction ----------

_STOP_WORDS = {
    "with", "your", "that", "this", "from", "have", "more", "best", "free",
    "easy", "fast", "also", "than", "been", "were", "what", "about", "some",
    "them", "into", "over", "such", "just", "like", "make", "made", "apps",
    "app", "users", "used", "using", "need", "take", "very", "well", "many",
    "much", "most", "each", "other", "only", "back", "way", "new", "want",
    "look", "good", "great", "love", "first", "will", "can", "get",
}

def _extract_keywords(text: str, max_words: int = 5) -> list[str]:
    """Extract meaningful keywords from text, ordered by distinctiveness."""
    words = [w for w in re.findall(r"[A-Za-z]{4,}", text.lower()) if w not in _STOP_WORDS]
    seen = set()
    unique = []
    for w in words:
        if w not in seen:
            seen.add(w)
            unique.append(w)
    return unique[:max_words]

def _description_overlap(desc_a: str, desc_b: str) -> float:
    """Jaccard similarity of keyword sets between two descriptions (0-1)."""
    ka = set(_extract_keywords(desc_a, 30))
    kb = set(_extract_keywords(desc_b, 30))
    if not ka or not kb:
        return 0.0
    return len(ka & kb) / len(ka | kb)


def _build_queries(seed: AppInfo, user_description: str) -> list[str]:
    """Build queries ordered from most specific to broadest.

    Specific queries run first so narrow results fill the pool before
    we fall back to broad category searches that pull in irrelevant apps.
    """
    queries = []
    desc_keywords = _extract_keywords(seed.description or "", 8)
    title_keywords = _extract_keywords(seed.title, 2)
    user_keywords = _extract_keywords(user_description or "", 3)

    # 1. Title + top description keyword (most specific)
    if title_keywords and desc_keywords:
        queries.append(f"{' '.join(title_keywords)} {desc_keywords[0]}")

    # 2. Two-word description-phrase queries
    if len(desc_keywords) >= 4:
        queries.append(" ".join(desc_keywords[:2]))
        queries.append(" ".join(desc_keywords[2:4]))
    elif len(desc_keywords) >= 2:
        queries.append(" ".join(desc_keywords[:2]))

    # 3. User-provided description (if different from store description)
    if user_keywords and user_description != (seed.description or ""):
        queries.append(" ".join(user_keywords))

    # 4. Category + top description keyword
    if seed.category and desc_keywords:
        queries.append(f"{seed.category} {desc_keywords[0]}")

    # 5. Developer name
    dev_keywords = _extract_keywords(seed.developer, 2)
    if dev_keywords:
        queries.append(" ".join(dev_keywords))

    # 6. Category alone (broadest — last resort)
    if seed.category:
        queries.append(seed.category)

    return [q for q in queries if q.strip()]


def find_play_competitors(seed: AppInfo, user_description: str, max_n: int, country: str) -> list[str]:
    """Return Play Store package IDs of likely competitors (excluding the seed)."""
    queries = _build_queries(seed, user_description)
    seen = set()
    out: list[str] = []
    for q in queries:
        q = q.strip()
        if not q:
            continue
        try:
            results = gp_search(q, lang="en", country=country, n_hits=30)
        except Exception as e:
            print(f"  (search failed for '{q}': {e})", file=sys.stderr)
            continue
        for r in results:
            pid = r.get("appId")
            if not pid or pid == seed.app_id or pid in seen:
                continue
            seen.add(pid)
            out.append(pid)
            if len(out) >= max_n:
                return out
    return out


def find_appstore_competitors(seed: AppInfo, user_description: str, max_n: int, country: str) -> list[str]:
    """Use iTunes Search API for App Store competitor discovery."""
    queries = _build_queries(seed, user_description)
    seen = set()
    out: list[str] = []
    for q in queries:
        q = q.strip()
        if not q:
            continue
        try:
            r = requests.get(
                "https://itunes.apple.com/search",
                params={"term": q, "country": country, "media": "software", "limit": 30},
                timeout=20,
            )
            r.raise_for_status()
            results = r.json().get("results", [])
        except Exception as e:
            print(f"  (appstore search failed for '{q}': {e})", file=sys.stderr)
            continue
        for d in results:
            aid = str(d.get("trackId") or "")
            if not aid or aid == seed.app_id or aid in seen:
                continue
            seen.add(aid)
            out.append(aid)
            if len(out) >= max_n:
                return out
    return out


# ---------- enriching competitors with momentum ----------

def enrich_play(app_id: str, country: str) -> Optional[AppInfo]:
    try:
        info = fetch_play_app(app_id, country=country)
    except Exception as e:
        print(f"  (skip {app_id}: {e})", file=sys.stderr)
        return None
    info.recent_reviews_30d = play_recent_reviews(app_id, country)
    return info


def enrich_appstore(app_id: str, country: str) -> Optional[AppInfo]:
    try:
        info = fetch_appstore_app(app_id, country=country)
    except Exception as e:
        print(f"  (skip {app_id}: {e})", file=sys.stderr)
        return None
    info.recent_reviews_30d = appstore_recent_reviews(
        app_id, country, app_name=info.title
    )
    return info


# ---------- downloading assets ----------

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def _safe_filename(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s).strip("_")[:80] or "asset"


def _download_file(url: str, dest: Path) -> Optional[str]:
    """Download a single URL to a file path. Returns path string or None."""
    try:
        r = requests.get(url, timeout=30, headers=_HEADERS)
        r.raise_for_status()
        ext = ".png"
        ct = r.headers.get("content-type", "")
        if "jpeg" in ct or "jpg" in ct:
            ext = ".jpg"
        elif "webp" in ct:
            ext = ".webp"
        path = dest.with_suffix(ext)
        path.write_bytes(r.content)
        return str(path)
    except Exception as e:
        print(f"  (download failed: {e})", file=sys.stderr)
        return None


def download_icon(info: AppInfo, dest_dir: Path) -> Optional[str]:
    """Download a single app's icon. Returns path or None."""
    if not info.icon_url:
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    return _download_file(info.icon_url, dest_dir / "icon.png")


def download_screenshots(info: AppInfo, dest_dir: Path, max_count: int = 25) -> list[str]:
    """Download screenshots for an app, up to max_count. Returns list of paths."""
    if not info.screenshots:
        return []
    dest_dir.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for i, url in enumerate(info.screenshots, start=1):
        if len(paths) >= max_count:
            break
        p = _download_file(url, dest_dir / f"screenshot_{i:02d}.png")
        if p:
            paths.append(p)
    return paths


# ---------- revenue estimation ----------

# Known Play Store install range midpoints (more accurate than using the floor)
_INSTALL_MIDPOINTS = {
    1: 3, 5: 8, 10: 30, 50: 75, 100: 300, 500: 750,
    1000: 3000, 5000: 7500, 10000: 30000, 50000: 75000,
    100000: 300000, 500000: 750000,
    1000000: 3000000, 5000000: 7500000,
    10000000: 30000000, 50000000: 75000000,
    100000000: 300000000, 500000000: 750000000,
    1000000000: 3000000000,
}

# Category-specific ARPU benchmarks (monthly, in USD).
# Sources: industry reports (data.ai, Sensor Tower 2024-25 benchmarks).
# iap = expected monthly ARPU for IAP-driven apps in this category
# ads = expected monthly ARPU from advertising
# paid_mult = multiplier for paid apps (one-time price spread)
_CATEGORY_ARPU = {
    "Finance":              {"iap": 4.00, "ads": 0.18, "paid_mult": 2.5},
    "Business":             {"iap": 2.50, "ads": 0.12, "paid_mult": 2.0},
    "Productivity":         {"iap": 1.80, "ads": 0.10, "paid_mult": 1.8},
    "Medical":              {"iap": 3.00, "ads": 0.06, "paid_mult": 2.2},
    "Education":            {"iap": 0.90, "ads": 0.07, "paid_mult": 1.3},
    "Music":                {"iap": 0.60, "ads": 0.05, "paid_mult": 1.0},
    "Photo & Video":        {"iap": 0.70, "ads": 0.06, "paid_mult": 1.3},
    "Social":               {"iap": 0.50, "ads": 0.10, "paid_mult": 1.0},
    "Entertainment":        {"iap": 0.40, "ads": 0.07, "paid_mult": 1.0},
    "Games":                {"iap": 1.40, "ads": 0.12, "paid_mult": 1.5},
    "Shopping":             {"iap": 0.35, "ads": 0.06, "paid_mult": 1.0},
    "Travel":               {"iap": 0.30, "ads": 0.05, "paid_mult": 1.0},
    "Food & Drink":         {"iap": 0.25, "ads": 0.04, "paid_mult": 1.0},
    "Health & Fitness":     {"iap": 1.20, "ads": 0.07, "paid_mult": 1.6},
    "Sports":               {"iap": 0.35, "ads": 0.05, "paid_mult": 1.0},
    "Weather":              {"iap": 0.15, "ads": 0.03, "paid_mult": 1.0},
    "News":                 {"iap": 0.25, "ads": 0.05, "paid_mult": 1.0},
    "Lifestyle":            {"iap": 0.30, "ads": 0.05, "paid_mult": 1.0},
    "Books":                {"iap": 0.90, "ads": 0.04, "paid_mult": 1.0},
    "Reference":            {"iap": 0.60, "ads": 0.04, "paid_mult": 1.0},
    "Navigation":           {"iap": 0.50, "ads": 0.05, "paid_mult": 1.0},
    "Maps":                 {"iap": 0.50, "ads": 0.05, "paid_mult": 1.0},
    "Utilities":            {"iap": 0.40, "ads": 0.04, "paid_mult": 1.0},
    "Communication":        {"iap": 0.30, "ads": 0.06, "paid_mult": 1.0},
    "Dating":               {"iap": 2.00, "ads": 0.08, "paid_mult": 1.5},
}

# Country revenue factors (US = 1.0 baseline).
# Reflects relative purchasing power + ad eCPM differences.
_COUNTRY_FACTOR = {
    "us": 1.00, "ca": 0.85, "gb": 0.90, "de": 0.88, "fr": 0.80,
    "au": 0.85, "jp": 0.95, "kr": 0.80, "sg": 0.75, "nz": 0.80,
    "ch": 1.05, "no": 1.00, "se": 0.90, "dk": 0.90, "nl": 0.85,
    "it": 0.70, "es": 0.65, "mx": 0.12, "br": 0.15, "in": 0.08,
    "id": 0.05, "ru": 0.10, "cn": 0.20, "jp": 0.95, "kr": 0.80,
    "hk": 0.70, "tw": 0.50, "th": 0.06, "vn": 0.05, "ph": 0.05,
    "my": 0.15, "za": 0.12, "eg": 0.05, "tr": 0.08, "pl": 0.30,
    "cz": 0.35, "ro": 0.15, "hu": 0.25, "ua": 0.06, "il": 0.70,
    "ae": 0.40, "sa": 0.35,
}


def _estimate_installs(installs_text: Optional[str], installs_min: Optional[int]) -> int:
    """Estimate the midpoint of the install range for more accurate revenue calc.

    Play Store shows ranges like '10,000,000+' meaning 10M-50M.
    Using the midpoint (~30M) is much better than using the floor (10M).
    """
    if installs_min:
        # Find the next range step to estimate midpoint
        low = installs_min
        # Typical Play Store range steps: 1, 5, 10, 50, 100, 500, 1000, ...
        # e.g. 10 (10K) → next step 50 (50K) → midpoint ~30K
        # We use the known midpoint table for well-known values
        if low in _INSTALL_MIDPOINTS:
            return _INSTALL_MIDPOINTS[low]
        # Fallback: assume the next range step is 5x (typical Play Store multiplier)
        return int(low * 3)
    if installs_text:
        parsed = parse_installs(installs_text)
        if parsed:
            if parsed in _INSTALL_MIDPOINTS:
                return _INSTALL_MIDPOINTS[parsed]
            return int(parsed * 3)
    return 0


def estimate_revenue(c: dict, country: str = "us") -> dict:
    """Estimate competitor revenue from available store signals.

    Uses midpoint install estimation, category-specific ARPU benchmarks,
    country purchasing-power adjustment, and review-velocity signals.

    Returns a dict with estimatedRevenue, estimatedRevenueFormatted,
    revenueScore (0-100), confidence (High/Medium/Low),
    monetizationType, and reason.
    """
    installs_text = c.get("installs_text") or ""
    installs_min = c.get("installs_min")
    rating_count = c.get("rating_count") or 0
    recent_reviews = c.get("recent_reviews_30d") or 0
    momentum = c.get("momentum_score") or 0
    category = c.get("category") or ""
    price = c.get("price")
    offers_iap = c.get("offers_iap", False)

    install_est = _estimate_installs(installs_text, installs_min)

    # Base revenue score from installs (0-35)
    install_score = 0
    if install_est >= 50_000_000:
        install_score = 35
    elif install_est >= 10_000_000:
        install_score = 30
    elif install_est >= 5_000_000:
        install_score = 26
    elif install_est >= 1_000_000:
        install_score = 22
    elif install_est >= 500_000:
        install_score = 18
    elif install_est >= 100_000:
        install_score = 13
    elif install_est >= 50_000:
        install_score = 9
    elif install_est >= 10_000:
        install_score = 5
    elif install_est > 0:
        install_score = 2

    # Rating count score (0-15)
    rating_score = 0
    if rating_count >= 1_000_000:
        rating_score = 15
    elif rating_count >= 500_000:
        rating_score = 13
    elif rating_count >= 100_000:
        rating_score = 11
    elif rating_count >= 50_000:
        rating_score = 9
    elif rating_count >= 10_000:
        rating_score = 6
    elif rating_count >= 1_000:
        rating_score = 3
    elif rating_count > 0:
        rating_score = 1

    # Monetization score (0-25)
    monetization_score = 0
    monetization_type = "Unknown"
    if price and price > 0:
        monetization_score = 25
        monetization_type = "Paid"
    elif offers_iap:
        monetization_score = 20
        monetization_type = "Free + IAP"
    else:
        monetization_score = 8
        monetization_type = "Free + Ads"

    # Category bonus (0-10)
    cat_benchmark = _CATEGORY_ARPU.get(category, {"iap": 0.30, "ads": 0.05, "paid_mult": 1.0})
    cat_score = 10 if cat_benchmark["iap"] >= 1.0 else 5 if cat_benchmark["iap"] >= 0.5 else 2

    # Momentum / review velocity bonus (0-15)
    review_velocity_bonus = 0
    if install_est > 0 and recent_reviews > 0:
        reviews_per_million = recent_reviews / (install_est / 1_000_000)
        if reviews_per_million > 50:
            review_velocity_bonus = 15
        elif reviews_per_million > 20:
            review_velocity_bonus = 10
        elif reviews_per_million > 5:
            review_velocity_bonus = 6
        else:
            review_velocity_bonus = 2
    elif recent_reviews > 100:
        review_velocity_bonus = 8

    momentum_capped = min(momentum / 200_000, 10)
    momentum_score_cat = max(momentum_capped, review_velocity_bonus)

    total = install_score + rating_score + monetization_score + cat_score + momentum_score_cat

    # Country factor
    country_factor = _COUNTRY_FACTOR.get(country.lower(), 0.50)

    # Confidence
    signals = 0
    if install_est > 0:
        signals += 1
    if rating_count > 0:
        signals += 1
    if price is not None:
        signals += 1
    if offers_iap:
        signals += 1
    if recent_reviews > 0:
        signals += 1

    if signals >= 4 and install_est >= 100_000:
        confidence = "High"
    elif signals >= 2:
        confidence = "Medium"
    else:
        confidence = "Low"

    # Estimated monthly revenue in USD
    if install_est > 0:
        arpu = cat_benchmark["ads"]  # default: ad-supported
        if monetization_type == "Paid" and price and price > 0:
            arpu = (price * cat_benchmark["paid_mult"]) / 12
        elif monetization_type == "Free + IAP":
            arpu = cat_benchmark["iap"]
        # Apply country factor
        arpu *= country_factor
        # Apply confidence discount
        confidence_mult = 1.0 if confidence == "High" else 0.75 if confidence == "Medium" else 0.50
        est = int(install_est * arpu * (total / 100) * confidence_mult)
    else:
        est = 0

    # Format
    if est >= 1_000_000:
        formatted = f"${est / 1_000_000:.1f}M/mo"
    elif est >= 1_000:
        formatted = f"${est / 1_000:.0f}K/mo"
    else:
        formatted = f"${est}/mo"

    reasons = []
    if install_est > 0:
        reasons.append(f"~{installs_text or f'{install_est:,}'} installs")
    if rating_count > 5000:
        reasons.append(f"{rating_count:,} ratings (strong engagement)")
    elif rating_count > 0:
        reasons.append(f"{rating_count:,} ratings")
    if offers_iap:
        reasons.append("in-app purchases available")
    if price and price > 0:
        reasons.append(f"paid app (${price})")
    if category:
        reasons.append(f"{category} category")
    if recent_reviews > 500:
        reasons.append(f"{recent_reviews} recent reviews (high velocity)")
    reasons.append(f"[country: {country.upper()}, factor: {country_factor:.2f}]")
    reason = ", ".join(reasons) if reasons else "Limited data available"

    return {
        "estimatedRevenue": est,
        "estimatedRevenueFormatted": formatted,
        "revenueScore": round(min(total, 100)),
        "confidence": confidence,
        "monetizationType": monetization_type,
        "reason": reason,
    }


# ---------- report writing ----------

def write_report(
    seed: AppInfo,
    top_10: list[AppInfo],
    output_dir: Path,
    search_queries: Optional[list[str]] = None,
    icon_results: Optional[list[dict]] = None,
    screenshot_results: Optional[list[dict]] = None,
    country: str = "us",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    icon_results = icon_results or []
    screenshot_results = screenshot_results or []

    report_json = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "your_app": asdict(seed),
        "search_queries_used": search_queries,
        "top_10_competitors": [
            {
                "rank": i,
                "title": c.title,
                "developer": c.developer,
                "store": c.store,
                "app_id": c.app_id,
                "url": c.url,
                "category": c.category,
                "rating": c.rating,
                "rating_count": c.rating_count,
                "installs_text": c.installs_text,
                "installs_min": c.installs_min,
                "recent_reviews_30d": c.recent_reviews_30d,
                "relevancy_score": c.relevancy_score,
                "momentum_score": c.momentum_score(),
                "price": c.price,
                "offers_iap": c.offers_iap,
            }
            for i, c in enumerate(top_10, 1)
        ],
        "revenue_estimates": [
            estimate_revenue({
                "installs_text": c.installs_text,
                "installs_min": c.installs_min,
                "rating_count": c.rating_count,
                "recent_reviews_30d": c.recent_reviews_30d,
                "momentum_score": c.momentum_score(),
                "category": c.category,
                "price": c.price,
                "offers_iap": c.offers_iap,
            }, country=country)
            for i, c in enumerate(top_10, 1)
        ],
        "downloaded_icons": [
            {"app": r["title"], "file": r["path"]}
            for r in icon_results if r.get("path")
        ],
        "downloaded_screenshots": [
            {"app": r["title"], "file": r["path"]}
            for r in screenshot_results if r.get("path")
        ],
        "methodology": (
            "Competitors are found by searching with multiple queries derived from "
            "the app's category, full store description, title, and developer name. "
            "Each candidate is scored by description-keyword overlap (relevancy) "
            "and recent download momentum. The final ranking combines relevancy (60%) "
            "with normalized momentum (40%) so that irrelevant apps sharing only a "
            "broad category (e.g. 'Productivity') are filtered out.\n\n"
            "Public app stores don't publish exact monthly download counts. "
            "We approximate 'last month downloads' using a momentum score that "
            "combines the install-range floor (long-term popularity) with the "
            "number of reviews left in the last 30 days (short-term velocity). "
            "Reviews-per-day is a widely used proxy for active install velocity."
        ),
    }
    (output_dir / "report.json").write_text(json.dumps(report_json, indent=2, default=str))

    # -- markdown report --
    md = []
    md.append(f"# Competitor Research: **{seed.title}**\n")
    md.append(f"_Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}_\n")

    # Your app info
    md.append("## Your App\n")
    md.append(f"- **Title:** {seed.title}  ")
    md.append(f"- **Developer:** {seed.developer}  ")
    md.append(f"- **Category:** {seed.category}  ")
    md.append(f"- **Store:** {seed.store}  ")
    md.append(f"- **URL:** {seed.url}  ")
    md.append(f"- **Rating:** {seed.rating or '—'} ({seed.rating_count or 0:,} ratings)  ")
    if seed.installs_text:
        md.append(f"- **Installs (Play range):** {seed.installs_text}  ")
    md.append(f"- **30d reviews:** {seed.recent_reviews_30d or 0}  \n")

    # Search queries used
    if search_queries:
        md.append("### Search queries used\n")
        for q in search_queries:
            md.append(f"- `{q}`")
        md.append("")

    # Top 10 ranking table
    md.append("## Top 10 Competitors by Download Momentum\n")
    md.append("| # | App | Developer | Category | Installs | 30d reviews | Relevancy | Momentum |")
    md.append("|---|-----|-----------|----------|----------|-------------|-----------|----------|")
    for i, c in enumerate(top_10, 1):
        md.append(
            f"| {i} | [{c.title}]({c.url}) | {c.developer} | "
            f"{c.category} | {c.installs_text or '—'} | {c.recent_reviews_30d or 0} | "
            f"{c.relevancy_score:.0%} | {c.momentum_score():.0f} |"
        )
    md.append("")

    # Per-app asset summary
    md.append("## Downloaded Assets\n")
    md.append("| # | App | Icon | Screenshots |")
    md.append("|---|-----|------|-------------|")
    for i, app in enumerate(top_10, 1):
        safe = _safe_filename(app.title)
        icon_ok = "yes" if any(r["title"] == app.title and r.get("path") for r in icon_results) else "no"
        screen_count = sum(1 for r in screenshot_results if r["title"] == app.title)
        md.append(f"| {i} | {app.title} | {icon_ok} | {screen_count} |")
    md.append("")

    # Methodology
    md.append("## Methodology\n")
    md.append(report_json["methodology"])
    (output_dir / "report.md").write_text("\n" + "\n".join(md))


# ---------- main ----------

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--app-link", help="Play Store or App Store URL of your app")
    p.add_argument("--description", help="Short description of what your app does")
    p.add_argument("--output", default="./output", help="Output directory (default: ./output)")
    p.add_argument("--max-competitors", type=int, default=15, help="Max competitors to analyze (default: 15)")
    p.add_argument("--country", default=None, help="Override country code (e.g. 'us', 'in', 'gb')")
    args = p.parse_args()

    # interactive prompts if args missing
    if not args.app_link:
        args.app_link = input("App link (Play Store or App Store URL): ").strip()
    if not args.description:
        args.description = input("Short description of the app: ").strip()

    if not HAS_GP:
        print("WARNING: google-play-scraper not installed. Play Store features disabled.", file=sys.stderr)
    if not HAS_AS:
        print("WARNING: app-store-scraper not installed. App Store review velocity disabled.", file=sys.stderr)

    store, app_id, link_country = parse_app_link(args.app_link)
    country = args.country or link_country or "us"

    print(f"\n[1/4] Fetching your app from {store} (id={app_id}, country={country})...")
    if store == "play":
        seed = fetch_play_app(app_id, country=country)
        seed.recent_reviews_30d = play_recent_reviews(app_id, country)
    else:
        seed = fetch_appstore_app(app_id, country=country)
        seed.recent_reviews_30d = appstore_recent_reviews(app_id, country, app_name=seed.title)
    print(f"  Found: {seed.title} by {seed.developer} (category: {seed.category})")

    print(f"\n[2/4] Searching for competitors...")
    queries = _build_queries(seed, args.description)
    print(f"  Search queries: {queries}")
    if store == "play":
        competitor_ids = find_play_competitors(seed, args.description, args.max_competitors, country)
    else:
        competitor_ids = find_appstore_competitors(seed, args.description, args.max_competitors, country)
    print(f"  Found {len(competitor_ids)} candidate competitor(s)")

    print(f"\n[3/4] Scoring competitors by relevancy + download momentum...")
    enriched: list[AppInfo] = []
    for i, cid in enumerate(competitor_ids, 1):
        print(f"  [{i}/{len(competitor_ids)}] {cid}")
        info = enrich_play(cid, country) if store == "play" else enrich_appstore(cid, country)
        if info:
            info.relevancy_score = _description_overlap(seed.description or "", info.description or "")
            enriched.append(info)
            time.sleep(0.4)  # be polite

    if not enriched:
        print("\nNo competitors could be analyzed. Exiting.", file=sys.stderr)
        sys.exit(1)

    # Filter out clearly irrelevant apps (less than 5% keyword overlap)
    min_relevancy = 0.05
    before = len(enriched)
    enriched = [e for e in enriched if e.relevancy_score >= min_relevancy]
    filtered = before - len(enriched)
    if filtered:
        print(f"  Filtered out {filtered} irrelevant competitor(s) (relevancy < {min_relevancy})")

    if not enriched:
        print("\nNo relevant competitors found after filtering. Exiting.", file=sys.stderr)
        sys.exit(1)

    # Sort by combined score: relevancy (60%) + normalized momentum (40%)
    # Apps in the same category as the seed get a 0.05 relevancy bonus.
    max_momentum = max(e.momentum_score() for e in enriched) or 1
    enriched.sort(
        key=lambda x: (x.relevancy_score + (0.05 if x.category == seed.category else 0)) * 0.6
        + (x.momentum_score() / max_momentum) * 0.4,
        reverse=True,
    )

    top_10 = enriched[:10]
    print(f"\n  Top 10 competitors ranked:")
    for i, app in enumerate(top_10, 1):
        print(f"    {i}. {app.title} — relevancy {app.relevancy_score:.0%}, momentum {app.momentum_score():.0f}")

    print(f"\n[4/4] Downloading assets into research folder...")
    output_dir = Path(args.output).resolve()

    # Auto-increment research folder number
    research_num = 1
    while (output_dir / f"research_{research_num}").exists():
        research_num += 1
    research_dir = output_dir / f"research_{research_num}"
    research_dir.mkdir(parents=True, exist_ok=True)

    icon_results: list[dict] = []
    screenshot_results: list[dict] = []

    MIN_SCREENSHOTS = 3
    MAX_SCREENSHOTS = 8

    for app in top_10:
        safe = _safe_filename(app.title)
        app_dir = research_dir / safe
        app_dir.mkdir(parents=True, exist_ok=True)

        # Download icon
        icon_path = download_icon(app, app_dir)
        icon_results.append({"title": app.title, "path": icon_path})
        print(f"  Icon for {app.title}: {'yes' if icon_path else 'no'}")

        # Download 3-8 screenshots per competitor (no global cap)
        max_for_app = min(MAX_SCREENSHOTS, max(MIN_SCREENSHOTS, len(app.screenshots)))
        paths = download_screenshots(app, app_dir, max_count=max_for_app)
        for p in paths:
            screenshot_results.append({"title": app.title, "path": p})
        print(f"  Screenshots from {app.title}: {len(paths)}")

    write_report(
        seed, top_10, output_dir,
        search_queries=queries,
        icon_results=icon_results,
        screenshot_results=screenshot_results,
        country=country,
    )
    print(f"\nDone. Results in: {output_dir}")
    print(f"  - report.md")
    print(f"  - report.json")
    print(f"  - {research_dir.name}/")
    for app in top_10:
        safe = _safe_filename(app.title)
        screen_count = sum(1 for r in screenshot_results if r["title"] == app.title)
        icon_yes = any(r["title"] == app.title and r.get("path") for r in icon_results)
        print(f"      {safe}/")
        print(f"          icon: {'yes' if icon_yes else 'no'}")
        print(f"          screenshots: {screen_count}")


if __name__ == "__main__":
    main()
