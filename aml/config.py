"""Thresholds for every monitoring scenario.

All numbers are in INR unless noted. They are starting points for a
synthetic book of clients, not regulatory limits. SEBI's AML/CFT master
circular (June 6, 2024) leaves thresholds to each intermediary's own
risk-based policy, so every value here is meant to be tuned.
"""
from dataclasses import dataclass, field

LAKH = 100_000
CRORE = 100 * LAKH


@dataclass
class Thresholds:
    # S01 Pay-in out of line with declared income
    income_window_days: int = 30
    income_ratio: float = 0.5          # 30-day pay-ins > 50% of annual income
    income_min_payin: float = 5 * LAKH  # ignore small absolute amounts

    # S02 Structuring just under a round figure
    structuring_ceiling: float = 10 * LAKH
    structuring_band: float = 0.90      # 9.0L to <10L counts as "just under"
    structuring_window_days: int = 7
    structuring_min_count: int = 3

    # S03 Pass-through (money in, money out, little trading)
    passthrough_min_payin: float = 2 * LAKH
    passthrough_payout_ratio: float = 0.80
    passthrough_days: int = 5
    passthrough_max_turnover_ratio: float = 0.10

    # S05 Dormant account suddenly active
    dormant_months: int = 12
    dormant_window_days: int = 30
    dormant_min_value: float = 10 * LAKH

    # S06 Off-market transfers
    offmarket_value_ratio: float = 0.5  # value > 50% of annual income
    offmarket_min_value: float = 2 * LAKH
    offmarket_freq_count: int = 3
    offmarket_freq_days: int = 30

    # S07 Concentration in illiquid scrips
    illiquid_share: float = 0.25        # client > 25% of exchange volume that day
    illiquid_min_value: float = 1 * LAKH

    # S08 Synchronised / circular trades between own clients
    sync_seconds: int = 60
    sync_qty_tol: float = 0.05
    sync_price_tol: float = 0.005
    sync_min_matches: int = 3

    # S09 Profit/loss transfer through matched trades
    pnl_transfer_min: float = 1 * LAKH

    # Scoring
    priority_bands: dict = field(default_factory=lambda: {"P1": 70, "P2": 40})
