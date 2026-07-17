import io
import json
import zipfile
import streamlit as st
import time
from pathlib import Path

from competitor_research import (
    AppInfo,
    parse_app_link,
    fetch_play_app,
    fetch_appstore_app,
    play_recent_reviews,
    appstore_recent_reviews,
    _build_queries,
    find_play_competitors,
    find_appstore_competitors,
    _description_overlap,
    enrich_play,
    enrich_appstore,
    download_icon,
    download_screenshots,
    _safe_filename,
    write_report,
    HAS_GP,
    HAS_AS,
)

st.set_page_config("Competitor Research", layout="wide")
st.title("Competitor Research")
st.markdown("Analyze a Google Play or App Store app and research its top competitors.")

if not HAS_GP:
    st.warning("google-play-scraper not installed — Play Store features disabled", icon="⚠️")
if not HAS_AS:
    st.warning("app-store-scraper not installed — App Store review velocity disabled", icon="⚠️")

# ── Show cached results if available ──────────────────────────────────
if "results" in st.session_state:
    r = st.session_state.results
    seed = r["seed"]
    top_10 = r["top_10"]
    icon_results = r["icon_results"]
    screenshot_results = r["screenshot_results"]
    report_md = r["report_md"]
    report_json_raw = r["report_json_raw"]
    report_data = r["report_data"]
    output_dir = r["output_dir"]

    st.info(f"Results saved to `{output_dir}` — files persist on disk.")

    st.header("Your App")
    cols = st.columns(4)
    cols[0].metric("Title", seed.title)
    cols[1].metric("Developer", seed.developer)
    cols[2].metric("Category", seed.category)
    cols[3].metric("Store", seed.store)

    st.header("Top 10 Competitors")
    table_rows = []
    for c in report_data["top_10_competitors"]:
        table_rows.append(
            {
                "Rank": c["rank"],
                "App": c["title"],
                "Developer": c["developer"],
                "Category": c["category"],
                "Installs": c.get("installs_text") or "—",
                "30d Reviews": c.get("recent_reviews_30d") or 0,
                "Relevancy": f"{c['relevancy_score']:.0%}",
                "Momentum": f"{c['momentum_score']:.0f}",
            }
        )
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    st.header("Icons")
    icon_cols = st.columns(5)
    for idx, icn in enumerate(icon_results):
        col = icon_cols[idx % 5]
        if icn.get("path") and Path(icn["path"]).exists():
            col.image(icn["path"], caption=icn["title"], use_container_width=True)

    st.header("Screenshots")
    if screenshot_results:
        apps_with_ss: dict[str, list[str]] = {}
        for ss in screenshot_results:
            apps_with_ss.setdefault(ss["title"], []).append(ss["path"])
        for app_name, paths in apps_with_ss.items():
            with st.expander(f"{app_name} ({len(paths)} screenshots)"):
                ss_cols = st.columns(min(4, len(paths)))
                for j, p in enumerate(paths):
                    if Path(p).exists():
                        ss_cols[j % 4].image(p, use_container_width=True)

    st.header("Report Files")
    
    # ── ZIP download (all assets) ──────────────────────────────────────
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fp in Path(output_dir).rglob("*"):
            if fp.is_file():
                zf.write(fp, str(fp.relative_to(output_dir)))
    zip_buf.seek(0)
    zip_size_kb = len(zip_buf.getvalue()) / 1024

    st.download_button(
        f"⬇ Download All as ZIP ({zip_size_kb:.0f} KB)",
        data=zip_buf,
        file_name=f"{output_dir.name}.zip",
        mime="application/zip",
        use_container_width=True,
    )

    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "Download report.json",
            data=report_json_raw,
            file_name="report.json",
            mime="application/json",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            "Download report.md",
            data=report_md,
            file_name="report.md",
            mime="text/markdown",
            use_container_width=True,
        )

    with st.expander("report.md preview"):
        st.markdown(report_md)

    if st.button("New Search", type="primary", use_container_width=True):
        del st.session_state["results"]
        st.rerun()

    st.stop()

# ── Run form ──────────────────────────────────────────────────────────
with st.form("form"):
    link = st.text_input(
        "App Store Link",
        placeholder="https://play.google.com/store/apps/details?id=...",
    )
    desc = st.text_area(
        "Short description",
        placeholder="What does this app do?",
        height=100,
    )
    col1, col2 = st.columns(2)
    with col1:
        max_c = st.number_input("Max competitors to fetch", 5, 30, 15)
    with col2:
        country_override = st.text_input("Country override (optional)", placeholder="us, in, gb, ...")
    run = st.form_submit_button("Run Research", type="primary", use_container_width=True)

if not run:
    st.stop()

if not link or not desc:
    st.error("Both fields are required.")
    st.stop()

store, app_id, link_country = parse_app_link(link)
country = (
    country_override.strip().lower()[:2]
    if country_override.strip()
    else link_country or "us"
)

output_base = Path("./output").resolve()
output_base.mkdir(parents=True, exist_ok=True)
research_num = 1
while (output_base / f"research_{research_num}").exists():
    research_num += 1
output_dir = output_base / f"research_{research_num}"
research_dir = output_dir
research_dir.mkdir(parents=True, exist_ok=True)

with st.status("Researching...", expanded=True) as status:
    st.write("Parsing app link...")
    st.write(f"Store: **{store}**  |  ID: `{app_id}`  |  Country: `{country}`")
    st.write(f"Output: `{output_dir}`")

    st.write("Fetching your app from the store...")
    if store == "play":
        seed = fetch_play_app(app_id, country=country)
        seed.recent_reviews_30d = play_recent_reviews(app_id, country)
    else:
        seed = fetch_appstore_app(app_id, country=country)
        seed.recent_reviews_30d = appstore_recent_reviews(
            app_id, country, app_name=seed.title
        )
    st.write(f"Found: **{seed.title}** by {seed.developer} (category: {seed.category})")

    queries = _build_queries(seed, desc)
    st.write(f"Search queries: `{queries}`")

    st.write("Searching for competitors...")
    if store == "play":
        competitor_ids = find_play_competitors(seed, desc, max_c, country)
    else:
        competitor_ids = find_appstore_competitors(seed, desc, max_c, country)
    st.write(f"Found **{len(competitor_ids)}** candidate(s)")

    st.write("Scoring competitors by relevancy + momentum...")
    enriched: list[AppInfo] = []
    progress_bar = st.progress(0, text="Fetching competitor details...")
    for i, cid in enumerate(competitor_ids):
        progress_bar.progress(
            (i + 1) / len(competitor_ids),
            text=f"({i+1}/{len(competitor_ids)}) {cid}",
        )
        info = enrich_play(cid, country) if store == "play" else enrich_appstore(cid, country)
        if info:
            info.relevancy_score = _description_overlap(
                seed.description or "", info.description or ""
            )
            enriched.append(info)
            time.sleep(0.4)

    if not enriched:
        st.error("No competitors could be analyzed.")
        st.stop()

    min_rel = 0.05
    before = len(enriched)
    enriched = [e for e in enriched if e.relevancy_score >= min_rel]
    filtered = before - len(enriched)
    if filtered:
        st.write(f"Filtered out {filtered} irrelevant app(s) (relevancy < {min_rel})")

    if not enriched:
        st.error("No relevant competitors found after filtering.")
        st.stop()

    max_momentum = max(e.momentum_score() for e in enriched) or 1
    enriched.sort(
        key=lambda x: (x.relevancy_score + (0.05 if x.category == seed.category else 0)) * 0.6
        + (x.momentum_score() / max_momentum) * 0.4,
        reverse=True,
    )

    top_10 = enriched[:10]

    icon_results: list[dict] = []
    screenshot_results: list[dict] = []

    st.write("Downloading assets...")
    asset_progress = st.progress(0, text="Downloading...")
    for i, app in enumerate(top_10):
        safe = _safe_filename(app.title)
        app_dir = research_dir / safe
        app_dir.mkdir(parents=True, exist_ok=True)

        icon_path = download_icon(app, app_dir)
        icon_results.append({"title": app.title, "path": icon_path})

        max_ss = min(8, max(3, len(app.screenshots)))
        paths = download_screenshots(app, app_dir, max_count=max_ss)
        for p in paths:
            screenshot_results.append({"title": app.title, "path": p})

        asset_progress.progress(
            (i + 1) / len(top_10),
            text=f"({i+1}/{len(top_10)}) {app.title}",
        )

    write_report(
        seed,
        top_10,
        output_dir,
        search_queries=queries,
        icon_results=icon_results,
        screenshot_results=screenshot_results,
        country=country,
    )

    report_md = (output_dir / "report.md").read_text()
    report_json_raw = (output_dir / "report.json").read_text()
    report_data = json.loads(report_json_raw)

status.update(label=f"Saved to `{output_dir}`", state="complete")

st.session_state.results = {
    "seed": seed,
    "top_10": top_10,
    "icon_results": icon_results,
    "screenshot_results": screenshot_results,
    "report_md": report_md,
    "report_json_raw": report_json_raw,
    "report_data": report_data,
    "output_dir": output_dir,
    "queries": queries,
}
st.rerun()
