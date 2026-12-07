"""Build an analyst case file for a flagged client, ready for STR review."""
from __future__ import annotations

import pandas as pd

from .config import LAKH
from .generate import Book

GROUNDS = {
    "S01": "funds brought in are far larger than the income the client declared at onboarding",
    "S02": "deposits were split into several amounts just under a round figure within a few days",
    "S03": "money moved in and straight back out with almost no trading, suggesting the account "
           "was used as a pass-through",
    "S04": "money was sent, or attempted, from a bank account that does not belong to the client",
    "S05": "a long-dormant account was suddenly used for large value",
    "S06": "securities were moved off-market to unrelated demat accounts",
    "S07": "the client accounted for a large share of exchange volume in a thinly traded scrip, "
           "which can indicate price support or ramping",
    "S08": "the client repeatedly traded against another client of ours on the opposite side, "
           "seconds apart, at the same price and quantity",
    "S09": "the matched trades produced a one-way transfer of profit between the two clients",
}

NEXT_STEPS = {
    "P1": "Escalate to the Principal Officer for an STR decision. If the conclusion is that the "
          "activity is suspicious, file the STR with FIU-IND within 7 days of reaching that "
          "conclusion (SEBI AML/CFT master circular, para 74(ii)).",
    "P2": "Enhanced review: request income proof / source-of-funds documents and check linked "
          "accounts before deciding to escalate or close.",
    "P3": "Review and close with a written reason, or escalate if new facts turn up.",
}

CHECKLIST = [
    "Re-check KYC: income proof, occupation, address, and when they were last updated",
    "Look for linked accounts sharing a phone number, email, address or bank account",
    "Review alert history for this client over the last 12 months",
    "Pull bank statements or ask for source-of-funds documents where needed",
    "Check the client and counterparties against designated lists (UNSC, UAPA)",
    "Keep the review confidential. Do not tip off the client",
    "Record the decision and reasoning; keep records for at least five years",
]


def _inr(x: float) -> str:
    return f"{x / LAKH:,.2f} L"


def build_case(cid: str, alerts: pd.DataFrame, queue_row: pd.Series, book: Book) -> dict:
    c = book.clients.set_index("client_id").loc[cid]
    a = alerts[alerts.client_id == cid].sort_values("date")
    f = book.funds[book.funds.client_id == cid].sort_values("date")
    tr = book.trades[book.trades.client_id == cid]
    dp = book.dp[book.dp.client_id == cid] if not book.dp.empty else book.dp

    codes = list(dict.fromkeys(a.scenario))
    grounds = "; ".join(GROUNDS[s] for s in codes)
    narrative = (
        f"{c['name']} ({cid}), a {c.age}-year-old {c.occupation.lower()} with declared annual "
        f"income in the {c.income_band} band, was flagged by {len(codes)} scenario(s). "
        f"Grounds: {grounds}. "
        f"Between {f.date.min():%d %b %Y} and {f.date.max():%d %b %Y} the client paid in "
        f"Rs {_inr(f[(f.kind == 'PAYIN') & (f.status == 'SUCCESS')].amount.sum())} and withdrew "
        f"Rs {_inr(f[f.kind == 'PAYOUT'].amount.sum())}, with total traded value of "
        f"Rs {_inr((tr.qty * tr.price).sum())}."
        if not f.empty else
        f"{c['name']} ({cid}), a {c.age}-year-old {c.occupation.lower()}, was flagged by "
        f"{len(codes)} scenario(s). Grounds: {grounds}."
    )

    timeline = []
    for _, r in f.iterrows():
        timeline.append((r.date, f"{r.kind} Rs {_inr(r.amount)} via {r.source_account} ({r.status})"))
    for _, r in dp.iterrows():
        timeline.append((r.date, f"Off-market transfer Rs {_inr(r.value)} to {r.to_account} ({r.reason})"))
    big = tr.assign(v=tr.qty * tr.price).sort_values("v", ascending=False).head(8)
    for _, r in big.iterrows():
        cp = f" vs own client {r.own_counterparty}" if isinstance(r.own_counterparty, str) else ""
        timeline.append((r.date, f"{r.side} {r.qty:,} {r.symbol} @ {r.price}{cp}"))
    timeline.sort(key=lambda x: x[0])

    return dict(client_id=cid, name=c["name"], profile=dict(
        age=int(c.age), occupation=c.occupation, income_band=c.income_band,
        nri=bool(c.is_nri), pep=bool(c.is_pep), account_open=f"{c.account_open:%d %b %Y}"),
        priority=queue_row.priority, score=int(queue_row.score),
        risk_category=queue_row.risk_category,
        alerts=a[["scenario", "scenario_name", "date", "severity", "evidence"]].to_dict("records"),
        narrative=narrative, timeline=timeline, next_step=NEXT_STEPS[queue_row.priority],
        checklist=CHECKLIST)


def to_markdown(case: dict) -> str:
    p = case["profile"]
    lines = [
        f"# Case file: {case['name']} ({case['client_id']})",
        "",
        f"**Priority:** {case['priority']}  |  **Score:** {case['score']}  |  "
        f"**Client risk category:** {case['risk_category']}",
        "",
        f"Age {p['age']}, {p['occupation']}, income band {p['income_band']}, "
        f"NRI: {'Yes' if p['nri'] else 'No'}, PEP: {'Yes' if p['pep'] else 'No'}, "
        f"account opened {p['account_open']}.",
        "",
        "## Alerts",
        "",
        "| Code | Scenario | Date | Severity | Evidence |",
        "|---|---|---|---|---|",
    ]
    for a in case["alerts"]:
        lines.append(f"| {a['scenario']} | {a['scenario_name']} | {a['date']:%d %b %Y} | "
                     f"{a['severity']} | {a['evidence']} |")
    lines += ["", "## Draft grounds of suspicion", "", case["narrative"], "",
              "## Activity timeline", ""]
    lines += [f"- {d:%d %b %Y}: {t}" for d, t in case["timeline"]]
    lines += ["", "## Recommended next step", "", case["next_step"], "", "## Analyst checklist", ""]
    lines += [f"- [ ] {c}" for c in case["checklist"]]
    lines += ["", "_Synthetic data. Generated by pmla-txn-monitor._", ""]
    return "\n".join(lines)
