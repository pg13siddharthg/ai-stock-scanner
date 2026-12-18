"""What changed since the previous scan, so the alert leads with news rather than repeats."""
import pandas as pd

from .signals import AVOID, BUY, EARN, EXIT, NONE, TIGHT, WAIT, WATCH

STRENGTH = {BUY: 3, TIGHT: 2, WATCH: 1, WAIT: 1, NONE: 0, EARN: 0, AVOID: -1, EXIT: -2}


def _short(sig: str) -> str:
    return sig.split(" ", 1)[-1] if " " in sig else sig


def compare(df: pd.DataFrame, history_path: str, today: str) -> dict:
    """Compare today's signals with the last earlier scan in history.csv."""
    try:
        h = pd.read_csv(history_path)
    except FileNotFoundError:
        return {"previous": None, "items": []}
    h = h[h["date"] < today]
    if h.empty:
        return {"previous": None, "items": []}
    prev_date = h["date"].max()
    prev = h[h["date"] == prev_date].set_index("ticker")
    prev_top = prev.get("top_pick", pd.Series(False, index=prev.index))
    prev_top = prev_top.fillna(False).astype(str).str.lower().isin(["true", "1"])

    items = []
    for r in df.itertuples():
        t = r.ticker
        if t not in prev.index:
            items.append({"ticker": t, "kind": "new", "text": f"{t} added to the scan ({_short(r.signal)})"})
            continue
        before = prev.at[t, "signal"]
        was_top = bool(prev_top.get(t, False))
        if r.top_pick and not was_top:
            items.append({"ticker": t, "kind": "top_in", "text": f"{t} is a new top pick (was {_short(before)})"})
        elif was_top and not r.top_pick:
            items.append({"ticker": t, "kind": "top_out", "text": f"{t} dropped out of the top picks (now {_short(r.signal)})"})
        if r.signal == before:
            continue
        if r.signal == EARN:
            items.append({"ticker": t, "kind": "earnings", "text": f"{t} reports within a week ({r.next_earnings})"})
            continue
        s0, s1 = STRENGTH.get(before, 0), STRENGTH.get(r.signal, 0)
        if s1 > s0 and s1 >= 2 and not r.top_pick:
            items.append({"ticker": t, "kind": "up", "text": f"{t} upgraded: {_short(before)} → {_short(r.signal)}"})
        elif s1 < s0 and (s1 <= -1 or s0 >= 2) and not was_top:
            items.append({"ticker": t, "kind": "down", "text": f"{t} downgraded: {_short(before)} → {_short(r.signal)}"})
        elif s1 < s0 and s1 <= -1 and was_top:
            items[-1]["text"] = f"{t} dropped out of the top picks, now {_short(r.signal)}"
    order = {"top_in": 0, "up": 1, "top_out": 2, "down": 3, "earnings": 4, "new": 5}
    items.sort(key=lambda i: order[i["kind"]])
    return {"previous": prev_date, "items": items}
