"""Paper trades: every top pick is followed forward with exactly the plan the dashboard shows.

This is the honest live test of the full recommendation, not just the signal:
  - entry at the next session's open, only if it opens at or below the "buy up to" price
    (otherwise it's recorded as a missed fill)
  - exit at the stop, the target or the time limit, whichever comes first (trailing if the plan says so)
  - costs taken off, and the result recorded in R: 1R = the risk planned on the card

Stored in data/paper_trades.csv (public: it only holds the public top picks, never your holdings).
"""
from pathlib import Path

import numpy as np
import pandas as pd

from .research import CEILING_ATR, COSTS

PATH = Path("data/paper_trades.csv")
COLS = ["id", "signal_date", "ticker", "market", "signal_close", "atr", "ceiling", "stop", "target",
        "stop_mult", "target_r", "time_limit", "trailing", "status", "entry_date", "entry",
        "exit_date", "exit", "exit_reason", "ret_net", "r", "days"]


def _load() -> pd.DataFrame:
    if PATH.exists():
        return pd.read_csv(PATH)
    return pd.DataFrame(columns=COLS)


def _advance(t: pd.Series, h: pd.DataFrame, today: pd.Timestamp) -> pd.Series:
    after = h[(h.index > pd.Timestamp(t["signal_date"])) & (h.index <= today)]
    if after.empty:
        return t                                   # next session hasn't happened yet
    d0 = after.iloc[0]
    if t["status"] == "pending":
        if not (t["stop"] < d0["Open"] <= t["ceiling"]):
            t["status"], t["exit_reason"] = "missed", ("opened above the buy-up-to price"
                                                       if d0["Open"] > t["ceiling"] else "opened below the stop")
            t["entry_date"] = str(after.index[0].date())
            return t
        t["status"], t["entry_date"], t["entry"] = "open", str(after.index[0].date()), float(d0["Open"])
    risk = t["signal_close"] - (t["signal_close"] - t["stop_mult"] * t["atr"])
    stop0 = t["signal_close"] - t["stop_mult"] * t["atr"]
    target = t["signal_close"] + t["target_r"] * risk if pd.notna(t["target_r"]) and t["target_r"] else np.inf
    cost = COSTS.get(t["market"], 0.004)
    path = after.iloc[: int(t["time_limit"])]
    peak, stop = t["entry"], stop0
    for i, (d, b) in enumerate(path.iterrows()):
        if str(t["trailing"]).lower() == "true" and i > 0:
            stop = max(stop0, peak - risk)
        if b["Low"] <= stop:
            px, why = min(b["Open"], stop) if i > 0 else stop, "stop"
        elif b["High"] >= target:
            px, why = max(b["Open"], target) if i > 0 else target, "target"
        elif i == int(t["time_limit"]) - 1:
            px, why = b["Close"], "time limit"
        else:
            peak = max(peak, b["Close"])
            continue
        ret = px / t["entry"] - 1 - cost
        t.update({"status": "closed", "exit_date": str(d.date()), "exit": round(float(px), 4), "exit_reason": why,
                  "ret_net": round(float(ret), 4), "r": round(float(ret * t["entry"] / risk), 3), "days": i + 1})
        return t
    last = path.iloc[-1]["Close"]                  # still open: mark to the latest close
    ret = last / t["entry"] - 1 - cost
    t.update({"ret_net": round(float(ret), 4), "r": round(float(ret * t["entry"] / risk), 3),
              "days": len(path), "stop": round(float(stop), 4)})
    return t


def _true_signal_date(t: pd.Series, h: pd.DataFrame) -> pd.Series:
    """A scan can run after midnight or before a session is published. Date the signal by the close it
    was worked out from, so the entry is always the very next session."""
    c = h["Close"][h.index <= pd.Timestamp(t["signal_date"])].tail(4)
    same = c[(c / float(t["signal_close"]) - 1).abs() < 0.0005]
    if len(same) and len(c) and abs(c.iloc[-1] / float(t["signal_close"]) - 1) >= 0.0005:
        t["signal_date"] = same.index[-1].date().isoformat()
    return t


def update(df: pd.DataFrame, hists: dict[str, pd.DataFrame], plan: dict, today, save: bool = True) -> dict:
    book = _load()
    # 1. move existing trades forward
    rows = []
    for _, t in book.iterrows():
        if t["status"] in ("pending", "open") and t["ticker"] in hists:
            if t["status"] == "pending":
                t = _true_signal_date(t.copy(), hists[t["ticker"]])
            t = _advance(t.copy(), hists[t["ticker"]], pd.Timestamp(today))
        rows.append(t)
    book = pd.DataFrame(rows, columns=COLS) if rows else book
    # 2. add today's top picks (one live paper trade per stock at a time)
    live = set(book.loc[book["status"].isin(["pending", "open"]), "ticker"]) if len(book) else set()
    new = []
    for r in df[df["top_pick"]].itertuples():
        if r.ticker in live or f"{r.last_bar}_{r.ticker}" in set(book.get("id", [])):
            continue
        new.append({"id": f"{r.last_bar}_{r.ticker}", "signal_date": r.last_bar, "ticker": r.ticker, "market": r.market,
                    "signal_close": r.close, "atr": r.atr, "ceiling": round(r.close + CEILING_ATR * r.atr, 4),
                    "stop": r.stop, "target": (round(r.close + plan["target_r"] * plan["stop_mult"] * r.atr, 4)
                                               if plan.get("target_r") else None),
                    "stop_mult": plan["stop_mult"], "target_r": plan.get("target_r"),
                    "time_limit": plan["time_limit"], "trailing": bool(plan.get("trailing")), "status": "pending"})
    if new:
        book = pd.concat([book, pd.DataFrame(new)], ignore_index=True)
    if save:
        PATH.parent.mkdir(exist_ok=True)
        book.to_csv(PATH, index=False)
    return summary(book)


def summary(book: pd.DataFrame) -> dict:
    if book.empty:
        return {"signals": 0}
    decided = book[book["status"].isin(["open", "closed", "missed"])]
    closed = book[book["status"] == "closed"]
    out = {
        "signals": int(len(book)), "since": str(book["signal_date"].min()),
        "fill_rate": round(float((decided["status"] != "missed").mean()), 3) if len(decided) else None,
        "missed": int((book["status"] == "missed").sum()),
        "closed": int(len(closed)),
        "open": book[book["status"].isin(["pending", "open"])][
            ["ticker", "signal_date", "status", "entry", "stop", "r", "days"]].fillna("").to_dict("records"),
        "recent": book[book["status"].isin(["closed", "missed"])].tail(8)[
            ["ticker", "signal_date", "status", "exit_reason", "r", "ret_net", "days"]].fillna("").to_dict("records"),
    }
    if len(closed):
        r = closed["r"].astype(float)
        out.update({"win_rate": round(float((r > 0).mean()), 3), "avg_r": round(float(r.mean()), 3),
                    "total_r": round(float(r.sum()), 2),
                    "avg_ret": round(float(closed["ret_net"].astype(float).mean()), 4)})
    return out
