"""The core: one broad UCITS ETF, held for the long term.

Why an ETF: the research found that picking stocks inside AI added little over owning the sector
broadly, once hindsight was removed. So the core simply owns the sector: bought straight away,
no dip rules, no profit locks, topped up or trimmed back to its share at the monthly review.

Default: VanEck Semiconductor UCITS ETF, GBP line on the London Stock Exchange (SMGB.L), which can
be held in a UK ISA. To use a different fund, set the optional GitHub secret CORE_ETF to its
Yahoo ticker (and add it to the daily workflow's env), or change ETF below.

Everything else you hold is treated as a swing position and managed by the swing rules.
"""
import os

import pandas as pd

ETF = (os.environ.get("CORE_ETF") or "SMGB.L").strip()
ETF_NAMES = {"SMGB.L": "VanEck Semiconductor UCITS ETF"}
PAIN_WARN = 0.20      # a warning, not a sell: the ETF is 20% or more below its best since you bought


def status(prices: pd.DataFrame | None) -> dict:
    """Public facts about the core ETF for the dashboard."""
    if prices is None or prices.empty:
        return {"ticker": ETF, "name": ETF_NAMES.get(ETF, ETF), "ok": False}
    c = prices["Close"].dropna()
    last = float(c.iloc[-1])
    s200 = float(c.iloc[-200:].mean()) if len(c) >= 200 else None
    hi = float(c.iloc[-252:].max())
    def chg(n):
        return round(last / float(c.iloc[-n - 1]) - 1, 4) if len(c) > n else None
    return {"ticker": ETF, "name": ETF_NAMES.get(ETF, ETF), "ok": True, "close": round(last, 4),
            "currency": "GBP" if ETF.endswith(".L") else "USD", "last_bar": c.index[-1].date().isoformat(),
            "chg_1m": chg(21), "chg_6m": chg(126), "chg_1y": chg(252), "off_high": round(last / hi - 1, 4),
            "above_200d": (last > s200) if s200 else None, "sma200": round(s200, 4) if s200 else None,
            "spark": [round(float(x), 3) for x in c.tail(120)]}


def manage(pf: dict, etf: dict, hists: dict) -> dict:
    """Label each holding core (the ETF) or swing, and give the ETF its long-term line."""
    for h in pf["holdings"]:
        if h["ticker"] == ETF:
            h["sleeve"] = "core"
            h["category"] = "Core ETF"
            h["action"] = "hold"
            hist = hists.get(ETF)
            peak = None
            if hist is not None and len(hist):
                opened = pd.Timestamp(h["opened"]) if h.get("opened") else hist.index[0]
                since = hist[hist.index >= opened]["Close"]
                peak = float(since.max()) if len(since) else None
            off = (h["price"] / peak - 1) if peak else None
            h["headline"] = "Core holding: kept for the long term, reviewed monthly"
            h["reasons"] = ["Owns the AI chip sector broadly instead of betting on a few names.",
                            "No stop and no profit lock: the 40% cap on AI money is what limits the damage in a crash."]
            if off is not None and off <= -PAIN_WARN:
                h["pain_warning"] = True
                h["headline"] = f"Pain warning: {off:.0%} below its best since you bought. Not a sell signal on its own"
            h.pop("stop", None)
        else:
            h["sleeve"] = "swing"
    # rebuild "where your money is" so the ETF shows as the core, not as "Not scanned"
    tot = pf.get("total") or 1
    cats = {}
    for h in pf["holdings"]:
        cats[h.get("category", "Other")] = cats.get(h.get("category", "Other"), 0) + h["value"] / tot
    pf["categories"] = [{"category": c, "weight": round(w, 4)} for c, w in sorted(cats.items(), key=lambda x: -x[1])]
    pf["core_etf"] = etf
    pf["core_value"] = round(sum(h["value"] for h in pf["holdings"] if h.get("sleeve") == "core"), 2)
    pf["swing_value"] = round(sum(h["value"] for h in pf["holdings"] if h.get("sleeve") == "swing"), 2)
    pf["stops"] = {h["ticker"]: h.get("stop") for h in pf["holdings"] if h.get("stop")}
    return pf
