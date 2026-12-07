"""Run the full pipeline: python -m aml --out output"""
from __future__ import annotations

import argparse
from pathlib import Path

from .casefile import build_case, to_markdown
from .config import Thresholds
from .dashboard import render
from .evaluate import evaluate
from .generate import generate, save
from .scenarios import run_all
from .scoring import rank_clients


def main(argv=None):
    ap = argparse.ArgumentParser(description="Broker AML transaction monitoring on synthetic data")
    ap.add_argument("--out", default="output")
    ap.add_argument("--clients", type=int, default=400)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(argv)

    out = Path(args.out)
    (out / "cases").mkdir(parents=True, exist_ok=True)

    t = Thresholds()
    book = generate(args.clients, args.seed)
    save(book, out / "data")
    alerts = run_all(book, t)
    queue = rank_clients(alerts, book, t)
    ev = evaluate(alerts, queue, book)

    alerts.to_csv(out / "alerts.csv", index=False)
    queue.to_csv(out / "review_queue.csv", index=False)
    ev["per_typology"].to_csv(out / "rule_quality.csv", index=False)

    cases = {}
    for _, r in queue.iterrows():
        cases[r.client_id] = build_case(r.client_id, alerts, r, book)
        (out / "cases" / f"{r.priority}_{r.client_id}.md").write_text(to_markdown(cases[r.client_id]))

    (out / "dashboard.html").write_text(render(alerts, queue, cases, ev, len(book.clients)))

    pc = queue.priority.value_counts()
    print(f"Clients monitored : {len(book.clients)}")
    print(f"Alerts raised     : {len(alerts)}")
    print(f"Clients flagged   : {len(queue)}  (P1 {pc.get('P1', 0)}, P2 {pc.get('P2', 0)}, P3 {pc.get('P3', 0)})")
    print(f"Precision / recall: {ev['precision']:.0%} / {ev['recall']:.0%}  (P1 precision {ev['p1_precision']:.0%})")
    print(f"Dashboard         : {out / 'dashboard.html'}")


if __name__ == "__main__":
    main()
