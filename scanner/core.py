"""Core + swing: longer holds at the centre of the portfolio, short swing trades around them.

Opportunistic accumulation
  - A master core list (the 8 best qualifiers) is re-ranked every day.
  - Core buying is opportunistic: a master-list stock is only bought when it offers a good entry,
    one third of its share at a time (tranches). Triggers, all inside a long-term uptrend:
      pullback  : the price is back in its buy zone, between its 20- and 50-day averages
      oversold  : RSI 40 or lower while still above the 200-day average
      sharp dip : down 6% or more over 5 days while still above the 200-day average
      confirmed : it's also a swing top pick today (passed every check), so it's bought as core,
                  not as a swing trade: one brain, one label
    Not during earnings week. The core share is a ceiling, not a target: the pot grows as
    opportunities come, and unused money stays available for swing trades.

Core pot
  - Picked by 6-month momentum (skipping the last month): the strategy lab's best longer-hold
    result. To qualify: rising over 6 months, above its 200-day average, fundamentals not negative.
  - Held for months, not days. No time limit. It sells when the long-term trend breaks (a close
    3% under the 200-day average), fundamentals turn negative, or momentum fades to the bottom third.
  - Pain threshold, adapted for long holds: armed once the gain reaches +15%. It warns at 15% of
    the best gain given back and sells at 20%, but always allows about three normal days' moves
    (3 ATR) so ordinary swings don't shake you out. It never sells below the buy price.

Swing pot
  - Everything else, managed by the existing swing rules (position manager in portfolio.py).

Which holdings are core is decided once and remembered inside the encrypted portfolio file. You can
also name them yourself with the optional CORE_TICKERS GitHub secret (e.g. "NVDA,TSM,RR.L").
"""
import pandas as pd

DEFAULT_COUNT = 4           # core slots (how many long holds at most)
MASTER = 8                  # the master core list: the best qualifiers, reviewed every day
ARM_GAIN = 0.15             # core profit lock arms at +15%
WARN, ACT = 0.15, 0.20      # share of the best gain given back
CUSHION_WARN, CUSHION_ACT = 2.5, 3.0   # minimum room below the peak, in ATRs
TREND_BREAK = 0.97          # a close 3% under the 200-day average
FADED = 0.33                # momentum in the bottom third of the list


def rank(df: pd.DataFrame, extra: pd.DataFrame, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rank core candidates on the public list; private holdings are scored against the same
    distribution but never appear in the public ranking."""
    pub = df["m6_1"].dropna().astype(float).sort_values().values

    def pct(x):
        return None if x is None or pd.isna(x) or not len(pub) else round(float((pub < x).mean()), 3)

    def add(d: pd.DataFrame) -> pd.DataFrame:
        d = d.copy()
        if d.empty:
            for c in ("m6_pct", "core_ok", "core_rank", "core_target"):
                d[c] = None
            return d
        d["m6_pct"] = [pct(x) for x in d["m6_1"]]
        d["core_ok"] = [bool(m is not None and not pd.isna(m) and m > 0 and s2 is not None and not pd.isna(s2)
                             and c > s2 and f >= 0 and sig != "🔴 Exit / avoid" and (p or 0) >= 0.5)
                        for m, s2, c, f, sig, p in zip(d["m6_1"], d["sma200"], d["close"], d["fund_score"],
                                                       d["signal"], d["m6_pct"])]
        return d

    df, extra = add(df), add(extra)
    order = df[df["core_ok"]].sort_values("m6_1", ascending=False).index
    df["core_rank"] = None
    df.loc[order, "core_rank"] = range(1, len(order) + 1)
    df["core_target"] = df["core_rank"].map(lambda r: r is not None and not pd.isna(r) and r <= MASTER)  # master list
    df = _zones(df)
    if not extra.empty:
        extra["core_rank"], extra["core_target"] = None, False
        extra = _zones(extra)
    return df, extra


def _zones(d: pd.DataFrame) -> pd.DataFrame:
    """Buy zone and today's opportunity for each stock (only meaningful for core qualifiers)."""
    lo_l, hi_l, opp_l = [], [], []
    for r in d.to_dict("records"):
        s20, s50, s200, c = r.get("sma20"), r.get("sma50"), r.get("sma200"), r["close"]
        if not r.get("core_ok") or s50 is None or pd.isna(s50) or s200 is None or pd.isna(s200):
            lo_l.append(None); hi_l.append(None); opp_l.append(None)
            continue
        lo = max(min(s20, s50) * 0.98, s200)
        hi = max(s20, s50) * 1.01
        why = None
        if r.get("signal") == "⚠️ Earnings risk":
            why = None
        elif r.get("top_pick"):
            why = "passed every swing check today (a top pick), so momentum and the chart agree"
        elif lo <= c <= hi:
            why = "pullback into its buy zone (between its 20- and 50-day averages)"
        elif r.get("rsi") is not None and r["rsi"] <= 40 and c > s200:
            why = f"oversold (RSI {r['rsi']:.0f}) while still in a long-term uptrend"
        elif r.get("chg_5d") is not None and r["chg_5d"] <= -6 and c > s200:
            why = f"sharp dip ({r['chg_5d']:+.0f}% in 5 days) while still in a long-term uptrend"
        lo_l.append(round(float(lo), 2)); hi_l.append(round(float(hi), 2)); opp_l.append(why)
    d = d.copy()
    d["core_zone_lo"], d["core_zone_hi"], d["core_opp"] = lo_l, hi_l, opp_l
    return d


def manage(pf: dict, rows: pd.DataFrame, prev: dict, named: str, n: int) -> dict:
    R = rows.set_index("ticker")
    explicit = {t.strip().upper() for t in named.split(",") if t.strip()}
    sleeves, n_core = {}, 0
    holdings = sorted(pf["holdings"], key=lambda h: -h["value"])
    for h in holdings:
        t = h["ticker"]
        if explicit:
            sl = "core" if t.upper() in explicit else "swing"
        elif t in prev:
            sl = prev[t]
        else:
            ok = t in R.index and bool(R.loc[t].get("core_target") or R.loc[t].get("core_ok"))
            sl = "core" if ok and n_core < n else "swing"
        n_core += sl == "core"
        sleeves[t] = h["sleeve"] = sl
        if sl == "core" and t in R.index and h.get("atr"):
            _core_rules(h, R.loc[t])
        elif sl == "swing" and t in R.index:
            m = R.loc[t].get("m6_1")
            if m is None or pd.isna(m):
                h["reasons"].append("Swing only for now: it's too new for the core pot (needs about 6 months of prices).")
    order = {"exit": 0, "trim": 1, "add": 2, "hold": 3}
    pf["holdings"] = sorted(holdings, key=lambda x: (order.get(x["action"], 3), -x["value"]))
    pf["sleeves"] = sleeves
    pf["core_count"] = n
    pf["core_targets"] = (rows[rows["core_target"] == True].sort_values("core_rank")["ticker"].tolist()
                          if "core_target" in rows else [])
    pf["stops"] = {h["ticker"]: h.get("stop") for h in pf["holdings"] if h.get("stop")}
    pf["core_value"] = round(sum(h["value"] for h in holdings if h["sleeve"] == "core"), 2)
    return pf


def _core_rules(h: dict, r) -> None:
    avg, close, atr, peak = h["avg_price"], h["close"], h["atr"], h.get("peak") or h["close"]
    s200 = None if r.get("sma200") is None or pd.isna(r.get("sma200")) else float(r["sma200"])
    g = peak - avg
    armed = avg > 0 and g / avg >= ARM_GAIN
    giveback = (peak - close) / g if g > 0 else 0.0
    lock = max(avg, min(avg + (1 - ACT) * g, peak - CUSHION_ACT * atr)) if armed else None
    warn = max(avg, min(avg + (1 - WARN) * g, peak - CUSHION_WARN * atr)) if armed else None
    floor = avg - 4 * atr                       # disaster floor before the trend rules have room to work
    trend = s200 * TREND_BREAK if s200 else None
    stop = max(floor, trend or 0.0, lock or 0.0, close * 0.01)
    kind = "profit lock" if lock and stop == lock else "200-day trend" if trend and stop == trend else "disaster floor"
    pct, fund = r.get("m6_pct"), float(r["fund_score"])
    ext = close / float(r["sma20"]) - 1 if r.get("sma20") else 0.0
    reasons = []
    if armed and close <= lock:
        action, head = "exit", (f"Core pain threshold hit: gave back {giveback:.0%} of its best gain (peak {peak:,.2f})")
    elif trend and close < trend:
        action, head = "exit", "Long-term trend broken: closed over 3% below its 200-day average"
    elif close <= floor:
        action, head = "exit", "Fell to its disaster floor (4 normal days' moves under your buy price)"
    elif fund <= -1:
        action, head = "exit", "Fundamentals turned negative: the long-term case has weakened"
    elif pct is not None and pct < FADED:
        action, head = "trim", "Momentum has faded to the bottom third: swap it at the monthly core review"
    elif r.get("core_target") and r.get("core_opp") and h["weight"] < 0.25:
        action, head = "add", f"Opportunity to accumulate: {r['core_opp']}"
    else:
        action, head = "hold", "Core hold: long-term trend and momentum intact"
    if armed and warn and close <= warn and action != "exit":
        h["pain_warning"] = True
        reasons.append(f"⚠️ Pain warning: given back {giveback:.0%} of its best gain. Sells at {lock:,.2f} if it keeps falling.")
        if action == "hold":
            head = f"Pain warning: gave back {giveback:.0%} of its best gain"
    else:
        h.pop("pain_warning", None)
    reasons.append(f"Core holding: judged on months, not days. 6-month momentum {r['m6_1']:+.0%}"
                   f"{f' (better than {pct:.0%} of the list)' if pct is not None else ''}; "
                   f"{'above' if s200 and close > s200 else 'below'} its 200-day average"
                   f"{f' ({s200:,.2f})' if s200 else ''}.")
    reasons.append(f"Stop {stop:,.2f} ({kind}). Profit lock "
                   + (f"armed at {lock:,.2f} (keeps 80% of the best gain)." if armed
                      else f"arms once it's up {ARM_GAIN:.0%} (now {h['pnl_pct']:+.0%})."))
    h.update({"action": action, "headline": head, "reasons": reasons, "stop": round(stop, 2), "stop_kind": kind,
              "stop_gap": round(stop / close - 1, 4), "lock": round(lock, 4) if lock else None,
              "lock_armed": bool(armed), "giveback": round(giveback, 3),
              "m6_1": r.get("m6_1"), "m6_pct": pct, "sma200": s200,
              "risk_to_stop": round(max(0.0, (close - stop) / close) * h["value"], 2)})
