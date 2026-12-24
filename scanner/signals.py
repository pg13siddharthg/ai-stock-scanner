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


MAX_TOP_PICKS = 5


OFF = "switched off: the rule audit found it hurts results"


def quality_checks(r: dict, rules: dict | None = None) -> list[dict]:
    """The checklist a buy setup has to pass to become a top pick.

    ok is True (pass), False (fail) or None (not enough data, or switched off by the audit:
    neither blocks a pick).
    """
    rules = rules or {}
    ext = r["close"] / r["sma20"] - 1 if r.get("sma20") else None
    # per-stock evidence: how the plan shown on the card did on this stock's own past setups,
    # traded realistically (next-day entry, missed fills, costs)
    ev = r.get("evidence") or {}
    has_edge = None
    if ev.get("trades", 0) >= 15:
        has_edge = ev["avg_r"] >= 0
    return [
        {"label": "Fundamentals clearly positive (fund score +1.5 or more)",
         "ok": r["fund_score"] >= 1.5, "detail": f"{r['fund_score']:+}"},
        {"label": "Technicals clearly bullish (tech score +3 or more)",
         "ok": (r["tech_score"] >= 3) if rules.get("strong_chart", True) else None,
         "detail": f"{r['tech_score']:+}" if rules.get("strong_chart", True) else OFF},
        {"label": "Not overbought (RSI under 75)",
         "ok": (r["rsi"] < 75) if rules.get("not_overbought", True) else None,
         "detail": f"RSI {r['rsi']:.0f}" if rules.get("not_overbought", True) else OFF},
        {"label": "Not stretched (within 10% of its 20-day average)",
         "ok": (None if ext is None else ext <= 0.10) if rules.get("not_stretched", True) else None,
         "detail": ("" if ext is None else f"{ext * 100:+.1f}% vs 20DMA") if rules.get("not_stretched", True) else OFF},
        {"label": "This plan hasn't lost money on this stock's past setups (after costs)",
         "ok": has_edge,
         "detail": (f"{ev['trades']} past trades, average {ev['avg_r']:+.2f}R"
                    if has_edge is not None else f"not enough history ({ev.get('trades', 0)} past trades)")},
        {"label": "Enough analyst coverage to trust the fundamentals",
         "ok": r["fund_inputs"] >= 3, "detail": f"{r['fund_inputs']} of 5 inputs found"},
        {"label": "No earnings in the next 7 days",
         "ok": r["signal"] != EARN,
         "detail": (pd.Timestamp(r["next_earnings"]).strftime("%-d %b")
                    if r.get("next_earnings") else "none known")},
    ]


MAX_PER_CATEGORY = 2  # stops five picks being one bet (e.g. five chip stocks)


def apply_quality_gate(df: pd.DataFrame, max_picks: int = MAX_TOP_PICKS, rules: dict | None = None,
                       pause_reason: str = "") -> pd.DataFrame:
    """A buy setup that fails any check drops to Watch. The best few that pass are top picks."""
    rules = rules or {}
    cat_cap = MAX_PER_CATEGORY if rules.get("category_cap", True) else 99
    df = df.copy()
    df["checks"] = [quality_checks(r, rules) for r in df.to_dict("records")]
    passed = df["checks"].map(lambda cs: all(c["ok"] is not False for c in cs))
    failed_buy = (df["signal"] == BUY) & ~passed
    df["gate_note"] = ""
    df.loc[failed_buy, "gate_note"] = "Buy setup on the grid, but failed a quality check"
    # Option 3: if the ONLY thing stopping a buy is being stretched, say what price would fix it
    STRETCH = "Not stretched (within 10% of its 20-day average)"
    only_stretch = df["checks"].map(lambda cs: [c["label"] for c in cs if c["ok"] is False] == [STRETCH])
    near = failed_buy & only_stretch
    df["buy_below"] = None
    df.loc[near, "buy_below"] = (df.loc[near, "sma20"] * 1.10).round(2)
    df.loc[near, "gate_note"] = [f"Strong, but stretched: it passes every check below {b:g}" for b in df.loc[near, "buy_below"]]
    df.loc[failed_buy, "signal"] = WATCH
    df["top_pick"] = False
    chosen, per_cat = [], {}
    for i, r in df[df["signal"] == BUY].sort_values("composite", ascending=False).iterrows():
        if len(chosen) >= max_picks:
            break
        if per_cat.get(r["category"], 0) >= cat_cap:
            df.at[i, "gate_note"] = f"Passed every check, but its category already has {cat_cap} top picks"
            continue
        per_cat[r["category"]] = per_cat.get(r["category"], 0) + 1
        chosen.append(i)
    df.loc[chosen, "top_pick"] = True
    if max_picks == 0:
        df.loc[df["signal"] == BUY, "gate_note"] = f"Passed every check, but top picks are paused: {pause_reason or 'the market is risk-off'}"
    return df


def add_ranks(df: pd.DataFrame) -> pd.DataFrame:
    """Rank 1 = highest composite, within each category and overall (ties share a rank)."""
    df = df.copy()
    df["rank_overall"] = df["composite"].rank(ascending=False, method="min").astype("Int64")
    df["rank_category"] = (
        df.groupby("category")["composite"].rank(ascending=False, method="min").astype("Int64")
    )
    return df
