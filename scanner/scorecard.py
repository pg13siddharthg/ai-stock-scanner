"""The live scorecard: how did the scanner's own calls actually do?

Reads data/history.csv (every day's scores and signals) and today's price histories, and for each
past call looks up the return 5 and 10 trading days later. Each group of calls is compared with the
average stock in the list over the same days, so a rising market doesn't flatter the results.

This is also how the fundamental side learns: free data has no history of analyst estimates, so the
only honest test of the fundamental score is whether it lined up with what happened next, live.
"""
import numpy as np
import pandas as pd

from .signals import AVOID, BUY, EXIT, TIGHT, WAIT, WATCH

GROUPS = [
    ("⭐ Top picks", lambda h: h["top_pick"]),
    ("🟢 Other buy setups", lambda h: (h["signal"] == BUY) & ~h["top_pick"]),
    ("🟡 Watch / tight-stop / wait", lambda h: h["signal"].isin([WATCH, TIGHT, WAIT])),
    ("🟠🔴 Avoid / exit", lambda h: h["signal"].isin([AVOID, EXIT])),
]
MIN_DAYS_FOR_FUND = 40  # distinct scan days with a 10-day result before judging the fundamental score


def _forward(prices: dict[str, pd.DataFrame], ticker: str, day: str, n: int):
    df = prices.get(ticker)
    if df is None:
        return None
    idx = df.index.searchsorted(pd.Timestamp(day))
    if idx >= len(df) or idx + n >= len(df):
        return None
    return float(df["Close"].iloc[idx + n] / df["Close"].iloc[idx] - 1)


def build(history_path: str, prices: dict[str, pd.DataFrame]) -> dict:
    try:
        h = pd.read_csv(history_path)
    except FileNotFoundError:
        return {"days": 0}
    if h.empty:
        return {"days": 0}
    h["top_pick"] = h.get("top_pick", False)
    h["top_pick"] = h["top_pick"].fillna(False).astype(str).str.lower().isin(["true", "1"])
    for n in (5, 10):
        h[f"r{n}"] = [_forward(prices, t, d, n) for t, d in zip(h["ticker"], h["date"])]
        h[f"x{n}"] = h[f"r{n}"] - h.groupby("date")[f"r{n}"].transform("mean")

    out = {"days": int(h["date"].nunique()), "since": str(h["date"].min()),
           "days_scored": int(h.dropna(subset=["r10"])["date"].nunique()), "groups": []}
    for name, rule in GROUPS:
        g = h[rule(h)]
        row = {"group": name, "calls": int(len(g))}
        for n in (5, 10):
            done = g.dropna(subset=[f"r{n}"])
            row[f"n{n}"] = int(len(done))
            if len(done):
                row[f"avg{n}"] = round(float(done[f"r{n}"].mean()) * 100, 2)
                row[f"vs{n}"] = round(float(done[f"x{n}"].mean()) * 100, 2)
                row[f"hit{n}"] = round(float((done[f"x{n}"] > 0).mean()) * 100, 0)
        out["groups"].append(row)

    # does a higher fundamental score line up with better 10-day results? (rank correlation per day)
    done = h.dropna(subset=["x10", "fund_score"])
    if done["date"].nunique() >= MIN_DAYS_FOR_FUND:
        ics = [g["fund_score"].rank().corr(g["x10"].rank()) for _, g in done.groupby("date") if len(g) >= 10]
        ics = [x for x in ics if pd.notna(x)]
        if ics:
            out["fund_ic"] = round(float(np.mean(ics)), 3)
            out["fund_ic_positive_days"] = round(float(np.mean([x > 0 for x in ics])) * 100, 0)
    return out
