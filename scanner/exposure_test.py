"""Exposure research: does it pay to change HOW MUCH is in AI stocks, and does stock selection add
anything on top? Run automatically at the end of the momentum test. Changes nothing in the scanner.
Writes docs/exposure-test.html and data/exposure_test.json.

Everything here uses the point-in-time list (a stock counts only from its ai_since year).

Sleeves (what the AI money is in)
  EW   every eligible AI stock, equal weight, monthly (the simple alternative)
  CA   Candidate A: blended 6+12-month momentum, 8 stocks, inverse-volatility, monthly
  Swing trades come from the same list, so they're treated as part of the same AI exposure.

Exposure (share of the whole pot in AI; the rest earns cash interest)
  Fixed      20, 25, 30, 35, 40, 50, 60%: back to target every 21 trading days
  Dynamic    risk-on / neutral / risk-off targets (A 50/35/15, B 60/30/10, C 40/25/10)
  Regime     4 checks at each close: QQQ above its 200-day average; over half the AI list above
             its 200-day average; the AI list less than 15% below its peak; QQQ 20-day volatility
             under 25% a year. 3-4 passing = risk-on, 2 = neutral, 0-1 = risk-off. A new regime must
             hold for 3 closes before acting, and trades happen at the next close.
Costs 0.25% per side on whatever is traded. Cash earns an approximation of the Bank of England rate.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .momentum_test import BASE, CANDIDATES, Panel, equal_weight, metrics, simulate

OUT_HTML, OUT_JSON = Path("docs/exposure-test.html"), Path("data/exposure_test.json")
FIXED = [0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60]
DYNAMIC = {"Dynamic A": (0.50, 0.35, 0.15), "Dynamic B": (0.60, 0.30, 0.10), "Dynamic C": (0.40, 0.25, 0.10)}
COST_SIDE = 0.0025
# approximate average Bank of England Bank Rate by year (cash in an ISA earns roughly this)
BOE = {2012: .005, 2013: .005, 2014: .005, 2015: .005, 2016: .004, 2017: .003, 2018: .006, 2019: .0075,
       2020: .002, 2021: .001, 2022: .015, 2023: .047, 2024: .051, 2025: .043, 2026: .038}
CAND_A = CANDIDATES["Candidate A: blended, 8 stocks, inverse-vol, monthly"]


def cash_series(idx):
    return pd.Series([BOE.get(d.year, 0.03) / 252 for d in idx], index=idx)


def regime(P: Panel, qqq: pd.Series, ew: pd.Series) -> pd.Series:
    idx = ew.index
    qf = qqq.ffill()
    c1 = (qf > qf.rolling(200).mean()).reindex(idx).fillna(True)   # computed on full history: no warm-up gap
    above = pd.DataFrame(P.C > P.s200, index=P.idx).where(pd.DataFrame(~np.isnan(P.s200) & P.elig, index=P.idx))
    c2 = (above.mean(axis=1) > 0.5).reindex(idx).fillna(False)
    eq = (1 + ew).cumprod()
    c3 = (eq / eq.cummax() - 1) > -0.15
    c4 = ((qf.pct_change().rolling(20).std() * np.sqrt(252)) < 0.25).reindex(idx).fillna(True)
    score = c1.astype(int) + c2.astype(int) + c3.astype(int) + c4.astype(int)
    raw = pd.Series(np.where(score >= 3, "on", np.where(score == 2, "neutral", "off")), index=idx)
    # must persist 3 closes before it counts
    out, cur, streak, last = [], raw.iloc[0], 0, raw.iloc[0]
    for r in raw:
        streak = streak + 1 if r == last else 1
        last = r
        if r != cur and streak >= 3:
            cur = r
        out.append(cur)
    return pd.Series(out, index=idx)


def expose(sleeve: pd.Series, target: pd.Series, cash: pd.Series, monthly=True, drift=True):
    """Portfolio with `target` share in the sleeve (decided at each close, traded at the next)."""
    idx = sleeve.index
    s, tg, cr = sleeve.values, target.reindex(idx).ffill().values, cash.reindex(idx).fillna(0).values
    e, pending, out, fees, expo, turn = 0.0, tg[0], np.zeros(len(idx)), np.zeros(len(idx)), np.zeros(len(idx)), 0.0
    for t in range(len(idx)):
        r = e * s[t] + (1 - e) * cr[t]
        out[t] = r
        if drift:
            e = e * (1 + s[t]) / (1 + r) if (1 + r) else e
        if pending is not None:
            tr = abs(pending - e)
            turn += tr
            fees[t] = tr * COST_SIDE
            e, pending = pending, None
        expo[t] = e
        if tg[t] != (tg[t - 1] if t else None) or (monthly and t % 21 == 0) or not drift:
            pending = tg[t]
    res = pd.Series(out - fees, index=idx)
    res.attrs.update({"turnover": turn / (len(idx) / 252), "cost_drag": fees.sum() / (len(idx) / 252),
                      "avg_exposure": float(expo.mean())})
    return res


def episodes(reg: pd.Series, sleeve: pd.Series):
    """Each risk-off spell: what the AI sleeve did during it (positive = a false alarm that cost gains)."""
    out, start = [], None
    for d, r in reg.items():
        if r == "off" and start is None:
            start = d
        elif r != "off" and start is not None:
            seg = sleeve[(sleeve.index >= start) & (sleeve.index < d)]
            eq = (1 + seg).cumprod()
            out.append({"from": str(start.date()), "to": str(d.date()), "days": len(seg),
                        "sleeve": float(eq.iloc[-1] - 1),
                        "rebound_missed": float(eq.iloc[-1] / eq.min() - 1)})      # rise from the low while out
            start = None
    if start is not None:
        seg = sleeve[sleeve.index >= start]
        eq = (1 + seg).cumprod()
        out.append({"from": str(start.date()), "to": "ongoing", "days": len(seg), "sleeve": float(eq.iloc[-1] - 1),
                    "rebound_missed": float(eq.iloc[-1] / eq.min() - 1)})
    return out


def m(r):
    x = metrics(r)
    x["avg_exposure"] = r.attrs.get("avg_exposure")
    return x


def run(D, P, qqq):
    pit = P["pit"]
    ew = equal_weight(pit)
    ca = simulate(pit, {**BASE, **CAND_A, "universe": "pit"})
    idx = ew.index
    cash = cash_series(idx)
    reg = regime(pit, qqq, ew)
    sleeves = {"Equal-weight AI": ew, "Candidate A": ca.reindex(idx).fillna(0)}
    res = {"regime_days": reg.value_counts().to_dict(), "switches": int((reg != reg.shift()).sum() - 1)}

    # 1. fixed ceilings
    fixed = {}
    for name, sl in sleeves.items():
        fixed[name] = [{"exposure": f, **m(expose(sl, pd.Series(f, index=idx), cash))} for f in FIXED]
    res["fixed"] = fixed

    # 2. dynamic rules, with matched comparisons
    dyn = {}
    for name, sl in sleeves.items():
        rows = []
        for dn, (on, neu, off) in DYNAMIC.items():
            tgt = reg.map({"on": on, "neutral": neu, "off": off})
            r = expose(sl, tgt, cash)
            mm = m(r)
            avg = mm["avg_exposure"]
            same_expo = m(expose(sl, pd.Series(avg, index=idx), cash))
            vol_target = mm["vol"]
            base_vol = metrics(expose(sl, pd.Series(1.0, index=idx), cash))["vol"]
            f_vol = min(1.0, vol_target / base_vol) if base_vol else avg
            same_vol = m(expose(sl, pd.Series(f_vol, index=idx), cash))
            rows.append({"rule": dn, "targets": [on, neu, off], **mm,
                         "matched_exposure": {"exposure": avg, **same_expo},
                         "matched_vol": {"exposure": f_vol, **same_vol}})
        dyn[name] = rows
    res["dynamic"] = dyn
    res["episodes"] = episodes(reg, ew)

    # 3. attribution 2x2 (fixed 35% vs Dynamic A)
    tgtA = reg.map({"on": .50, "neutral": .35, "off": .15})
    grid = {}
    for name, sl in sleeves.items():
        dr = expose(sl, tgtA, cash)
        avg = dr.attrs["avg_exposure"]
        grid[name] = {"fixed_35": m(expose(sl, pd.Series(0.35, index=idx), cash)), "dynamic_A": m(dr),
                      "fixed_at_dynamic_avg": m(expose(sl, pd.Series(avg, index=idx), cash))}
    res["attribution"] = grid

    # 4. drawdown reconciliation for Candidate A at 30%
    ca_dd = metrics(ca)["max_dd"]
    eq = (1 + ca).cumprod()
    peak_day = (eq.cummax()).loc[:(eq / eq.cummax()).idxmin()].idxmax()
    trough = (eq / eq.cummax()).idxmin()
    hold = 0.3 * (eq[trough] / eq[peak_day] - 1)
    zero = pd.Series(0.0, index=idx)
    res["reconcile"] = {"candidate_a_max_dd": ca_dd, "simple_30pct": 0.3 * ca_dd, "hold_no_rebalance": hold,
                        "daily_rebalance": metrics(expose(ca, pd.Series(0.3, index=idx), zero, drift=False))["max_dd"],
                        "monthly_rebalance": metrics(expose(ca, pd.Series(0.3, index=idx), zero))["max_dd"],
                        "peak": str(peak_day.date()), "trough": str(trough.date())}
    return res


def report(R):
    P = lambda v, d=1: "—" if v is None else f"{v * 100:+.{d}f}%"
    A = lambda v, d=0: "—" if v is None else f"{v * 100:.{d}f}%"
    F = lambda v, d=2: "—" if v is None else f"{v:.{d}f}"

    def table(head, body):
        return "<div class=s><table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(
            "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in body) + "</table></div>"
    cols = ["Per year", "Max drawdown", "Longest under water", "Sharpe", "Sortino", "Calmar", "Worst year", "Avg exposure", "Turnover / yr", "Cost drag / yr"]
    met = lambda x: [P(x.get("cagr")), A(x.get("max_dd")), f"{x.get('underwater', '—')}d", F(x.get("sharpe")), F(x.get("sortino")),
                     F(x.get("calmar")), P(x.get("worst_year"), 0), A(x.get("avg_exposure")), F(x.get("turnover"), 2), A(x.get("cost_drag"), 2)]
    fx = "".join(f"<h3>{k}</h3>" + table(["AI exposure"] + cols, [[A(r["exposure"])] + met(r) for r in v]) for k, v in R["fixed"].items())
    dy = ""
    for k, v in R["dynamic"].items():
        body = []
        for r in v:
            body.append([f"<b>{r['rule']}</b> ({'/'.join(A(x) for x in r['targets'])})"] + met(r))
            body.append([f"&nbsp; fixed at the same average exposure ({A(r['matched_exposure']['exposure'])})"] + met(r["matched_exposure"]))
            body.append([f"&nbsp; fixed at the same volatility ({A(r['matched_vol']['exposure'])})"] + met(r["matched_vol"]))
        dy += f"<h3>{k}</h3>" + table(["Rule"] + cols, body)
    ep = R["episodes"]
    false = [e for e in ep if e["sleeve"] > 0]
    eptab = table(["Risk-off from", "to", "Trading days", "AI list during it", "Rise from the low while out"],
                  [[e["from"], e["to"], e["days"], P(e["sleeve"]), P(e["rebound_missed"])] for e in ep])
    at = R["attribution"]
    att = table(["", "Fixed 35%", "Dynamic A (50/35/15)", "Fixed at Dynamic A's average exposure"],
                [[k, f"{P(v['fixed_35'].get('cagr'))} · DD {A(v['fixed_35'].get('max_dd'))} · Sharpe {F(v['fixed_35'].get('sharpe'))}",
                  f"{P(v['dynamic_A'].get('cagr'))} · DD {A(v['dynamic_A'].get('max_dd'))} · Sharpe {F(v['dynamic_A'].get('sharpe'))}",
                  f"{P(v['fixed_at_dynamic_avg'].get('cagr'))} · DD {A(v['fixed_at_dynamic_avg'].get('max_dd'))} · Sharpe {F(v['fixed_at_dynamic_avg'].get('sharpe'))}"]
                 for k, v in at.items()])
    rc = R["reconcile"]
    pit = R.get("pit_groups", "")
    return f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Exposure research</title>
<style>body{{font:15px/1.5 -apple-system,Segoe UI,Arial;max-width:1100px;margin:24px auto;padding:0 14px;color:#1b2a2c}}
.s{{overflow-x:auto}}table{{border-collapse:collapse;font-size:12.5px;margin:6px 0 16px}}
th,td{{border-bottom:1px solid #e2e6e4;padding:5px 7px;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}
th{{color:#5d6d6f;font-weight:600}}h2{{margin-top:28px;font-size:18px}}h3{{font-size:15px;margin:14px 0 2px}}.ft{{color:#5d6d6f;font-size:13px}}</style>
<h1>Exposure research</h1>
<p class=ft>Run {R['run']}{' · DEMO DATA, not real' if R['demo'] else ''} · point-in-time list · whole pot (AI share + cash at ≈Bank Rate) · after costs, trades one close late.
Regime days: {R['regime_days']} · regime changes: {R['switches']}.</p>
<h2>1. Fixed AI exposure</h2>{fx}
<h2>2. Dynamic exposure, with fair comparisons</h2>
<p class=ft>A timing rule that holds more cash will look safer just from the cash. Each rule is compared with fixed exposure at the same average exposure and at the same volatility.</p>{dy}
<h2>3. Risk-off spells: false alarms and missed recoveries</h2>
<p class=ft>{len(ep)} spells; in {len(false)} the AI list rose while we were out (false alarms).</p>{eptab}
<h2>4. Attribution: stock selection vs exposure management</h2>
<p class=ft>Same list, period and execution. Rows = selection, columns = exposure. Dynamic beats "fixed at its average exposure" → timing helps. Candidate A beats equal weight in the same column → selection helps.</p>{att}
<h2>5. Drawdown reconciliation (Candidate A at 30%)</h2>
<ul class=ft><li>Candidate A's own worst fall: {A(rc['candidate_a_max_dd'])} ({rc['peak']} → {rc['trough']}). Simple 30% × that: {A(rc['simple_30pct'], 1)}.</li>
<li>Holding 30% from that peak with no top-ups: {A(rc['hold_no_rebalance'], 1)}. Rebalanced back to 30% monthly: {A(rc['monthly_rebalance'], 1)}. Rebalanced daily: {A(rc['daily_rebalance'], 1)}.</li>
<li>Why they differ: topping back up to 30% while prices fall buys more of the falling sleeve, so the fall compounds (roughly 1 − (1 − 48%)^0.3 ≈ 18% instead of 14.4%). The worst whole-pot fall can also come from a different window than the sleeve's own worst fall.</li></ul>
{pit}
"""


if __name__ == "__main__":
    print("Run via: python -m scanner.momentum_test (it calls this at the end)")
