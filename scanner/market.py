"""Market mood: read the tide before reading the stocks.

AI stocks move together, so a buy signal in a falling market fails far more often. Four checks,
each +1 (good), 0 (neutral) or -1 (bad):

  Nasdaq-100 trend   QQQ above or below its 200-day average
  Chip sector trend  SMH (semiconductor ETF) above or below its 200-day average
  Fear gauge         VIX under 18 (calm), 18-25 (nervous), over 25 (fearful)
  Breadth            share of our stocks above their 50-day average: over 60% / 40-60% / under 40%

Total +2 or more = risk-on, -2 or less = risk-off, otherwise neutral.
Risk-on allows up to 5 top picks, neutral 3, risk-off none (buy setups still show, but no picks).
"""
import pandas as pd

MOOD_INDEX = ["QQQ", "SMH", "^VIX", "^FTMC", "GBPUSD=X"]
MAX_PICKS = {"risk-on": 5, "neutral": 3, "risk-off": 0}


def _above_200(close: pd.Series | None):
    if close is None or len(close.dropna()) < 200:
        return None, None
    c = close.dropna()
    ma = c.rolling(200).mean().iloc[-1]
    return bool(c.iloc[-1] > ma), round(float(c.iloc[-1] / ma - 1) * 100, 1)


def read(indexes: dict[str, pd.Series], hists: dict[str, pd.DataFrame]) -> dict:
    checks, score = [], 0

    for sym, name in (("QQQ", "Nasdaq-100 (QQQ)"), ("SMH", "Chip sector (SMH)")):
        up, gap = _above_200(indexes.get(sym))
        if up is None:
            checks.append({"label": f"{name} trend", "ok": None, "detail": "no data"})
            continue
        score += 1 if up else -1
        checks.append({"label": f"{name} trend", "ok": up,
                       "detail": f"{gap:+.1f}% vs its 200-day average"})

    vix = indexes.get("^VIX")
    if vix is not None and len(vix.dropna()):
        v = float(vix.dropna().iloc[-1])
        s = 1 if v < 18 else -1 if v > 25 else 0
        score += s
        checks.append({"label": "Fear gauge (VIX)", "ok": True if s > 0 else False if s < 0 else None,
                       "detail": f"{v:.1f}: {'calm' if s > 0 else 'fearful' if s < 0 else 'nervous'}"})
    else:
        checks.append({"label": "Fear gauge (VIX)", "ok": None, "detail": "no data"})

    above = [bool(h["Close"].iloc[-1] > h["sma50"].iloc[-1]) for h in hists.values()
             if pd.notna(h["sma50"].iloc[-1])]
    if above:
        share = sum(above) / len(above)
        s = 1 if share > 0.6 else -1 if share < 0.4 else 0
        score += s
        checks.append({"label": "Breadth (our stocks above their 50-day)", "ok": True if s > 0 else False if s < 0 else None,
                       "detail": f"{share * 100:.0f}% of {len(above)}"})

    up_uk, gap_uk = _above_200(indexes.get("^FTMC"))
    state = "risk-on" if score >= 2 else "risk-off" if score <= -2 else "neutral"
    line = {
        "risk-on": "Risk-on: the AI trade is in an uptrend and the market is calm. Buy signals work best in this setting.",
        "neutral": "Neutral: mixed market signals. Up to 3 top picks, and be choosier than usual.",
        "risk-off": "Risk-off: the market is falling or fearful. Buy signals fail more often here, so top picks are paused. Protect what you hold.",
    }[state]
    return {
        "state": state, "score": score, "line": line, "checks": checks, "max_picks": MAX_PICKS[state],
        "uk_note": (None if up_uk is None else
                    f"FTSE 250 is {'above' if up_uk else 'below'} its 200-day average ({gap_uk:+.1f}%)."),
    }
