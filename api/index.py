import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import base64
import io
import json
import time
import zipfile
from pathlib import Path

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

import competitor_research as cr

# Reduce sleep for faster local dev
_original_sleep = time.sleep
cr.time.sleep = lambda s: _original_sleep(s * 0.25)

app = FastAPI(title="Competitor Research")

# ── Environment detection ─────────────────────────────────────────────
# Vercel serverless: /tmp is the only writable directory;
# static mounts don't serve runtime-created files.
IS_VERCEL = os.environ.get("VERCEL") == "1" or os.environ.get("VERCEL_ENV") is not None

if IS_VERCEL:
    OUTPUT_BASE = Path("/tmp/output")
else:
    OUTPUT_BASE = Path("./output").resolve()

OUTPUT_BASE.mkdir(parents=True, exist_ok=True)

# Use a dynamic route instead of a static mount so files written at
# runtime are servable on both local and Vercel.
@app.get("/output/{rest_of_path:path}")
async def serve_output_file(rest_of_path: str):
    """Serve any file inside the output directory."""
    path = OUTPUT_BASE / rest_of_path
    if not path.exists() or not path.is_file():
        from fastapi.responses import HTMLResponse as _HR
        return _HR("Not found", status_code=404)
    return FileResponse(path)


HTML_PAGE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Competitor Research</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         background: #f0f2f5; color: #1a1a2e; line-height: 1.6; min-height: 100vh; }}
  a {{ color: #2563eb; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .container {{ max-width: 1000px; margin: 0 auto; padding: 1.5rem; }}

  .hero {{ background: linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #3b3e99 100%);
           color: #fff; border-radius: 20px; padding: 3rem 2.5rem; margin-bottom: 2rem;
           position: relative; overflow: hidden; }}
  .hero::after {{ content: ''; position: absolute; top: -50%; right: -20%;
                  width: 400px; height: 400px; border-radius: 50%;
                  background: rgba(255,255,255,.04); pointer-events: none; }}
  .hero-icon {{ font-size: 2.5rem; margin-bottom: .75rem; }}
  .hero h1 {{ font-size: 2rem; font-weight: 700; letter-spacing: -.02em; }}
  .hero p {{ font-size: 1.05rem; opacity: .85; max-width: 540px; }}

  .card {{ background: #fff; border-radius: 16px; padding: 2rem;
           box-shadow: 0 1px 3px rgba(0,0,0,.06), 0 1px 2px rgba(0,0,0,.04);
           margin-bottom: 1.5rem; }}
  .card h2 {{ font-size: 1.25rem; font-weight: 600; margin-bottom: 1rem; color: #1e1b4b; }}

  .form-group {{ margin-bottom: 1.25rem; }}
  .form-group label {{ display: block; font-weight: 600; font-size: .9rem;
                       margin-bottom: .35rem; color: #374151; }}
  .form-group input, .form-group textarea {{ width: 100%; padding: .75rem 1rem;
    border: 1.5px solid #e5e7eb; border-radius: 10px; font-size: .95rem;
    transition: border-color .2s, box-shadow .2s; background: #fafafa;
    font-family: inherit; }}
  .form-group input:focus, .form-group textarea:focus {{ outline: none;
    border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,.15); background: #fff; }}
  .form-group textarea {{ height: 85px; resize: vertical; }}
  .form-row {{ display: flex; gap: 1rem; flex-wrap: wrap; }}
  .form-row .form-group {{ flex: 1; min-width: 140px; }}

  .btn {{ display: inline-flex; align-items: center; justify-content: center; gap: .5rem;
    padding: .8rem 1.75rem; border-radius: 10px; font-size: 1rem; font-weight: 600;
    border: none; cursor: pointer; transition: all .2s; text-decoration: none; }}
  .btn-primary {{ background: #6366f1; color: #fff; }}
  .btn-primary:hover {{ background: #4f46e5; transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(99,102,241,.35); }}
  .btn-primary:disabled {{ opacity: .5; cursor: not-allowed; transform: none; box-shadow: none; }}
  .btn-green {{ background: #059669; color: #fff; }}
  .btn-green:hover {{ background: #047857; transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(5,150,105,.35); }}
  .btn-outline {{ background: transparent; color: #6366f1; border: 1.5px solid #6366f1; }}
  .btn-outline:hover {{ background: #6366f1; color: #fff; }}
  .btn-sm {{ padding: .5rem 1rem; font-size: .85rem; }}

  .loading-overlay {{ display: none; position: fixed; inset: 0; z-index: 9999;
    background: rgba(15,15,30,.85); backdrop-filter: blur(8px);
    align-items: center; justify-content: center; flex-direction: column;
    color: #fff; text-align: center; padding: 2rem; }}
  .loading-overlay.active {{ display: flex; }}
  .spinner {{ width: 48px; height: 48px; border: 4px solid rgba(255,255,255,.15);
    border-top-color: #818cf8; border-radius: 50%; animation: spin .8s linear infinite; }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  .loading-overlay h2 {{ font-size: 1.5rem; font-weight: 600; margin-top: 1.5rem; }}
  .loading-overlay p {{ opacity: .7; margin-top: .5rem; max-width: 400px; }}
  .loading-steps {{ margin-top: 2rem; display: flex; flex-direction: column; gap: .6rem;
    text-align: left; }}
  .loading-step {{ display: flex; align-items: center; gap: .6rem; opacity: .5;
    font-size: .9rem; transition: opacity .5s; }}
  .loading-step.active {{ opacity: 1; }}
  .loading-step.done {{ opacity: .6; }}
  .loading-step .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #818cf8;
    flex-shrink: 0; }}
  .loading-step.active .dot {{ animation: pulse-dot 1s ease-in-out infinite; }}
  .loading-step.done .dot {{ background: #34d399; }}
  @keyframes pulse-dot {{ 0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: .4; transform: scale(.8); }} }}

  .meta {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: .75rem; }}
  .meta-item {{ background: #f8fafc; padding: .8rem 1rem; border-radius: 10px;
    border: 1px solid #f1f5f9; }}
  .meta-item strong {{ display: block; font-size: .75rem; color: #64748b;
    text-transform: uppercase; letter-spacing: .03em; }}
  .meta-item span {{ font-size: 1rem; font-weight: 600; color: #1e293b;
    word-break: break-word; }}

  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: .88rem; }}
  th {{ text-align: left; padding: .75rem .5rem; font-weight: 600; color: #64748b;
    font-size: .78rem; text-transform: uppercase; letter-spacing: .03em;
    border-bottom: 2px solid #f1f5f9; white-space: nowrap; }}
  td {{ padding: .7rem .5rem; border-bottom: 1px solid #f1f5f9; }}
  tr:last-child td {{ border-bottom: none; }}
  tr:hover td {{ background: #f8fafc; }}
  .rank-badge {{ display: inline-flex; align-items: center; justify-content: center;
    width: 24px; height: 24px; border-radius: 50%; font-size: .75rem; font-weight: 700;
    color: #fff; }}
  .rank-1 {{ background: #f59e0b; }} .rank-2 {{ background: #94a3b8; }}
  .rank-3 {{ background: #92400e; }}

  .icon-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(90px, 1fr));
    gap: 1rem; }}
  .icon-grid figure {{ margin: 0; text-align: center; }}
  .icon-grid img {{ width: 64px; height: 64px; border-radius: 14px; object-fit: cover;
    cursor: pointer; transition: transform .15s, box-shadow .15s;
    box-shadow: 0 2px 6px rgba(0,0,0,.08); }}
  .icon-grid img:hover {{ transform: scale(1.1); box-shadow: 0 4px 14px rgba(0,0,0,.15); }}
  .icon-grid figcaption {{ font-size: .72rem; color: #64748b; margin-top: .3rem;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}

  .imgs {{ display: flex; flex-wrap: wrap; gap: .6rem; align-items: flex-start; }}
  .imgs a {{ text-decoration: none; }}
  .imgs img {{ width: 110px; border-radius: 8px; border: 1px solid #f1f5f9;
    transition: transform .15s; }}
  .imgs img:hover {{ transform: scale(1.05); }}
  details {{ margin: .5rem 0; }}
  details summary {{ cursor: pointer; font-weight: 600; font-size: .9rem;
    padding: .4rem .6rem; border-radius: 8px; background: #f8fafc;
    transition: background .15s; }}
  details summary:hover {{ background: #f1f5f9; }}
  details[open] summary {{ margin-bottom: .6rem; }}

  .download-bar {{ display: flex; gap: .75rem; flex-wrap: wrap;
    align-items: center; justify-content: space-between; }}
  .report-links {{ display: flex; gap: 1rem; flex-wrap: wrap; }}
  .report-links a {{ font-weight: 500; }}

  .error {{ background: #fef2f2; border: 1px solid #fecaca; color: #991b1b;
    padding: 1.25rem; border-radius: 12px; }}
  .error h3 {{ margin-bottom: .5rem; }}
  .error pre {{ white-space: pre-wrap; font-size: .85rem; }}

  .path {{ font-family: SFMono-Regular, Consolas, monospace; font-size: .82rem;
    background: #f1f5f9; padding: .25rem .6rem; border-radius: 6px;
    word-break: break-all; }}

  @media (max-width: 600px) {{
    .hero {{ padding: 2rem 1.5rem; }}
    .hero h1 {{ font-size: 1.5rem; }}
    .card {{ padding: 1.25rem; }}
    .icon-grid {{ grid-template-columns: repeat(auto-fill, minmax(75px, 1fr)); }}
    .imgs img {{ width: 80px; }}
  }}
</style>
</head>
<body>

<div class="loading-overlay" id="loadingOverlay">
  <div class="spinner"></div>
  <h2>Researching your app…</h2>
  <p>This typically takes 30–60 seconds while we fetch and rank competitors.</p>
  <div class="loading-steps" id="loadingSteps">
    <div class="loading-step active" data-step="0"><span class="dot"></span> Parsing app link…</div>
    <div class="loading-step" data-step="1"><span class="dot"></span> Fetching app details…</div>
    <div class="loading-step" data-step="2"><span class="dot"></span> Searching for competitors…</div>
    <div class="loading-step" data-step="3"><span class="dot"></span> Scoring &amp; ranking…</div>
    <div class="loading-step" data-step="4"><span class="dot"></span> Downloading icons &amp; screenshots…</div>
    <div class="loading-step" data-step="5"><span class="dot"></span> Generating report…</div>
  </div>
</div>

<div class="container">
{content}
</div>

<script>
  (function() {{
    var form = document.querySelector('form');
    if (form) {{
      form.addEventListener('submit', function(e) {{
        document.getElementById('loadingOverlay').classList.add('active');
        var steps = document.querySelectorAll('.loading-step');
        var idx = 0;
        var interval = setInterval(function() {{
          if (idx > 0 && steps[idx-1]) steps[idx-1].classList.remove('active');
          if (idx < steps.length) {{
            steps[idx].classList.add('active');
            idx++;
          }}
          if (idx >= steps.length) clearInterval(interval);
        }}, 8000);
      }});
    }}
  }})();
</script>
</body>
</html>
"""


def _serve_url(research_name: str, *parts: str) -> str:
    """URL path to a file inside the output directory."""
    return "/output/" + "/".join(parts)


def _img_data_uri(path: str) -> str:
    """Read image file and return a base64 data URI."""
    p = Path(path)
    if not p.exists():
        return ""
    ext = p.suffix.lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp", "gif": "image/gif"}.get(ext.lstrip("."), "application/octet-stream")
    raw = p.read_bytes()
    b64 = base64.b64encode(raw).decode()
    return f"data:{mime};base64,{b64}"


def _render_results(seed, top_10, icon_results, screenshot_results, report_data, research_name, output_dir_abs, elapsed):
    embed = IS_VERCEL  # embed images as data URIs on Vercel (no persistent storage)
    parts = []

    # ── Success banner ────────────────────────────────────────────────
    parts.append(f'<div class="hero" style="padding:2rem 2.5rem">')
    parts.append(f'<div style="font-size:2rem;margin-bottom:.5rem">✅</div>')
    parts.append(f"<h1>Research Complete</h1>")
    parts.append(f"<p>Finished in <strong>{elapsed:.1f}s</strong> &middot; "
                 f"Results saved to <span class='path' style='background:rgba(255,255,255,.15)'>{output_dir_abs}</span></p>")
    parts.append(f"</div>")

    # ── Your App ─────────────────────────────────────────────────────
    parts.append('<div class="card">')
    parts.append("<h2>Your App</h2>")
    parts.append('<div class="meta">')
    for label, val in [("Title", seed.title), ("Developer", seed.developer),
                        ("Category", seed.category), ("Store", seed.store)]:
        parts.append(f'<div class="meta-item"><strong>{label}</strong><span>{val}</span></div>')
    parts.append("</div>")
    parts.append("</div>")

    # ── Download All button ──────────────────────────────────────────
    zip_url = _serve_url(research_name, f"{research_name}.zip")
    parts.append(f'<div class="card download-bar">')
    parts.append(f'<div><strong style="font-size:1.05rem">⬇ Download All</strong><br>'
                 f'<span style="color:#64748b;font-size:.85rem">report.json, report.md, all icons &amp; screenshots</span></div>')
    parts.append(f'<a class="btn btn-green" href="{zip_url}">Download ZIP</a>')
    parts.append("</div>")

    # ── Top 10 table ─────────────────────────────────────────────────
    parts.append('<div class="card">')
    parts.append("<h2>Top 10 Competitors</h2>")
    parts.append('<div class="table-wrap"><table><thead><tr>')
    for h in ["#", "App", "Developer", "Category", "Installs", "30d Reviews", "Relevancy", "Momentum"]:
        parts.append(f"<th>{h}</th>")
    parts.append("</tr></thead><tbody>")
    for c in report_data["top_10_competitors"]:
        url = c.get("url", "")
        rank = c["rank"]
        badge_cls = f"rank-badge rank-{rank}" if rank <= 3 else ""
        rank_html = f'<span class="{badge_cls}">{rank}</span>' if badge_cls else str(rank)
        parts.append(
            f"<tr><td>{rank_html}</td>"
            f"<td><a href='{url}' target='_blank'>{c['title']}</a></td>"
            f"<td>{c['developer']}</td>"
            f"<td>{c['category']}</td>"
            f"<td>{c.get('installs_text') or '—'}</td>"
            f"<td>{c.get('recent_reviews_30d') or 0}</td>"
            f"<td>{c['relevancy_score']:.0%}</td>"
            f"<td>{c['momentum_score']:.0f}</td></tr>"
        )
    parts.append("</tbody></table></div></div>")

    # ── Icons with download links ────────────────────────────────────
    parts.append('<div class="card">')
    parts.append("<h2>Icons</h2>")
    parts.append('<div class="icon-grid">')
    for icn in icon_results:
        if icn.get("path"):
            p = Path(icn["path"])
            ext = p.suffix if p.exists() else ".png"
            fname = f"icon{ext}"
            safe = cr._safe_filename(icn["title"])
            if embed:
                src = _img_data_uri(icn["path"])
                href = src
            else:
                src = _serve_url(research_name, safe, fname)
                href = src
            if not src:
                continue
            parts.append(
                f"<figure>"
                f"<a href='{href}' download><img src='{src}' alt='{icn['title']}' loading='lazy'></a>"
                f"<figcaption>{icn['title']}</figcaption>"
                f"</figure>"
            )
    parts.append("</div></div>")

    # ── Screenshots with download links ──────────────────────────────
    parts.append('<div class="card">')
    parts.append("<h2>Screenshots</h2>")
    if screenshot_results:
        apps: dict[str, list[str]] = {}
        for ss in screenshot_results:
            apps.setdefault(ss["title"], []).append(ss["path"])
        for app_name, paths in apps.items():
            parts.append(f"<details><summary>{app_name} ({len(paths)} screenshots)</summary>")
            parts.append('<div class="imgs">')
            for p in paths:
                pp = Path(p)
                fname = pp.name
                safe = cr._safe_filename(app_name)
                if embed:
                    src = _img_data_uri(p)
                    href = src
                else:
                    src = _serve_url(research_name, safe, fname)
                    href = src
                if not src:
                    continue
                parts.append(f"<a href='{href}' download><img src='{src}' "
                             f"alt='{app_name} screenshot' loading='lazy'></a>")
            parts.append("</div></details>")
    else:
        parts.append("<p style='color:#64748b'>No screenshots downloaded.</p>")
    parts.append("</div>")

    # ── Report files ─────────────────────────────────────────────────
    parts.append('<div class="card">')
    parts.append("<h2>Reports</h2>")
    parts.append(f'<div class="report-links">')
    parts.append(f'<a class="btn btn-outline btn-sm" href="{_serve_url(research_name, "report.json")}" download>📄 report.json</a>')
    parts.append(f'<a class="btn btn-outline btn-sm" href="{_serve_url(research_name, "report.md")}" download>📄 report.md</a>')
    parts.append(f'<a class="btn btn-green btn-sm" href="{zip_url}">⬇ Download All as ZIP</a>')
    parts.append("</div></div>")

    # ── New Search ──────────────────────────────────────────────────
    parts.append('<div style="text-align:center;margin:2rem 0">')
    parts.append(f'<a href="/" class="btn btn-primary">New Search</a>')
    parts.append("</div>")

    return HTML_PAGE.format(content="\n".join(parts))


# ── Routes ────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def form_page():
    form_html = """
    <div class="hero">
      <div class="hero-icon">🔍</div>
      <h1>Competitor Research</h1>
      <p>Analyze any app from Google Play or the App Store. We'll find its top competitors, rank them by momentum, and download their icons &amp; screenshots.</p>
    </div>
    <div class="card">
      <form action="/research" method="post">
        <div class="form-group">
          <label for="link">App Store Link</label>
          <input id="link" name="link" type="text"
                 placeholder="https://play.google.com/store/apps/details?id=com.example.app"
                 required>
        </div>
        <div class="form-group">
          <label for="description">What does this app do?</label>
          <textarea id="description" name="description" placeholder="e.g. A fitness tracking app with workout plans, meal logging, and step counting…" required></textarea>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label for="max_competitors">Max competitors</label>
            <input id="max_competitors" name="max_competitors" type="number"
                   value="10" min="3" max="20">
          </div>
        </div>
        <button class="btn btn-primary" type="submit" style="width:100%;margin-top:.5rem">
          Run Research
        </button>
      </form>
    </div>
    """
    return HTML_PAGE.format(content=form_html)


@app.post("/research", response_class=HTMLResponse)
async def run_research(
    link: str = Form(...),
    description: str = Form(...),
    max_competitors: int = Form(10),
):
    start = time.time()

    if not cr.HAS_GP and "play.google.com" in link:
        return HTML_PAGE.format(
            content='<div class="card error">google-play-scraper is not installed.</div>'
        )

    try:
        research_num = 1
        while (OUTPUT_BASE / f"research_{research_num}").exists():
            research_num += 1
        research_name = f"research_{research_num}"
        output_dir = OUTPUT_BASE / research_name
        research_dir = output_dir
        research_dir.mkdir(parents=True, exist_ok=True)

        store, app_id, link_country = cr.parse_app_link(link)
        country = link_country or "us"

        if store == "play":
            seed = cr.fetch_play_app(app_id, country=country)
            seed.recent_reviews_30d = cr.play_recent_reviews(app_id, country)
        else:
            seed = cr.fetch_appstore_app(app_id, country=country)
            seed.recent_reviews_30d = cr.appstore_recent_reviews(
                app_id, country, app_name=seed.title
            )

        queries = cr._build_queries(seed, description)

        if store == "play":
            competitor_ids = cr.find_play_competitors(seed, description, max_competitors, country)
        else:
            competitor_ids = cr.find_appstore_competitors(seed, description, max_competitors, country)

        enriched: list[cr.AppInfo] = []
        for cid in competitor_ids:
            info = cr.enrich_play(cid, country) if store == "play" else cr.enrich_appstore(cid, country)
            if info:
                info.relevancy_score = cr._description_overlap(
                    seed.description or "", info.description or ""
                )
                enriched.append(info)
                time.sleep(0.1)

        if not enriched:
            return HTML_PAGE.format(
                content='<div class="card error">No competitors could be analyzed.</div>'
            )

        enriched = [e for e in enriched if e.relevancy_score >= 0.05]
        if not enriched:
            return HTML_PAGE.format(
                content='<div class="card error">No relevant competitors found after filtering.</div>'
            )

        max_momentum = max(e.momentum_score() for e in enriched) or 1
        enriched.sort(
            key=lambda x: (x.relevancy_score + (0.05 if x.category == seed.category else 0)) * 0.6
            + (x.momentum_score() / max_momentum) * 0.4,
            reverse=True,
        )

        top_10 = enriched[:10]

        icon_results: list[dict] = []
        screenshot_results: list[dict] = []

        for app in top_10:
            safe = cr._safe_filename(app.title)
            app_dir = research_dir / safe
            app_dir.mkdir(parents=True, exist_ok=True)

            icon_path = cr.download_icon(app, app_dir)
            icon_results.append({"title": app.title, "path": icon_path})

            max_ss = min(8, max(3, len(app.screenshots)))
            paths = cr.download_screenshots(app, app_dir, max_count=max_ss)
            for p in paths:
                screenshot_results.append({"title": app.title, "path": p})

        cr.write_report(
            seed, top_10, output_dir,
            search_queries=queries,
            icon_results=icon_results,
            screenshot_results=screenshot_results,
        )

        # ── Generate and save ZIP alongside the report files ──────────
        zip_path = output_dir / f"{research_name}.zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in output_dir.rglob("*"):
                if file_path.is_file() and file_path.name != zip_path.name:
                    arcname = str(file_path.relative_to(output_dir))
                    zf.write(file_path, arcname)
        zip_path.write_bytes(buf.getvalue())

        report_data = json.loads((output_dir / "report.json").read_text())

        elapsed = time.time() - start
        return _render_results(
            seed, top_10, icon_results, screenshot_results,
            report_data, research_name, str(output_dir), elapsed,
        )

    except Exception as e:
        return HTML_PAGE.format(
            content=f'<div class="card error"><h3>Error</h3><pre>{e}</pre></div>'
        )
