"""Testing the scanner's own rules against history: signal health, rule audit and trade plan test.

Everything here replays up to ~10 years of daily data for every stock. Nothing is taken on faith:

1. SIGNAL HEALTH (daily). Over the last ~3 months, did the stocks with the best chart scores
   beat the average stock in the list over the following 10 days? Working / weak / failing.
   When chart signals have been failing lately, top picks pause.

2. RULE AUDIT (monthly). Each rule is replayed with and without it, on the same days:
   strong-chart threshold, not overbought, not stretched, max 2 per category, market mood caps,
   and the signal-health pause itself. A rule only earns its place if it helps on average AND in
   most years. A rule that hurts is switched off automatically. Rules that need data free sources
   don't have historically (analyst estimates, past earnings dates) are listed as untested.

3. TRADE PLAN TEST (monthly). Complete trades are replayed: buy at the close, sell at the stop,
   the target or after a time limit, whichever comes first. 36 combinations of stop, target and
   time limit are compared on the older years; the best one is then checked on the last two years
   it never saw, and only replaces the current plan if it does at least as well there.

Every figure is "per 10 trading days, compared with the average stock in the list" unless it says
otherwise. That comparison matters: the list is today's AI winners, so in hindsight almost anything
looks good. Measuring against the list's own average removes most of that bias.
"""
import logging

import numpy as np
import pandas as pd

from .technical import PARTS

log = logging.getLogger("scanner")

HORIZON = 10
TOP_N = 5
BASE_MIN_SCORE = 2.0
HEALTH_DAYS = 63                     # ~3 months
HEALTH_WORKING, HEALTH_FAILING = 0.005, -0.005
HEALTH_CAP = {"working": 5, "weak": 3, "failing": 0}
ROUND_STEP = 5                       # sample a round every 5 trading days for the audit
HELPS = 0.0015                       # +0.15% per 10 days, and better in at least 60% of years

DEFAULT_PLAN = {"stop_mult": 2.0, "target_r": 2.0, "time_limit": 15, "trailing": False}
GRID_STOP = [1.5, 2.0, 2.5, 3.0]
GRID_TARGET = [1.5, 2.0, 3.0, None]   # None = no target: let winners run until the stop or time limit
GRID_TRAIL = [False, True]
GRID_TIME = [10, 15, 20]
TEST_DAYS = 504                      # last ~2 years are kept unseen for the trade plan check

AUDITED = {
    "strong_chart": "Technicals clearly bullish (tech score +3 or more)",
    "not_overbought": "Not overbought (RSI under 75)",
    "not_stretched": "Not stretched (within 10% of its 20-day average)",
    "category_cap": "No more than 2 top picks from one category",
    "market_mood": "Fewer picks when the market mood is neutral or risk-off",
    "health_pause": "Pause picks when chart signals have been failing lately",
}
UNTESTED = {
    "fundamentals": "Fundamentals clearly positive: free data has no history of analyst estimates (being collected weekly now)",
    "coverage": "Enough analyst coverage: same reason",
    "earnings": "No earnings in the next 7 days: free data has no history of past earnings dates",
    "past_setups": "Past setups like this worked for this stock: per-stock check, not yet replayed",
}


# ---------- the replay frame ----------

def build_frame(hists: dict[str, pd.DataFrame], weights: dict, categories: dict[str, str]) -> pd.DataFrame:
    frames = []
    for t, h in hists.items():
        d = h[PARTS + ["rsi", "Close", "sma20"]].copy()
        d["score"] = sum(h[p] * weights.get(p, 1.0) for p in PARTS)
        d["fwd"] = h["Close"].shift(-HORIZON) / h["Close"] - 1
        d["ext"] = h["Close"] / h["sma20"] - 1
        d["ticker"], d["category"] = t, categories.get(t, "")
        frames.append(d.dropna(subset=PARTS + ["rsi", "sma20"]))
    f = pd.concat(frames).rename_axis("date").reset_index()
    n = f.groupby("date")["ticker"].transform("count")
    f = f[n >= 10].copy()
    f["excess"] = f["fwd"] - f.groupby("date")["fwd"].transform("mean")
    return f.sort_values(["date", "score"], ascending=[True, False]).reset_index(drop=True)


def pick(f: pd.DataFrame, rules: dict, caps: pd.Series | None = None) -> pd.DataFrame:
    """Vectorised version of the scanner's pick logic, for every day at once."""
    g = f[f["score"] >= (3.0 if rules.get("strong_chart") else BASE_MIN_SCORE)]
    if rules.get("not_overbought"):
        g = g[g["rsi"] < 75]
    if rules.get("not_stretched"):
        g = g[g["ext"] <= 0.10]
    if rules.get("category_cap"):
        g = g[g.groupby(["date", "category"]).cumcount() < 2]
    rank = g.groupby("date").cumcount()
    limit = TOP_N if caps is None else g["date"].map(caps).fillna(TOP_N)
    return g[rank < limit]


def round_excess(f: pd.DataFrame, picks: pd.DataFrame, dates) -> pd.Series:
    """Average excess of the picks on each date; 0 when nothing was picked (stood aside)."""
    per = picks.dropna(subset=["excess"]).groupby("date")["excess"].mean()
    return per.reindex(dates).fillna(0.0)


# ---------- 1. signal health ----------

def daily_base_excess(f: pd.DataFrame) -> pd.Series:
    known = f.dropna(subset=["excess"])
    dates = np.sort(known["date"].unique())
    return round_excess(known, pick(known, {}), dates)


def health(f: pd.DataFrame) -> dict:
    daily = daily_base_excess(f)
    if len(daily) < HEALTH_DAYS:
        return {"state": "unknown", "edge": None, "series": []}
    recent = float(daily.tail(HEALTH_DAYS).mean())
    year = float(daily.tail(252).mean())
    state = "working" if recent > HEALTH_WORKING else "failing" if recent < HEALTH_FAILING else "weak"
    roll = daily.rolling(HEALTH_DAYS).mean().tail(252).iloc[::5].dropna()
    return {
        "state": state, "edge": round(recent, 4), "edge_year": round(year, 4), "cap": HEALTH_CAP[state],
        "through": str(pd.Timestamp(daily.index[-1]).date()),
        "series": [[str(pd.Timestamp(d).date()), round(float(v), 4)] for d, v in roll.items()],
        "line": {
            "working": "Chart signals have been working lately: the strongest charts beat the average stock.",
            "weak": "Chart signals have been weak lately: the strongest charts did about as well as the average stock. Fewer top picks.",
            "failing": "Chart signals have been failing lately: the strongest charts did worse than the average stock. Top picks are paused.",
        }[state],
    }


def trailing_health_caps(f: pd.DataFrame) -> pd.Series:
    """For each past day, what the health check would have said then (using only results known then)."""
    daily = daily_base_excess(f)
    known_then = daily.rolling(HEALTH_DAYS).mean().shift(HORIZON)  # 10-day results arrive 10 days later
    state = np.where(known_then > HEALTH_WORKING, 5, np.where(known_then < HEALTH_FAILING, 0, 3))
    s = pd.Series(state, index=daily.index)
    return s[known_then.notna()]


# ---------- 2. rule audit ----------

def audit(f: pd.DataFrame, indexes: dict[str, pd.Series], breadth: pd.Series) -> dict:
    known = f.dropna(subset=["excess"])
    all_dates = np.sort(known["date"].unique())
    dates = all_dates[::ROUND_STEP]
    sample = known[known["date"].isin(dates)]

    mood = _mood_series(indexes, pd.DatetimeIndex(dates), breadth)
    health_caps = trailing_health_caps(f).reindex(pd.DatetimeIndex(dates))
    years = pd.DatetimeIndex(dates).year

    def run(rules, caps=None):
        ex = round_excess(sample, pick(sample, rules, caps), dates)
        return ex

    base = run({})
    out = {"period": f"{pd.Timestamp(dates[0]).date()} to {pd.Timestamp(dates[-1]).date()}",
           "rounds": int(len(dates)), "base_edge": round(float(base.mean()), 4),
           "base_invested": round(float((round_excess(sample, pick(sample, {}), dates) != 0).mean()), 3),
           "rules": {}, "untested": UNTESTED}
    for key, label in AUDITED.items():
        if key == "market_mood":
            ex = run({}, mood)
        elif key == "health_pause":
            caps = health_caps.dropna()
            ex = run({}, caps.reindex(pd.DatetimeIndex(dates)).fillna(TOP_N))
        else:
            ex = run({key: True})
        diff = ex - base
        by_year = diff.groupby(years).mean()
        by_year = by_year[pd.Series(years).value_counts().sort_index().reindex(by_year.index) >= 10]
        better = float((by_year > 0).mean()) if len(by_year) else 0.0
        worse = float((by_year < 0).mean()) if len(by_year) else 0.0
        d = float(diff.mean())
        verdict = ("helps" if d > HELPS and better >= 0.6 else
                   "hurts" if d < -HELPS and worse >= 0.6 else "no clear effect")
        out["rules"][key] = {
            "label": label, "verdict": verdict, "effect": round(d, 4),
            "years_better": int((by_year > 0).sum()), "years": int(len(by_year)),
            "with_rule": round(float(ex.mean()), 4),
            "invested": round(float((ex != 0).mean()), 3),
        }
    return out


def _mood_series(indexes, dates: pd.DatetimeIndex, breadth: pd.Series) -> pd.Series:
    score = pd.Series(0, index=dates, dtype=float)
    for sym in ("QQQ", "SMH"):
        c = indexes.get(sym)
        if c is None or len(c.dropna()) < 250:
            continue
        c = c.dropna()
        c.index = pd.to_datetime(c.index)
        up = (c > c.rolling(200).mean()).astype(float).reindex(dates, method="ffill")
        score += up.map(lambda x: 1 if x == 1 else -1 if x == 0 else 0)
    vix = indexes.get("^VIX")
    if vix is not None and len(vix.dropna()):
        v = vix.dropna()
        v.index = pd.to_datetime(v.index)
        v = v.reindex(dates, method="ffill")
        score += np.where(v < 18, 1, np.where(v > 25, -1, 0))
    b = breadth.reindex(dates, method="ffill")
    score += np.where(b > 0.6, 1, np.where(b < 0.4, -1, 0))
    return score.map(lambda s: 5 if s >= 2 else 0 if s <= -2 else 3)


def breadth_series(hists: dict[str, pd.DataFrame]) -> pd.Series:
    above = pd.concat({t: (h["Close"] > h["sma50"]).where(h["sma50"].notna()) for t, h in hists.items()}, axis=1)
    return above.mean(axis=1, skipna=True)


# ---------- 3. trade plan test ----------

def list_index(hists: dict[str, pd.DataFrame]) -> pd.Series:
    """An equal-weight index of the whole list, to judge each trade against."""
    rets = pd.concat({t: h["Close"].pct_change() for t, h in hists.items()}, axis=1)
    return (1 + rets.mean(axis=1, skipna=True).fillna(0)).cumprod()


def _paths(hists: dict[str, pd.DataFrame], entries: pd.DataFrame, max_days: int, idx: pd.Series):
    """For each entry: entry close, ATR, the next max_days of open/high/low/close,
    and the list index on the same days."""
    n = len(entries)
    O = np.full((n, max_days), np.nan); H = O.copy(); L = O.copy(); C = O.copy(); U = O.copy()
    c0 = np.empty(n); a0 = np.empty(n); u0 = np.empty(n)
    for i, (t, d) in enumerate(zip(entries["ticker"], entries["date"])):
        h = hists[t]
        k = h.index.get_loc(d)
        c0[i], a0[i] = h["Close"].iloc[k], h["atr"].iloc[k]
        u0[i] = idx.asof(d)
        nxt = h.iloc[k + 1:k + 1 + max_days]
        m = len(nxt)
        O[i, :m], H[i, :m], L[i, :m], C[i, :m] = nxt["Open"], nxt["High"], nxt["Low"], nxt["Close"]
        U[i, :m] = idx.reindex(nxt.index, method="ffill").to_numpy()
    return c0, a0, O, H, L, C, U / u0[:, None] - 1


def simulate(c0, a0, O, H, L, C, stop_mult, target_r, T, UR=None, trailing=False):
    """Returns each trade's return, and (if UR is given) its return minus the list's over the same days.

    trailing=True: the stop follows the highest close so far, staying stop_mult x ATR below it
    (it only ever moves up). target_r=None: no profit target, exit only by stop or time limit."""
    ok = ~np.isnan(C[:, T - 1])
    c0, a0, O, H, L, C = c0[ok], a0[ok], O[ok, :T], H[ok, :T], L[ok, :T], C[ok, :T]
    risk = stop_mult * a0
    stop0 = c0 - risk
    tgt = c0 + (target_r if target_r else np.inf) * risk
    if trailing:
        peak = np.maximum.accumulate(np.concatenate([c0[:, None], C[:, :T - 1]], axis=1), axis=1)
        stopM = np.maximum(stop0[:, None], peak - risk[:, None])
    else:
        stopM = np.repeat(stop0[:, None], T, axis=1)
    stop = stopM  # per-day stop level
    hs, ht = L <= stopM, H >= tgt[:, None]
    ds = np.where(hs.any(1), hs.argmax(1), T)
    dt = np.where(ht.any(1), ht.argmax(1), T)
    rows = np.arange(len(c0))
    exit_px = C[:, T - 1].copy()
    s_first = (ds <= dt) & (ds < T)            # same day: assume the stop came first (cautious)
    t_first = (dt < ds) & (dt < T)
    o = O[rows, np.minimum(ds, T - 1)]
    sd = stop[rows, np.minimum(ds, T - 1)]
    exit_px[s_first] = np.minimum(o[s_first], sd[s_first])       # gapped below the stop: sold at the open
    o = O[rows, np.minimum(dt, T - 1)]
    exit_px[t_first] = np.maximum(o[t_first], tgt[t_first])
    ret = exit_px / c0 - 1
    if UR is None:
        return ret
    day = np.where(s_first, ds, np.where(t_first, dt, T - 1))
    return ret, ret - UR[ok][rows, day]


def _stats(r: np.ndarray, x: np.ndarray) -> dict:
    if not len(r):
        return {"trades": 0, "expectancy": 0.0, "vs_list": 0.0}
    w, l = r[r > 0], r[r <= 0]
    return {"trades": int(len(r)), "win_rate": round(float(len(w) / len(r)), 3),
            "avg_win": round(float(w.mean()), 4) if len(w) else 0.0,
            "avg_loss": round(float(l.mean()), 4) if len(l) else 0.0,
            "expectancy": round(float(r.mean()), 4),
            "vs_list": round(float(x.mean()), 4),          # what the plan adds over just holding the list
            "beat_list": round(float((x > 0).mean()), 3)}


def plan_test(hists: dict[str, pd.DataFrame], f: pd.DataFrame, current: dict | None = None) -> dict:
    picks = pick(f, {})
    picks = picks.sort_values(["ticker", "date"])
    # only count a trade when a stock newly becomes a pick (not every day it stays one)
    prev = picks.groupby("ticker")["date"].shift(1)
    dates = np.sort(f["date"].unique())
    pos = pd.Series(np.arange(len(dates)), index=dates)
    gap = pos.reindex(picks["date"]).to_numpy() - pos.reindex(prev).to_numpy()
    entries = picks[np.isnan(gap) | (gap > 1)][["ticker", "date"]]
    if len(entries) < 200:
        return {"plan": dict(current or DEFAULT_PLAN), "note": "not enough trades to test"}
    c0, a0, O, H, L, C, UR = _paths(hists, entries, max(GRID_TIME), list_index(hists))
    split = dates[-TEST_DAYS] if len(dates) > TEST_DAYS + 500 else dates[len(dates) // 2]
    is_test = entries["date"].to_numpy() >= split

    def run(p, mask):
        r, x = simulate(c0[mask], a0[mask], O[mask], H[mask], L[mask], C[mask],
                        p["stop_mult"], p["target_r"], p["time_limit"], UR[mask], p.get("trailing", False))
        return _stats(r, x)

    grid = []
    combos = [{"stop_mult": s, "target_r": t, "time_limit": T, "trailing": tr_}
              for s in GRID_STOP for t in GRID_TARGET for T in GRID_TIME for tr_ in GRID_TRAIL]
    for p in combos:
        tr = run(p, ~is_test)
        if tr["trades"] >= 100:
            grid.append((tr["vs_list"], p, tr))
    grid.sort(key=lambda x: -x[0])
    best = grid[0][1]
    current = {**DEFAULT_PLAN, **(current or {})}
    best_test, cur_test = run(best, is_test), run(current, is_test)
    adopt = best != current and best_test["vs_list"] >= cur_test["vs_list"]
    chosen = best if adopt else current
    return {
        "plan": chosen, "adopted_new": bool(adopt), "candidate": best,
        "candidate_test": best_test, "current_test": cur_test,
        "chosen_all": run(chosen, np.ones(len(entries), bool)),
        "chosen_test": best_test if adopt else cur_test,
        "test_from": str(pd.Timestamp(split).date()), "entries": int(len(entries)),
        "grid_size": len(grid),
    }


# ---------- 4. strategy lab: does anything work better than 10-day chart signals? ----------
#
# Two hypotheses, tested on the same ~10 years and judged against holding the whole list:
#
#  A. Longer-horizon momentum. Research on momentum mostly finds it over 3-12 months, not days:
#     stocks that led over the past 6-12 months tend to keep leading for a while. Each variant
#     ranks the list, holds the top 5 for 1 or 3 months, then re-ranks (no overlapping trades).
#     "12-1" means the return from 12 months ago to 1 month ago (the last month is skipped, a
#     standard adjustment because very recent winners often dip back briefly).
#
#  B. Market mood as a timing tool. Instead of picking stocks, hold the whole list and change how
#     much you hold with the mood. The point here is mainly smaller falls, so the worst drawdown is
#     reported alongside the return.
#
# Nothing here is fitted: the variants are fixed in advance. Even so, testing several variants means
# one can look good by luck, which is why a verdict needs a strong t-statistic, most years positive,
# and a positive result in the last 3 years.

LAB_TOP = 5
MOMENTUM = {
    "m12_1": "12-month momentum (skip last month)",
    "m6_1": "6-month momentum (skip last month)",
    "m3": "3-month momentum",
    "tech": "Today's chart score (for comparison)",
}


def _close_panel(hists):
    close = pd.concat({t: h["Close"] for t, h in hists.items()}, axis=1).sort_index()
    return close.ffill(limit=3)  # bridge UK/US holiday gaps


def _momentum_signals(hists, close):
    tech = pd.concat({t: h["tech_score"] for t, h in hists.items()}, axis=1).reindex(close.index).ffill(limit=3)
    return {
        "m12_1": close.shift(21) / close.shift(252) - 1,
        "m6_1": close.shift(21) / close.shift(126) - 1,
        "m3": close / close.shift(63) - 1,
        "tech": tech,
    }


def _verdict(t, years_share, recent):
    if t >= 2 and years_share >= 0.6 and (recent or 0) > 0:
        return "edge"
    if t >= 1 and years_share >= 0.5:
        return "promising, not proven"
    return "no edge"


def momentum_lab(hists) -> dict:
    close = _close_panel(hists)
    sigs = _momentum_signals(hists, close)
    dates = close.index
    recent_from = dates[-1] - pd.Timedelta(days=3 * 365)
    out = []
    for key, label in MOMENTUM.items():
        sig = sigs[key]
        for H in (21, 63):
            fwd = close.shift(-H) / close - 1
            ex, spread, when = [], [], []
            for i in range(252, len(dates) - H, H):
                d = dates[i]
                s, f = sig.loc[d], fwd.loc[d]
                ok = s.notna() & f.notna()
                if ok.sum() < 15:
                    continue
                s, f = s[ok], f[ok]
                top, bot = s.nlargest(LAB_TOP).index, s.nsmallest(LAB_TOP).index
                ex.append(float(f[top].mean() - f.mean()))
                spread.append(float(f[top].mean() - f[bot].mean()))
                when.append(d)
            if len(ex) < 12:
                continue
            ex = pd.Series(ex, index=pd.DatetimeIndex(when))
            per_year = 252 / H
            t = float(ex.mean() / (ex.std(ddof=1) / np.sqrt(len(ex)))) if ex.std() > 0 else 0.0
            yearly = ex.groupby(ex.index.year).mean()
            recent = ex[ex.index >= recent_from]
            out.append({
                "key": key, "label": label, "hold_days": H,
                "periods": int(len(ex)),
                "annual_vs_list": round(float(ex.mean() * per_year), 4),
                "beat_share": round(float((ex > 0).mean()), 3),
                "years_better": int((yearly > 0).sum()), "years": int(len(yearly)),
                "recent_annual": round(float(recent.mean() * per_year), 4) if len(recent) else None,
                "top_minus_bottom_annual": round(float(np.mean(spread) * per_year), 4),
                "t_stat": round(t, 2),
                "verdict": _verdict(t, float((yearly > 0).mean()), recent.mean() if len(recent) else None),
                "from": str(ex.index[0].date()),
            })
    return {"rows": out}


def _perf(r: pd.Series) -> dict:
    eq = (1 + r).cumprod()
    years = len(r) / 252
    cagr = float(eq.iloc[-1] ** (1 / years) - 1) if years > 0 else 0.0
    vol = float(r.std() * np.sqrt(252))
    dd = float((eq / eq.cummax() - 1).min())
    yearly = (1 + r).groupby(r.index.year).prod() - 1
    return {"annual": round(cagr, 4), "volatility": round(vol, 4), "worst_fall": round(dd, 4),
            "worst_year": round(float(yearly.min()), 4), "worst_year_label": int(yearly.idxmin()),
            "return_per_risk": round(cagr / vol, 2) if vol else None}


def mood_timing_lab(hists, indexes) -> dict:
    close = _close_panel(hists)
    r = close.pct_change().mean(axis=1, skipna=True).dropna()
    caps = _mood_series(indexes, r.index, breadth_series(hists))
    qqq = indexes.get("QQQ")
    start = r.index[0]
    for c in (indexes.get("QQQ"), indexes.get("SMH")):
        if c is not None and len(c.dropna()) > 200:
            start = max(start, pd.to_datetime(c.dropna().index[200]))
    r = r[r.index >= start]
    state = caps.reindex(r.index).shift(1)  # decided at yesterday's close, acted on today
    exposures = {
        "always": ("Always hold the whole list", pd.Series(1.0, index=r.index)),
        "skip_risk_off": ("Hold, but go to cash when risk-off", (state != 0).astype(float)),
        "scale": ("Full when risk-on, half when neutral, cash when risk-off",
                  state.map({5: 1.0, 3: 0.5, 0: 0.0}).fillna(1.0)),
    }
    if qqq is not None and len(qqq.dropna()) > 250:
        q = qqq.dropna()
        q.index = pd.to_datetime(q.index)
        above = (q > q.rolling(200).mean()).astype(float).reindex(r.index, method="ffill").shift(1).fillna(1.0)
        exposures["qqq200"] = ("Hold only when the Nasdaq-100 is above its 200-day average", above)
    recent_from = r.index[-1] - pd.Timedelta(days=3 * 365)
    rows = []
    for key, (label, e) in exposures.items():
        sr = e * r  # cash earns nothing here, a slightly harsh assumption for the timed versions
        rows.append({"key": key, "label": label, "invested": round(float(e.mean()), 3),
                     **_perf(sr), "recent": _perf(sr[sr.index >= recent_from])})
    return {"from": str(r.index[0].date()), "to": str(r.index[-1].date()), "rows": rows}
