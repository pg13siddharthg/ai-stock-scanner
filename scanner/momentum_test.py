"""Fair momentum test, version 2: how much capital does the core deserve, and how does it survive being wrong?

Run by hand (Actions -> Momentum test). It changes nothing in the scanner. It writes a readable report
(docs/momentum-test.html) and its numbers (data/momentum_test.json).

Design (predefined hypotheses, one change at a time from a baseline):
  Baseline       6-month momentum (skip last month), top 4, equal weight, rebalanced every 21 trading
                 days, 200-day trend filter, bought at once. This is the v1 "core rule".
  Signals        6m | 6m+12m blended ranks | 12-1 month (Fama-French style) | blended, volatility-adjusted
  Entries        at once | staggered (half at once, half on a dip or after 21 days) | dip with a 21-day
                 deadline | dip with no deadline (what the live core does)
  Exits          hold until an exit instead of rebalancing: fade swap only | + trend break | + profit lock |
                 all three (= the live core rule)
  Holdings       4 | 6 | 8 | 12
  Sizing         equal | inverse volatility
  Universe       fair list | fair list with point-in-time AI eligibility (ai_since.csv) | today's list only
  Live core      hold-until-exit + all exits + dip entry with no deadline
  Two candidates chosen on economic grounds before seeing results (see CANDIDATES)
  Winner dependency, core allocation 20-60% (rest in cash, or in equal-weight AI as concurrent exposure),
  walk-forward selection of the signal, rolling 12/24/36-month comparisons, and a bias audit.

Execution: every decision is made at a close and traded at the NEXT close. Costs per side: US 0.2%,
UK 0.35% (half the round trip used in the trade tests), charged on what is traded. All returns in pounds.
"""
import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import data

COST_RT = {"US": 0.004, "UK": 0.007}
EXAMINED = pd.Timestamp("2023-01-01")          # looked at in v1: no longer an untouched holdout
OUT_HTML, OUT_JSON = Path("docs/momentum-test.html"), Path("data/momentum_test.json")
BASE = {"signal": "m6", "n": 4, "build": "rebalance", "exits": (), "entry": "now", "sizing": "equal",
        "trend": True, "universe": "fair"}
CANDIDATES = {
    # chosen for robustness, not returns: more holdings, a blended signal, risk-based sizing
    "Candidate A: blended, 8 stocks, inverse-vol, monthly":
        {"signal": "blend", "n": 8, "sizing": "invvol"},
    "Candidate B: blended, 8 stocks, hold + trend exit, staggered entry":
        {"signal": "blend", "n": 8, "build": "hold", "exits": ("fade", "trend"), "entry": "stagger"},
}
LIVE = {"build": "hold", "exits": ("fade", "trend", "lock"), "entry": "dip_open"}


# ---------------------------------------------------------------- data
def load(demo: bool):
    uni = pd.read_csv("universe.csv")
    if "in_scan" in uni:
        uni = uni[uni["in_scan"].astype(str).str.lower().isin(["true", "1", "yes"])]
    faded = pd.read_csv("faded.csv")
    since = pd.read_csv("ai_since.csv") if Path("ai_since.csv").exists() else pd.DataFrame(columns=["ticker", "ai_since"])
    tick = list(dict.fromkeys(list(uni["ticker"]) + list(faded["ticker"])))
    market = {**dict(zip(uni["ticker"], uni["market"])), **dict(zip(faded["ticker"], faded["market"]))}
    if demo:
        from . import demo as dm
        px = dm.get_prices(tick + ["QQQ", "SMH"])
        fx = pd.Series(1.27, index=px["QQQ"].index)
    else:
        px = data.get_prices(tick + ["QQQ", "SMH", "GBPUSD=X"], period="max")
        px = {t: d[d.index >= "2012-01-01"] for t, d in px.items()}
        fx = px.pop("GBPUSD=X")["Close"] if "GBPUSD=X" in px else None
    idx = px["QQQ"].index
    fx = fx.reindex(idx).ffill().bfill() if fx is not None else pd.Series(1.0, index=idx)
    C = pd.DataFrame({t: px[t]["Close"].reindex(idx).ffill(limit=3) for t in tick if t in px})
    got = list(C.columns)
    usd = [t for t in got if market.get(t) == "US"]
    Cg = C.copy()
    Cg[usd] = C[usd].div(fx, axis=0)
    fs = set(faded["ticker"])
    yrs = dict(zip(since["ticker"], since["ai_since"]))
    return {"C": C, "Cg": Cg, "market": market, "faded": [t for t in got if t in fs],
            "listed": [t for t in got if t not in fs], "missing": [t for t in tick if t not in px],
            "bench": {b: px[b]["Close"].reindex(idx).ffill() / fx for b in ("QQQ", "SMH") if b in px},
            "qqq_local": px["QQQ"]["Close"].reindex(idx).ffill(), "since": yrs,
            "no_since": [t for t in got if t not in yrs]}


class Panel:
    """Everything the simulator needs for a set of stocks, computed once."""
    def __init__(self, D, cols, pit=False):
        self.cols = cols
        C = D["C"][cols]
        self.idx = C.index
        self.C = C.values
        self.R = D["Cg"][cols].pct_change().fillna(0.0).values
        r = C.pct_change()
        self.s20 = C.rolling(20, min_periods=20).mean().values
        self.s50 = C.rolling(50, min_periods=50).mean().values
        self.s200 = C.rolling(200, min_periods=200).mean().values
        self.atr = C.diff().abs().rolling(14, min_periods=14).mean().values          # close-to-close proxy
        self.vol63 = (r.rolling(63, min_periods=40).std() * np.sqrt(252)).values
        self.vol126 = (r.rolling(126, min_periods=80).std() * np.sqrt(252)).values
        d = C.diff()
        up, dn = d.clip(lower=0), -d.clip(upper=0)
        self.rsi = (100 - 100 / (1 + up.ewm(alpha=1 / 14, adjust=False).mean() /
                                 dn.ewm(alpha=1 / 14, adjust=False).mean())).values
        self.chg5 = C.pct_change(5).values
        self.cost = np.array([COST_RT.get(D["market"].get(t), 0.004) / 2 for t in cols])
        years = self.idx.year.values
        if pit:
            since = np.array([D["since"].get(t, 2100) for t in cols])
            self.elig = years[:, None] >= since[None, :]
        else:
            self.elig = np.ones(self.C.shape, bool)

    def dip(self, t, i):
        c, a, b, s200 = self.C[t, i], self.s20[t, i], self.s50[t, i], self.s200[t, i]
        if np.isnan(c) or np.isnan(s200):
            return False
        lo, hi = max(min(a, b) * 0.98, s200), max(a, b) * 1.01
        return bool((lo <= c <= hi) or (self.rsi[t, i] <= 40 and c > s200) or (self.chg5[t, i] <= -0.06 and c > s200))

    def score(self, t, kind):
        C = self.C
        def ret(lb):
            with np.errstate(invalid="ignore", divide="ignore"):
                return C[t - 21] / C[t - lb] - 1
        m6, m12 = ret(126), ret(252)
        if kind == "m6":
            s, ok = m6, m6 > 0
        elif kind == "m12":
            s, ok = m12, m12 > 0
        else:
            def prank(x):
                v = pd.Series(x).rank(pct=True).values
                return v
            s = (prank(m6) + prank(m12)) / 2
            ok = (m6 + m12) / 2 > 0
            if kind == "voladj":
                s = ((m6 + m12) / 2) / self.vol126[t]
        have = ~np.isnan(s) & ~np.isnan(C[t]) & self.elig[t]
        return np.where(have, s, np.nan), have & ok


def simulate(P: Panel, cfg: dict, cost_mult=1.0, start=253, keep_contrib=False):
    cfg = {**BASE, **cfg}
    T, N = P.R.shape
    n, hold, exits = cfg["n"], 21, set(cfg["exits"])
    w = np.zeros(N)
    out, fees = np.zeros(T), np.zeros(T)
    contrib = np.zeros(N)
    entry, peak = np.full(N, np.nan), np.full(N, np.nan)
    trades = {}                     # i -> target weight, executed at the next close
    orders = {}                     # i -> [weight still to buy, deadline index or None]
    turnover = 0.0

    def slot_w(i, picks):
        if cfg["sizing"] == "invvol":
            iv = 1 / np.array([max(P.vol63[t, j], 0.05) if not np.isnan(P.vol63[t, j]) else 0.5 for j in picks])
            return float((1 / max(P.vol63[t, i], 0.05) if not np.isnan(P.vol63[t, i]) else 2.0) / iv.mean() / n)
        return 1.0 / n

    for t in range(start, T):
        daily = w * P.R[t]
        out[t] = daily.sum()
        if keep_contrib:
            contrib += daily
        grow = w * (1 + P.R[t])
        tot = grow.sum() + (1 - w.sum())
        w = grow / tot if tot > 0 else grow
        # 1. execute yesterday's decisions at today's close
        for i, tw in trades.items():
            tr = abs(tw - w[i])
            turnover += tr
            fees[t] += tr * P.cost[i] * cost_mult
            if w[i] == 0 and tw > 0:
                entry[i], peak[i] = P.C[t, i], P.C[t, i]
            w[i] = tw
            if tw == 0:
                entry[i] = peak[i] = np.nan
        trades = {}
        held = np.where(w > 1e-9)[0]
        for i in held:
            if not np.isnan(P.C[t, i]):
                peak[i] = max(peak[i], P.C[t, i]) if not np.isnan(peak[i]) else P.C[t, i]
        # 2. daily exits (decided at this close, traded at the next)
        for i in held:
            c = P.C[t, i]
            if np.isnan(c):
                continue
            if "trend" in exits and not np.isnan(P.s200[t, i]) and c < 0.97 * P.s200[t, i]:
                trades[i] = 0.0
            elif "lock" in exits and not np.isnan(entry[i]):
                g = peak[i] - entry[i]
                if entry[i] > 0 and g / entry[i] >= 0.15:
                    lock = max(entry[i], min(entry[i] + 0.8 * g, peak[i] - 3 * (P.atr[t, i] if not np.isnan(P.atr[t, i]) else 0)))
                    if c <= lock:
                        trades[i] = 0.0
        # 3. open dip orders
        for i in list(orders):
            if i in trades:
                continue
            amt, dl = orders[i]
            if P.dip(t, i) or (dl is not None and t >= dl):
                trades[i] = w[i] + amt
                del orders[i]
        # 4. monthly review
        if (t - start) % hold == 0:
            s, ok = P.score(t, cfg["signal"])
            if cfg["trend"]:
                ok &= ~np.isnan(P.s200[t]) & (P.C[t] > P.s200[t])
            cand = np.where(ok)[0]
            cand = cand[np.argsort(-s[cand])]
            if cfg["build"] == "rebalance":
                picks = list(cand[:n])
                for i in held:
                    if i not in picks:
                        trades[i] = 0.0
                        orders.pop(i, None)
                for i in list(orders):
                    if i not in picks:
                        del orders[i]
                new = [i for i in picks if w[i] <= 1e-9 and i not in orders]
                for i in picks:
                    if i not in new and i not in orders:
                        trades[i] = slot_w(i, picks)           # rebalance existing to target
            else:   # hold until an exit
                master = set(cand[:2 * n])               # like the live master list: unfilled orders lapse if it drops off
                for i in list(orders):
                    if i not in master:
                        del orders[i]
                valid = s[~np.isnan(s)]
                if "fade" in exits and len(valid):
                    for i in held:
                        if i in trades:
                            continue
                        if np.isnan(s[i]) or (valid < s[i]).mean() < 0.33:
                            trades[i] = 0.0
                keep = [i for i in held if i not in trades]
                free = n - len(keep) - len(orders)
                new = [i for i in cand if i not in keep and i not in orders][:max(0, free)]
                picks = keep + new
            for i in new:
                sw = slot_w(i, picks)
                if cfg["entry"] == "now":
                    trades[i] = sw
                elif cfg["entry"] == "stagger":
                    trades[i] = sw / 2
                    orders[i] = [sw / 2, t + 21]
                elif cfg["entry"] == "dip":
                    orders[i] = [sw, t + 21]
                else:                                           # dip_open: no deadline
                    orders[i] = [sw, None]
            if cfg["entry"] == "dip_open" and cfg["build"] == "rebalance":
                pass
    s = pd.Series(out - fees, index=P.idx).iloc[start:]
    s.attrs.update({"turnover": turnover / (len(s) / 252), "cost_drag": fees[start:].sum() / (len(s) / 252)})
    if keep_contrib:
        s.attrs["contrib"] = dict(zip(P.cols, contrib))
    return s


def equal_weight(P: Panel, start=253):
    """Every eligible stock equally, rebalanced every 21 days, same costs."""
    T, N = P.R.shape
    w, out, fees, turnover = np.zeros(N), np.zeros(T), np.zeros(T), 0.0
    pending = None
    for t in range(start, T):
        out[t] = w @ P.R[t]
        grow = w * (1 + P.R[t]); tot = grow.sum() + (1 - w.sum()); w = grow / tot if tot > 0 else grow
        if pending is not None:
            tr = np.abs(pending - w); turnover += tr.sum(); fees[t] = tr @ P.cost; w, pending = pending, None
        if (t - start) % 21 == 0:
            have = ~np.isnan(P.C[t]) & ~np.isnan(P.C[t - 126]) & P.elig[t]
            pending = np.where(have, 1 / max(have.sum(), 1), 0.0)
    s = pd.Series(out - fees, index=P.idx).iloc[start:]
    s.attrs.update({"turnover": turnover / (len(s) / 252), "cost_drag": fees[start:].sum() / (len(s) / 252)})
    return s


# ---------------------------------------------------------------- metrics (all defined in the report)
def metrics(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 120:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(252)
    down = r[r < 0].std() * np.sqrt(252)
    dd = eq / eq.cummax() - 1
    longest = cur = 0
    for u in (dd < -1e-9).values:
        cur = cur + 1 if u else 0
        longest = max(longest, cur)
    mdd = float(dd.min())
    return {"cagr": cagr, "vol": vol, "sharpe": r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else None,
            "sortino": r.mean() * 252 / down if down > 0 else None, "max_dd": mdd,
            "calmar": cagr / abs(mdd) if mdd < 0 else None, "underwater": longest,
            "worst_year": float(((1 + r).groupby(r.index.year).prod() - 1).min()),
            "turnover": r.attrs.get("turnover"), "cost_drag": r.attrs.get("cost_drag")}


def rolling_beat(r: pd.Series, b: pd.Series, months: int):
    """Share of rolling windows (stepped monthly) in which r beat b."""
    x = pd.concat([r, b], axis=1).dropna()
    if len(x) < 21 * months + 21:
        return None
    L = (1 + x).cumprod()
    n = 21 * months
    wins = [(L.iloc[i + n, 0] / L.iloc[i, 0]) > (L.iloc[i + n, 1] / L.iloc[i, 1]) for i in range(0, len(L) - n, 21)]
    return float(np.mean(wins)) if wins else None


def row(name, r, ew, qqq):
    pre, post = r[r.index < EXAMINED], r[r.index >= EXAMINED]
    return {"name": name, "all": metrics(r), "pre": metrics(pre), "post": metrics(post),
            "roll": {m: {"ew": rolling_beat(r, ew, m) if r is not ew else None,
                         "qqq": rolling_beat(r, qqq, m) if qqq is not None and r is not qqq else None}
                     for m in (12, 24, 36)}}


# ---------------------------------------------------------------- bias audit: look-ahead check on random walks
def random_walk_check(seeds=6):
    res = []
    for seed in range(seeds):
        rng = np.random.default_rng(seed)
        idx = pd.bdate_range("2014-01-01", periods=2000)
        C = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.02, (2000, 40)), 0)), index=idx,
                         columns=[f"S{i}" for i in range(40)])
        D = {"C": C, "Cg": C, "market": {c: "US" for c in C}, "since": {}}
        P = Panel(D, list(C))
        a = simulate(P, {"trend": False}, cost_mult=0).mean() * 252
        b = equal_weight(P).mean() * 252 - 0      # equal weight pays tiny costs; close enough for a sign check
        res.append(a - b)
    return {"avg_gap": float(np.mean(res)), "ok": bool(abs(np.mean(res)) < 0.04)}


# ---------------------------------------------------------------- the test
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    D = load(a.demo)
    fair = D["listed"] + D["faded"]
    P = {"fair": Panel(D, fair), "pit": Panel(D, fair, pit=True), "today": Panel(D, D["listed"])}
    ewr = {k: equal_weight(p) for k, p in P.items()}
    qqq = D["bench"]["QQQ"].pct_change().fillna(0).iloc[253:] if "QQQ" in D["bench"] else None
    smh = D["bench"]["SMH"].pct_change().fillna(0).iloc[253:] if "SMH" in D["bench"] else None
    EW = ewr["fair"]

    def run(cfg, **kw):
        cfg = {**BASE, **cfg}
        return simulate(P["pit" if cfg["universe"] == "pit" else "today" if cfg["universe"] == "today" else "fair"], cfg, **kw)

    groups = {}
    def exp(group, label, cfg):
        groups.setdefault(group, []).append(row(label, run(cfg), EW, qqq))

    exp("Benchmarks", "Baseline (v1 core rule)", {})
    for lab, r in (("Equal weight, fair list", EW), ("Equal weight, point-in-time list", ewr["pit"]),
                   ("Equal weight, today's list only", ewr["today"]), ("QQQ", qqq), ("SMH", smh)):
        if r is not None:
            groups["Benchmarks"].append(row(lab, r, EW, qqq))
    for lab, s in (("6 months (baseline)", "m6"), ("6 + 12 months blended", "blend"), ("12 months minus last month", "m12"),
                   ("Blended, volatility-adjusted", "voladj")):
        exp("1. Signal", lab, {"signal": s})
    for lab, e in (("At once (baseline)", "now"), ("Staggered: half now, half on a dip or after 21 days", "stagger"),
                   ("Wait for a dip, 21-day deadline", "dip"), ("Wait for a dip, no deadline (live core)", "dip_open")):
        exp("2. Entry", lab, {"entry": e})
    exp("3. Exits", "Monthly rebalance (baseline)", {})
    for lab, ex in (("Hold until faded (bottom third)", ("fade",)), ("+ trend break", ("fade", "trend")),
                    ("+ profit lock", ("fade", "lock")), ("All three (live core exits)", ("fade", "trend", "lock"))):
        exp("3. Exits", lab, {"build": "hold", "exits": ex})
    for n in (4, 6, 8, 12):
        exp("4. Number of holdings", f"{n} stocks{' (baseline)' if n == 4 else ''}", {"n": n})
    exp("5. Sizing", "Equal (baseline)", {})
    exp("5. Sizing", "Inverse volatility", {"sizing": "invvol"})
    EWp = ewr["pit"]
    def expp(group, label, cfg):
        groups.setdefault(group, []).append(row(label, run({**cfg, "universe": "pit"}), EWp, qqq))
    for lab, s_ in (("6 months", "m6"), ("6 + 12 months blended", "blend"), ("12 months minus last month", "m12"),
                    ("Blended, volatility-adjusted", "voladj")):
        expp("1b. Signal, point-in-time list", lab, {"signal": s_})
    for lab, e in (("At once", "now"), ("Staggered", "stagger"), ("Dip, 21-day deadline", "dip"), ("Dip, no deadline (live core)", "dip_open")):
        expp("2b. Entry, point-in-time list", lab, {"entry": e})
    expp("3b. Exits, point-in-time list", "Monthly rebalance", {})
    for lab, ex in (("Hold until faded", ("fade",)), ("+ trend break", ("fade", "trend")), ("+ profit lock", ("fade", "lock")),
                    ("All three (live core exits)", ("fade", "trend", "lock"))):
        expp("3b. Exits, point-in-time list", lab, {"build": "hold", "exits": ex})
    for n_ in (4, 6, 8, 12):
        expp("4b. Holdings, point-in-time list", f"{n_} stocks", {"n": n_})
    expp("5b. Sizing, point-in-time list", "Equal", {})
    expp("5b. Sizing, point-in-time list", "Inverse volatility", {"sizing": "invvol"})
    expp("7b. Live core, point-in-time list", "Live core rule", LIVE)
    # how much do the judgement-based ai_since years matter? shift them all a year earlier / later
    for shift in (-1, 1):
        Ds = {**D, "since": {t: y + shift for t, y in D["since"].items()}}
        Ps = Panel(Ds, fair, pit=True)
        ews = equal_weight(Ps)
        for lab, cfg in (("Equal weight", None), ("Baseline", {}), ("Candidate A", CANDIDATES["Candidate A: blended, 8 stocks, inverse-vol, monthly"])):
            r_ = ews if cfg is None else simulate(Ps, {**BASE, **cfg})
            groups.setdefault("6b. ai_since years shifted", []).append(row(f"{lab}, years {shift:+d}", r_, ews, qqq))
    exp("6. Universe", "Fair list (baseline)", {})
    exp("6. Universe", "Point-in-time AI eligibility", {"universe": "pit"})
    exp("6. Universe", "Today's list only (survivorship reference)", {"universe": "today"})
    exp("7. Live core and candidates", "Live core rule (hold, all exits, dip entry)", LIVE)
    for lab, c in CANDIDATES.items():
        exp("7. Live core and candidates", lab, c)
        exp("7. Live core and candidates", lab + ", point-in-time", {**c, "universe": "pit"})

    # winner dependency: remove the biggest contributors and rerun (equal weight recomputed without them too)
    winners = {}
    for lab, cfg in (("Baseline", {}), ("Candidate A", CANDIDATES["Candidate A: blended, 8 stocks, inverse-vol, monthly"]),
                     ("Live core", LIVE)):
        base = simulate(P["fair"], {**BASE, **cfg}, keep_contrib=True)
        top = sorted(base.attrs["contrib"].items(), key=lambda x: -x[1])
        res = [{"removed": "none", "cagr": metrics(base)["cagr"], "ew": metrics(EW)["cagr"]}]
        for k in (1, 3, 5):
            drop = {t for t, _ in top[:k]}
            cols = [c for c in fair if c not in drop]
            Pk = Panel(D, cols)
            res.append({"removed": ", ".join(t for t, _ in top[:k]), "cagr": metrics(simulate(Pk, {**BASE, **cfg}))["cagr"],
                        "ew": metrics(equal_weight(Pk))["cagr"]})
        winners[lab] = res

    # allocation: core share of the whole pot, rest in cash or in equal-weight AI (concurrent AI exposure)
    alloc = {}
    for lab, cfg in (("Live core", LIVE), ("Candidate A", CANDIDATES["Candidate A: blended, 8 stocks, inverse-vol, monthly"])):
        core = run(cfg)
        rows_ = []
        for f in (0.2, 0.25, 0.3, 0.4, 0.6):
            for rest, rr in (("cash", 0 * core), ("equal-weight AI", EW.reindex(core.index).fillna(0))):
                m = metrics(f * core + (1 - f) * rr)
                rows_.append({"core": f, "rest": rest, "cagr": m.get("cagr"), "max_dd": m.get("max_dd"),
                              "underwater": m.get("underwater"), "worst_year": m.get("worst_year")})
        alloc[lab] = rows_

    # walk-forward: each year, use the signal with the best Sharpe on all years before it (min 3 years)
    sig = {s: run({"signal": s}) for s in ("m6", "blend", "m12", "voladj")}
    wf, chosen = [], {}
    years = sorted(set(sig["m6"].index.year))
    for y in years:
        past = {s: r[r.index.year < y] for s, r in sig.items()}
        if len(past["m6"]) < 252 * 3:
            continue
        best = max(past, key=lambda s: (past[s].mean() / past[s].std()) if past[s].std() > 0 else -9)
        chosen[y] = best
        wf.append(sig[best][sig[best].index.year == y])
    walk = pd.concat(wf) if wf else pd.Series(dtype=float)
    walk_row = row("Walk-forward (signal re-chosen each year)", walk, EW.reindex(walk.index), qqq.reindex(walk.index) if qqq is not None else None) if len(walk) else None
    ew_wf = metrics(EW.reindex(walk.index)) if len(walk) else {}

    audit = {
        "look_ahead": random_walk_check(),
        "execution": "Decisions at a close, traded at the next close (one day late on purpose).",
        "currency": "US returns converted to pounds with GBP/USD daily; costs include FX fees.",
        "corporate_actions": "Prices are Yahoo's split- and dividend-adjusted series (auto_adjust). Mergers and "
                             "spin-offs aren't modelled; a stock that stops trading is held at its last price for 3 days, then dropped.",
        "survivorship": f"{len(D['faded'])} faded AI names added. Delisted and taken-over companies are missing; "
                        "their effect could go either way (failures pull returns down, takeover premiums push them up).",
        "point_in_time": "ai_since.csv gives the year each stock would reasonably have counted as an AI investment. "
                         "These years are judgement, not data: edit the file and rerun to challenge them.",
        "examined_period": "2023 onwards was examined in v1, so results there are exploratory, not a clean holdout.",
        "missing": D["missing"], "no_since": D["no_since"],
    }
    res = {"run": date.today().isoformat(), "demo": a.demo, "period": [str(EW.index[0].date()), str(EW.index[-1].date())],
           "groups": groups, "winners": winners, "alloc": alloc, "walk": walk_row, "walk_ew": ew_wf,
           "walk_chosen": {int(k): v for k, v in chosen.items()}, "audit": audit, "faded": D["faded"]}
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(res, indent=1, default=lambda o: None if o is None else float(o)))
    OUT_HTML.write_text(report(res))
    print("Done:", OUT_HTML)
    # exposure research (point-in-time list), on the same data
    from . import exposure_test as xt
    if qqq is not None or a.demo:
        X = xt.run(D, P, D["qqq_local"])
        X.update({"run": res["run"], "demo": a.demo})
        # saved inside the momentum test's own files, so the existing workflow commits it as is
        res["exposure"] = X
        OUT_JSON.write_text(json.dumps(res, indent=1, default=lambda o: None if o is None else float(o)))
        page = xt.report(X)
        body = page[page.index("<h1>"):]
        OUT_HTML.write_text(report(res) + "<hr style='margin:40px 0'>" + body.replace("<h1>Exposure research</h1>", "<h1 id=exposure>Part 2: exposure research</h1>"))
        print("Done: exposure research added to", OUT_HTML)


# ---------------------------------------------------------------- report page
def report(R):
    P = lambda v, d=1: "—" if v is None else f"{v * 100:+.{d}f}%"
    A = lambda v, d=0: "—" if v is None else f"{v * 100:.{d}f}%"
    F = lambda v, d=2: "—" if v is None else f"{v:.{d}f}"

    def table(head, body):
        return "<div class=s><table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in body) + "</table></div>"

    def gtable(rows):
        body = []
        for x in rows:
            a, pre, post, rl = x["all"], x["pre"], x["post"], x["roll"]
            body.append([x["name"], P(a.get("cagr")), P(pre.get("cagr")), P(post.get("cagr")), A(a.get("max_dd")),
                         f"{a.get('underwater', '—')}d", F(a.get("sharpe")), F(a.get("sortino")), F(a.get("calmar")),
                         P(a.get("worst_year"), 0), F(a.get("turnover"), 1), A(a.get("cost_drag"), 1),
                         A(rl[12]["ew"]), A(rl[36]["ew"]), A(rl[36]["qqq"])])
        return table(["", "Per year", "Before 2023", "2023+ (examined)", "Max drawdown", "Longest under water", "Sharpe",
                      "Sortino", "Calmar", "Worst year", "Turnover / yr", "Cost drag / yr", "Beats EW 12m", "Beats EW 36m",
                      "Beats QQQ 36m"], body)

    sections = "".join(f"<h2>{g}</h2>{gtable(rows)}" for g, rows in R["groups"].items())
    win = "".join(f"<h3>{k}</h3>" + table(["Removed (biggest contributors)", "Strategy / yr", "Equal weight without them / yr", "Edge"],
                  [[x["removed"], P(x["cagr"]), P(x["ew"]), P((x["cagr"] or 0) - (x["ew"] or 0))] for x in v]) for k, v in R["winners"].items())
    al = "".join(f"<h3>{k}</h3>" + table(["Core share", "Rest in", "Per year", "Max drawdown", "Longest under water", "Worst year"],
                 [[A(x["core"]), x["rest"], P(x["cagr"]), A(x["max_dd"]), f"{x['underwater']}d", P(x["worst_year"], 0)] for x in v]) for k, v in R["alloc"].items())
    w = R["walk"]
    wf = (table(["", "Per year", "Max drawdown", "Sharpe", "Beats EW 12m"],
                [[w["name"], P(w["all"].get("cagr")), A(w["all"].get("max_dd")), F(w["all"].get("sharpe")), A(w["roll"][12]["ew"])],
                 ["Equal weight, same years", P(R["walk_ew"].get("cagr")), A(R["walk_ew"].get("max_dd")), F(R["walk_ew"].get("sharpe")), "—"]])
          + f"<p class=ft>Signal chosen each year: {', '.join(f'{y}: {s}' for y, s in R['walk_chosen'].items())}</p>") if w else "<p>Not enough history.</p>"
    au = R["audit"]
    lk = au["look_ahead"]
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Momentum test v2</title>
<style>body{{font:15px/1.5 -apple-system,Segoe UI,Arial;max-width:1100px;margin:24px auto;padding:0 14px;color:#1b2a2c}}
.s{{overflow-x:auto}}table{{border-collapse:collapse;font-size:12.5px;margin:6px 0 16px}}
th,td{{border-bottom:1px solid #e2e6e4;padding:5px 7px;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}
th{{color:#5d6d6f;font-weight:600}}h2{{margin-top:28px;font-size:18px}}h3{{font-size:15px;margin:14px 0 2px}}.ft{{color:#5d6d6f;font-size:13px}}</style>
<h1>Momentum test v2</h1>
<p class=ft>Run {R['run']}{' · DEMO DATA, not real' if R['demo'] else ''} · {R['period'][0]} to {R['period'][1]} · pounds, after costs.
Each section changes one thing from the baseline (6-month momentum, top 4, equal weight, monthly, trend filter, bought at once).</p>
{sections}
<h2>8. Winner dependency</h2><p class=ft>Does the edge over equal weight survive without the stocks that contributed most?</p>{win}
<h2>9. How much of the pot should be core?</h2><p class=ft>Rest in cash = best case. Rest in equal-weight AI = a stand-in for swing trades in the same stocks falling at the same time.</p>{al}
<h2>10. Walk-forward</h2><p class=ft>Each year uses only the signal that looked best on the years before it, so no future knowledge is used.</p>{wf}
<h2>11. Bias audit</h2>
<ul class=ft>
<li><b>Look-ahead check:</b> on random price paths with no momentum, the baseline vs equal weight gap averaged {P(lk['avg_gap'])} a year ({'passes: no sign of using future data' if lk['ok'] else 'CHECK: gap larger than noise'}).</li>
<li><b>Execution timing:</b> {au['execution']}</li><li><b>Currency:</b> {au['currency']}</li>
<li><b>Corporate actions:</b> {au['corporate_actions']}</li><li><b>Survivorship:</b> {au['survivorship']}</li>
<li><b>Point-in-time universe:</b> {au['point_in_time']}</li><li><b>2023+:</b> {au['examined_period']}</li>
<li>Couldn't fetch: {', '.join(au['missing']) or 'none'}. No AI-since year: {', '.join(au['no_since']) or 'none'}.</li></ul>
<h2>Definitions</h2><ul class=ft>
<li><b>Per year</b>: compound annual growth rate. <b>Max drawdown</b>: biggest fall from a peak. <b>Longest under water</b>: most trading days spent below a previous peak.</li>
<li><b>Sharpe</b>: average daily return ÷ its volatility, annualised, no risk-free rate. <b>Sortino</b>: the same but only counting falls as risk. <b>Calmar</b>: per-year return ÷ max drawdown.</li>
<li><b>Turnover</b>: share of the portfolio traded per year (2.0 = twice). <b>Cost drag</b>: return lost to costs per year.</li>
<li><b>Beats EW 12m/36m</b>: share of rolling 12- or 36-month periods (stepped monthly) in which it beat equal weight of the fair list.</li></ul>
"""


if __name__ == "__main__":
    main()
