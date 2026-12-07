"""Synthetic stock-broker book with planted money-laundering typologies.

Everything here is fake: client names, scrips in the illiquid list, bank
accounts. The point is to have ground truth, so the detection rules can
be scored on recall and precision instead of eyeballed.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import LAKH, CRORE

START = dt.date(2026, 7, 1)
DAYS = 90

INCOME_BANDS = {
    "<1L": 0.75 * LAKH,
    "1-5L": 3 * LAKH,
    "5-10L": 7.5 * LAKH,
    "10-25L": 17.5 * LAKH,
    "25L-1Cr": 60 * LAKH,
    ">1Cr": 1.5 * CRORE,
}
OCCUPATIONS = ["Salaried", "Professional", "Business", "Self-employed",
               "Retired", "Student", "Homemaker"]

LIQUID = {  # symbol: (approx price, typical daily exchange volume in shares)
    "RELIANCE": (1400, 8_000_000), "TCS": (3200, 2_500_000),
    "INFY": (1500, 6_000_000), "HDFCBANK": (950, 12_000_000),
    "ICICIBANK": (1350, 10_000_000), "SBIN": (800, 14_000_000),
    "ITC": (420, 15_000_000), "LT": (3600, 2_000_000),
}
# Fictional thinly traded names. Not real companies.
ILLIQUID = {
    "ZENTEXSME": (42, 60_000), "KAVYAAGRO": (18, 120_000),
    "ORBITMICRO": (95, 25_000), "NILGIRIFAB": (27, 80_000),
}
# Fictional illiquid stock-option contract used for loss transfer.
ILLIQUID_OPT = {"ORBITMICRO-OPT-CE": (6.0, 4_000)}

FIRST = ["Aarav", "Vihaan", "Ananya", "Diya", "Ishaan", "Kavya", "Rohan",
         "Meera", "Arjun", "Saanvi", "Kabir", "Nisha", "Rahul", "Pooja",
         "Siddharth", "Lakshmi", "Farhan", "Zoya", "Harpreet", "Joseph"]
LAST = ["Sharma", "Iyer", "Reddy", "Patel", "Nair", "Gupta", "Khan",
        "Singh", "Das", "Menon", "Rao", "Joshi", "Fernandes", "Mehta"]


@dataclass
class Book:
    clients: pd.DataFrame
    funds: pd.DataFrame
    trades: pd.DataFrame
    dp: pd.DataFrame
    market: pd.DataFrame
    truth: pd.DataFrame  # client_id, typology


def _day(i: int) -> pd.Timestamp:
    return pd.Timestamp(START + dt.timedelta(days=int(i)))


def generate(n_clients: int = 400, seed: int = 42) -> Book:
    rng = np.random.default_rng(seed)
    ids = [f"C{10000 + i}" for i in range(n_clients)]

    band_keys = list(INCOME_BANDS)
    band_p = [0.08, 0.30, 0.25, 0.20, 0.12, 0.05]
    clients = pd.DataFrame({
        "client_id": ids,
        "name": [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in ids],
        "age": rng.integers(19, 75, n_clients),
        "occupation": rng.choice(OCCUPATIONS, n_clients,
                                 p=[.38, .14, .12, .12, .08, .10, .06]),
        "income_band": rng.choice(band_keys, n_clients, p=band_p),
        "is_nri": rng.random(n_clients) < 0.04,
        "is_pep": rng.random(n_clients) < 0.01,
        "account_open": [_day(-int(d)) for d in rng.integers(90, 2500, n_clients)],
    })
    clients["annual_income"] = clients["income_band"].map(INCOME_BANDS)
    clients["bank_account"] = [f"XXXX{rng.integers(1000, 9999)}" for _ in ids]
    clients["last_active_before"] = [_day(-int(d)) for d in rng.integers(1, 60, n_clients)]

    funds, trades, dp = [], [], []
    tid = [0]

    def trade(cid, day, sym, side, qty, price, seg="EQ", ts=None, cp=None):
        tid[0] += 1
        trades.append(dict(trade_id=f"T{tid[0]:07d}", client_id=cid, date=_day(day),
                           ts=ts if ts is not None else _day(day) + pd.Timedelta(
                               seconds=int(rng.integers(33_300, 55_800))),
                           symbol=sym, segment=seg, side=side, qty=int(qty),
                           price=round(float(price), 2), own_counterparty=cp))

    def fund(cid, day, kind, amt, acct=None, status="SUCCESS"):
        funds.append(dict(client_id=cid, date=_day(day), kind=kind,
                          amount=round(float(amt), 2), source_account=acct,
                          status=status))

    # ---------- normal behaviour for everyone ----------
    syms = list(LIQUID)
    for _, c in clients.iterrows():
        inc = c.annual_income
        for _ in range(rng.integers(0, 6)):
            amt = min(inc * rng.uniform(0.01, 0.08), 9 * LAKH) * rng.uniform(0.5, 1.5)
            fund(c.client_id, rng.integers(0, DAYS), "PAYIN", max(amt, 2000), c.bank_account)
        for _ in range(rng.integers(0, 12)):
            sym = rng.choice(syms)
            px = LIQUID[sym][0] * rng.uniform(0.95, 1.05)
            budget = inc * rng.uniform(0.005, 0.03)
            qty = max(1, int(budget / px))
            d = rng.integers(0, DAYS)
            trade(c.client_id, d, sym, "BUY", qty, px)
            if rng.random() < 0.6:
                trade(c.client_id, min(DAYS - 1, d + rng.integers(1, 20)), sym, "SELL",
                      qty, px * rng.uniform(0.95, 1.08))
        if rng.random() < 0.05:  # small, legit dabbling in illiquid names
            sym = rng.choice(list(ILLIQUID))
            trade(c.client_id, rng.integers(0, DAYS), sym, "BUY",
                  rng.integers(50, 400), ILLIQUID[sym][0])
        if rng.random() < 0.15:
            fund(c.client_id, rng.integers(0, DAYS), "PAYOUT",
                 inc * rng.uniform(0.005, 0.03), c.bank_account)
        if rng.random() < 0.03:  # legit gift to family member
            dp.append(dict(client_id=c.client_id, date=_day(rng.integers(0, DAYS)),
                           to_account="FAMILY", reason="Gift to spouse",
                           value=inc * rng.uniform(0.01, 0.1), related=True))

    # ---------- planted typologies ----------
    truth = []
    pool = list(rng.permutation(ids))

    def take(k):
        out = [pool.pop() for _ in range(k)]
        return out

    def set_profile(cid, **kw):
        for k, v in kw.items():
            clients.loc[clients.client_id == cid, k] = v
        if "income_band" in kw:
            clients.loc[clients.client_id == cid, "annual_income"] = INCOME_BANDS[kw["income_band"]]

    def acct(cid):
        return clients.loc[clients.client_id == cid, "bank_account"].iloc[0]

    def wipe(cid):
        """Remove the normal activity generated above for this client."""
        funds[:] = [f for f in funds if f["client_id"] != cid]
        trades[:] = [t for t in trades if t["client_id"] != cid]

    # T1: income mismatch. Low-income profile, large pay-ins, real trading.
    for i, cid in enumerate(take(6)):
        set_profile(cid, occupation=rng.choice(["Student", "Homemaker"]), income_band="1-5L")
        d0 = rng.integers(5, 60)
        size = (2.5, 4.5) if i % 2 else (6, 14)  # half blatant, half borderline
        for k in range(rng.integers(2, 4)):
            fund(cid, d0 + k * 3, "PAYIN", rng.uniform(*size) * LAKH, acct(cid))
        for k in range(4):
            sym = rng.choice(syms)
            trade(cid, d0 + 1 + k * 3, sym, "BUY", int(4 * LAKH / LIQUID[sym][0]), LIQUID[sym][0])
        truth.append((cid, "income_mismatch"))

    # T2: structuring. Many pay-ins just under 10 lakh within a week.
    for cid in take(5):
        set_profile(cid, income_band="25L-1Cr", occupation="Business")
        d0 = rng.integers(5, 70)
        for k in range(rng.integers(4, 7)):
            fund(cid, d0 + int(k * 1.2), "PAYIN", rng.uniform(9.1, 9.95) * LAKH, acct(cid))
        trade(cid, d0 + 7, "HDFCBANK", "BUY", 3000, 950)
        truth.append((cid, "structuring"))

    # T3: pass-through. In and out within days, almost no trades.
    for cid in take(5):
        set_profile(cid, income_band="10-25L")
        d0 = rng.integers(5, 70)
        amt = rng.uniform(8, 20) * LAKH
        fund(cid, d0, "PAYIN", amt, acct(cid))
        trade(cid, d0 + 1, "ITC", "BUY", 20, 420)
        trade(cid, d0 + 2, "ITC", "SELL", 20, 421)
        fund(cid, d0 + rng.integers(2, 5), "PAYOUT", amt * rng.uniform(0.9, 0.99), acct(cid))
        truth.append((cid, "pass_through"))

    # T4: third-party funds. Pay-in attempted from an unregistered account.
    for cid in take(4):
        for k in range(rng.integers(1, 3)):
            fund(cid, rng.integers(0, DAYS), "PAYIN", rng.uniform(1, 6) * LAKH,
                 f"XXXX{rng.integers(1000, 9999)}", status="REJECTED")
        truth.append((cid, "third_party_funds"))

    # T5: dormant account wakes up with big money.
    for cid in take(4):
        wipe(cid)
        set_profile(cid, last_active_before=_day(-int(rng.integers(400, 900))),
                    income_band="5-10L")
        d0 = rng.integers(10, 60)
        fund(cid, d0, "PAYIN", rng.uniform(12, 25) * LAKH, acct(cid))
        for k in range(3):
            sym = rng.choice(syms)
            trade(cid, d0 + k + 1, sym, "BUY", int(4 * LAKH / LIQUID[sym][0]), LIQUID[sym][0])
        truth.append((cid, "dormant_reactivation"))

    # T6: off-market transfers to unrelated demat accounts.
    for cid in take(4):
        set_profile(cid, income_band="5-10L")
        d0 = rng.integers(5, 55)
        for k in range(rng.integers(3, 5)):
            dp.append(dict(client_id=cid, date=_day(d0 + k * 4),
                           to_account=f"IN30{rng.integers(100000, 999999)}",
                           reason=rng.choice(["Gift", "Off-market sale", "Donation"]),
                           value=rng.uniform(1.5, 6) * LAKH, related=False))
        truth.append((cid, "off_market"))

    # T7: heavy share of volume in illiquid scrips (price support / ramping).
    for cid in take(5):
        sym = rng.choice(list(ILLIQUID))
        px, vol = ILLIQUID[sym]
        d0 = rng.integers(5, 75)
        for k in range(rng.integers(3, 6)):
            q = int(vol * rng.uniform(0.3, 0.6))
            trade(cid, d0 + k, sym, "BUY", q, px * (1 + 0.02 * k))
        truth.append((cid, "illiquid_concentration"))

    # T8: synchronised option trades between two own clients, moving profit B -> A.
    opt = "ORBITMICRO-OPT-CE"
    for _ in range(4):
        a, b = take(2)
        d0 = rng.integers(5, 70)
        for k in range(rng.integers(3, 6)):
            day = d0 + k * 2
            t0 = _day(day) + pd.Timedelta(seconds=int(rng.integers(35_000, 50_000)))
            q = int(rng.integers(8, 20)) * 500
            buy_px, sell_px = rng.uniform(2, 4), rng.uniform(18, 30)
            # leg 1: A buys cheap from B
            trade(a, day, opt, "BUY", q, buy_px, "FO", t0, b)
            trade(b, day, opt, "SELL", q, buy_px, "FO", t0 + pd.Timedelta(seconds=int(rng.integers(1, 20))), a)
            # leg 2: A sells back to B at a much higher price
            t1 = t0 + pd.Timedelta(minutes=int(rng.integers(20, 120)))
            trade(a, day, opt, "SELL", q, sell_px, "FO", t1, b)
            trade(b, day, opt, "BUY", q, sell_px, "FO", t1 + pd.Timedelta(seconds=int(rng.integers(1, 20))), a)
        truth.append((a, "sync_trades"))
        truth.append((b, "sync_trades"))

    # ---------- benign look-alikes (should be closed after review) ----------
    # B1: salaried client parks an annual bonus or property-sale proceeds.
    for cid in take(8):
        set_profile(cid, occupation="Salaried", income_band="5-10L")
        fund(cid, rng.integers(5, 80), "PAYIN", rng.uniform(5, 9) * LAKH, acct(cid))
        truth.append((cid, "benign_lump_sum"))

    # B2: funds the account, changes mind, withdraws a few days later.
    for cid in take(4):
        wipe(cid)
        set_profile(cid, income_band="25L-1Cr")
        d0 = rng.integers(5, 80)
        amt = rng.uniform(2.5, 4) * LAKH
        fund(cid, d0, "PAYIN", amt, acct(cid))
        fund(cid, d0 + rng.integers(2, 5), "PAYOUT", amt, acct(cid))
        truth.append((cid, "benign_withdrawal"))

    # B3: genuine investor buys a decent block of a thin stock on a quiet day.
    for cid in take(3):
        sym = rng.choice(list(ILLIQUID))
        px, vol = ILLIQUID[sym]
        q = max(int(vol * rng.uniform(0.28, 0.4)), int(1.2 * LAKH / px))
        trade(cid, rng.integers(0, DAYS), sym, "BUY", q, px)
        truth.append((cid, "benign_thin_stock"))

    # keep ages plausible for the occupation
    age_range = {"Student": (18, 25), "Retired": (58, 78)}
    for occ, (lo, hi) in age_range.items():
        m = clients.occupation == occ
        clients.loc[m, "age"] = rng.integers(lo, hi, int(m.sum()))
    m = ~clients.occupation.isin(age_range)
    clients.loc[m, "age"] = rng.integers(24, 60, int(m.sum()))

    # ---------- market volume table ----------
    mkt = []
    for i in range(DAYS):
        for sym, (px, vol) in {**LIQUID, **ILLIQUID, **ILLIQUID_OPT}.items():
            mkt.append(dict(date=_day(i), symbol=sym,
                            exchange_volume=int(vol * rng.uniform(0.6, 1.4))))
    market = pd.DataFrame(mkt)

    trades_df = pd.DataFrame(trades)
    # make exchange volume at least as large as our own clients' volume
    own = trades_df.groupby(["date", "symbol"])["qty"].sum().rename("own").reset_index()
    market = market.merge(own, on=["date", "symbol"], how="left").fillna({"own": 0})
    market["exchange_volume"] = market[["exchange_volume", "own"]].max(axis=1).astype(int)
    market = market.drop(columns="own")

    return Book(
        clients=clients,
        funds=pd.DataFrame(funds),
        trades=trades_df,
        dp=pd.DataFrame(dp),
        market=market,
        truth=pd.DataFrame(truth, columns=["client_id", "typology"]),
    )


def save(book: Book, folder) -> None:
    from pathlib import Path
    p = Path(folder)
    p.mkdir(parents=True, exist_ok=True)
    for name in ["clients", "funds", "trades", "dp", "market", "truth"]:
        getattr(book, name).to_csv(p / f"{name}.csv", index=False)
