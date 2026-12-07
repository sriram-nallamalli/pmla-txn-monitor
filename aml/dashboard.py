"""Single-file HTML dashboard: alert queue, case files and rule quality."""
from __future__ import annotations

import html
import json

import pandas as pd

from .scenarios import SCENARIOS

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1f;--muted:#6b6b70;--line:#e4e4e0;
--p1:#c0392b;--p2:#d68910;--p3:#5d6d7e;--accent:#2e5bba}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 -apple-system,Segoe UI,Inter,Roboto,sans-serif;
background:var(--bg);color:var(--ink)}
header{padding:28px 32px 8px}h1{margin:0;font-size:22px}header p{margin:4px 0 0;color:var(--muted)}
main{padding:16px 32px 48px;display:grid;gap:20px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.kpi b{display:block;font-size:26px}.kpi span{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.two{display:grid;grid-template-columns:1fr 1fr;gap:20px}@media(max-width:900px){.two{grid-template-columns:1fr}}
h2{font-size:15px;margin:0 0 12px}
.bar{display:grid;grid-template-columns:44px 1fr 40px;gap:8px;align-items:center;margin:6px 0}
.bar i{display:block;height:10px;background:var(--accent);border-radius:5px}
.bar small{color:var(--muted)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600}
.pill{display:inline-block;padding:1px 8px;border-radius:10px;color:#fff;font-size:12px;font-weight:600}
.P1{background:var(--p1)}.P2{background:var(--p2)}.P3{background:var(--p3)}
.controls{display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap}
.controls button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:6px 12px;cursor:pointer}
.controls button.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.controls input{flex:1;min-width:180px;border:1px solid var(--line);border-radius:6px;padding:6px 10px}
tr.row{cursor:pointer}tr.row:hover{background:#fafaf8}
tr.case td{background:#fbfbfa;padding:16px 20px}tr.case h3{font-size:13px;margin:14px 0 6px}
tr.case ul{margin:0;padding-left:18px}.muted{color:var(--muted)}
footer{color:var(--muted);font-size:12px;padding:0 32px 32px}
"""

JS = """
const q=document.getElementById('q');let pf='ALL';
function apply(){const s=q.value.toLowerCase();document.querySelectorAll('tr.row').forEach(r=>{
const ok=(pf==='ALL'||r.dataset.p===pf)&&r.textContent.toLowerCase().includes(s);
r.style.display=ok?'':'none';const c=r.nextElementSibling;if(!ok)c.style.display='none';});}
document.querySelectorAll('.controls button').forEach(b=>b.onclick=()=>{
document.querySelectorAll('.controls button').forEach(x=>x.classList.remove('on'));b.classList.add('on');pf=b.dataset.p;apply();});
q.oninput=apply;
document.querySelectorAll('tr.row').forEach(r=>r.onclick=()=>{const c=r.nextElementSibling;
c.style.display=c.style.display==='none'?'':'none';});
"""


def _e(x) -> str:
    return html.escape(str(x))


def render(alerts: pd.DataFrame, queue: pd.DataFrame, cases: dict, ev: dict,
           n_clients: int) -> str:
    pc = queue.priority.value_counts()
    kpis = [("Clients monitored", n_clients), ("Alerts raised", len(alerts)),
            ("Clients flagged", len(queue)), ("P1 cases", int(pc.get("P1", 0))),
            ("P2 cases", int(pc.get("P2", 0))), ("P3 cases", int(pc.get("P3", 0)))]
    kpi_html = "".join(f'<div class="card kpi"><span>{k}</span><b>{v}</b></div>' for k, v in kpis)

    counts = alerts.scenario.value_counts()
    mx = max(counts.max(), 1)
    bars = "".join(
        f'<div class="bar"><b>{s}</b><div><small>{_e(SCENARIOS[s])}</small>'
        f'<i style="width:{100 * counts.get(s, 0) / mx:.0f}%"></i></div><span>{counts.get(s, 0)}</span></div>'
        for s in SCENARIOS)

    pt = ev["per_typology"]
    qual_rows = "".join(f"<tr><td>{_e(r.typology.replace('_', ' '))}</td><td>{r.planted}</td>"
                        f"<td>{r.caught}</td><td>{r.recall:.0%}</td></tr>" for r in pt.itertuples())
    quality = (f"<table><tr><th>Planted typology</th><th>Planted</th><th>Caught</th><th>Recall</th></tr>"
               f"{qual_rows}</table><p class='muted'>Client-level precision {ev['precision']:.0%}, "
               f"recall {ev['recall']:.0%}. P1 precision {ev['p1_precision']:.0%}. "
               f"{len(ev['false_positives'])} benign clients were flagged; all sit in P2/P3 for "
               f"review and closure.</p>")

    rows = []
    for r in queue.itertuples():
        c = cases[r.client_id]
        al = "".join(f"<li><b>{_e(a['scenario'])}</b> {_e(a['scenario_name'])} "
                     f"(severity {a['severity']}): {_e(a['evidence'])}</li>" for a in c["alerts"])
        tl = "".join(f"<li>{d:%d %b %Y}: {_e(t)}</li>" for d, t in c["timeline"][:14])
        ck = "".join(f"<li>{_e(x)}</li>" for x in c["checklist"])
        rows.append(
            f'<tr class="row" data-p="{r.priority}"><td><span class="pill {r.priority}">{r.priority}</span></td>'
            f"<td>{r.score}</td><td><b>{_e(r.name)}</b><br><span class='muted'>{r.client_id}</span></td>"
            f"<td>{_e(r.occupation)}<br><span class='muted'>{_e(r.income_band)}</span></td>"
            f"<td>{_e(r.scenarios)}</td><td>{r.first_alert:%d %b}</td></tr>"
            f'<tr class="case" style="display:none"><td colspan="6">'
            f"<h3>Alerts</h3><ul>{al}</ul><h3>Draft grounds of suspicion</h3><p>{_e(c['narrative'])}</p>"
            f"<h3>Timeline</h3><ul>{tl}</ul><h3>Next step</h3><p>{_e(c['next_step'])}</p>"
            f"<h3>Checklist</h3><ul>{ck}</ul></td></tr>")

    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PMLA transaction monitoring: alert queue</title><style>{CSS}</style></head><body>
<header><h1>PMLA transaction monitoring: alert queue</h1>
<p>Synthetic stock-broker book. Nine scenarios, risk-ranked review queue, draft STR case files.</p></header>
<main><section class="kpis">{kpi_html}</section>
<section class="two"><div class="card"><h2>Alerts by scenario</h2>{bars}</div>
<div class="card"><h2>Rule quality on planted cases</h2>{quality}</div></section>
<section class="card"><h2>Review queue (click a row for the case file)</h2>
<div class="controls"><button class="on" data-p="ALL">All</button><button data-p="P1">P1</button>
<button data-p="P2">P2</button><button data-p="P3">P3</button>
<input id="q" placeholder="Search name, client ID, scenario"></div>
<table><tr><th>Priority</th><th>Score</th><th>Client</th><th>Profile</th><th>Scenarios</th><th>First alert</th></tr>
{''.join(rows)}</table></section></main>
<footer>All data is synthetic. Thresholds are illustrative and need tuning to a firm's own risk-based policy.</footer>
<script>{JS}</script></body></html>"""
