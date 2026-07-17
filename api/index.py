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
from fastapi.responses import HTMLResponse, FileResponse

import competitor_research as cr

_original_sleep = time.sleep
cr.time.sleep = lambda s: _original_sleep(s * 0.25)

app = FastAPI(title="Know Your Competitor")

IS_VERCEL = os.environ.get("VERCEL") == "1" or os.environ.get("VERCEL_ENV") is not None
OUTPUT_BASE = Path("/tmp/output") if IS_VERCEL else Path("./output").resolve()
OUTPUT_BASE.mkdir(parents=True, exist_ok=True)


@app.get("/output/{rest_of_path:path}")
async def serve_output_file(rest_of_path: str):
    path = OUTPUT_BASE / rest_of_path
    if not path.exists() or not path.is_file():
        from fastapi.responses import HTMLResponse as _HR
        return _HR("Not found", status_code=404)
    return FileResponse(path)


CSS = """
@import url('https://fonts.googleapis.com/css2?family=Albert+Sans:wght@400;500;600;700&display=swap');
:root {
  --sidebar-w: 240px; --header-h: 60px;
  --primary: #6366f1; --primary-dark: #4f46e5;
  --success: #10b981; --warning: #f59e0b; --error: #ef4444;
  --bg: #f0f2f5; --surface: #fff;
  --sidebar-bg: #111827; --sidebar-text: #9ca3af; --sidebar-active: #fff;
  --text: #111827; --text-secondary: #6b7280; --text-muted: #9ca3af;
  --border: #e5e7eb; --border-light: #f3f4f6;
  --radius: 10px; --radius-sm: 6px; --radius-lg: 14px;
  --shadow: 0 1px 2px rgba(0,0,0,.05); --shadow-md: 0 4px 12px rgba(0,0,0,.06);
  --transition: .18s ease;
}
body.dark-mode{--bg:#0f172a;--surface:#1e293b;--sidebar-bg:#020617;
  --sidebar-text:#64748b;--sidebar-active:#f8fafc;
  --text:#f1f5f9;--text-secondary:#94a3b8;--text-muted:#64748b;
  --border:#475569;--border-light:#334155;
  --shadow:0 1px 2px rgba(0,0,0,.2);--shadow-md:0 4px 12px rgba(0,0,0,.25)}
body.dark-mode .conf-high{background:#064e3b;color:#6ee7b7}
body.dark-mode .conf-medium{background:#78350f;color:#fbbf24}
body.dark-mode .conf-low{background:#334155;color:#94a3b8}
body.dark-mode .badge-store{background:#1e1b4b;color:#a5b4fc}
body.dark-mode .monetization-badge{background:#1e1b4b;color:#a5b4fc}
body.dark-mode .alert-banner{background:#422006;border-color:#78350f;color:#fbbf24}
body.dark-mode .error-card{background:#450a0a;border-color:#991b1b}
body.dark-mode .error-card h3,.dark-mode .error-card pre{color:#fca5a5}
body.dark-mode .rank-2{background:#475569}
body.dark-mode .rank-3{background:#451a03}
body.dark-mode .sidebar-brand span{color:#fff}
body.dark-mode .app-card .ac-badge{background:#1e1b4b;color:#a5b4fc}
body.dark-mode .widget-card .wico{background:rgba(255,255,255,.06) !important}
body.dark-mode tr:hover td{background:rgba(99,102,241,.08)}
body.dark-mode .app-card:hover,.dark-mode .dash-app-card:hover{box-shadow:0 2px 12px rgba(0,0,0,.25)}
body.dark-mode .skeleton{background:linear-gradient(90deg,var(--border-light) 25%,#475569 50%,var(--border-light) 75%)}
body.dark-mode th{background:#0f172a}
body.dark-mode .header{background:var(--surface);border-bottom-color:var(--border)}
body.dark-mode .modal{background:var(--surface)}
body.dark-mode .loading-card{background:var(--surface)}
body.dark-mode .header-search input{background:var(--bg)}
body.dark-mode .hero-banner .btn{background:#fff;color:#312e81}
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
body{font-family:"Albert Sans",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  background:var(--bg);color:var(--text);line-height:1.5;min-height:100vh}
a{color:var(--primary);text-decoration:none}
a:hover{color:var(--primary-dark)}
.dboard{display:flex;min-height:100vh}
.sidebar{width:var(--sidebar-w);background:var(--sidebar-bg);display:flex;
  flex-direction:column;position:fixed;top:0;left:0;bottom:0;z-index:200;
  transition:transform var(--transition)}
.sidebar-brand{display:flex;align-items:center;gap:.65rem;padding:1rem 1.15rem;
  border-bottom:1px solid rgba(255,255,255,.08);flex-shrink:0}
.sidebar-brand svg{width:28px;height:28px;flex-shrink:0}
.sidebar-brand span{font-size:.95rem;font-weight:700;color:#fff;white-space:nowrap}
.sidebar-nav{padding:.6rem .75rem;flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:2px}
.sidebar-item{display:flex;align-items:center;gap:.7rem;padding:.58rem .75rem;
  border-radius:var(--radius-sm);font-size:.84rem;font-weight:500;color:var(--sidebar-text);
  cursor:pointer;transition:var(--transition);white-space:nowrap;border:none;background:none;width:100%;text-align:left}
.sidebar-item:hover{color:#d1d5db;background:rgba(255,255,255,.06)}
.sidebar-item.active{color:var(--sidebar-active);background:rgba(255,255,255,.1);font-weight:600}
.sidebar-item .ico{font-size:1.05rem;width:20px;text-align:center;flex-shrink:0}
.sidebar-bottom{margin-top:auto;border-top:1px solid rgba(255,255,255,.08);padding:.6rem .75rem}
.sidebar-toggle{display:none;position:fixed;top:10px;left:10px;z-index:250;
  background:var(--surface);border:1px solid var(--border);border-radius:var(--radius-sm);
  padding:.45rem .65rem;cursor:pointer;font-size:1.1rem;box-shadow:var(--shadow)}
.main{flex:1;margin-left:var(--sidebar-w);display:flex;flex-direction:column;min-height:100vh}
.header{height:var(--header-h);display:flex;align-items:center;gap:.75rem;
  padding:0 1.5rem;background:var(--surface);border-bottom:1px solid var(--border);
  position:sticky;top:0;z-index:100;flex-shrink:0}
.header .page-title{font-size:1.05rem;font-weight:700;margin-right:auto;white-space:nowrap}
.header-search{position:relative;max-width:280px;width:100%}
.header-search input{width:100%;padding:.45rem .75rem .45rem 2rem;
  border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.82rem;
  background:var(--bg);color:var(--text);outline:none;transition:var(--transition)}
.header-search input:focus{border-color:var(--primary);background:var(--surface)}
.header-search .ico{position:absolute;left:.6rem;top:50%;transform:translateY(-50%);
  font-size:.85rem;color:var(--text-muted);pointer-events:none}
.header .btn-add{padding:.45rem 1rem;font-size:.82rem;font-weight:600;flex-shrink:0}
.content{flex:1;padding:1.25rem 1.5rem 2rem;overflow-y:auto}
.tab-content{display:none;animation:fadeIn .22s ease}
.tab-content.active{display:block}
@keyframes fadeIn{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:.35rem;
  padding:.55rem 1.15rem;border-radius:var(--radius-sm);font-size:.85rem;font-weight:600;
  border:none;cursor:pointer;transition:var(--transition);text-decoration:none;line-height:1.3}
.btn:disabled{opacity:.5;cursor:not-allowed}
.btn-primary{background:var(--primary);color:#fff}
.btn-primary:hover{background:var(--primary-dark);box-shadow:0 2px 8px rgba(99,102,241,.3)}
.btn-secondary{background:var(--surface);color:var(--text);border:1px solid var(--border)}
.btn-secondary:hover{border-color:var(--primary);background:var(--bg)}
.btn-success{background:var(--success);color:#fff}
.btn-danger{background:var(--error);color:#fff}
.btn-sm{padding:.35rem .8rem;font-size:.78rem}
.btn-lg{padding:.7rem 1.5rem;font-size:.9rem}
.btn-full{width:100%;justify-content:center}
.btn-ghost{background:transparent;color:var(--text-secondary)}
.btn-ghost:hover{color:var(--text);background:var(--bg)}
.btn-icon{padding:.35rem;font-size:1rem;border-radius:var(--radius-sm);
  background:transparent;color:var(--text-muted);border:none;cursor:pointer}
.btn-icon:hover{color:var(--text);background:var(--bg)}
.card{background:var(--surface);border-radius:var(--radius-lg);padding:1.25rem;
  box-shadow:var(--shadow);margin-bottom:1rem;border:1px solid var(--border-light)}
.card-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:.85rem}
.card-title{font-size:.95rem;font-weight:700;color:var(--text)}
.card-subtitle{font-size:.78rem;color:var(--text-muted)}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.65rem;margin-bottom:1rem}
.kpi-card{padding:1rem .9rem;border-radius:var(--radius);border:1px solid var(--border-light);background:var(--surface)}
.kpi-label{font-size:.7rem;font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:.04em;margin-bottom:.25rem}
.kpi-value{font-size:1.25rem;font-weight:700;color:var(--text);line-height:1.2}
.kpi-sub{font-size:.75rem;color:var(--text-secondary);margin-top:.15rem}
.table-wrap{overflow-x:auto;border:1px solid var(--border-light);border-radius:var(--radius-sm)}
table{width:100%;border-collapse:collapse;font-size:.82rem}
th{padding:.55rem .6rem;font-weight:600;color:var(--text-muted);
  font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;
  border-bottom:1px solid var(--border);background:var(--border-light);white-space:nowrap;text-align:left}
td{padding:.5rem .6rem;border-bottom:1px solid var(--border-light);vertical-align:middle}
tr:last-child td{border-bottom:none}
tr:hover td{background:rgba(99,102,241,.03)}
.rank-badge{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;
  border-radius:50%;font-size:.7rem;font-weight:700;color:#fff}
.rank-1{background:var(--warning)}.rank-2{background:#94a3b8}.rank-3{background:#92400e}
.app-icon{width:30px;height:30px;border-radius:7px;object-fit:cover;flex-shrink:0}
.cell-flex{display:flex;align-items:center;gap:.5rem}
.cell-flex .name{font-weight:600;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:150px}
.cell-flex .dev{font-size:.72rem;color:var(--text-muted)}
.bar-wrap{background:var(--border-light);border-radius:99px;height:6px;overflow:hidden}
.bar-fill{height:100%;border-radius:99px;transition:width .6s ease;min-width:2px}
.badge{display:inline-flex;align-items:center;font-size:.7rem;font-weight:600;
  padding:.12rem .45rem;border-radius:99px}
.badge-store{background:#e0e7ff;color:#3730a3}
.badge-success{background:#d1fae5;color:#065f46}
body.dark-mode .badge-success{background:#064e3b;color:#6ee7b7}
.tag{display:inline-flex;align-items:center;font-size:.7rem;padding:.15rem .45rem;
  border-radius:5px;background:var(--border-light);color:var(--text-secondary)}
.revenue-card{border-left:3px solid var(--primary);margin-bottom:.65rem}
.revenue-header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.4rem}
.revenue-info{display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}
.revenue-value{font-size:1rem;font-weight:700;color:var(--text)}
.revenue-confidence{font-size:.68rem;font-weight:600;padding:.1rem .45rem;border-radius:99px}
.conf-high{background:#d1fae5;color:#065f46}
.conf-medium{background:#fef3c7;color:#92400e}
.conf-low{background:#f3f4f6;color:#6b7280}
.monetization-badge{font-size:.68rem;font-weight:600;padding:.1rem .45rem;border-radius:99px;background:#e0e7ff;color:#3730a3}
.hero-banner{background:linear-gradient(135deg,#1e1b4b 0%,#312e81 50%,#3730a3 100%);
  color:#fff;border-radius:var(--radius-lg);padding:1.75rem 1.5rem;margin-bottom:1.25rem;
  position:relative;overflow:hidden}
.hero-banner::after{content:'';position:absolute;top:-30%;right:-10%;width:280px;height:280px;
  border-radius:50%;background:rgba(255,255,255,.04);pointer-events:none}
.hero-banner h2{font-size:1.35rem;font-weight:700;letter-spacing:-.02em;margin-bottom:.3rem}
.hero-banner p{font-size:.85rem;opacity:.85;max-width:480px;margin-bottom:.8rem;line-height:1.4}
.hero-banner .btn{background:var(--surface);color:var(--primary);font-weight:700}
.widget-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:.65rem;margin-bottom:1rem}
.widget-card{padding:.85rem 1rem;border-radius:var(--radius);border:1px solid var(--border-light);
  background:var(--surface);display:flex;align-items:center;gap:.75rem}
.widget-card .wico{width:34px;height:34px;border-radius:8px;display:flex;align-items:center;
  justify-content:center;font-size:1rem;flex-shrink:0}
.widget-card .winfo{flex:1;min-width:0}
.widget-card .wlabel{font-size:.7rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:.03em}
.widget-card .wvalue{font-size:.85rem;font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.history-empty{text-align:center;padding:2.5rem 1rem}
.history-empty .ico{font-size:2.5rem;margin-bottom:.5rem;opacity:.4}
.history-empty h3{font-size:1rem;font-weight:600;margin-bottom:.25rem}
.history-empty p{font-size:.82rem;color:var(--text-secondary);margin-bottom:1rem}
.modal-overlay{display:none;position:fixed;inset:0;z-index:500;
  background:rgba(0,0,0,.5);backdrop-filter:blur(4px);
  align-items:center;justify-content:center;padding:1.5rem}
.modal-overlay.active{display:flex}
.modal{background:var(--surface);border-radius:var(--radius-lg);padding:1.5rem;
  max-width:520px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.15);animation:fadeIn .2s ease;max-height:90vh;overflow-y:auto}
.modal-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:1.25rem}
.modal-header h2{font-size:1.1rem;font-weight:700}
.modal-close{background:none;border:none;font-size:1.3rem;color:var(--text-muted);cursor:pointer;padding:.2rem;line-height:1}
.modal-close:hover{color:var(--text)}
.form-group{margin-bottom:.85rem}
.form-group label{display:block;font-weight:600;font-size:.82rem;margin-bottom:.3rem;color:var(--text)}
.form-group input,.form-group textarea,.form-group select{width:100%;padding:.6rem .8rem;
  border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.85rem;
  transition:var(--transition);background:var(--surface);font-family:inherit;color:var(--text)}
.form-group input:focus,.form-group textarea:focus,.form-group select:focus{outline:none;
  border-color:var(--primary);box-shadow:0 0 0 3px rgba(99,102,241,.1)}
.form-group textarea{height:76px;resize:vertical;font-size:.85rem}
.form-row{display:flex;gap:.75rem;flex-wrap:wrap}
.form-row .form-group{flex:1;min-width:100px}
.form-error{font-size:.78rem;color:var(--error);margin-top:.2rem;display:none}
.form-group.has-error input,.form-group.has-error textarea{border-color:var(--error)}
.form-group.has-error .form-error{display:block}
.empty-state{text-align:center;padding:2.5rem 1rem}
.empty-state .ico{font-size:2.5rem;margin-bottom:.5rem;opacity:.4}
.empty-state h3{font-size:1rem;font-weight:600;margin-bottom:.25rem}
.empty-state p{font-size:.82rem;color:var(--text-secondary);margin-bottom:1rem}
.loading-overlay{display:none;position:fixed;inset:0;z-index:9999;
  background:rgba(15,23,42,.75);backdrop-filter:blur(6px);
  align-items:center;justify-content:center;padding:1.5rem}
.loading-overlay.active{display:flex}
.loading-card{background:var(--surface);border-radius:var(--radius-lg);padding:1.5rem;
  max-width:440px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.2)}
.loading-card .spinner{width:36px;height:36px;border:3px solid var(--border);
  border-top-color:var(--primary);border-radius:50%;animation:spin .7s linear infinite;margin:0 auto .75rem}
@keyframes spin{to{transform:rotate(360deg)}}
.loading-card h3{font-size:1rem;font-weight:600;text-align:center;margin-bottom:.15rem}
.loading-card p{font-size:.8rem;color:var(--text-secondary);text-align:center;margin-bottom:1rem}
.loading-step{display:flex;align-items:center;gap:.5rem;padding:.35rem .5rem;
  border-radius:5px;font-size:.78rem;color:var(--text-muted);transition:var(--transition)}
.loading-step .dot{width:7px;height:7px;border-radius:50%;background:var(--border);flex-shrink:0;transition:var(--transition)}
.loading-step.active{color:var(--text);background:rgba(99,102,241,.06)}
.loading-step.active .dot{background:var(--primary);animation:pulse-dot 1s ease-in-out infinite}
.loading-step.done{color:var(--text-secondary)}
.loading-step.done .dot{background:var(--success)}
@keyframes pulse-dot{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.4;transform:scale(.75)}}
.skel-row{display:flex;gap:.65rem;padding:.5rem 0;align-items:center}
.skel-icon{width:28px;height:28px;border-radius:6px;flex-shrink:0}
.skel-line{height:12px;flex:1;border-radius:4px}
.skel-line-sm{height:12px;width:50px;border-radius:4px}
.skeleton{background:linear-gradient(90deg,var(--border-light) 25%,#e5e7eb 50%,var(--border-light) 75%);
  background-size:200% 100%;animation:shimmer 1.5s infinite}
@keyframes shimmer{0%{background-position:200% 0}100%{background-position:-200% 0}}
.ss-grid{display:flex;flex-wrap:wrap;gap:.4rem}
.ss-grid img{width:80px;border-radius:5px;border:1px solid var(--border-light);transition:var(--transition);cursor:pointer}
.ss-grid img:hover{transform:scale(1.05)}
details{margin-bottom:.3rem}
details summary{cursor:pointer;font-weight:600;font-size:.82rem;padding:.3rem .5rem;
  border-radius:5px;background:var(--border-light);transition:var(--transition);user-select:none}
details summary:hover{background:var(--border)}
details[open] summary{margin-bottom:.4rem}
.link-row{display:flex;gap:.4rem;flex-wrap:wrap}
.alert-banner{background:#fef3c7;border:1px solid #fde68a;border-radius:var(--radius-sm);
  padding:.5rem .85rem;font-size:.8rem;color:#92400e;margin-bottom:.75rem}
.error-card{background:#fef2f2;border:1px solid #fecaca;border-radius:var(--radius);padding:1.25rem}
.error-card h3{color:#991b1b;font-size:.95rem;margin-bottom:.25rem}
.error-card pre{white-space:pre-wrap;font-size:.8rem;color:#991b1b;margin-top:.25rem}
.settings-row{display:flex;align-items:center;justify-content:space-between;padding:.6rem 0;
  border-bottom:1px solid var(--border-light)}
.settings-row:last-child{border-bottom:none}
.app-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:.75rem}
.app-card{border-radius:var(--radius-lg);border:1.5px solid var(--border-light);background:var(--surface);
  padding:1rem;cursor:pointer;transition:var(--transition);position:relative}
.app-card:hover{border-color:var(--primary);box-shadow:0 2px 12px rgba(99,102,241,.1)}
.app-card.selected{border-color:var(--primary);background:rgba(99,102,241,.03)}
.app-card .ac-icon{width:48px;height:48px;border-radius:12px;object-fit:cover;margin-bottom:.6rem}
.app-card .ac-name{font-weight:700;font-size:.85rem;margin-bottom:.15rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.app-card .ac-meta{font-size:.72rem;color:var(--text-muted);display:flex;gap:.4rem;align-items:center}
.app-card .ac-badge{font-size:.65rem;font-weight:600;padding:.1rem .4rem;border-radius:99px;background:#e0e7ff;color:#3730a3}
.app-card .ac-action{position:absolute;top:.6rem;right:.6rem}
.dash-app-card{background:var(--surface);border:1px solid var(--border-light);border-radius:var(--radius);padding:.75rem;text-align:center;cursor:pointer;transition:var(--transition)}
.dash-app-card:hover{border-color:var(--primary)}
.app-detail{padding:1.25rem;border-radius:var(--radius-lg);border:1.5px solid var(--border-light);background:var(--surface)}
.app-detail .ad-header{display:flex;align-items:center;gap:1rem;margin-bottom:1rem}
.app-detail .ad-icon{width:64px;height:64px;border-radius:14px;object-fit:cover}
.app-detail .ad-name{font-size:1.1rem;font-weight:700}
.app-detail .ad-dev{font-size:.8rem;color:var(--text-muted)}
.app-detail .ad-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:.65rem}
.app-detail .ad-item{padding:.5rem;border-radius:var(--radius-sm);background:var(--border-light)}
.app-detail .ad-label{font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:.03em;margin-bottom:.15rem}
.app-detail .ad-value{font-size:.85rem;font-weight:600;color:var(--text)}
@media(max-width:900px){
  .sidebar{transform:translateX(-100%)}
  .sidebar.open{transform:translateX(0)}
  .sidebar-toggle{display:block}
  .main{margin-left:0}
  .kpi-grid{grid-template-columns:repeat(2,1fr)}
  .widget-grid{grid-template-columns:repeat(2,1fr)}
}
@media(max-width:600px){
  .sidebar{width:100%;max-width:280px}
  .kpi-grid{grid-template-columns:1fr}
  .widget-grid{grid-template-columns:1fr}
  .content{padding:1rem}
  .header{padding:0 .75rem}
  .header-search{max-width:160px}
}
"""


def _img_data_uri(path: str) -> str:
    p = Path(path)
    if not p.exists():
        return ""
    ext = p.suffix.lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp", "gif": "image/gif"}.get(ext.lstrip("."), "application/octet-stream")
    raw = p.read_bytes()
    b64 = base64.b64encode(raw).decode()
    return f"data:{mime};base64,{b64}"


def _md_to_html(md: str) -> str:
    lines = md.split("\n")
    out = []
    in_table = False
    for line in lines:
        if line.startswith("# "):
            out.append(f"<h2 style='margin-top:1rem;margin-bottom:.4rem;font-size:1.05rem'>{line[2:]}</h2>")
        elif line.startswith("## "):
            out.append(f"<h3 style='margin-top:.85rem;margin-bottom:.3rem;font-size:.92rem;color:var(--text)'>{line[3:]}</h3>")
        elif line.startswith("### "):
            out.append(f"<h4 style='margin-top:.6rem;margin-bottom:.2rem;font-size:.85rem;color:var(--text-secondary)'>{line[4:]}</h4>")
        elif line.startswith("- "):
            out.append(f"<li style='margin-left:1rem;font-size:.82rem;color:var(--text-secondary)'>{line[2:]}</li>")
        elif "|" in line and line.strip().startswith("|"):
            if not in_table:
                in_table = True
            cells = [c.strip() for c in line.split("|") if c.strip()]
            if all(c in ("-", "---", ":", ":---", "---:") for c in cells):
                continue
            out.append(f"<tr>{''.join(f'<td style=\"padding:.2rem .4rem;font-size:.8rem;border-bottom:1px solid var(--border-light)\">{c}</td>' for c in cells)}</tr>")
        elif line.strip() == "":
            if in_table:
                out.append("</table>")
                in_table = False
            out.append("<br>")
        else:
            out.append(f"<p style='font-size:.82rem;color:var(--text-secondary);margin-bottom:.2rem'>{line}</p>")
    if in_table:
        out.append("</table>")
    return "\n".join(out)


# ── Dashboard HTML template (no f-strings!) ─────────────────────────

_SHELL_BEFORE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>__CSS__</style>
</head>
<body>
<button class="sidebar-toggle" id="sidebarToggle">&#9776;</button>
<div class="dboard" id="app">
  <aside class="sidebar" id="sidebar">
    <div class="sidebar-brand">
      <svg viewBox="0 0 28 28" fill="none"><rect width="28" height="28" rx="7" fill="#6366f1"/>
      <path d="M14 6c4 0 7 3 7 7s-3 7-7 7-7-3-7-7 3-7 7-7zm0 3a4 4 0 100 8 4 4 0 000-8z" fill="#fff"/>
      </svg>
      <span>Know Your<br>Competitor</span>
    </div>
    <nav class="sidebar-nav">
      <button class="sidebar-item active" data-tab="dashboard"><span class="ico">&#9638;</span> Dashboard</button>
      <button class="sidebar-item" data-tab="our-apps"><span class="ico">&#9733;</span> Our Apps</button>
      <button class="sidebar-item" data-tab="competitor-research"><span class="ico">&#9672;</span> Competitor Research</button>
      <button class="sidebar-item" data-tab="competitors"><span class="ico">&#9673;</span> Competitors</button>
      <button class="sidebar-item" data-tab="revenue"><span class="ico">&#9670;</span> Revenue Insights</button>
      <button class="sidebar-item" data-tab="store-assets"><span class="ico">&#8898;</span> Store Assets</button>
    </nav>
    <div class="sidebar-bottom">
      <button class="sidebar-item" id="themeToggle" onclick="toggleTheme()"><span class="ico" id="themeIcon">&#9788;</span> <span id="themeLabel">Light</span></button>
      <button class="sidebar-item" data-tab="settings"><span class="ico">&#9881;</span> Settings</button>
    </div>
  </aside>
  <main class="main">
    <header class="header">
      <h1 class="page-title" id="pageTitle">Dashboard</h1>
      <button class="btn btn-primary btn-add" onclick="openModal()">+ Start Research</button>
    </header>
    <div class="content">
      <section id="tab-dashboard" class="tab-content active"><div id="dashboardHome"></div></section>
      <section id="tab-our-apps" class="tab-content"><div id="ourAppsTab"></div></section>
      <section id="tab-competitor-research" class="tab-content"><div id="competitorResearchTab"></div></section>
      <section id="tab-competitors" class="tab-content"><div id="competitorsTab"><div class="empty-state"><div class="ico">&#9673;</div><h3>No Research Selected</h3><p>Run a research or select one from Competitor Research to see competitors.</p></div></div></section>
      <section id="tab-revenue" class="tab-content"><div id="revenueTab"><div class="empty-state"><div class="ico">&#9670;</div><h3>No Research Selected</h3><p>Revenue insights will appear here after running a research.</p></div></div></section>
      <section id="tab-store-assets" class="tab-content"><div id="storeAssetsTab"><div class="empty-state"><div class="ico">&#8898;</div><h3>No Research Selected</h3><p>Store assets will appear here after running a research.</p></div></div></section>
      <section id="tab-settings" class="tab-content"><div id="settingsTab"></div></section>
    </div>
  </main>
</div>
<div class="modal-overlay" id="researchModal">
  <div class="modal">
    <div class="modal-header">
      <h2>Start New Research</h2>
      <button class="modal-close" onclick="closeModal()">&#10005;</button>
    </div>
    <form action="/research" method="post" id="researchForm">
      <div class="form-group" id="linkGroup">
        <label for="link">App Store Link</label>
        <input id="link" name="link" type="text" placeholder="https://play.google.com/store/apps/details?id=..." required>
        <div class="form-error">Please enter a valid Play Store or App Store URL.</div>
      </div>
      <div style="display:flex;align-items:flex-end;gap:.5rem;justify-content:flex-end;margin-top:.85rem">
        <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Start Research</button>
      </div>
    </form>
  </div>
</div>
<div class="modal-overlay" id="appDetailModal" onclick="if(event.target===this)closeAppDetail()"></div>
<div class="modal-overlay" id="researchDetailModal" onclick="if(event.target===this)closeResearchDetail()"></div>
<div class="loading-overlay" id="loadingOverlay">
  <div class="loading-card">
    <div class="spinner"></div>
    <h3>Researching your app&#8230;</h3>
    <p>This typically takes 30&#8211;60 seconds.</p>
    <div id="loadingSteps">
      <div class="loading-step active" data-step="0"><span class="dot"></span> Parsing app link&#8230;</div>
      <div class="loading-step" data-step="1"><span class="dot"></span> Fetching app details&#8230;</div>
      <div class="loading-step" data-step="2"><span class="dot"></span> Searching for competitors&#8230;</div>
      <div class="loading-step" data-step="3"><span class="dot"></span> Scoring &amp; ranking&#8230;</div>
      <div class="loading-step" data-step="4"><span class="dot"></span> Downloading icons &amp; screenshots&#8230;</div>
      <div class="loading-step" data-step="5"><span class="dot"></span> Generating report&#8230;</div>
    </div>
    <div style="margin-top:.75rem">
      <div class="skel-row"><div class="skel-icon skeleton"></div><div class="skel-line skeleton"></div><div class="skel-line-sm skeleton"></div><div class="skel-line-sm skeleton"></div></div>
      <div class="skel-row"><div class="skel-icon skeleton"></div><div class="skel-line skeleton"></div><div class="skel-line-sm skeleton"></div><div class="skel-line-sm skeleton"></div></div>
      <div class="skel-row"><div class="skel-icon skeleton"></div><div class="skel-line skeleton"></div><div class="skel-line-sm skeleton"></div><div class="skel-line-sm skeleton"></div></div>
    </div>
  </div>
</div>
<script>
var KYC={};KYC.storageKey='kyc_research_history';KYC.appsKey='kyc_apps';KYC.currentResearch=null;KYC.currentApp=null;var revenueLookupData=null,revenueResearchData=null,revPeriod='month',storeAssetsData=null;
function toggleTheme(){
var b=document.body;b.classList.toggle('dark-mode');
var isDark=b.classList.contains('dark-mode');
localStorage.setItem('kyc_theme',isDark?'dark':'light');
document.getElementById('themeIcon').innerHTML=isDark?'&#9790;':'&#9788;';
document.getElementById('themeLabel').textContent=isDark?'Dark':'Light'}
(function(){
KYC.history=JSON.parse(localStorage.getItem(KYC.storageKey)||'[]');
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
var savedTheme=localStorage.getItem('kyc_theme');
if(savedTheme==='dark'||(!savedTheme&&window.matchMedia('(prefers-color-scheme:dark)').matches)){document.body.classList.add('dark-mode');document.getElementById('themeIcon').innerHTML='&#9790;';document.getElementById('themeLabel').textContent='Dark'}
__RESEARCH_JS__
if(!KYC.currentResearch&&KYC.history.length>0)selectResearch(KYC.history[0]);
renderDashboard();renderOurApps();renderCompetitorResearch();renderSettings();
document.querySelectorAll('.sidebar-item[data-tab]').forEach(function(el){el.addEventListener('click',function(){
document.querySelectorAll('.sidebar-item').forEach(function(i){i.classList.remove('active')});
el.classList.add('active');var t=el.getAttribute('data-tab');
document.querySelectorAll('.tab-content').forEach(function(c){c.classList.remove('active')});
var g=document.getElementById('tab-'+t);if(g)g.classList.add('active');
document.getElementById('pageTitle').textContent=el.textContent.trim();
document.getElementById('sidebar').classList.remove('open');
try{localStorage.setItem('kyc_tab',t)}catch(e){}})});
var st=localStorage.getItem('kyc_tab');if(st){var se=document.querySelector('.sidebar-item[data-tab="'+st+'"]');if(se)se.click()}
document.getElementById('sidebarToggle').addEventListener('click',function(){
document.getElementById('sidebar').classList.toggle('open')});
document.getElementById('app').addEventListener('click',function(e){
var s=document.getElementById('sidebar');
if(window.innerWidth<=900&&s.classList.contains('open')&&!s.contains(e.target)&&e.target!==document.getElementById('sidebarToggle'))
s.classList.remove('open')})})();

function saveAppFromResearch(d){
var appName=d.appName||'',appIcon=d.appIcon||'',store=d.store||'',cat=d.category||'',dev=d.developer||'';
if(!appName)return;
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
for(var i=0;i<KYC.apps.length;i++){if(KYC.apps[i].url===d.appUrl){KYC.apps[i].lastResearchId=d.researchId;try{localStorage.setItem(KYC.appsKey,JSON.stringify(KYC.apps))}catch(le){};return}}
KYC.apps.unshift({id:'app_'+Date.now(),appName:appName,appIcon:appIcon,store:store,category:cat,developer:dev,url:d.appUrl||'',rating:d.rating,description:d.description||'',installsText:'',installsMin:0,offersIap:false,price:null,recentReviews30d:0,estimatedRevenue:d.topRevenue||0,estimatedRevenueFormatted:d.topRevenueFormatted||'N/A',revenueConfidence:'Medium',lastResearchId:d.researchId,dateAdded:d.date||new Date().toISOString().slice(0,10)});
try{localStorage.setItem(KYC.appsKey,JSON.stringify(KYC.apps))}catch(le){}}

function saveResearch(d){
KYC.history=JSON.parse(localStorage.getItem(KYC.storageKey)||'[]');
KYC.history=KYC.history.filter(function(r){return r.researchId!==d.researchId});
var ld={};for(var k in d){if(k!=='zipBase64'&&k!=='reportJson'&&k!=='reportMd'&&k!=='screenshots')ld[k]=d[k]}
KYC.history.unshift(ld);
try{localStorage.setItem(KYC.storageKey,JSON.stringify(KYC.history))}catch(lsErr){}
KYC.currentResearch=d;try{saveAppFromResearch(d)}catch(ae){}
renderDashboard();renderOurApps();renderCompetitorResearch();
document.querySelector('.sidebar-item[data-tab="dashboard"]').click()}

function selectResearch(d){
KYC.currentResearch=d;
renderCompetitors(d);renderRevenue(d);renderStoreAssets(d)}

function deleteResearch(id){
if(!confirm('Delete this research?'))return;
KYC.history=JSON.parse(localStorage.getItem(KYC.storageKey)||'[]');
KYC.history=KYC.history.filter(function(r){return r.researchId!==id});
localStorage.setItem(KYC.storageKey,JSON.stringify(KYC.history));
if(KYC.currentResearch&&KYC.currentResearch.researchId===id)
KYC.currentResearch=KYC.history.length>0?KYC.history[0]:null;
renderDashboard();renderCompetitorResearch();
if(KYC.currentResearch)selectResearch(KYC.currentResearch);
else{renderCompetitors(null);['revenueTab','storeAssetsTab'].forEach(function(i){
document.getElementById(i).innerHTML='<div class="empty-state"><div class="ico">&#9673;</div><h3>No Research Selected</h3><p>Select a research to see data.</p></div>'})}}

function selectByKey(k){if(!k||!k.length)return;for(var i=0;i<KYC.history.length;i++){if(KYC.history[i].researchId===k){selectResearch(KYC.history[i]);break}}}
function viewResearch(k){selectByKey(k);var t=document.querySelector('.sidebar-item[data-tab=competitors]');if(t)t.click()}
function showResearchDetail(k){
var d=null;for(var i=0;i<KYC.history.length;i++){if(KYC.history[i].researchId===k){d=KYC.history[i];break}}
if(!d)return;
var html='<div class="modal" style="max-width:900px;max-height:90vh;overflow-y:auto">';
html+='<div class="modal-header"><h2>Research: '+(d.appName||'App')+'</h2><button class="modal-close" onclick="closeResearchDetail()">&#10005;</button></div>';
var ai=d.appIcon||'',fu='<img src="'+ai+'" alt="" style="width:48px;height:48px;border-radius:10px;object-fit:cover">',f2='<div style="width:48px;height:48px;border-radius:10px;background:var(--border-light)"></div>';
html+='<div style="display:flex;align-items:center;gap:.75rem;padding:.7rem 0;border-bottom:1px solid var(--border-light);margin-bottom:.75rem">'+(ai?fu:f2)+'<div><div style="font-weight:700">'+d.appName+'</div><div style="font-size:.78rem;color:var(--text-muted)">'+(d.store||'')+' &middot; '+(d.category||'')+' &middot; '+(d.date||'')+'</div></div></div>';
html+='<h3 style="font-size:.9rem;font-weight:700;margin-bottom:.5rem">Top 10 Competitors</h3>';
html+='<div class="table-wrap" style="margin-bottom:.75rem"><table><thead><tr><th>#</th><th>App</th><th>Category</th><th>Rating</th><th>Installs</th><th>30d Reviews</th><th>Relevancy</th><th>Momentum</th></tr></thead><tbody>';
var comps=d.competitors||[];
comps.forEach(function(c){
var rk=c.rank||0,bc=rk<=3?'rank-badge rank-'+rk:'',rh=bc?'<span class="'+bc+'">'+rk+'</span>':rk;
var rat=c.rating,rh2=rat!=null?'&#9733; '+rat.toFixed(1):'—';
var ic=c.icon||'',fi='<img src="'+ic+'" alt="" class="app-icon">',f2i='<div class="app-icon" style="background:var(--border-light)"></div>';
html+='<tr><td>'+rh+'</td><td><div class="cell-flex">'+(ic?fi:f2i)+'<div><div class="name"><a href="'+(c.url||'')+'" target="_blank">'+c.title+'</a></div><div class="dev">'+(c.developer||'')+'</div></div></div></td>';
html+='<td><span class="tag">'+(c.category||'—')+'</span></td><td>'+rh2+'</td><td>'+(c.installs_text||'—')+'</td><td>'+(c.recent_reviews_30d||0)+'</td>';
html+='<td>'+(c.relevancy_score!=null?(c.relevancy_score*100).toFixed(0)+'%':'—')+'</td>';
var mm=d.maxMomentum||1,mp=mm?Math.min((c.momentum_score||0)/mm*100,100):0;
html+='<td><div class="bar-wrap" style="width:60px;display:inline-block;vertical-align:middle;margin-right:.25rem"><div class="bar-fill" style="width:'+mp+'%;background:var(--primary)"></div></div>'+(c.momentum_score||0).toLocaleString()+'</td></tr>'});
html+='</tbody></table></div>';
html+='<h3 style="font-size:.9rem;font-weight:700;margin-bottom:.5rem">Top 10 by Revenue</h3>';
var revs=d.revenueEstimates||[];
var pairs=[];for(var ri=0;ri<Math.min(comps.length,revs.length);ri++)pairs.push({comp:comps[ri],rev:revs[ri]});
pairs.sort(function(a,b){return(b.rev.estimatedRevenue||0)-(a.rev.estimatedRevenue||0)});
pairs.slice(0,10).forEach(function(p,idx){
var r=p.rev,c=p.comp,rank=idx+1;
var pct=Math.min(r.revenueScore||0,100);
var bc=pct>=70?'var(--success)':(pct>=40?'var(--warning)':'var(--text-muted)');
var conf=r.confidence||'Low',cc=conf==='High'?'conf-high':(conf==='Medium'?'conf-medium':'conf-low');
var ic=c.icon||'',fi='<img src="'+ic+'" alt="" class="app-icon">',f2i='<div class="app-icon" style="background:var(--border-light)"></div>';
var rk=rank<=3?'<span class="rank-badge rank-'+rank+'" style="width:20px;height:20px;font-size:.65rem;display:inline-flex;margin-right:.3rem">'+rank+'</span>':'<span style="color:var(--text-muted);font-weight:600;font-size:.78rem;margin-right:.3rem">'+rank+'</span>';
html+='<div class="revenue-card card" style="padding:.7rem .85rem;margin-bottom:.5rem"><div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.4rem"><div class="cell-flex">'+(ic?fi:f2i)+'<div><div style="font-weight:600;font-size:.82rem">'+rk+'<a href="'+(c.url||'')+'" target="_blank">'+c.title+'</a></div><div class="dev">'+(c.developer||'')+'</div></div></div>';
html+='<div style="display:flex;align-items:center;gap:.4rem"><span class="monetization-badge">'+(r.monetizationType||'Unknown')+'</span><span class="revenue-confidence '+cc+'">'+conf+'</span><span class="revenue-value">'+(r.estimatedRevenueFormatted||'N/A')+'</span></div></div>';
html+='<div style="margin-top:.35rem;display:flex;align-items:center;gap:.5rem"><div style="flex:1;min-width:80px"><div class="bar-wrap"><div class="bar-fill" style="width:'+pct+'%;background:'+bc+'"></div></div></div><span style="font-size:.72rem;color:var(--text-muted)">Score: '+pct+'/100</span></div></div>'});
html+='<div style="display:grid;grid-template-columns:1fr 1fr;gap:.75rem;margin-top:.75rem">';
html+='<div><h3 style="font-size:.9rem;font-weight:700;margin-bottom:.5rem">Icons</h3><div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(56px,1fr));gap:.5rem">';
comps.forEach(function(c){if(c.icon)html+='<a href="'+c.icon+'" download><img src="'+c.icon+'" alt="'+c.title+'" style="width:44px;height:44px;border-radius:8px;object-fit:cover" loading="lazy"></a>'});
html+='</div></div>';
html+='<div><h3 style="font-size:.9rem;font-weight:700;margin-bottom:.5rem">Screenshots</h3><div style="max-height:300px;overflow-y:auto">';
var sss=d.screenshots||{};
var hasSs=false;Object.keys(sss).forEach(function(n){var sl=sss[n];if(sl.length){hasSs=true;html+='<details style="margin-bottom:.25rem"><summary style="font-size:.78rem;cursor:pointer;font-weight:600">'+n+' ('+sl.length+')</summary><div class="ss-grid" style="margin-top:.25rem">';sl.forEach(function(s){html+='<a href="'+s+'" download><img src="'+s+'" alt="" style="width:60px;border-radius:4px" loading="lazy"></a>'});html+='</div></details>'}});
if(!hasSs)html+='<div style="font-size:.78rem;color:var(--text-muted)">No screenshots available.</div>';
html+='</div></div></div>';
html+='<div style="margin-top:.75rem;display:flex;gap:.5rem;justify-content:flex-end;border-top:1px solid var(--border-light);padding-top:.75rem">';
if(d.zipBase64)html+='<button class="btn btn-primary" onclick="downloadReportZip(this)" data-zip="'+d.zipBase64+'" data-name="'+(d.appName||'research')+'">Download Report (ZIP)</button>';
if(d.reportMd)html+='<button class="btn btn-secondary" onclick="downloadReportMd(this)" data-md="'+d.reportMd.replace(/"/g,'&quot;')+'" data-name="'+(d.appName||'research')+'">Download Report (MD)</button>';
html+='</div></div>';
document.getElementById('researchDetailModal').innerHTML=html;document.getElementById('researchDetailModal').classList.add('active')}
function closeResearchDetail(){document.getElementById('researchDetailModal').classList.remove('active')}
function downloadReportZip(el){var z=el.getAttribute('data-zip');if(!z)return;var a=document.createElement('a');a.href='data:application/zip;base64,'+z;a.download=el.getAttribute('data-name').replace(/[^a-z0-9]/gi,'_')+'_assets.zip';document.body.appendChild(a);a.click();document.body.removeChild(a)}
function downloadReportMd(el){var md=el.getAttribute('data-md');if(!md)return;var blob=new Blob([md],{type:'text/markdown'});var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=el.getAttribute('data-name').replace(/[^a-z0-9]/gi,'_')+'_report.md';document.body.appendChild(a);a.click();document.body.removeChild(a);URL.revokeObjectURL(a.href)}
function gotoTab(t){var el=document.querySelector('.sidebar-item[data-tab="'+t+'"]');if(el)el.click()}
function gotoTabFromLink(el){var t=el.getAttribute('data-tab');if(t)gotoTab(t)}
function gotoApp(el){var id=el.getAttribute('data-aid');if(!id)return;document.querySelector('.sidebar-item[data-tab="our-apps"]').click();setTimeout(function(){selectApp(id)},100)}
function showAppDetail(el){
var id=el.getAttribute('data-aid');if(!id)return;
var a=KYC.apps||[];var app=null;for(var i=0;i<a.length;i++){if(a[i].id===id){app=a[i];break}}
if(!app)return;
var ic=app.appIcon?'<img src="'+app.appIcon+'" alt="" style="width:64px;height:64px;border-radius:14px;object-fit:cover">':'<div style="width:64px;height:64px;border-radius:14px;background:var(--border-light)"></div>';
var rev=app.estimatedRevenueFormatted||'N/A',conf=app.revenueConfidence||'Low',cc=conf==='High'?'conf-high':(conf==='Medium'?'conf-medium':'conf-low');
var rat=app.rating!=null?'&#9733; '+app.rating.toFixed(1):'Rating: N/A';
var html='<div class="modal" style="max-width:560px">';
html+='<div class="modal-header"><h2>App Details</h2><button class="modal-close" onclick="closeAppDetail()">&#10005;</button></div>';
html+='<div style="display:flex;align-items:center;gap:1rem;margin-bottom:1rem">'+ic+'<div><div style="font-size:1.05rem;font-weight:700">'+app.appName+'</div><div style="font-size:.8rem;color:var(--text-muted)">'+(app.developer||'')+'</div></div></div>';
html+='<div style="display:grid;grid-template-columns:1fr 1fr;gap:.5rem;margin-bottom:1rem">';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Store</div><div style="font-size:.85rem;font-weight:600">'+(app.store||'—')+'</div></div>';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Category</div><div style="font-size:.85rem;font-weight:600">'+(app.category||'—')+'</div></div>';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Rating</div><div style="font-size:.85rem;font-weight:600">'+rat+'</div></div>';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Installs</div><div style="font-size:.85rem;font-weight:600">'+(app.installsText||'—')+'</div></div>';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Est. Revenue</div><div style="font-size:.85rem;font-weight:600">'+rev+' <span class="revenue-confidence '+cc+'" style="font-size:.65rem">'+conf+'</span></div></div>';
html+='<div style="padding:.5rem;background:var(--border-light);border-radius:var(--radius-sm)"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase">Developer</div><div style="font-size:.8rem;font-weight:600">'+(app.developer||'—')+'</div></div></div>';
if(app.description)html+='<div style="margin-bottom:.85rem;font-size:.82rem;color:var(--text-secondary);line-height:1.5">'+(app.description.slice(0,300))+'</div>';
html+='<div style="display:flex;gap:.5rem"><button class="btn btn-primary" onclick="closeAppDetail();openResearchForApp(this)" data-aid="'+(app.id||'')+'">&#9654; Start Competitor Research</button>';
html+='<button class="btn btn-secondary" onclick="copyAppLink(this)" data-url="'+(app.url||'')+'">Copy Link</button>';
html+='<button class="btn btn-danger" onclick="deleteApp(this)" data-aid="'+(app.id||'')+'" style="margin-left:auto">Delete</button></div></div>';
document.getElementById('appDetailModal').innerHTML=html;document.getElementById('appDetailModal').classList.add('active')}
function closeAppDetail(){document.getElementById('appDetailModal').classList.remove('active')}
function deleteApp(el){
var id=el.getAttribute('data-aid');if(!id||!confirm('Remove this app from your list?'))return;
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
KYC.apps=KYC.apps.filter(function(a){return a.id!==id});
localStorage.setItem(KYC.appsKey,JSON.stringify(KYC.apps));
if(KYC.currentApp&&KYC.currentApp.id===id)KYC.currentApp=null;
closeAppDetail();renderDashboard();renderOurApps()}
function copyAppLink(el){var u=el.getAttribute('data-url');if(!u)u='';var inp=document.getElementById('addAppLink');if(inp){inp.value=u;inp.focus();inp.select()}}

function renderDashboard(){
var h=KYC.history||[],a=KYC.apps||[],el=document.getElementById('dashboardHome');
var tc=h.reduce(function(s,r){return s+(r.competitorsCount||0)},0);
var lr=h.length>0?h[0].appName||'N/A':'N/A';
var trn='N/A',trv='N/A',tr=0;
a.forEach(function(aa){var r=aa.estimatedRevenue||0;if(r>tr){tr=r;trn=aa.appName||'N/A';trv=aa.estimatedRevenueFormatted||'N/A'}});
var html='';
html+='<div class="hero-banner"><h2>Competitor Research Dashboard</h2><p>Add your apps and get competitor rankings, revenue estimates, store asset analysis, and market insights in minutes.</p><button class="btn btn-lg" onclick="openModal()">Start Research</button></div>';
html+='<div class="kpi-grid"><div class="kpi-card"><div class="kpi-label">Total Apps</div><div class="kpi-value">'+a.length+'</div><div class="kpi-sub">Added apps</div></div>';
html+='<div class="kpi-card"><div class="kpi-label">Research Completed</div><div class="kpi-value">'+h.length+'</div><div class="kpi-sub">Competitor analyses</div></div>';
html+='<div class="kpi-card"><div class="kpi-label">Total Competitors</div><div class="kpi-value">'+tc+'</div><div class="kpi-sub">Across all researches</div></div>';
html+='<div class="kpi-card"><div class="kpi-label">Latest Research</div><div class="kpi-value" style="font-size:.95rem">'+lr+'</div><div class="kpi-sub">Most recent analysis</div></div>';
html+='<div class="kpi-card"><div class="kpi-label">Top Revenue App</div><div class="kpi-value" style="font-size:.95rem">'+trn+'</div><div class="kpi-sub">'+trv+'</div></div></div>';
if(a.length>0){
html+='<div class="card"><div class="card-header"><span class="card-title">Your Apps</span><span style="font-size:.78rem;color:var(--primary);cursor:pointer" onclick="gotoTabFromLink(this)" data-tab="our-apps">View all</span></div><div style="display:grid;grid-template-columns:repeat(5,1fr);gap:.5rem">';
a.slice(0,5).forEach(function(aa){
var ic=aa.appIcon?'<img src="'+aa.appIcon+'" alt="" style="width:40px;height:40px;border-radius:10px;object-fit:cover;margin-bottom:.4rem">':'<div style="width:40px;height:40px;border-radius:10px;background:var(--border-light);margin:0 auto .4rem"></div>';
html+='<div class="dash-app-card" onclick="showAppDetail(this)" data-aid="'+aa.id+'">'+ic+'<div style="font-weight:600;font-size:.78rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+aa.appName+'</div><div style="font-size:.68rem;color:var(--text-muted)">'+(aa.store||'App')+'</div></div>'});
html+='</div></div>'}
if(h.length>0){
html+='<div class="card"><div class="card-header"><span class="card-title">Recent Research</span><span class="card-subtitle">Last 5 researches</span></div><div class="table-wrap"><table><thead><tr><th>App</th><th>Store</th><th>Category</th><th>Competitors</th><th>Date</th><th></th></tr></thead><tbody>';
h.slice(0,5).forEach(function(r){
var f1='<img src="'+r.appIcon+'" alt="" class="app-icon">',f2='<div class="app-icon" style="background:var(--border-light)"></div>';
html+='<tr><td><div class="cell-flex">'+(r.appIcon?f1:f2)+'<div><div class="name">'+(r.appName||'Research')+'</div></div></div></td>';
html+='<td><span class="badge badge-store">'+(r.store||'—')+'</span></td>';
html+='<td><span class="tag">'+(r.category||'—')+'</span></td>';
html+='<td>'+(r.competitorsCount||0)+'</td>';
html+='<td style="font-size:.78rem">'+(r.date||'—')+'</td>';
html+='<td><button class="btn btn-sm btn-secondary" onclick="showResearchDetail('+r.researchId+')">View</button></td></tr>'});
html+='</tbody></table></div></div>'}
el.innerHTML=html}

function selectApp(id){
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
for(var i=0;i<KYC.apps.length;i++){if(KYC.apps[i].id===id){KYC.currentApp=KYC.apps[i];renderOurApps();break}}}

function renderOurApps(){
var a=KYC.apps||[],el=document.getElementById('ourAppsTab');
var html='<div class="card"><div class="card-header"><span class="card-title">Our Apps</span><span class="card-subtitle">'+a.length+' apps</span></div><div style="display:flex;gap:.4rem;margin-bottom:.85rem"><input id="addAppLink" type="text" placeholder="Paste App Store or Play Store link..." style="flex:1;padding:.55rem .75rem;border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.85rem;outline:none;font-family:inherit"><button class="btn btn-primary" onclick="addAppFromLink()">+ Add App</button></div></div>';
if(a.length===0){
html+='<div class="history-empty"><div class="ico">&#9733;</div><h3>No apps added yet</h3><p>Add your first app by pasting an App Store or Play Store link above.</p></div>'}
else{
html+='<div class="app-grid">';
a.forEach(function(aa){
var ic=aa.appIcon?'<img src="'+aa.appIcon+'" alt="" class="ac-icon">':'<div class="ac-icon" style="background:var(--border-light);border-radius:12px;width:48px;height:48px;margin-bottom:.6rem"></div>';
html+='<div class="app-card" onclick="showAppDetail(this)" data-aid="'+aa.id+'">'+ic+'<div class="ac-name">'+aa.appName+'</div><div class="ac-meta"><span class="ac-badge">'+(aa.store||'App')+'</span><span>'+(aa.category||'')+'</span></div><div style="display:flex;gap:.3rem;margin-top:.5rem"><button class="btn btn-sm btn-primary" onclick="event.stopPropagation();openResearchForApp(this)" data-aid="'+aa.id+'" style="flex:1;font-size:.68rem;padding:.3rem 0">Research</button><button class="btn btn-sm btn-secondary" onclick="event.stopPropagation();showAppDetail(this)" data-aid="'+aa.id+'" style="flex:1;font-size:.68rem;padding:.3rem 0">View</button></div></div>\'});\nel.innerHTML=html}}\n\nfunction addAppFromLink(){
var link=document.getElementById('addAppLink').value.trim();
if(!link){alert('Please paste an app store link.');return}
var btn=document.querySelector('#ourAppsTab .btn-primary');if(btn){btn.disabled=true;btn.textContent='Fetching...'}
var fd=new FormData();fd.append('link',link);
fetch('/lookup-app',{method:'POST',body:fd})
.then(function(r){if(!r.ok)return r.json().then(function(e){throw new Error(e.error||'Lookup failed')});return r.json()})
.then(function(d){
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
for(var di=0;di<KYC.apps.length;di++){if(KYC.apps[di].url===d.url){alert('This app is already in your list: '+d.appName);if(btn){btn.disabled=false;btn.textContent='+ Add App'}return}}
var id='app_'+Date.now();
KYC.apps.unshift({id:id,appName:d.appName,appIcon:d.icon,store:d.store,category:d.category,developer:d.developer,url:d.url,rating:d.rating,description:d.description,installsText:d.installsText,installsMin:d.installsMin,offersIap:d.offersIap,price:d.price,recentReviews30d:d.recentReviews30d,estimatedRevenue:d.estimatedRevenue,estimatedRevenueFormatted:d.estimatedRevenueFormatted,revenueConfidence:d.revenueConfidence,lastResearchId:null,dateAdded:new Date().toISOString().slice(0,10)});
localStorage.setItem(KYC.appsKey,JSON.stringify(KYC.apps));
KYC.currentApp=KYC.apps[0];renderDashboard();renderOurApps();
document.getElementById('addAppLink').value='';
if(btn){btn.disabled=false;btn.textContent='+ Add App'}})
.catch(function(err){alert('Failed to fetch app: '+err.message);if(btn){btn.disabled=false;btn.textContent='+ Add App'}})}

function openResearchForApp(id){
if(id&&id.getAttribute){id=id.getAttribute('data-aid')}
KYC.apps=JSON.parse(localStorage.getItem(KYC.appsKey)||'[]');
for(var i=0;i<KYC.apps.length;i++){if(KYC.apps[i].id===id){var a=KYC.apps[i];document.getElementById('link').value=a.url||'';openModal();break}}}

function crSelectApp(el){var inp=document.getElementById('crLink');if(inp)inp.value=el.value}
function crStartResearch(){
var inp=document.getElementById('crLink');if(!inp)return;
var url=inp.value.trim();if(!url){alert('Please enter an app store URL or select an app.');return}
document.getElementById('link').value=url;openModal()}
function renderCompetitorResearch(){
var h=KYC.history||[],a=KYC.apps||[],el=document.getElementById('competitorResearchTab');
var html='';
html+='<div class="card"><div class="card-header"><span class="card-title">New Research</span><span class="card-subtitle">Enter a URL or select an app from your portfolio</span></div>';
html+='<div style="display:flex;gap:.5rem;align-items:center;flex-wrap:wrap">';
html+='<input id="crLink" type="text" placeholder="Paste App Store or Play Store link\u2026" style="flex:1;min-width:200px;padding:.55rem .75rem;border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.85rem;outline:none;font-family:inherit">';
if(a.length>0){
html+='<span style="color:var(--text-muted);font-size:.78rem">or</span>';
html+='<select id="crAppSelect" style="padding:.55rem .75rem;border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.85rem;outline:none;font-family:inherit;background:var(--surface);color:var(--text);min-width:180px" onchange="crSelectApp(this)">';
html+='<option value="">Select from Our Apps\u2026</option>';
a.forEach(function(aa){html+='<option value="'+aa.url+'">'+aa.appName+' ('+(aa.store||'App')+')</option>'});
html+='</select>'}
html+='<button class="btn btn-primary" onclick="crStartResearch()">\u25B6 Start Research</button>';
html+='</div></div>';
var completed=h.filter(function(r){return r.status==='Completed'||!r.status});
if(completed.length>0){
var recent=completed.slice(0,3);
html+='<div class="card"><div class="card-header"><span class="card-title">Recent Reports</span><span class="card-subtitle">'+completed.length+' total reports</span></div>';
html+='<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:.65rem">';
recent.forEach(function(r){
var f1='<img src="'+r.appIcon+'" alt="" class="app-icon" style="width:44px;height:44px;border-radius:10px">',f2='<div class="app-icon" style="background:var(--border-light);width:44px;height:44px;border-radius:10px"></div>';
html+='<div style="border:1px solid var(--border-light);border-radius:var(--radius);padding:.85rem;cursor:pointer;transition:var(--transition)" onclick="showResearchDetail('+r.researchId+')">';
html+='<div style="display:flex;align-items:center;gap:.65rem;margin-bottom:.5rem">'+(r.appIcon?f1:f2)+'<div><div style="font-weight:700;font-size:.85rem">'+(r.appName||'Research')+'</div><div style="font-size:.72rem;color:var(--text-muted)">'+(r.store||'')+'</div></div></div>';
html+='<div style="display:flex;gap:.75rem;font-size:.75rem;color:var(--text-secondary)"><span>'+(r.competitorsCount||0)+' competitors</span><span>'+(r.date||'')+'</span></div>';
html+='</div>'});
html+='</div></div>'}
if(h.length>0){
html+='<div class="card"><div class="card-header"><span class="card-title">Research History</span><span class="card-subtitle">'+h.length+' total</span></div><div class="table-wrap"><table><thead><tr><th>App</th><th>Store</th><th>Category</th><th>Date</th><th>Competitors</th><th>Top Competitor</th><th>Revenue Leader</th><th>Status</th><th></th><th></th></tr></thead><tbody>';
h.forEach(function(r){
var tc=r.competitors&&r.competitors.length?r.competitors[0].title||'—':'—';
var f1='<img src="'+r.appIcon+'" alt="" class="app-icon">',f2='<div class="app-icon" style="background:var(--border-light)"></div>';
html+='<tr><td><div class="cell-flex">'+(r.appIcon?f1:f2)+'<div><div class="name">'+(r.appName||'Research')+'</div></div></div></td>';
html+='<td><span class="badge badge-store">'+(r.store||'—')+'</span></td>';
html+='<td><span class="tag">'+(r.category||'—')+'</span></td>';
html+='<td style="font-size:.78rem;white-space:nowrap">'+(r.date||'—')+'</td>';
html+='<td>'+(r.competitorsCount||0)+'</td><td style="font-size:.8rem">'+tc+'</td>';
html+='<td style="font-size:.8rem">'+(r.topRevenueName||'—')+'</td>';
html+='<td><span class="badge badge-success">'+(r.status||'Completed')+'</span></td>';
html+='<td><button class="btn btn-sm btn-secondary" onclick="showResearchDetail('+r.researchId+')">View</button></td>';
html+='<td><button class="btn-icon" onclick="deleteResearch('+r.researchId+')">&#10005;</button></td></tr>'});
html+='</tbody></table></div></div>'}
else{
html+='<div class="history-empty"><div class="ico">&#9672;</div><h3>No research completed yet</h3><p>Start your first competitor research to see results here.</p><button class="btn btn-primary" onclick="openModal()">Start Research</button></div>'}
el.innerHTML=html}

function renderCompetitors(d){
var apps=KYC.apps||[],el=document.getElementById('competitorsTab'),html='';
html+='<div class="card" style="padding:.85rem 1rem;margin-bottom:1rem">';
html+='<div style="display:flex;gap:.75rem;flex-wrap:wrap;align-items:end">';
html+='<div style="flex:2;min-width:200px">';
html+='<label style="display:block;font-size:.78rem;font-weight:600;margin-bottom:.35rem;color:var(--text-secondary)">App Store URL</label>';
html+='<div style="display:flex;gap:.5rem">';
html+='<input type="text" id="compUrl" placeholder="https://apps.apple.com/... or https://play.google.com/..." style="flex:1;padding:.45rem .75rem;border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.82rem;background:var(--surface);color:var(--text);outline:none">';
html+='<button class="btn btn-primary" onclick="lookupAppFromComp()">Lookup</button></div></div>';
html+='<div style="flex:1;min-width:160px">';
html+='<label style="display:block;font-size:.78rem;font-weight:600;margin-bottom:.35rem;color:var(--text-secondary)">Added Apps</label>';
html+='<select id="compAppSelect" onchange="selectCompApp(this.value)" style="width:100%;padding:.45rem .75rem;border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.82rem;background:var(--surface);color:var(--text);outline:none">';
html+='<option value="">— Select —</option>';
if(apps.length)apps.forEach(function(a){
html+='<option value="'+a.id+'">'+a.appName+' ('+(a.store||'')+')</option>'});
html+='</select></div></div></div>';
if(!d||!d.competitors||!d.competitors.length&&(!d.appName)){
html+='<div class="empty-state"><div class="ico">&#9672;</div><h3>No Competitor Data</h3><p>Paste an app store URL above or select a previously researched app to view its competitive landscape.</p></div>';el.innerHTML=html;return}
var mm=d.maxMomentum||1,top10=d.competitors.slice(0,10);
var chtml='';
if(d.appName){
var ai=d.appIcon||'',fu='<img src="'+ai+'" alt="" style="width:36px;height:36px;border-radius:8px;object-fit:cover">',f2='<div style="width:36px;height:36px;border-radius:8px;background:var(--border-light)"></div>';
chtml+='<div style="display:flex;align-items:center;gap:.75rem;padding:.85rem 1rem;border-radius:var(--radius);border:1px solid var(--border-light);margin-bottom:1rem">';
chtml+=(ai?fu:f2)+'<div><div style="font-weight:700;font-size:.9rem">'+d.appName+'</div><div style="font-size:.78rem;color:var(--text-muted)">'+(d.developer||'')+' &middot; '+(d.store||'')+' &middot; '+(d.category||'')+' &middot; Rating: '+(d.rating!=null?d.rating.toFixed(1):'—')+'</div></div></div>'}
chtml+='<div class="card"><div class="card-header"><span class="card-title">Competitor Ranking</span><span class="card-subtitle">Top 10 competitors</span></div>';
chtml+='<div style="display:flex;gap:1rem;flex-wrap:wrap;padding:.5rem 1rem 1rem;border-bottom:1px solid var(--border-light)">';
chtml+='<div style="min-width:130px"><label style="display:block;font-size:.75rem;font-weight:600;margin-bottom:.25rem;color:var(--text-secondary)">Revenue</label>';
chtml+='<select id="fRev" onchange="applyCompFilters()" style="width:100%;padding:.35rem .6rem;border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.78rem;background:var(--surface);color:var(--text);outline:none">';
chtml+='<option value="all">All Time</option><option value="month">Last Month</option><option value="week">Last Week</option></select></div>';
chtml+='<div style="min-width:130px"><label style="display:block;font-size:.75rem;font-weight:600;margin-bottom:.25rem;color:var(--text-secondary)">Reviews</label>';
chtml+='<select id="fRevw" onchange="applyCompFilters()" style="width:100%;padding:.35rem .6rem;border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.78rem;background:var(--surface);color:var(--text);outline:none">';
chtml+='<option value="all">All Time</option><option value="month">Last Month</option><option value="week">Last Week</option></select></div>';
chtml+='<div style="min-width:130px"><label style="display:block;font-size:.75rem;font-weight:600;margin-bottom:.25rem;color:var(--text-secondary)">Ratings</label>';
chtml+='<select id="fRat" onchange="applyCompFilters()" style="width:100%;padding:.35rem .6rem;border:1px solid var(--border);border-radius:var(--radius-sm);font-size:.78rem;background:var(--surface);color:var(--text);outline:none">';
chtml+='<option value="all">All Time</option><option value="month">Last Month</option><option value="week">Last Week</option></select></div></div>';
chtml+='<div class="table-wrap"><table><thead><tr><th>#</th><th>App</th><th>Category</th><th>Rating</th><th>Installs</th><th>Revenue</th><th>30d Reviews</th><th>Relevancy</th><th>Momentum</th><th></th></tr></thead><tbody id="compTBody">';
top10.forEach(function(c,i){
var rk=c.rank||0,bc=rk<=3?'rank-badge rank-'+rk:'',rh=bc?'<span class="'+bc+'">'+rk+'</span>':rk;
var rat=c.rating,rh2=rat!=null?'&#9733; '+rat.toFixed(1):'—';
var ins=c.installs_text||'—',rv=c.recent_reviews_30d||0,m=c.momentum_score||0;
var rev=d.revenueEstimates&&i<d.revenueEstimates.length?d.revenueEstimates[i].estimatedRevenueFormatted||'N/A':'—';
var mp=mm?Math.min(m/mm*100,100):0,mc=mp>=60?'var(--success)':(mp>=30?'var(--warning)':'var(--text-muted)');
var ic=c.icon||'',f1='<img src="'+ic+'" alt="" class="app-icon">',f2='<div class="app-icon" style="background:var(--border-light)"></div>';
chtml+='<tr><td>'+rh+'</td><td><div class="cell-flex">'+(ic?f1:f2)+'<div><div class="name"><a href="'+(c.url||'')+'" target="_blank">'+c.title+'</a></div><div class="dev">'+(c.developer||'')+'</div></div></div></td>';
chtml+='<td><span class="tag">'+(c.category||'—')+'</span></td><td>'+rh2+'</td><td>'+ins+'</td><td>'+rev+'</td><td>'+rv+'</td>';
chtml+='<td>'+(c.relevancy_score!=null?(c.relevancy_score*100).toFixed(0)+'%':'—')+'</td>';
chtml+='<td><div class="bar-wrap" style="width:70px;display:inline-block;vertical-align:middle;margin-right:.35rem"><div class="bar-fill" style="width:'+mp.toFixed(0)+'%;background:'+mc+'"></div></div>'+m.toLocaleString()+'</td>';
chtml+='<td><a href="'+(c.url||'')+'" target="_blank" style="font-size:.75rem">Store &#8599;</a></td></tr>'});
chtml+='</tbody></table></div></div>';
el.innerHTML=html+chtml}

function lookupAppFromComp(){
var url=document.getElementById('compUrl').value.trim();
if(!url){alert('Please enter an app store URL.');return}
var xhr=new XMLHttpRequest();
xhr.open('POST','/lookup-app',true);
xhr.setRequestHeader('Content-Type','application/x-www-form-urlencoded');
xhr.onload=function(){
if(xhr.status===200){try{var data=JSON.parse(xhr.responseText)}catch(e){alert('Invalid response');return}
if(data.error){alert(data.error);return}
var h=KYC.history||[],existing=null;
for(var i=0;i<h.length;i++){if(h[i].appUrl===url||h[i].appName===data.appName){existing=h[i];break}}
if(existing){
if(confirm(`Switch to existing research for "${data.appName}"?`)){
selectResearch(existing);var sel=document.getElementById('compAppSelect');
if(sel)sel.value='';var t=document.querySelector('.sidebar-item[data-tab=competitors]');if(t)t.click()}
return}
if(confirm(`App found: ${data.appName}. Research it now?`)){
closeModal();document.getElementById('loadingOverlay').classList.add('active');
var fd=new FormData();fd.append('link',url);fd.append('max_competitors','20');
fetch('/research',{method:'POST',body:fd})
.then(function(r){if(!r.ok)throw new Error('Server error '+r.status);return r.text()})
.then(function(html){
var sm='KYC.currentResearch={',em=';saveResearch(KYC.currentResearch);';
var s=html.indexOf(sm),e=html.indexOf(em,s);
if(s>=0&&e>=0){try{var d=JSON.parse(html.substring(s+20,e));document.getElementById('loadingOverlay').classList.remove('active');saveResearch(d);return}catch(ex){}}
window.location.reload()})
.catch(function(err){document.getElementById('loadingOverlay').classList.remove('active');alert('Research: '+err.message)})}else{alert('Failed to lookup app. Check the URL and try again.')}}};
xhr.send('link='+encodeURIComponent(url))}

function selectCompApp(id){
if(!id){renderCompetitors(null);return}
var apps=KYC.apps||[],app=null;
for(var i=0;i<apps.length;i++){if(apps[i].id===id){app=apps[i];break}}
if(!app)return;
var h=KYC.history||[],found=null;
for(var i=0;i<h.length;i++){if(h[i].appUrl===app.url||h[i].appName===app.appName){found=h[i];break}}
if(found){selectResearch(found);var t=document.querySelector('.sidebar-item[data-tab=competitors]');if(t)t.click()}
else if(confirm(`"${app.appName}" has not been researched yet. Start research now?`)){
closeModal();document.getElementById('loadingOverlay').classList.add('active');
var fd=new FormData();fd.append('link',app.url);fd.append('max_competitors','20');
fetch('/research',{method:'POST',body:fd})
.then(function(r){if(!r.ok)throw new Error('Server error '+r.status);return r.text()})
.then(function(html){
var sm='KYC.currentResearch={',em=';saveResearch(KYC.currentResearch);';
var s=html.indexOf(sm),e=html.indexOf(em,s);
if(s>=0&&e>=0){try{var d=JSON.parse(html.substring(s+20,e));document.getElementById('loadingOverlay').classList.remove('active');saveResearch(d);return}catch(ex){}}
window.location.reload()})
.catch(function(err){document.getElementById('loadingOverlay').classList.remove('active');alert('Research: '+err.message)})}}

function applyCompFilters(){
var d=KYC.currentResearch;
if(!d||!d.competitors)return;
var rev=document.getElementById('fRev').value;
var rvw=document.getElementById('fRevw').value;
var rat=document.getElementById('fRat').value;
var sorted=d.competitors.slice(0);
if(rev!=='all'){
var revs=d.revenueEstimates||[];
sorted.sort(function(a,b){
var ai=d.competitors.indexOf(a),bi=d.competitors.indexOf(b);
var ra=ai>=0&&ai<revs.length?revs[ai].estimatedRevenue||0:0;
var rb=bi>=0&&bi<revs.length?revs[bi].estimatedRevenue||0:0;
return rb-ra})}
if(rat!=='all'){
sorted.sort(function(a,b){return(b.rating||0)-(a.rating||0)})}
if(rvw!=='all'){
sorted.sort(function(a,b){return(b.recent_reviews_30d||0)-(a.recent_reviews_30d||0)})}
var top10=sorted.slice(0,10),mm=d.maxMomentum||1;
var tbody=document.getElementById('compTBody');
if(!tbody)return;
var html='';
top10.forEach(function(c,i){
var rank=i+1,bc=rank<=3?'rank-badge rank-'+rank:'',rh=bc?'<span class="'+bc+'">'+rank+'</span>':rank;
var ratVal=c.rating,rh2=ratVal!=null?'&#9733; '+ratVal.toFixed(1):'—';
var ins=c.installs_text||'—',rv=c.recent_reviews_30d||0,m=c.momentum_score||0;
var rev=d.revenueEstimates&&i<d.revenueEstimates.length?d.revenueEstimates[i].estimatedRevenueFormatted||'N/A':'—';
var mp=mm?Math.min(m/mm*100,100):0,mc=mp>=60?'var(--success)':(mp>=30?'var(--warning)':'var(--text-muted)');
var ic=c.icon||'',f1='<img src="'+ic+'" alt="" class="app-icon">',f2='<div class="app-icon" style="background:var(--border-light)"></div>';
html+='<tr><td>'+rh+'</td><td><div class="cell-flex">'+(ic?f1:f2)+'<div><div class="name"><a href="'+(c.url||'')+'" target="_blank">'+c.title+'</a></div><div class="dev">'+(c.developer||'')+'</div></div></div></td>';
html+='<td><span class="tag">'+(c.category||'—')+'</span></td><td>'+rh2+'</td><td>'+ins+'</td><td>'+rev+'</td><td>'+rv+'</td>';
html+='<td>'+(c.relevancy_score!=null?(c.relevancy_score*100).toFixed(0)+'%':'—')+'</td>';
html+='<td><div class="bar-wrap" style="width:70px;display:inline-block;vertical-align:middle;margin-right:.35rem"><div class="bar-fill" style="width:'+mp.toFixed(0)+'%;background:'+mc+'"></div></div>'+m.toLocaleString()+'</td>';
html+='<td><a href="'+(c.url||'')+'" target="_blank" style="font-size:.75rem">Store &#8599;</a></td></tr>'});
tbody.innerHTML=html}

function formatRev(v){
if(v>=1000000)return '$'+(v/1000000).toFixed(1)+'M';
if(v>=1000)return '$'+(v/1000).toFixed(v>=100000?0:1)+'K';
return '$'+Math.round(v).toLocaleString()}

function lookupRevenue(){
var url=document.getElementById('revUrl').value.trim();
if(!url){alert('Please enter an app store URL.');return}
var btn=document.querySelector('#revenueTab .btn-primary');if(btn){btn.disabled=true;btn.textContent='Looking up...'}
fetch('/lookup-app',{method:'POST',body:new URLSearchParams({link:url})})
.then(function(r){if(!r.ok)return r.json().then(function(e){throw new Error(e.error||'Lookup failed')});return r.json()})
.then(function(d){
revenueLookupData=d;revPeriod='month';
var fd=new FormData();fd.append('link',url);
return fetch('/research',{method:'POST',body:fd}).then(function(r){if(!r.ok)return null;return r.text()}).then(function(html){
if(html){var s=html.indexOf('KYC.currentResearch={'),e=html.indexOf(';saveResearch(KYC.currentResearch);',s);if(s>=0&&e>s)revenueResearchData=JSON.parse(html.substring(s+20,e))}
if(btn){btn.disabled=false;btn.textContent='Lookup Revenue'}
renderRevenue(revenueResearchData)})})
.catch(function(err){
if(btn){btn.disabled=false;btn.textContent='Lookup Revenue'}
alert('Failed: '+err.message)})}

function setRevPeriod(p){
revPeriod=p;renderRevenue(revenueResearchData||KYC.currentResearch)}

function renderRevenue(d){
var el=document.getElementById('revenueTab');
var html='';
html+='<div class="card"><div class="card-header"><span class="card-title">Revenue Lookup</span><span class="card-subtitle">Enter any app store URL to estimate revenue</span></div>';
html+='<div style="display:flex;gap:.5rem;padding:0 1rem 1rem;flex-wrap:wrap;align-items:end">';
html+='<div style="flex:1;min-width:200px"><label style="display:block;font-size:.75rem;font-weight:600;margin-bottom:.25rem;color:var(--text-secondary)">App Store URL</label>';
html+='<input type="text" id="revUrl" placeholder="https://apps.apple.com/... or https://play.google.com/..." style="width:100%;padding:.45rem .75rem;border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.82rem;background:var(--surface);color:var(--text);outline:none;font-family:inherit"></div>';
html+='<button class="btn btn-primary" onclick="lookupRevenue()" style="white-space:nowrap">&#128269; Lookup Revenue</button></div></div>';
if(revenueLookupData){
var monthly=revenueLookupData.estimatedRevenue||0;
var periodVal=revPeriod==='week'?monthly/4.33:(revPeriod==='year'?monthly*12:monthly);
var periodLabel=revPeriod==='week'?'Weekly':(revPeriod==='year'?'Yearly':'Monthly');
var periodFmt=formatRev(periodVal);
var conf=revenueLookupData.revenueConfidence||'Medium',cc=conf==='High'?'conf-high':(conf==='Medium'?'conf-medium':'conf-low');
var ic=revenueLookupData.icon||'';
html+='<div class="card" style="margin-bottom:1rem">';
html+='<div style="display:flex;align-items:center;gap:.75rem;padding:.85rem 1rem;border-bottom:1px solid var(--border-light)">'+(ic?'<img src="'+ic+'" alt="" style="width:44px;height:44px;border-radius:10px;object-fit:cover">':'<div style="width:44px;height:44px;border-radius:10px;background:var(--border-light)"></div>')+'<div style="flex:1"><div style="font-weight:700;font-size:.95rem">'+(revenueLookupData.appName||'App')+'</div><div style="font-size:.78rem;color:var(--text-muted)">'+(revenueLookupData.developer||'')+' &middot; '+(revenueLookupData.store||'')+' &middot; '+(revenueLookupData.category||'')+'</div></div></div>';
html+='<div style="display:flex;gap:.35rem;padding:.6rem 1rem;border-bottom:1px solid var(--border-light)">';
html+='<button class="btn btn-sm '+(revPeriod==='week'?'btn-primary':'btn-secondary')+'" onclick="setRevPeriod(\\'week\\')">Last Week</button>';
html+='<button class="btn btn-sm '+(revPeriod==='month'?'btn-primary':'btn-secondary')+'" onclick="setRevPeriod(\\'month\\')">Last Month</button>';
html+='<button class="btn btn-sm '+(revPeriod==='year'?'btn-primary':'btn-secondary')+'" onclick="setRevPeriod(\\'year\\')">Last Year</button></div>';
html+='<div style="padding:.85rem 1rem">';
html+='<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:.65rem;margin-bottom:.85rem">';
html+='<div style="padding:.65rem;background:var(--border-light);border-radius:var(--radius-sm);text-align:center"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:.02em">'+periodLabel+' Revenue</div><div style="font-size:1.25rem;font-weight:800;color:var(--primary);margin-top:.15rem">'+periodFmt+'</div></div>';
html+='<div style="padding:.65rem;background:var(--border-light);border-radius:var(--radius-sm);text-align:center"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:.02em">Monthly Revenue</div><div style="font-size:1rem;font-weight:700;margin-top:.15rem">'+formatRev(monthly)+'</div></div>';
html+='<div style="padding:.65rem;background:var(--border-light);border-radius:var(--radius-sm);text-align:center"><div style="font-size:.68rem;color:var(--text-muted);font-weight:600;text-transform:uppercase;letter-spacing:.02em">Confidence</div><div style="font-size:.85rem;font-weight:600;margin-top:.15rem"><span class="revenue-confidence '+cc+'">'+conf+'</span></div></div></div>';
html+='<div style="display:grid;grid-template-columns:1fr 1fr;gap:.4rem .85rem;font-size:.82rem">';
html+='<div><span style="color:var(--text-muted)">Rating:</span> '+(revenueLookupData.rating!=null?'&#9733; '+revenueLookupData.rating.toFixed(1):'—')+'</div>';
html+='<div><span style="color:var(--text-muted)">Installs:</span> '+(revenueLookupData.installsText||'—')+'</div>';
html+='<div style="grid-column:1/3"><span style="color:var(--text-muted)">Description:</span> <span style="font-size:.78rem;color:var(--text-secondary)">'+(revenueLookupData.description?revenueLookupData.description.slice(0,200):'—')+'</span></div></div></div></div>'}
if(d&&d.competitors&&d.revenueEstimates){
var pairs=[];for(var i=0;i<Math.min(d.competitors.length,d.revenueEstimates.length);i++)pairs.push({comp:d.competitors[i],rev:d.revenueEstimates[i]});
pairs.sort(function(a,b){return(b.rev.estimatedRevenue||0)-(a.rev.estimatedRevenue||0)});
html+='<div class="card"><div class="card-header"><span class="card-title">Competitors by Revenue</span><span class="card-subtitle">Estimated revenue, highest to lowest</span></div>';
html+='<div class="alert-banner" style="font-size:.78rem">Revenue is estimated using available public store signals such as installs, pricing, rating volume, in-app purchase indicators, category, and competitor momentum. These numbers are directional estimates, not confirmed earnings.</div>';
pairs.forEach(function(p,idx){
var r=p.rev,c=p.comp,rank=idx+1,pct=Math.min(r.revenueScore||0,100);
var bc=pct>=70?'var(--success)':(pct>=40?'var(--warning)':'var(--text-muted)');
var conf=r.confidence||'Low',cc=conf==='High'?'conf-high':(conf==='Medium'?'conf-medium':'conf-low');
var ic=c.icon||'',f1='<img src="'+ic+'" alt="" class="app-icon">',f2='<div class="app-icon" style="background:var(--border-light)"></div>';
var rk=rank<=3?'<span class="rank-badge rank-'+rank+'" style="width:20px;height:20px;font-size:.65rem;display:inline-flex;margin-right:.3rem">'+rank+'</span>':'<span style="color:var(--text-muted);font-weight:600;font-size:.78rem;margin-right:.3rem">'+rank+'</span>';
html+='<div class="revenue-card card" style="padding:.85rem 1rem"><div class="revenue-header"><div class="cell-flex">'+(ic?f1:f2)+'<div><div style="font-weight:600;font-size:.85rem">'+rk+'<a href="'+(c.url||'')+'" target="_blank">'+c.title+'</a></div><div class="dev">'+(c.developer||'')+'</div></div></div>';
html+='<div class="revenue-info"><span class="monetization-badge">'+(r.monetizationType||'Unknown')+'</span><span class="revenue-confidence '+cc+'">'+conf+'</span><span class="revenue-value">'+(r.estimatedRevenueFormatted||'N/A')+'</span></div></div>';
html+='<div style="margin-top:.5rem;display:flex;align-items:center;gap:.5rem;flex-wrap:wrap"><div style="flex:1;min-width:100px"><div class="bar-wrap"><div class="bar-fill" style="width:'+pct+'%;background:'+bc+'"></div></div></div><span style="font-size:.75rem;color:var(--text-muted)">Score: '+pct+'/100</span><span style="font-size:.75rem;color:var(--text-muted)">'+(c.installs_text?'Installs: '+c.installs_text:'')+'</span></div>';
html+='<div style="margin-top:.3rem;font-size:.75rem;color:var(--text-muted)">'+(r.reason||'')+'</div></div>'});
html+='</div>'}
el.innerHTML=html}

function downloadResearchZip(){
var d=KYC.currentResearch;if(!d||!d.zipBase64)return;
var a=document.createElement('a');a.href='data:application/zip;base64,'+d.zipBase64;
a.download=(d.appName||'research').replace(/[^a-z0-9]/gi,'_')+'_assets.zip';document.body.appendChild(a);a.click();document.body.removeChild(a)}
function downloadStoreZip(){
if(!storeAssetsData||!storeAssetsData.zipBase64)return;
var a=document.createElement('a');a.href='data:application/zip;base64,'+storeAssetsData.zipBase64;
a.download=(storeAssetsData.appName||'assets').replace(/[^a-z0-9]/gi,'_')+'_assets.zip';document.body.appendChild(a);a.click();document.body.removeChild(a)}
function fetchStoreAssets(){
var url=document.getElementById('saUrl').value.trim();
if(!url){alert('Please enter an app store URL.');return}
var btn=document.querySelector('#storeAssetsTab .btn-primary');if(btn){btn.disabled=true;btn.textContent='Fetching...'}
var fd=new FormData();fd.append('link',url);
fetch('/fetch-assets',{method:'POST',body:fd})
.then(function(r){if(!r.ok)throw new Error('Server error');return r.json()})
.then(function(d){
if(btn){btn.disabled=false;btn.textContent='Fetch Assets'}
if(d.error){alert(d.error);return}
storeAssetsData=d;renderStoreAssets(KYC.currentResearch)})
.catch(function(err){if(btn){btn.disabled=false;btn.textContent='Fetch Assets'};alert('Failed: '+err.message)})}
function renderStoreAssets(d){
var el=document.getElementById('storeAssetsTab'),html='';
html+='<div class="card"><div class="card-header"><span class="card-title">Store Assets</span><span class="card-subtitle">Fetch icons and screenshots from any app store URL</span></div>';
html+='<div style="display:flex;gap:.5rem;padding:0 1rem 1rem;flex-wrap:wrap;align-items:end">';
html+='<div style="flex:1;min-width:200px"><label style="display:block;font-size:.75rem;font-weight:600;margin-bottom:.25rem;color:var(--text-secondary)">App Store URL</label>';
html+='<input type="text" id="saUrl" placeholder="https://apps.apple.com/... or https://play.google.com/..." style="width:100%;padding:.45rem .75rem;border:1.5px solid var(--border);border-radius:var(--radius-sm);font-size:.82rem;background:var(--surface);color:var(--text);outline:none;font-family:inherit"></div>';
html+='<button class="btn btn-primary" onclick="fetchStoreAssets()" style="white-space:nowrap">&#128269; Fetch Assets</button></div></div>';
if(storeAssetsData){
var sa=storeAssetsData;
html+='<div class="card" style="margin-bottom:1rem">';
html+='<div style="display:flex;align-items:center;justify-content:space-between;gap:.75rem;flex-wrap:wrap;padding:.85rem 1rem;border-bottom:1px solid var(--border-light)">';
html+='<div style="display:flex;align-items:center;gap:.65rem">'+(sa.icon?'<img src="'+sa.icon+'" alt="" style="width:40px;height:40px;border-radius:10px;object-fit:cover">':'<div style="width:40px;height:40px;border-radius:10px;background:var(--border-light)"></div>')+'<div><div style="font-weight:700;font-size:.9rem">'+(sa.appName||'App')+'</div><div style="font-size:.75rem;color:var(--text-muted)">'+(sa.store||'')+' &middot; '+((sa.screenshots||[]).length)+' screenshots</div></div></div>';
html+='<button class="btn btn-primary" onclick="downloadStoreZip()" '+(sa.zipBase64?'':'disabled')+'>Download ZIP</button></div>';
if(sa.icon){
html+='<div style="padding:.85rem 1rem;border-bottom:1px solid var(--border-light)"><div style="font-size:.82rem;font-weight:600;margin-bottom:.5rem">App Icon</div><img src="'+sa.icon+'" alt="" style="width:64px;height:64px;border-radius:12px;object-fit:cover;border:1px solid var(--border-light)"></div>'}
if(sa.screenshots&&sa.screenshots.length){
html+='<div style="padding:.85rem 1rem"><div style="font-size:.82rem;font-weight:600;margin-bottom:.5rem">Screenshots ('+sa.screenshots.length+')</div>';
html+='<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:.65rem">';
sa.screenshots.forEach(function(s){html+='<a href="'+s+'" download><img src="'+s+'" alt="" style="width:100%;border-radius:6px;border:1px solid var(--border-light);object-fit:cover" loading="lazy"></a>'});
html+='</div></div></div>'}}
if(d&&d.competitors){
var comps=d.competitors,html2='';
if(d.zipBase64){
html2+='<div class="card" style="display:flex;align-items:center;justify-content:space-between;gap:.75rem;flex-wrap:wrap;padding:.85rem 1rem">';
html2+='<div><div style="font-weight:600;font-size:.85rem">Research Assets</div><div style="font-size:.78rem;color:var(--text-muted)">'+(d.appName||'Research')+' — '+comps.length+' apps, complete research folder</div></div>';
html2+='<button class="btn btn-primary" onclick="downloadResearchZip()">Download All (ZIP)</button></div>'}
if(d.screenshots&&Object.keys(d.screenshots).length){
html2+='<div class="card"><div class="card-header"><span class="card-title">Screenshots</span></div>';
Object.keys(d.screenshots).forEach(function(n){var ss=d.screenshots[n];
html2+='<details><summary>'+n+' ('+ss.length+' screenshots)</summary><div class="ss-grid">';
ss.forEach(function(s){html2+='<a href="'+s+'" download><img src="'+s+'" alt="'+n+'" loading="lazy"></a>'});
html2+='</div></details>'})}
el.innerHTML=html+html2}
else el.innerHTML=html}

function renderSettings(){
var h=KYC.history||[],a=KYC.apps||[],el=document.getElementById('settingsTab');
var html='<div class="card"><div class="card-header"><span class="card-title">Settings</span><span class="card-subtitle">Manage your data</span></div>';
html+='<div class="settings-row"><div><div style="font-weight:600;font-size:.85rem">Stored Researches</div><div style="font-size:.78rem;color:var(--text-secondary)">'+h.length+' research records</div></div></div>';
html+='<div class="settings-row"><div><div style="font-weight:600;font-size:.85rem">Added Apps</div><div style="font-size:.78rem;color:var(--text-secondary)">'+a.length+' apps in portfolio</div></div></div>';
html+='<div class="settings-row"><div><div style="font-weight:600;font-size:.85rem">Data Storage</div><div style="font-size:.78rem;color:var(--text-secondary)">All data stored in your browser localStorage</div></div></div>';
html+='<div class="settings-row"><div><div style="font-weight:600;font-size:.85rem">Clear All Data</div><div style="font-size:.78rem;color:var(--text-secondary)">Remove all saved researches and apps from this browser</div></div><button class="btn btn-danger btn-sm" onclick="clearAllData()">Clear All</button></div>';
html+='</div>';el.innerHTML=html}

function clearAllData(){if(confirm('Clear all saved research data and apps?')){localStorage.removeItem(KYC.storageKey);localStorage.removeItem(KYC.appsKey);KYC.history=[];KYC.apps=[];KYC.currentResearch=null;KYC.currentApp=null;renderDashboard();renderOurApps();renderCompetitorResearch();renderSettings()}}

function openModal(){document.getElementById('researchModal').classList.add('active')}
function closeModal(){document.getElementById('researchModal').classList.remove('active')}
document.addEventListener('keydown',function(e){if(e.key==='Escape')closeModal()});

(function(){var f=document.getElementById('researchForm');if(!f)return;
f.addEventListener('submit',function(e){
e.preventDefault();
var link=document.getElementById('link').value.trim();
if(!link){document.getElementById('linkGroup').classList.add('has-error');return}
document.getElementById('linkGroup').classList.remove('has-error');
closeModal();document.getElementById('loadingOverlay').classList.add('active');
var st=document.querySelectorAll('#loadingSteps .loading-step'),i=0;
var ti=setInterval(function(){if(i>0&&st[i-1]){st[i-1].classList.remove('active');st[i-1].classList.add('done')}
if(i<st.length){st[i].classList.add('active');i++}},8000);
var fd=new FormData(f);fd.set('max_competitors','20');
fetch('/research',{method:'POST',body:fd})
.then(function(r){if(!r.ok)throw new Error('Server error '+r.status);return r.text()})
.then(function(html){
clearInterval(ti);
var sm='KYC.currentResearch={',em=';saveResearch(KYC.currentResearch);';
var s=html.indexOf(sm),e=html.indexOf(em,s);
if(s>=0&&e>=0){try{var d=JSON.parse(html.substring(s+20,e));document.getElementById('loadingOverlay').classList.remove('active');KYC.currentResearch=d;saveResearch(d);selectResearch(d);return}catch(ex){}}
window.location.reload()})
.catch(function(err){clearInterval(ti);document.getElementById('loadingOverlay').classList.remove('active');alert('Research failed: '+err.message)})})})();
</script>
</body>
</html>"""


def _dashboard_shell(title: str, research_js: str = "") -> str:
    return (_SHELL_BEFORE
            .replace("__TITLE__", title)
            .replace("__CSS__", CSS)
            .replace("__RESEARCH_JS__", research_js))


# ── Generate research JSON for embedding ────────────────────────────

def _generate_results_js(seed, top_10, icon_results, screenshot_results, report_data,
                         research_name, output_dir_abs, elapsed,
                         zip_base64="", report_json_str="", report_md_str="") -> str:
    import datetime
    from collections import Counter

    max_momentum = max((c.get("momentum_score") or 0) for c in report_data["top_10_competitors"]) or 1
    avg_rating = 0
    ratings_count = 0
    for c in report_data["top_10_competitors"]:
        r = c.get("rating")
        if r is not None:
            avg_rating += r
            ratings_count += 1
    avg_rating = round(avg_rating / ratings_count, 2) if ratings_count else 0

    revenue_estimates = report_data.get("revenue_estimates", [])
    total_est_revenue = sum(r.get("estimatedRevenue", 0) for r in revenue_estimates)
    top_rev = max(revenue_estimates, key=lambda r: r.get("estimatedRevenue", 0)) if revenue_estimates else {}
    top_rev_name = ""
    top_rev_fmt = "N/A"
    if top_rev:
        idx = revenue_estimates.index(top_rev)
        if idx < len(report_data["top_10_competitors"]):
            top_rev_name = report_data["top_10_competitors"][idx]["title"]
        top_rev_fmt = top_rev.get("estimatedRevenueFormatted", "N/A")

    seed_icon = _img_data_uri(next((i["path"] for i in icon_results if i["path"]), ""))

    competitors_list = []
    for i, c in enumerate(report_data["top_10_competitors"]):
        rank = c["rank"]
        icon_src = ""
        if rank <= len(icon_results):
            ic = icon_results[rank - 1]
            if ic.get("path"):
                icon_src = _img_data_uri(ic["path"])
        competitors_list.append({
            "rank": rank, "title": c["title"], "developer": c.get("developer", ""),
            "category": c.get("category", ""), "rating": c.get("rating"),
            "rating_count": c.get("rating_count"), "installs_text": c.get("installs_text"),
            "installs_min": c.get("installs_min"), "recent_reviews_30d": c.get("recent_reviews_30d", 0),
            "relevancy_score": c.get("relevancy_score", 0), "momentum_score": c.get("momentum_score", 0),
            "offers_iap": c.get("offers_iap", False), "price": c.get("price"),
            "url": c.get("url", ""), "icon": icon_src,
        })

    screenshots_dict = {}
    for ss in screenshot_results:
        src = _img_data_uri(ss["path"]) if ss.get("path") else ""
        if src:
            screenshots_dict.setdefault(ss["title"], []).append(src)

    rev_estimates_json = []
    for rev in revenue_estimates:
        rev_estimates_json.append({
            "estimatedRevenue": rev.get("estimatedRevenue", 0),
            "estimatedRevenueFormatted": rev.get("estimatedRevenueFormatted", "N/A"),
            "revenueScore": rev.get("revenueScore", 0),
            "confidence": rev.get("confidence", "Low"),
            "monetizationType": rev.get("monetizationType", "Unknown"),
            "reason": rev.get("reason", ""),
        })

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    ratings_list = [c.get("rating") for c in report_data["top_10_competitors"]]

    def fmt_rev(v):
        if v >= 1_000_000: return f"${v / 1_000_000:.1f}M"
        if v >= 1_000: return f"${v / 1_000:.0f}K"
        return f"${v}"

    research_data = {
        "researchId": int(time.time() * 1000),
        "appName": seed.title, "appIcon": seed_icon, "appUrl": seed.url,
        "store": seed.store.title(), "category": seed.category or "N/A",
        "description": seed.description or "", "developer": seed.developer or "",
        "rating": seed.rating, "date": now_str, "status": "Completed",
        "competitorsCount": len(report_data["top_10_competitors"]),
        "maxMomentum": max_momentum,
        "topRevenue": top_rev.get("estimatedRevenue", 0) if top_rev else 0,
        "topRevenueName": top_rev_name, "topRevenueFormatted": top_rev_fmt,
        "topMomentumName": report_data["top_10_competitors"][0]["title"] if report_data["top_10_competitors"] else "",
        "totalEstRevenue": total_est_revenue,
        "totalEstRevenueFormatted": fmt_rev(total_est_revenue),
        "avgRating": avg_rating, "ratingsList": ratings_list,
        "elapsed": round(elapsed, 1),
        "searchQueries": report_data.get("search_queries_used", []),
        "competitors": competitors_list,
        "revenueEstimates": rev_estimates_json,
        "screenshots": screenshots_dict,
        "zipBase64": zip_base64,
        "reportJson": report_json_str,
        "reportMd": report_md_str,
    }

    data_json = json.dumps(research_data, default=str)
    return f"KYC.currentResearch={data_json};saveResearch(KYC.currentResearch);selectResearch(KYC.currentResearch);"


# ── Routes ──────────────────────────────────────────────────────────

@app.post("/lookup-app", response_class=HTMLResponse)
async def lookup_app(
    link: str = Form(...),
):
    try:
        store, app_id, link_country = cr.parse_app_link(link)
        country = link_country or "us"
        if store == "play":
            if not cr.HAS_GP:
                return HTMLResponse(json.dumps({"error": "google-play-scraper not installed"}), status_code=400,
                    headers={"Content-Type": "application/json"})
            info = cr.fetch_play_app(app_id, country=country)
            info.recent_reviews_30d = cr.play_recent_reviews(app_id, country)
        else:
            if not cr.HAS_AS:
                return HTMLResponse(json.dumps({"error": "app-store-scraper not installed"}), status_code=400,
                    headers={"Content-Type": "application/json"})
            info = cr.fetch_appstore_app(app_id, country=country)
            info.recent_reviews_30d = cr.appstore_recent_reviews(app_id, country, app_name=info.title)
        rev_dict = {
            "installs_text": info.installs_text, "installs_min": info.installs_min,
            "rating_count": info.rating_count, "recent_reviews_30d": info.recent_reviews_30d,
            "momentum_score": info.momentum_score(),
            "category": info.category, "price": info.price, "offers_iap": info.offers_iap,
        }
        rev = cr.estimate_revenue(rev_dict, country=country)
        data = {
            "appName": info.title, "store": store,
            "category": info.category or "", "developer": info.developer or "",
            "icon": info.icon_url or "", "rating": info.rating,
            "ratingCount": info.rating_count, "installsText": info.installs_text or "",
            "installsMin": info.installs_min,
            "description": (info.description or "")[:500],
            "price": info.price, "url": info.url,
            "offersIap": info.offers_iap,
            "recentReviews30d": info.recent_reviews_30d,
            "estimatedRevenue": rev.get("estimatedRevenue", 0) if rev else 0,
            "estimatedRevenueFormatted": rev.get("estimatedRevenueFormatted", "N/A") if rev else "N/A",
            "revenueConfidence": rev.get("confidence", "Low") if rev else "Low",
            "revenueScore": rev.get("revenueScore", 0) if rev else 0,
            "monetizationType": rev.get("monetizationType", "Unknown") if rev else "Unknown",
        }
        return HTMLResponse(json.dumps(data), headers={"Content-Type": "application/json"})
    except Exception as e:
        return HTMLResponse(json.dumps({"error": str(e)}), status_code=400,
            headers={"Content-Type": "application/json"})


@app.get("/", response_class=HTMLResponse)
async def form_page():
    return _dashboard_shell("Know Your Competitor — Dashboard")


@app.get("/research", response_class=HTMLResponse)
async def research_page():
    return _dashboard_shell("Know Your Competitor — Dashboard")


@app.post("/research", response_class=HTMLResponse)
async def run_research(
    link: str = Form(...),
    description: str = Form(""),
    max_competitors: int = Form(10),
):
    start = time.time()

    if not cr.HAS_GP and "play.google.com" in link:
        html = _dashboard_shell("Error — Know Your Competitor")
        html = html.replace('<div id="dashboardHome"></div>',
            '<div class="card error-card"><h3>Missing Dependency</h3><pre>google-play-scraper is not installed.</pre></div>',
            1)
        return HTMLResponse(html)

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
            html = _dashboard_shell("No Competitors — Know Your Competitor")
            html = html.replace('<div id="dashboardHome"></div>',
                '<div class="card error-card"><h3>No Competitors Found</h3><pre>No competitors could be analyzed.</pre></div>',
                1)
            return HTMLResponse(html)

        enriched = [e for e in enriched if e.relevancy_score >= 0.05]
        if not enriched:
            html = _dashboard_shell("No Relevant Competitors — Know Your Competitor")
            html = html.replace('<div id="dashboardHome"></div>',
                '<div class="card error-card"><h3>No Relevant Competitors</h3><pre>No relevant competitors found after filtering.</pre></div>',
                1)
            return HTMLResponse(html)

        max_momentum_val = max(e.momentum_score() for e in enriched) or 1
        enriched.sort(
            key=lambda x: (x.relevancy_score + (0.05 if x.category == seed.category else 0)) * 0.6
            + (x.momentum_score() / max_momentum_val) * 0.4,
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
            country=country,
        )

        zip_path = output_dir / f"{research_name}.zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in output_dir.rglob("*"):
                if file_path.is_file() and file_path.name != zip_path.name:
                    arcname = str(file_path.relative_to(output_dir))
                    zf.write(file_path, arcname)
        zip_bytes = buf.getvalue()
        zip_path.write_bytes(zip_bytes)
        zip_base64 = base64.b64encode(zip_bytes).decode()

        report_json_str = (output_dir / "report.json").read_text()
        report_data = json.loads(report_json_str)
        report_md_str = (output_dir / "report.md").read_text()

        elapsed = time.time() - start

        research_js = _generate_results_js(
            seed, top_10, icon_results, screenshot_results,
            report_data, research_name, str(output_dir), elapsed,
            zip_base64=zip_base64,
            report_json_str=report_json_str,
            report_md_str=report_md_str,
        )

        return _dashboard_shell(
            f"Results — {seed.title} — Know Your Competitor",
            research_js=research_js,
        )

    except Exception as e:
        html = _dashboard_shell("Error — Know Your Competitor")
        error_html = f'<div class="card error-card"><h3>Research Failed</h3><pre>{e}</pre></div>'
        html = html.replace('<div id="dashboardHome"></div>', error_html, 1)
        return HTMLResponse(html)


@app.post("/fetch-assets")
async def fetch_assets(link: str = Form(...)):
    try:
        store, app_id, link_country = cr.parse_app_link(link)
        country = link_country or "us"

        if store == "play":
            if not cr.HAS_GP:
                return {"error": "google-play-scraper not installed"}
            info = cr.fetch_play_app(app_id, country=country)
        else:
            if not cr.HAS_AS:
                return {"error": "app-store-scraper not installed"}
            info = cr.fetch_appstore_app(app_id, country=country)

        tmp = Path("/tmp/store_assets")
        tmp.mkdir(parents=True, exist_ok=True)

        icon_path = cr.download_icon(info, tmp) if info.icon_url else None
        icon_b64 = ""
        if icon_path:
            with open(icon_path, "rb") as f:
                icon_b64 = base64.b64encode(f.read()).decode()

        ss_paths = cr.download_screenshots(info, tmp, max_count=8)
        ss_b64 = []
        for sp in ss_paths:
            with open(sp, "rb") as f:
                ss_b64.append(base64.b64encode(f.read()).decode())

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            if icon_path:
                zf.write(icon_path, "icon.png")
            for i, sp in enumerate(ss_paths):
                zf.write(sp, f"screenshot_{i+1:02d}.png")
        zip_b64 = base64.b64encode(buf.getvalue()).decode()

        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

        return {
            "appName": info.title,
            "store": store,
            "icon": f"data:image/png;base64,{icon_b64}" if icon_b64 else "",
            "screenshots": [f"data:image/png;base64,{s}" for s in ss_b64],
            "zipBase64": zip_b64,
        }
    except Exception as e:
        return {"error": str(e)}
