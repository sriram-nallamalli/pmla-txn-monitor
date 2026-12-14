"""Glue between the browser app (index.html) and the aml package.

The web page runs this file in Pyodide (Python compiled to WebAssembly), so the
browser uses exactly the same scenarios, scoring and case-file code as the CLI.
Every function returns plain JSON-friendly data.
"""
from __future__ import annotations

import io
import json
from dataclasses import asdict, fields

import pandas as pd

from aml.casefile import build_case, to_markdown
from aml.config import Thresholds
from aml.evaluate import evaluate
from aml.generate import Book, generate
from aml.scenarios import SCENARIOS, run_all
from aml.scoring import rank_clients

TABLES = ["clients", "funds", "trades", "dp", "market", "truth"]
REQUIRED = ["clients", "funds", "trades", "market"]
DATES = {"clients": ["account_open", "last_active_before"], "funds": ["date"],
         "trades": ["date", "ts"], "dp": ["date"], "market": ["date"]}

STATE: dict = {}


def _j(x) -> str:
    return json.dumps(x, default=str)


def defaults() -> str:
    t = Thresholds()
    out = []
    for f in fields(Thresholds):
        if f.name == "priority_bands":
            continue
        out.append(dict(name=f.name, value=getattr(t, f.name)))
    return _j(dict(thresholds=out, bands=t.priority_bands, scenarios=SCENARIOS))


def _thresholds(overrides: dict) -> Thresholds:
    t = Thresholds()
    for k, v in (overrides or {}).items():
        if k == "priority_bands":
            t.priority_bands = {"P1": int(v["P1"]), "P2": int(v["P2"])}
        elif hasattr(t, k):
            cur = getattr(t, k)
            setattr(t, k, type(cur)(v))
    return t


def _empty(name: str) -> pd.DataFrame:
    cols = {"dp": ["client_id", "date", "to_account", "reason", "value", "related"],
            "truth": ["client_id", "typology"]}[name]
    return pd.DataFrame(columns=cols)


def book_from_csv(texts: dict) -> Book:
    """Build a Book from CSV text, in the same layout `python -m aml` writes to output/data."""
    missing = [n for n in REQUIRED if not texts.get(n)]
    if missing:
        raise ValueError("Missing CSV: " + ", ".join(missing))
    parts = {}
    for n in TABLES:
        if not texts.get(n):
            parts[n] = _empty(n)
            continue
        df = pd.read_csv(io.StringIO(texts[n]))
        for c in DATES.get(n, []):
            if c in df:
                df[c] = pd.to_datetime(df[c])
        parts[n] = df
    c = parts["clients"]
    for col in ["is_nri", "is_pep"]:
        c[col] = c[col].astype(str).str.lower().isin(["true", "1", "yes"])
    if not parts["dp"].empty:
        parts["dp"]["related"] = parts["dp"]["related"].astype(str).str.lower().isin(["true", "1", "yes"])
    tr = parts["trades"]
    if "own_counterparty" not in tr:
        tr["own_counterparty"] = pd.NA
    tr["own_counterparty"] = tr["own_counterparty"].where(tr["own_counterparty"].notna(), None)
    return Book(**parts)


def _run(book: Book, overrides: dict, enabled: list) -> str:
    t = _thresholds(overrides)
    alerts = run_all(book, t)
    if enabled is not None and not alerts.empty:
        alerts = alerts[alerts.scenario.isin(enabled)].reset_index(drop=True)
    queue = rank_clients(alerts, book, t) if not alerts.empty else pd.DataFrame(
        columns=["client_id", "name", "occupation", "income_band", "risk_category", "scenarios",
                 "n_alerts", "first_alert", "score", "priority"])
    has_truth = not book.truth.empty
    ev = None
    if has_truth:
        e = evaluate(alerts, queue, book) if not alerts.empty else None
        if e:
            ev = dict(precision=e["precision"], recall=e["recall"], p1_precision=e["p1_precision"],
                      false_positives=e["false_positives"], missed=e["missed"],
                      per_typology=e["per_typology"].to_dict("records"))
    STATE.update(book=book, alerts=alerts, queue=queue, t=t)
    truth = dict(zip(book.truth.client_id.astype(str), book.truth.typology.astype(str))) if has_truth else {}
    a = alerts.copy()
    if not a.empty:
        a["date"] = a.date.dt.strftime("%Y-%m-%d")
    q = queue.copy()
    if not q.empty:
        q["first_alert"] = pd.to_datetime(q.first_alert).dt.strftime("%Y-%m-%d")
    return _j(dict(
        n_clients=len(book.clients), n_funds=len(book.funds), n_trades=len(book.trades),
        n_dp=len(book.dp), alerts=a.to_dict("records"), queue=q.to_dict("records"),
        evaluation=ev, truth=truth,
        period=[str(book.funds.date.min())[:10], str(book.funds.date.max())[:10]] if len(book.funds) else None))


def run_synthetic(n_clients: int, seed: int, overrides_json: str, enabled_json: str) -> str:
    book = generate(int(n_clients), int(seed))
    STATE["source"] = f"synthetic: {n_clients} clients, seed {seed}"
    return _run(book, json.loads(overrides_json or "{}"), json.loads(enabled_json or "null"))


def run_uploaded(texts_json: str, overrides_json: str, enabled_json: str) -> str:
    book = book_from_csv(json.loads(texts_json))
    STATE["source"] = "uploaded CSVs"
    return _run(book, json.loads(overrides_json or "{}"), json.loads(enabled_json or "null"))


def rerun(overrides_json: str, enabled_json: str) -> str:
    """Re-run the rules on the data already loaded, with new thresholds."""
    return _run(STATE["book"], json.loads(overrides_json or "{}"), json.loads(enabled_json or "null"))


def case(cid: str) -> str:
    b, alerts, queue = STATE["book"], STATE["alerts"], STATE["queue"]
    row = queue[queue.client_id == cid].iloc[0]
    c = build_case(cid, alerts, row, b)
    md = to_markdown(c)
    c["alerts"] = [{**a, "date": a["date"].strftime("%Y-%m-%d")} for a in c["alerts"]]
    c["timeline"] = [[d.strftime("%Y-%m-%d"), t] for d, t in c["timeline"]]
    f = b.funds[b.funds.client_id == cid].sort_values("date")
    tr = b.trades[b.trades.client_id == cid]
    days = sorted(set(f.date.dt.strftime("%Y-%m-%d")) | set(tr.date.dt.strftime("%Y-%m-%d")))
    flow = []
    for d in days:
        fd = f[f.date.dt.strftime("%Y-%m-%d") == d]
        td = tr[tr.date.dt.strftime("%Y-%m-%d") == d]
        flow.append(dict(date=d,
                         payin=float(fd[(fd.kind == "PAYIN") & (fd.status == "SUCCESS")].amount.sum()),
                         payout=float(fd[fd.kind == "PAYOUT"].amount.sum()),
                         traded=float((td.qty * td.price).sum())))
    cl = b.clients[b.clients.client_id == cid].iloc[0]
    c["annual_income"] = float(cl.annual_income)
    c["flow"] = flow
    c["markdown"] = md
    return _j(c)


def export(name: str) -> str:
    if name in ("alerts", "review_queue"):
        df = STATE["alerts" if name == "alerts" else "queue"]
    else:
        df = getattr(STATE["book"], name)
    return df.to_csv(index=False)
