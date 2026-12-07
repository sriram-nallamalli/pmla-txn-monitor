"""Monitoring scenarios. Each takes a Book and Thresholds and returns alerts.

Alert columns: client_id, scenario, date, severity (0-100), evidence (str).
The scenario codes follow red flags in SEBI's AML/CFT master circular
(para 39: funds that don't fit the client profile, proceeds sent to
unrelated third parties, unusual activity in special-category accounts)
and the alert themes exchanges and depositories send to brokers
(off-market transfers, trading in illiquid scrips, synchronised trades).
"""
from __future__ import annotations

import pandas as pd

from .config import LAKH, Thresholds
from .generate import Book

COLUMNS = ["client_id", "scenario", "date", "severity", "evidence"]

SCENARIOS = {
    "S01": "Pay-in out of line with declared income",
    "S02": "Structuring just under a round figure",
    "S03": "Pass-through: funds in and out with little trading",
    "S04": "Pay-in attempted from a third-party bank account",
    "S05": "Dormant account suddenly active",
    "S06": "Off-market transfers to unrelated accounts",
    "S07": "Large share of volume in an illiquid scrip",
    "S08": "Synchronised trades between own clients",
    "S09": "Profit/loss transfer through matched trades",
}


def _inr(x: float) -> str:
    return f"Rs {x / LAKH:,.2f} lakh"


def _alerts(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=COLUMNS)


def s01_income_mismatch(b: Book, t: Thresholds) -> pd.DataFrame:
    f = b.funds[(b.funds.kind == "PAYIN") & (b.funds.status == "SUCCESS")]
    inc = b.clients.set_index("client_id")["annual_income"]
    rows = []
    for cid, g in f.groupby("client_id"):
        s = g.set_index("date").sort_index()["amount"]
        roll = s.rolling(f"{t.income_window_days}D").sum()
        peak_day, peak = roll.idxmax(), roll.max()
        ratio = peak / inc[cid]
        if peak >= t.income_min_payin and ratio > t.income_ratio:
            sev = min(100, 30 + 12 * ratio)
            rows.append(dict(client_id=cid, scenario="S01", date=peak_day, severity=sev,
                             evidence=f"{_inr(peak)} paid in over {t.income_window_days} days "
                                      f"against declared income of {_inr(inc[cid])} a year "
                                      f"({ratio:.1f}x)"))
    return _alerts(rows)


def s02_structuring(b: Book, t: Thresholds) -> pd.DataFrame:
    lo, hi = t.structuring_ceiling * t.structuring_band, t.structuring_ceiling
    f = b.funds[(b.funds.kind == "PAYIN") & b.funds.amount.between(lo, hi, inclusive="left")]
    rows = []
    for cid, g in f.groupby("client_id"):
        s = g.set_index("date").sort_index()["amount"]
        cnt = s.rolling(f"{t.structuring_window_days}D").count()
        if cnt.max() >= t.structuring_min_count:
            day = cnt.idxmax()
            n = int(cnt.max())
            rows.append(dict(client_id=cid, scenario="S02", date=day,
                             severity=min(100, 45 + 10 * n),
                             evidence=f"{n} pay-ins between {_inr(lo)} and {_inr(hi)} within "
                                      f"{t.structuring_window_days} days"))
    return _alerts(rows)


def s03_pass_through(b: Book, t: Thresholds) -> pd.DataFrame:
    ok = b.funds[b.funds.status == "SUCCESS"]
    ins = ok[(ok.kind == "PAYIN") & (ok.amount >= t.passthrough_min_payin)]
    outs = ok[ok.kind == "PAYOUT"]
    tr = b.trades.assign(value=b.trades.qty * b.trades.price)
    rows = []
    for _, p in ins.iterrows():
        end = p.date + pd.Timedelta(days=t.passthrough_days)
        o = outs[(outs.client_id == p.client_id) & outs.date.between(p.date, end)]
        if o.empty or o.amount.sum() < t.passthrough_payout_ratio * p.amount:
            continue
        turn = tr[(tr.client_id == p.client_id) & tr.date.between(p.date, end)].value.sum()
        if turn <= t.passthrough_max_turnover_ratio * p.amount:
            rows.append(dict(client_id=p.client_id, scenario="S03", date=p.date,
                             severity=min(95, 45 + 2.5 * p.amount / LAKH),
                             evidence=f"{_inr(p.amount)} in, {_inr(o.amount.sum())} out within "
                                      f"{t.passthrough_days} days; traded only {_inr(turn)}"))
    return _alerts(rows).drop_duplicates(["client_id"])


def s04_third_party(b: Book, t: Thresholds) -> pd.DataFrame:
    reg = b.clients.set_index("client_id")["bank_account"]
    f = b.funds[b.funds.kind == "PAYIN"].copy()
    f = f[f.source_account != f.client_id.map(reg)]
    rows = []
    for cid, g in f.groupby("client_id"):
        rows.append(dict(client_id=cid, scenario="S04", date=g.date.min(),
                         severity=min(100, 50 + 10 * len(g)),
                         evidence=f"{len(g)} pay-in(s) totalling {_inr(g.amount.sum())} from "
                                  f"unregistered account(s) {', '.join(g.source_account.unique())}; "
                                  f"status {', '.join(g.status.unique())}. Attempted transactions "
                                  f"are reportable too (master circular para 41)"))
    return _alerts(rows)


def s05_dormant(b: Book, t: Thresholds) -> pd.DataFrame:
    c = b.clients.set_index("client_id")
    ok = b.funds[(b.funds.status == "SUCCESS") & (b.funds.kind == "PAYIN")]
    tr = b.trades.assign(value=b.trades.qty * b.trades.price)
    first_new = pd.concat([ok[["client_id", "date"]], tr[["client_id", "date"]]]) \
        .groupby("client_id").date.min()
    rows = []
    for cid, d0 in first_new.items():
        gap_days = (d0 - c.loc[cid, "last_active_before"]).days
        if gap_days < t.dormant_months * 30:
            continue
        end = d0 + pd.Timedelta(days=t.dormant_window_days)
        val = ok[(ok.client_id == cid) & ok.date.between(d0, end)].amount.sum() + \
            tr[(tr.client_id == cid) & tr.date.between(d0, end)].value.sum()
        if val >= t.dormant_min_value:
            rows.append(dict(client_id=cid, scenario="S05", date=d0, severity=65,
                             evidence=f"No activity for {gap_days // 30} months, then "
                                      f"{_inr(val)} of pay-ins and trades in "
                                      f"{t.dormant_window_days} days"))
    return _alerts(rows)


def s06_off_market(b: Book, t: Thresholds) -> pd.DataFrame:
    if b.dp.empty:
        return _alerts([])
    inc = b.clients.set_index("client_id")["annual_income"]
    d = b.dp[~b.dp.related]
    rows = []
    for cid, g in d.groupby("client_id"):
        s = g.set_index("date").sort_index()
        cnt = s["value"].rolling(f"{t.offmarket_freq_days}D").count().max()
        total = s["value"].sum()
        by_value = total >= max(t.offmarket_min_value, t.offmarket_value_ratio * inc[cid])
        by_freq = cnt >= t.offmarket_freq_count
        if by_value or by_freq:
            rows.append(dict(client_id=cid, scenario="S06", date=s.index.min(),
                             severity=50 + 15 * by_value + 15 * by_freq,
                             evidence=f"{len(g)} off-market transfer(s) worth {_inr(total)} to "
                                      f"{g.to_account.nunique()} unrelated demat account(s); "
                                      f"reasons given: {', '.join(sorted(g.reason.unique()))}"))
    return _alerts(rows)


def s07_illiquid(b: Book, t: Thresholds, illiquid: set[str] | None = None) -> pd.DataFrame:
    from .generate import ILLIQUID
    illiquid = illiquid or set(ILLIQUID)
    tr = b.trades[b.trades.symbol.isin(illiquid)]
    day = tr.groupby(["client_id", "date", "symbol"]).agg(qty=("qty", "sum"),
                                                          price=("price", "mean")).reset_index()
    day = day.merge(b.market, on=["date", "symbol"])
    day["share"] = day.qty / day.exchange_volume
    day["value"] = day.qty * day.price
    hit = day[(day.share > t.illiquid_share) & (day.value >= t.illiquid_min_value)]
    rows = []
    for cid, g in hit.groupby("client_id"):
        rows.append(dict(client_id=cid, scenario="S07", date=g.date.min(),
                         severity=min(100, 25 + 10 * len(g) + 35 * g.share.max()),
                         evidence=f"On {len(g)} day(s) the client was up to "
                                  f"{g.share.max():.0%} of exchange volume in "
                                  f"{', '.join(g.symbol.unique())} ({_inr(g.value.sum())} traded)"))
    return _alerts(rows)


def _matched_pairs(b: Book, t: Thresholds) -> pd.DataFrame:
    """Opposite-side trades by two different own clients in the same contract,
    seconds apart, with near-identical quantity and price."""
    tr = b.trades.sort_values("ts")
    out = []
    for sym, g in tr.groupby("symbol"):
        buys, sells = g[g.side == "BUY"], g[g.side == "SELL"]
        if buys.empty or sells.empty:
            continue
        m = pd.merge_asof(buys.sort_values("ts"), sells.sort_values("ts"), on="ts",
                          direction="nearest", tolerance=pd.Timedelta(seconds=t.sync_seconds),
                          suffixes=("_b", "_s"), allow_exact_matches=True)
        m = m.dropna(subset=["client_id_s"])
        m = m[m.client_id_b != m.client_id_s]
        m = m[(abs(m.qty_b - m.qty_s) <= t.sync_qty_tol * m.qty_b) &
              (abs(m.price_b - m.price_s) <= t.sync_price_tol * m.price_b)]
        m["symbol"] = sym
        out.append(m)
    if not out:
        return pd.DataFrame()
    return pd.concat(out, ignore_index=True)


def s08_s09_sync(b: Book, t: Thresholds) -> pd.DataFrame:
    m = _matched_pairs(b, t)
    if m.empty:
        return _alerts([])
    m["pair"] = m.apply(lambda r: tuple(sorted([r.client_id_b, r.client_id_s])), axis=1)
    rows = []
    for pair, g in m.groupby("pair"):
        if len(g) < t.sync_min_matches:
            continue
        # cash flow per client across the matched legs = realised P&L on round trips
        pnl = {c: 0.0 for c in pair}
        for _, r in g.iterrows():
            pnl[r.client_id_b] -= r.qty_b * r.price_b
            pnl[r.client_id_s] += r.qty_s * r.price_s
        loser = min(pnl, key=pnl.get)
        winner = max(pnl, key=pnl.get)
        syms = ", ".join(g.symbol.unique())
        for c in pair:
            other = pair[1] if c == pair[0] else pair[0]
            rows.append(dict(client_id=c, scenario="S08", date=g.date_b.min(),
                             severity=min(100, 50 + 8 * len(g)),
                             evidence=f"{len(g)} matched trades with own client {other} in {syms} "
                                      f"(opposite sides, within {t.sync_seconds}s, same qty/price)"))
        if pnl[winner] >= t.pnl_transfer_min:
            for c in pair:
                rows.append(dict(client_id=c, scenario="S09", date=g.date_b.min(), severity=90,
                                 evidence=f"Matched trades moved about {_inr(pnl[winner])} "
                                          f"from {loser} to {winner} in {syms}"))
    return _alerts(rows)


def run_all(b: Book, t: Thresholds | None = None) -> pd.DataFrame:
    t = t or Thresholds()
    parts = [s01_income_mismatch(b, t), s02_structuring(b, t), s03_pass_through(b, t),
             s04_third_party(b, t), s05_dormant(b, t), s06_off_market(b, t),
             s07_illiquid(b, t), s08_s09_sync(b, t)]
    parts = [p for p in parts if not p.empty]
    if not parts:
        return _alerts([])
    a = pd.concat(parts, ignore_index=True)
    a["scenario_name"] = a.scenario.map(SCENARIOS)
    a["severity"] = a.severity.round(0).astype(int)
    return a.sort_values(["severity", "client_id"], ascending=[False, True]).reset_index(drop=True)
