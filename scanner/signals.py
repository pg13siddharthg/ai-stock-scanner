"""Turns the two scores into one decision, using the same grid as the tracking sheet.

Fundamentals positive if >= +1, negative if <= -1.
Technicals bullish if >= +2, bearish if <= -2.
Earnings within 7 calendar days overrides everything with "Earnings risk".
"""
from datetime import date

import pandas as pd

BUY, WATCH, WAIT, TIGHT, NONE, AVOID, EXIT, EARN = (
    "🟢 Buy setup", "🟡 Watch", "🟡 Wait for dip", "🟡 Tight-stop trade",
    "⚪ No action", "🟠 Avoid", "🔴 Exit / avoid", "⚠️ Earnings risk",
)
SIGNAL_ORDER = [BUY, TIGHT, WATCH, WAIT, EARN, NONE, AVOID, EXIT]


def composite(fund: float, tech: float) -> float:
    """-10 to +10: fundamentals scaled to +/-4, technicals to +/-6."""
    return round(fund / 3 * 4 + tech / 5 * 6, 1)


def decide(fund: float, tech: float, next_earnings: date | None, today: date) -> str:
    if next_earnings is not None and 0 <= (next_earnings - today).days <= 7:
        return EARN
    bull, bear = tech >= 2, tech <= -2
    if fund >= 1:
        return BUY if bull else WAIT if bear else WATCH
    if fund <= -1:
        return EXIT if bear else AVOID
    return TIGHT if bull else AVOID if bear else NONE


def add_ranks(df: pd.DataFrame) -> pd.DataFrame:
    """Rank 1 = highest composite, within each category and overall (ties share a rank)."""
    df = df.copy()
    df["rank_overall"] = df["composite"].rank(ascending=False, method="min").astype("Int64")
    df["rank_category"] = (
        df.groupby("category")["composite"].rank(ascending=False, method="min").astype("Int64")
    )
    return df
