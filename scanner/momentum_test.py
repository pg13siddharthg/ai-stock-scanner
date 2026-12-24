"""Fair momentum test: does 6-month momentum deserve real money?

Run by hand (Actions → Momentum test). It changes nothing in the scanner: it only writes
docs/momentum-test.html (a readable report) and data/momentum_test.json.

What makes it fair
  - Survivorship: the AI list is today's survivors. faded.csv adds AI-themed stocks that were
    popular and then fell. Stocks that were delisted or taken over can't be fetched for free,
    so some bias remains; the report measures how much the faded names change the result.
  - Costs: every trade pays a round-trip cost (US 0.4% incl. FX fees and spread; UK 0.7% incl.
    stamp duty), charged on the actual turnover. Sensitivity at 0×, 1× and 2× costs.
  - Currency: everything is measured in pounds (US prices converted with GBP/USD).
  - Timing: picks are made at a close and held from the NEXT close (one day late, on purpose).
  - Out of sample: settings are chosen on data up to 2022 only; 2023 onwards is an untouched holdout.
  - Benchmarks: buy-and-hold QQQ and SMH (in pounds), and an equal-weight portfolio of the
    whole fair universe, rebalanced monthly with the same costs.
  - Risk: maximum drawdown, longest time to recover, worst year, results in bull vs bear markets.
  - Sensitivity: lookbacks 3/6/9/12 months, top 4/8, review every 1 or 3 months, with and
    without the 200-day trend filter.
  - Core entries: buying immediately vs waiting for the dip triggers the core pot uses.
"""
import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import data

COST_RT = {"US": 0.004, "UK": 0.007}         # round trip, as in the trade-plan tests
HOLDOUT = pd.Timestamp("2023-01-01")
LOOKBACKS, TOPS, HOLDS, TRENDS = [3, 6, 9, 12], [4, 8], [21, 63], [True, False]
DEFAULT = {"lookback": 6, "top": 4, "hold": 21, "trend": True}   # what the core pot does today
OUT_HTML, OUT_JSON = Path("docs/momentum-test.html"), Path("data/momentum_test.json")


# ---------------------------------------------------------------- data
def load(demo: bool):
    uni = pd.read_csv("universe.csv")
    uni = uni[uni["in_scan"].astype(str).str.lower().isin(["true", "1", "yes"])] if "in_scan" in uni else uni
    faded = pd.read_csv("faded.csv")
    tick = list(dict.fromkeys(list(uni["ticker"]) + list(faded["ticker"])))
    market = {**dict(zip(uni["ticker"], uni["market"])), **dict(zip(faded["ticker"], faded["market"]))}
    if demo:
        from . import demo as dm
        px = dm.get_prices(tick + ["QQQ", "SMH"])
        fx = pd.Series(1.27, index=px["QQQ"].index)
    else:
        px = data.get_prices(tick + ["QQQ", "SMH", "GBPUSD=X"], period="max")
        px = {t: d[d.index >= "2012-01-01"] for t, d in px.items()}   # 2012 on: covers 2015-16, 2018, 2020 and 2022 sell-offs
        fx = px.pop("GBPUSD=X")["Close"] if "GBPUSD=X" in px else None
    idx = px["QQQ"].index
    fx = (fx.reindex(idx).ffill().bfill() if fx is not None else pd.Series(1.0, index=idx))
    C = pd.DataFrame({t: px[t]["Close"].reindex(idx).ffill(limit=3) for t in tick if t in px})
    got = list(C.columns)
    missing = [t for t in tick if t not in px]
    faded_set = set(faded["ticker"])
    # pounds: a US stock's return in GBP includes the move in the dollar
    usd = [t for t in got if market.get(t) == "US"]
    Cg = C.copy()
    Cg[usd] = C[usd].div(fx, axis=0)
    bench = {b: px[b]["Close"].reindex(idx).ffill() / fx for b in ("QQQ", "SMH") if b in px}
    return {"C": C, "Cg": Cg, "market": market, "faded": [t for t in got if t in faded_set],
            "listed": [t for t in got if t not in faded_set], "missing": missing, "bench": bench,
            "qqq_local": px["QQQ"]["Close"].reindex(idx).ffill()}


# ---------------------------------------------------------------- engine
def run(D, cols, lookback=6, top=4, hold=21, trend=True, cost_mult=1.0, equal_weight=False):
    """Daily portfolio returns (in pounds) for a momentum strategy on the given stocks."""
    C, Cg = D["C"][cols], D["Cg"][cols]
    R = Cg.pct_change().fillna(0.0).values
    Cv = C.values
    lb, skip = 21 * lookback, 21
    sma200 = C.rolling(200, min_periods=200).mean().values
    cost = np.array([COST_RT.get(D["market"].get(t), 0.004) / 2 for t in cols]) * cost_mult   # per side
    T, N = R.shape
    w = np.zeros(N)
    out = np.zeros(T)
    fees = np.zeros(T)
    turnover = 0.0
    start = 253
    pending = None
    for t in range(start, T):
        out[t] = float(w @ R[t])
        grow = w * (1 + R[t])
        tot = grow.sum() + (1 - w.sum())
        w = grow / tot if tot > 0 else grow
        if pending is not None:          # yesterday's decision is traded at today's close
            trade = np.abs(pending - w)
            turnover += trade.sum()
            fees[t] += float(trade @ cost)
            w, pending = pending, None
        if (t - start) % hold == 0:
            have = ~np.isnan(Cv[t]) & ~np.isnan(Cv[t - lb]) & ~np.isnan(Cv[t - skip])
            if equal_weight:
                pick = np.where(have)[0]
            else:
                mom = np.where(have, Cv[t - skip] / Cv[t - lb] - 1, np.nan)
                ok = have & (mom > 0)
                if trend:
                    ok &= ~np.isnan(sma200[t]) & (Cv[t] > sma200[t])
                cand = np.where(ok)[0]
                pick = cand[np.argsort(-mom[cand])][:top]
            new = np.zeros(N)
            if len(pick):
                new[pick] = 1.0 / (len(pick) if equal_weight else top)   # unused slots stay in cash
            pending = new                # decided at this close, traded at the next one
    s = pd.Series(out - fees, index=C.index).iloc[start:]
    s.attrs["turnover_per_year"] = turnover / (len(s) / 252)
    return s


# ---------------------------------------------------------------- metrics
def stats(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 60:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(252)
    peak = eq.cummax()
    dd = eq / peak - 1
    # longest time under water (trading days from a peak until it's regained)
    under, longest, cur = dd < -1e-9, 0, 0
    for u in under.values:
        cur = cur + 1 if u else 0
        longest = max(longest, cur)
    years = (1 + r).groupby(r.index.year).prod() - 1
    return {"cagr": round(float(cagr), 4), "vol": round(float(vol), 4),
            "ret_vol": round(float(cagr / vol), 2) if vol > 0 else None,
            "max_dd": round(float(dd.min()), 4), "longest_underwater_days": int(longest),
            "still_underwater": bool(under.iloc[-1]), "worst_year": round(float(years.min()), 4),
            "years": {int(k): round(float(v), 4) for k, v in years.items()}}


def split(r: pd.Series):
    return r[r.index < HOLDOUT], r[r.index >= HOLDOUT]


def regimes(r: pd.Series, qqq_local: pd.Series) -> dict:
    bull = (qqq_local > qqq_local.rolling(200).mean()).reindex(r.index).fillna(True)
    ann = lambda x: float((1 + x).prod() ** (252 / max(len(x), 1)) - 1) if len(x) > 20 else None
    return {"bull": ann(r[bull]), "bear": ann(r[~bull]), "bear_days": int((~bull).sum())}


# ---------------------------------------------------------------- core dip entries
def dip_entry_check(D, cols, cfg=DEFAULT):
    """For each monthly pick: buy at once vs wait (up to 21 days) for a core dip trigger."""
    C = D["C"][cols]
    s20, s50, s200 = (C.rolling(n, min_periods=n).mean() for n in (20, 50, 200))
    d = C.diff()
    up, dn = d.clip(lower=0), -d.clip(upper=0)
    rsi = 100 - 100 / (1 + up.ewm(alpha=1 / 14, adjust=False).mean() / dn.ewm(alpha=1 / 14, adjust=False).mean())
    chg5 = C.pct_change(5)
    lo, hi = np.maximum(np.minimum(s20, s50) * 0.98, s200), np.maximum(s20, s50) * 1.01
    trig = ((C >= lo) & (C <= hi)) | ((rsi <= 40) & (C > s200)) | ((chg5 <= -0.06) & (C > s200))
    Cv, Tv = C.values, trig.values
    lb, T = 21 * cfg["lookback"], len(C)
    now, wait, waited, missed, never = [], [], [], [], 0
    for t in range(253, T - 64, 21):
        have = ~np.isnan(Cv[t]) & ~np.isnan(Cv[t - lb])
        mom = np.where(have, Cv[t - 21] / Cv[t - lb] - 1, np.nan)
        ok = have & (mom > 0) & ~np.isnan(s200.values[t]) & (Cv[t] > s200.values[t])
        cand = np.where(ok)[0]
        for i in cand[np.argsort(-mom[cand])][:cfg["top"]]:
            end = t + 63                         # judge both over the same 3-month window
            now.append(Cv[end, i] / Cv[t + 1, i] - 1)
            hits = np.where(Tv[t + 1:t + 22, i])[0]
            if len(hits):
                e = t + 1 + hits[0]
                wait.append(Cv[end, i] / Cv[e, i] - 1)
                waited.append(hits[0])
            else:
                never += 1
                missed.append(Cv[end, i] / Cv[t + 1, i] - 1)
    n = len(now)
    if not n:
        return {}
    return {"picks": n, "fill_rate": round(1 - never / n, 3),
            "avg_now": round(float(np.nanmean(now)), 4),
            "avg_wait_filled": round(float(np.nanmean(wait)), 4) if wait else None,
            "avg_days_waited": round(float(np.mean(waited)), 1) if waited else None,
            "avg_missed": round(float(np.nanmean(missed)), 4) if missed else None,
            # the whole dip strategy: filled ones at their dip price, missed ones earn 0 (cash)
            "avg_wait_all": round(float((np.nansum(wait)) / n), 4)}


# ---------------------------------------------------------------- the test
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    D = load(a.demo)
    fair = D["listed"] + D["faded"]
    print(f"Fair universe: {len(D['listed'])} listed + {len(D['faded'])} faded; missing {D['missing']}")

    bench = {}
    for b, c in D["bench"].items():
        r = c.pct_change().fillna(0).iloc[253:]
        bench[b] = r
    bench["Equal weight (fair list)"] = run(D, fair, hold=21, equal_weight=True)
    bench["Equal weight (today's list only)"] = run(D, D["listed"], hold=21, equal_weight=True)

    # sensitivity grid, on the fair universe
    grid = []
    for lb in LOOKBACKS:
        for top in TOPS:
            for hold in HOLDS:
                for tr in TRENDS:
                    r = run(D, fair, lb, top, hold, tr)
                    ins, out = split(r)
                    ew_in, ew_out = split(bench["Equal weight (fair list)"])
                    grid.append({"lookback": lb, "top": top, "hold": hold, "trend": tr,
                                 "in": stats(ins), "out": stats(out),
                                 "in_vs_ew": round(stats(ins).get("cagr", 0) - stats(ew_in).get("cagr", 0), 4),
                                 "out_vs_ew": round(stats(out).get("cagr", 0) - stats(ew_out).get("cagr", 0), 4),
                                 "turnover": round(r.attrs["turnover_per_year"], 2)})
    best = max(grid, key=lambda g: (g["in"].get("ret_vol") or -9))          # chosen on data up to 2022 only
    default = next(g for g in grid if all(g[k] == DEFAULT[k] for k in DEFAULT))

    def full(cfg, cols=None, mult=1.0):
        return run(D, cols or fair, cfg["lookback"], cfg["top"], cfg["hold"], cfg["trend"], mult)

    strat = {"Core rule today (6m, top 4, monthly, trend filter)": full(DEFAULT),
             f"Best up to 2022 ({best['lookback']}m, top {best['top']}, every {best['hold']}d, "
             f"{'trend filter' if best['trend'] else 'no filter'})": full(best)}
    rows = {}
    for name, r in {**strat, **bench}.items():
        ins, out = split(r)
        rows[name] = {"all": stats(r), "in": stats(ins), "out": stats(out), "regime": regimes(r, D["qqq_local"])}

    costs = {f"{m}×": {"all": stats(full(DEFAULT, mult=m)).get("cagr"),
                       "out": stats(split(full(DEFAULT, mult=m))[1]).get("cagr")} for m in (0.0, 1.0, 2.0)}
    surv = {"fair list": stats(full(DEFAULT)).get("cagr"),
            "today's list only": stats(full(DEFAULT, cols=D["listed"])).get("cagr")}
    dips = dip_entry_check(D, fair)

    # verdict, on the untouched holdout, with costs
    o = rows["Core rule today (6m, top 4, monthly, trend filter)"]["out"]
    q = rows.get("QQQ", {}).get("out", {})
    ew = rows["Equal weight (fair list)"]["out"]
    beats_q = o.get("cagr", -9) > q.get("cagr", 9)
    beats_ew = o.get("cagr", -9) > ew.get("cagr", 9)
    dd_ok = q.get("max_dd") is not None and o.get("max_dd", -1) >= 1.5 * q["max_dd"]
    if beats_q and beats_ew and dd_ok:
        verdict = ("deserves capital", "Beat buy-and-hold QQQ and the equal-weight list on the untouched 2023+ holdout, "
                   "after costs, without a much deeper drawdown. Still size it modestly: past results can fade.")
    elif beats_ew or beats_q:
        verdict = ("promising, not proven", "Beat one benchmark on the holdout but not both (or only with a much deeper "
                   "drawdown). Keep the core pot small and let the paper record build.")
    else:
        verdict = ("doesn't beat buy-and-hold", "On the untouched 2023+ holdout, after costs, it did no better than simply "
                   "holding QQQ or the whole list. The core pot shouldn't rely on this rule as it stands.")

    res = {"run": date.today().isoformat(), "demo": a.demo, "universe": {"listed": len(D["listed"]), "faded": D["faded"],
           "missing": D["missing"]}, "verdict": verdict, "rows": rows, "costs": costs, "survivorship": surv,
           "dips": dips, "grid": grid, "best": {k: best[k] for k in ("lookback", "top", "hold", "trend")},
           "default": {k: default[k] for k in ("lookback", "top", "hold", "trend")}, "period": [str(D["C"].index[253].date()), str(D["C"].index[-1].date())]}
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    OUT_HTML.write_text(report(res))
    print("Verdict:", verdict[0])


# ---------------------------------------------------------------- report page (plain, readable)
def report(R: dict) -> str:
    P = lambda v, d=1: "—" if v is None else f"{v * 100:+.{d}f}%"
    A = lambda v, d=1: "—" if v is None else f"{v * 100:.{d}f}%"
    def table(head, body):
        return "<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in body) + "</table>"
    rows = R["rows"]
    perf = []
    for name, x in rows.items():
        a, i, o, g = x["all"], x["in"], x["out"], x["regime"]
        perf.append([name, P(i.get("cagr")), P(o.get("cagr")), P(a.get("cagr")), A(a.get("max_dd")),
                     f"{a.get('longest_underwater_days', '—')} days{' (still under)' if a.get('still_underwater') else ''}",
                     a.get("ret_vol", "—"), P(a.get("worst_year")), P(g["bull"]), P(g["bear"])])
    yrs = sorted({y for x in rows.values() for y in x["all"].get("years", {})})
    ytab = [[n] + [P(x["all"].get("years", {}).get(y), 0) for y in yrs] for n, x in rows.items()]
    grid = sorted(R["grid"], key=lambda g: -(g["out"].get("cagr") or -9))
    gtab = [[f"{g['lookback']}m", g["top"], f"{g['hold']}d", "yes" if g["trend"] else "no", P(g["in"].get("cagr")),
             P(g["in_vs_ew"]), P(g["out"].get("cagr")), P(g["out_vs_ew"]), A(g["out"].get("max_dd")), g["turnover"]] for g in grid]
    dp = R["dips"]
    v = R["verdict"]
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fair momentum test</title>
<style>body{{font:15px/1.5 -apple-system,Segoe UI,Arial;max-width:980px;margin:24px auto;padding:0 14px;color:#1b2a2c}}
table{{border-collapse:collapse;width:100%;font-size:13px;margin:8px 0 18px;display:block;overflow-x:auto}}
th,td{{border-bottom:1px solid #e2e6e4;padding:5px 7px;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}
th{{color:#5d6d6f;font-weight:600}}h2{{margin-top:30px;font-size:18px}}.v{{padding:12px 14px;border-radius:10px;background:#f2f5f3}}
.ft{{color:#5d6d6f;font-size:13px}}</style>
<h1>Fair momentum test</h1>
<p class="ft">Run {R['run']}{' · DEMO DATA, not real' if R['demo'] else ''} · {R['period'][0]} to {R['period'][1]} · all figures in pounds, after costs unless stated</p>
<div class="v"><b>Verdict: {v[0]}</b><br>{v[1]}</div>

<h2>1. Performance vs buy-and-hold</h2>
<p class="ft">In-sample (up to 2022) is where settings could be tuned; the 2023+ holdout was never used to choose anything.</p>
{table(["Strategy", "Up to 2022 / yr", "2023+ / yr (holdout)", "Whole period / yr", "Max drawdown", "Longest recovery", "Return/risk", "Worst year", "Bull markets / yr", "Bear markets / yr"], perf)}
<p class="ft">Bull/bear = QQQ above/below its 200-day average. Recovery = longest stretch below a previous peak, in trading days.</p>

<h2>2. Year by year</h2>
{table(["Strategy"] + [str(y) for y in yrs], ytab)}

<h2>3. Costs</h2>
{table(["Cost level", "Whole period / yr", "2023+ / yr"], [[k, P(x['all']), P(x['out'])] for k, x in R['costs'].items()])}
<p class="ft">1× = 0.4% per round trip on US stocks (FX fees, spread), 0.7% on UK (stamp duty, spread).</p>

<h2>4. Survivorship</h2>
{table(["Universe", "Core rule / yr"], [[k, P(x)] for k, x in R['survivorship'].items()])}
<p class="ft">Faded AI names added: {', '.join(R['universe']['faded']) or 'none'}. Couldn't fetch: {', '.join(R['universe']['missing']) or 'none'}.
Delisted and taken-over stocks aren't available for free, so some bias remains: treat the fair-list result as an upper bound.</p>

<h2>5. Core dip entries vs buying at once</h2>
{table(["Picks", "Dip found within 21 days", "Buy at once (3-month return)", "Dip buys, when filled", "Days waited", "Picks with no dip (missed)", "Dip rule overall (missed = cash)"],
      [[dp.get('picks', '—'), A(dp.get('fill_rate'), 0), P(dp.get('avg_now')), P(dp.get('avg_wait_filled')), dp.get('avg_days_waited', '—'), P(dp.get('avg_missed')), P(dp.get('avg_wait_all'))]]) if dp else '<p>Not enough data.</p>'}
<p class="ft">Both judged over the same 3-month window from each monthly pick. "Missed" shows what the stocks that never dipped went on to do.</p>

<h2>6. Sensitivity: every combination</h2>
{table(["Lookback", "Top", "Review", "Trend filter", "Up to 2022 / yr", "vs equal weight", "2023+ / yr", "vs equal weight", "Max drawdown 2023+", "Turnover / yr"], gtab)}
<p class="ft">Sorted by holdout return. A robust edge shows up across many settings, not just one. Chosen on data up to 2022: {R['best']}. Core rule today: {R['default']}.</p>
"""


if __name__ == "__main__":
    main()
