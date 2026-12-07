import pandas as pd
import pytest

from aml.config import LAKH, Thresholds
from aml.evaluate import evaluate
from aml.generate import Book, generate
from aml.scenarios import (s01_income_mismatch, s02_structuring, s03_pass_through,
                           s04_third_party, s08_s09_sync, run_all)
from aml.scoring import rank_clients

T = Thresholds()
D = pd.Timestamp("2026-07-10")


def tiny_book(funds=(), trades=(), income=3 * LAKH):
    clients = pd.DataFrame([dict(client_id=c, name=c, age=30, occupation="Salaried",
                                 income_band="1-5L", annual_income=income, is_nri=False,
                                 is_pep=False, bank_account="XXXX1111",
                                 account_open=D - pd.Timedelta(days=400),
                                 last_active_before=D - pd.Timedelta(days=5))
                            for c in ["A", "B"]])
    f = pd.DataFrame(list(funds), columns=["client_id", "date", "kind", "amount",
                                           "source_account", "status"])
    t = pd.DataFrame(list(trades), columns=["trade_id", "client_id", "date", "ts", "symbol",
                                            "segment", "side", "qty", "price", "own_counterparty"])
    empty = pd.DataFrame()
    return Book(clients, f, t, pd.DataFrame(columns=["client_id", "date", "to_account", "reason",
                                                     "value", "related"]), empty, empty)


def pay(cid, day, amt, kind="PAYIN", acct="XXXX1111", status="SUCCESS"):
    return (cid, D + pd.Timedelta(days=day), kind, amt, acct, status)


def test_income_mismatch_fires_above_ratio():
    b = tiny_book([pay("A", 0, 6 * LAKH)])
    assert list(s01_income_mismatch(b, T).client_id) == ["A"]


def test_income_mismatch_ignores_small_amounts():
    b = tiny_book([pay("A", 0, 2 * LAKH)], income=1 * LAKH)
    assert s01_income_mismatch(b, T).empty


def test_structuring_needs_three_just_under_ceiling():
    two = tiny_book([pay("A", 0, 9.5 * LAKH), pay("A", 2, 9.6 * LAKH)], income=1e8)
    three = tiny_book([pay("A", d, 9.5 * LAKH) for d in (0, 2, 4)], income=1e8)
    assert s02_structuring(two, T).empty
    assert len(s02_structuring(three, T)) == 1


def test_pass_through():
    b = tiny_book([pay("A", 0, 5 * LAKH), pay("A", 3, 4.8 * LAKH, "PAYOUT")])
    assert list(s03_pass_through(b, T).client_id) == ["A"]


def test_third_party_includes_rejected_attempts():
    b = tiny_book([pay("A", 0, 1 * LAKH, acct="XXXX9999", status="REJECTED")])
    assert list(s04_third_party(b, T).client_id) == ["A"]


def test_sync_trades_and_profit_transfer():
    rows = []
    for k in range(3):
        ts = D + pd.Timedelta(hours=10, minutes=k)
        rows += [(f"a{k}", "A", D, ts, "OPT", "FO", "BUY", 1000, 2.0, "B"),
                 (f"b{k}", "B", D, ts + pd.Timedelta(seconds=5), "OPT", "FO", "SELL", 1000, 2.0, "A"),
                 (f"c{k}", "A", D, ts + pd.Timedelta(minutes=30), "OPT", "FO", "SELL", 1000, 50.0, "B"),
                 (f"d{k}", "B", D, ts + pd.Timedelta(minutes=30, seconds=3), "OPT", "FO", "BUY", 1000, 50.0, "A")]
    a = s08_s09_sync(tiny_book(trades=rows), T)
    assert set(a[a.scenario == "S08"].client_id) == {"A", "B"}
    assert "from B to A" in a[a.scenario == "S09"].evidence.iloc[0]


@pytest.fixture(scope="module")
def full():
    b = generate(400, 42)
    a = run_all(b)
    q = rank_clients(a, b)
    return b, a, q, evaluate(a, q, b)


def test_every_planted_typology_is_caught(full):
    *_, ev = full
    assert (ev["per_typology"].recall == 1.0).all()


def test_p1_queue_has_no_benign_clients(full):
    *_, ev = full
    assert ev["p1_precision"] == 1.0


def test_benign_lookalikes_do_raise_some_alerts(full):
    # a monitoring system that never fires on benign activity is probably too loose to trust
    *_, ev = full
    assert len(ev["false_positives"]) > 0
