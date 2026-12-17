"""Fundamental score from -3 to +3.

Built from the inputs that tend to move prices over days and weeks, not long-term value:

  Estimate revisions   up to +/-1    analysts raising or cutting EPS forecasts
  Earnings surprise    up to +/-1    beat or miss last quarter
  Rating changes       up to +/-1    upgrades vs downgrades in the last 30 days
  Target upside        up to +/-0.5  room to the average analyst target (below it = stretched)
  Insider buying       up to +/-0.5  net insider purchases over 6 months

The raw inputs are collected in data.py. Any input that is missing scores 0, so a stock
with thin analyst coverage (common for smaller UK names) is not punished, just less certain.
"""
import math


def _num(x):
    try:
        x = float(x)
        return None if math.isnan(x) else x
    except (TypeError, ValueError):
        return None


def score(f: dict) -> tuple[float, list[str], int]:
    """Return (score, reasons, number of inputs found)."""
    total, reasons, found = 0.0, [], 0

    # 1. Estimate revisions
    up, down = _num(f.get("eps_rev_up30")), _num(f.get("eps_rev_down30"))
    chg = _num(f.get("eps_trend_change_pct"))
    if up is not None or down is not None or chg is not None:
        found += 1
        s = 0.0
        net = (up or 0) - (down or 0)
        s += 0.5 if net > 0 else -0.5 if net < 0 else 0
        if chg is not None:
            s += 0.5 if chg > 2 else -0.5 if chg < -2 else 0
        total += s
        if s > 0:
            reasons.append("EPS estimates rising")
        elif s < 0:
            reasons.append("EPS estimates being cut")

    # 2. Last earnings surprise
    sp = _num(f.get("last_surprise_pct"))
    if sp is not None:
        found += 1
        s = 1.0 if sp > 5 else 0.5 if sp > 0 else -1.0 if sp < -5 else -0.5 if sp < 0 else 0
        total += s
        reasons.append(f"last quarter {'beat' if sp >= 0 else 'missed'} by {abs(sp):.0f}%")

    # 3. Analyst rating changes
    ups, downs = _num(f.get("upgrades30")), _num(f.get("downgrades30"))
    if ups is not None or downs is not None:
        found += 1
        net = (ups or 0) - (downs or 0)
        s = 1.0 if net >= 2 else 0.5 if net == 1 else -1.0 if net <= -2 else -0.5 if net == -1 else 0
        total += s
        if net:
            reasons.append(f"{int(ups or 0)} upgrades / {int(downs or 0)} downgrades (30d)")

    # 4. Upside to analyst target
    tu = _num(f.get("target_upside_pct"))
    if tu is not None:
        found += 1
        s = 0.5 if tu > 20 else -0.5 if tu < 0 else 0
        total += s
        if s:
            reasons.append(f"{tu:+.0f}% to analyst target")

    # 5. Insider buying
    ins = _num(f.get("insider_net_pct_6m"))
    if ins is not None:
        found += 1
        s = 0.5 if ins > 1 else -0.5 if ins < -10 else 0
        total += s
        if s > 0:
            reasons.append("insiders buying")
        elif s < 0:
            reasons.append("heavy insider selling")

    return round(max(-3.0, min(3.0, total)), 1), reasons, found
