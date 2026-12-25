"""Frozen prospective benchmark for the core: three rules, fixed on the day this first runs, followed
forward with real prices. Nothing here can be tuned after the fact, so it's the clean test that the
backtests can't give (they've been looked at).

Rules (frozen):
  baseline_v1   6-month momentum (skip last month), top 4, equal weight, 200-day trend filter, monthly
  candidate_a   6+12-month blended ranks, top 8, inverse-volatility sizing, trend filter, monthly
  equal_weight  every stock on the scan list, equal weight, monthly

Monthly = every 21 trading days from the start. Trades at today's close with the same costs as the
tests (US 0.2%, UK 0.35% per side). Values in pounds. Public: uses only the public scan list.
Files: data/core_paper.csv (daily values), data/core_paper_state.json (holdings).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

RULES = ("baseline_v1", "candidate_a", "equal_weight")
COST_SIDE = {"US": 0.002, "UK": 0.0035}
CSV, STATE = Path("data/core_paper.csv"), Path("data/core_paper_state.json")


def _targets(rule, hists, markets):
    C = {t: h["Close"].dropna() for t, h in hists.items() if len(h) >= 253}
    if rule == "equal_weight":
        ok = [t for t in hists if len(hists[t]) >= 2]
        return {t: 1 / len(ok) for t in ok} if ok else {}
    rows = []
    for t, c in C.items():
        m6, m12 = c.iloc[-22] / c.iloc[-127] - 1, c.iloc[-22] / c.iloc[-253] - 1
        s200 = c.iloc[-200:].mean()
        vol = c.pct_change().iloc[-63:].std() * np.sqrt(252)
        rows.append({"t": t, "m6": m6, "m12": m12, "trend": c.iloc[-1] > s200, "vol": max(vol, 0.05)})
    d = pd.DataFrame(rows)
    if d.empty:
        return {}
    d = d[d["trend"]]
    if rule == "baseline_v1":
        d = d[d["m6"] > 0].sort_values("m6", ascending=False).head(4)
        return {t: 0.25 for t in d["t"]}
    d = d.assign(score=(d["m6"].rank(pct=True) + d["m12"].rank(pct=True)) / 2)
    d = d[(d["m6"] + d["m12"]) / 2 > 0].sort_values("score", ascending=False).head(8)
    if d.empty:
        return {}
    iv = 1 / d["vol"]
    return {t: float(w) * len(d) / 8 for t, w in zip(d["t"], iv / iv.sum())}     # empty slots stay in cash


def _real_days(d: pd.DataFrame) -> pd.DataFrame:
    """Drop rows recorded on days when no market was open (weekends, Christmas Day, New Year's Day)."""
    t = pd.to_datetime(d["date"])
    return d[(t.dt.dayofweek < 5) & ~t.dt.strftime("%m-%d").isin(["12-25", "01-01"])]


def update(hists: dict, markets: dict, fx: pd.Series | None, today, save: bool = True) -> dict:
    # a day counts once, by the date of the prices used, not by when the scan happened to run
    bars = [h["Close"].dropna().index[-1] for h in hists.values() if len(h["Close"].dropna())]
    if not bars:
        return summary()
    today = pd.Series(bars).mode().iloc[-1].date().isoformat()
    usd = float(fx.dropna().iloc[-1]) if fx is not None and len(fx.dropna()) else 1.27
    px = {t: float(h["Close"].dropna().iloc[-1]) / (usd if markets.get(t) == "US" else 1.0)
          for t, h in hists.items() if len(h["Close"].dropna())}
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    if st and st.get("last", "") >= today:       # no new session since the last record
        return summary()
    first = not st
    if first:
        st = {"start": today, "days": 0, "rules": {r: {"cash": 100.0, "units": {}} for r in RULES}}
    st["days"] = 0 if first else (_real_days(pd.read_csv(CSV))["date"].nunique() if CSV.exists() else st["days"] + 1)
    rebalance = first or st["days"] % 21 == 0
    rows = []
    for r in RULES:
        s = st["rules"][r]
        nav = s["cash"] + sum(u * px.get(t, s.get("last_px", {}).get(t, 0)) for t, u in s["units"].items())
        if rebalance:
            tgt = _targets(r, hists, markets)
            cur = {t: u * px.get(t, 0) for t, u in s["units"].items()}
            cost = sum(abs(tgt.get(t, 0) * nav - cur.get(t, 0)) * COST_SIDE.get(markets.get(t), 0.002)
                       for t in set(tgt) | set(cur))
            nav -= cost
            s["units"] = {t: w * nav / px[t] for t, w in tgt.items() if px.get(t)}
            s["cash"] = nav - sum(u * px[t] for t, u in s["units"].items())
        s["last_px"] = {t: px[t] for t in s["units"] if t in px}
        rows.append({"date": today, "rule": r, "nav": round(nav, 4), "holdings": " ".join(sorted(s["units"]))})
    st["last"] = today
    if save:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps(st))
        pd.DataFrame(rows).to_csv(CSV, mode="a", header=not CSV.exists(), index=False)
    return summary(rows if not save else None)


def summary(extra=None) -> dict:
    if not CSV.exists() and not extra:
        return {}
    d = pd.read_csv(CSV) if CSV.exists() else pd.DataFrame(extra)
    d = _real_days(d)
    if d.empty:
        return {}
    out = {"start": str(d["date"].min()), "days": int(d["date"].nunique()), "rules": {}}
    for r, g in d.groupby("rule"):
        g = g.sort_values("date")
        nav = g["nav"].astype(float)
        out["rules"][r] = {"value": round(float(nav.iloc[-1]), 2), "ret": round(float(nav.iloc[-1] / 100 - 1), 4),
                           # measured from the £100 put in, so the cost of buying in counts too
                           "max_dd": round(float((nav / nav.cummax().clip(lower=100) - 1).min()), 4),
                           "holdings": str(g["holdings"].iloc[-1])}
    return out
