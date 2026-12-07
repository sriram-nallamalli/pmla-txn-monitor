"""Score the rules against the planted ground truth."""
from __future__ import annotations

import pandas as pd

from .generate import Book

# which scenario codes are expected to catch each planted typology
EXPECTED = {
    "income_mismatch": {"S01"},
    "structuring": {"S02"},
    "pass_through": {"S03"},
    "third_party_funds": {"S04"},
    "dormant_reactivation": {"S05"},
    "off_market": {"S06"},
    "illiquid_concentration": {"S07"},
    "sync_trades": {"S08", "S09"},
}


def evaluate(alerts: pd.DataFrame, queue: pd.DataFrame, book: Book) -> dict:
    truth = book.truth[~book.truth.typology.str.startswith("benign")]
    hit = alerts.groupby("client_id").scenario.apply(set).to_dict()

    per_typ = []
    for typ, g in truth.groupby("typology"):
        caught = sum(bool(hit.get(c, set()) & EXPECTED[typ]) for c in g.client_id)
        per_typ.append(dict(typology=typ, planted=len(g), caught=caught,
                            recall=caught / len(g)))
    per_typ = pd.DataFrame(per_typ)

    bad = set(truth.client_id)
    flagged = set(queue.client_id)
    tp = len(flagged & bad)
    fp = len(flagged - bad)
    fn = len(bad - flagged)
    p1 = set(queue[queue.priority == "P1"].client_id)
    return dict(
        per_typology=per_typ,
        clients_total=len(book.clients),
        clients_flagged=len(flagged),
        precision=tp / max(1, tp + fp),
        recall=tp / max(1, tp + fn),
        false_positives=sorted(str(x) for x in flagged - bad),
        missed=sorted(str(x) for x in bad - flagged),
        p1_precision=len(p1 & bad) / max(1, len(p1)),
    )
