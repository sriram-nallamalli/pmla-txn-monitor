"""Roll alerts up to one row per client and rank the review queue."""
from __future__ import annotations

import pandas as pd

from .config import Thresholds
from .generate import Book


def client_risk_category(c: pd.Series) -> str:
    """Rough client risk category used as a score multiplier.

    SEBI's master circular asks intermediaries to classify clients as
    low / medium / high risk using their own parameters (para 18(ii)), and
    lists Clients of Special Category such as NRIs, HNIs and PEPs
    (para 18(iii)) for enhanced due diligence.
    """
    if c.is_pep:
        return "High"
    if c.is_nri or c.annual_income >= 1e7:
        return "Medium"
    return "Low"


MULTIPLIER = {"Low": 1.0, "Medium": 1.1, "High": 1.25}


def rank_clients(alerts: pd.DataFrame, book: Book, t: Thresholds | None = None) -> pd.DataFrame:
    t = t or Thresholds()
    if alerts.empty:
        return pd.DataFrame()
    c = book.clients.set_index("client_id")
    rows = []
    for cid, g in alerts.groupby("client_id"):
        per_scn = g.groupby("scenario").severity.max().sort_values(ascending=False)
        # strongest scenario counts fully, each extra distinct scenario adds less
        score = per_scn.iloc[0] + sum(v * 0.35 / (i + 1) for i, v in enumerate(per_scn.iloc[1:]))
        cat = client_risk_category(c.loc[cid])
        score = min(100, score * MULTIPLIER[cat])
        rows.append(dict(client_id=cid, name=c.loc[cid, "name"],
                         occupation=c.loc[cid, "occupation"],
                         income_band=c.loc[cid, "income_band"], risk_category=cat,
                         scenarios=", ".join(per_scn.index), n_alerts=len(g),
                         first_alert=g.date.min(), score=round(score)))
    q = pd.DataFrame(rows)
    p1, p2 = t.priority_bands["P1"], t.priority_bands["P2"]
    q["priority"] = pd.cut(q.score, [-1, p2 - 1, p1 - 1, 101], labels=["P3", "P2", "P1"]).astype(str)
    return q.sort_values(["score", "client_id"], ascending=[False, True]).reset_index(drop=True)
