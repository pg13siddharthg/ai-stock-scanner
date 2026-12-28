"""Your position manager: one suggested action per holding, plus a portfolio overview.

These are discipline rules, not predictions. The scanner's tests found no proven edge in picking
stocks within this list, so it doesn't pretend to forecast. What it does is apply the habits that
protect money: cut losers at the stop, protect gains with a trailing stop, don't let one position
dominate, don't add to losers, and know when results are due. The exit rules are the ones that did
best in the trade plan test (see the Learning engine section).

Priority of actions: Exit > Trim > Add > Hold. Earnings warnings are added to any of them.
"""
import re
import base64
import json
import logging
import os
from datetime import date

import numpy as np
import pandas as pd

from .signals import AVOID, BUY, EARN, EXIT, TIGHT, WATCH

log = logging.getLogger("scanner")

MAX_WEIGHT = 0.20       # one holding above 20% of the portfolio: suggest trimming
MAX_ADD_WEIGHT = 0.15   # don't suggest adding to anything already above 15%
MAX_CATEGORY = 0.40     # one category above 40%: flag concentration


def _num(d: dict, *words):
    """First number in a (possibly nested) dict whose key contains all the words."""
    for k, v in (d or {}).items():
        if isinstance(v, dict):
            n = _num(v, *words)
            if n is not None:
                return n
        elif isinstance(v, (int, float)) and all(w in k.lower() for w in words):
            return float(v)
    return None


GIVEBACK_WARN, GIVEBACK_ACT = 0.15, 0.20   # your pain threshold: share of the best gain given back


def manage(t212: dict, df: pd.DataFrame, hists: dict[str, pd.DataFrame], plan: dict, today: date) -> dict:
    rows = df.set_index("ticker")
    positions = t212["positions"]
    invested = sum(p["value"] for p in positions)
    cash = _num(t212.get("summary"), "free") or _num(t212.get("summary"), "available") or 0.0
    total = _num(t212.get("summary"), "total") or (invested + cash)
    total = total if total > 0 else invested or 1.0
    k = plan.get("stop_mult", 2.0)

    out, risk_total, by_cat, earnings = [], 0.0, {}, []
    for p in positions:
        t = p["ticker"]
        weight = p["value"] / total
        pnl_pct = p["pnl"] / p["cost"] if p["cost"] else 0.0
        h = {"ticker": t, "name": p["name"], "quantity": p["quantity"], "avg_price": p["avg_price"],
             "price": p["price"], "value": round(p["value"], 2), "pnl": round(p["pnl"], 2),
             "pnl_pct": round(pnl_pct, 4), "weight": round(weight, 4), "opened": p["opened"]}
        if t not in rows.index or t not in hists:
            h.update({"action": "hold", "headline": "Not in the scan list, so no signals",
                      "reasons": ["Add it to universe.csv to get stops and signals for it."], "category": "Not scanned"})
            by_cat["Not scanned"] = by_cat.get("Not scanned", 0) + weight
            out.append(h)
            continue
        r, hist = rows.loc[t], hists[t]
        cat = r["category"]
        by_cat[cat] = by_cat.get(cat, 0) + weight
        atr, close = float(r["atr"]), float(r["close"])

        # stops: the initial stop from the buy price, and a trailing stop under the highest close since
        opened = pd.Timestamp(p["opened"]) if p["opened"] else hist.index[-60]
        since = hist[hist.index >= opened]
        peak = float(since["Close"].max()) if len(since) else close
        atr_entry = float(since["atr"].iloc[0]) if len(since) and pd.notna(since["atr"].iloc[0]) else atr
        initial = p["avg_price"] - k * atr_entry
        trailing = peak - k * atr if plan.get("trailing") else initial
        # profit lock (your pain threshold): once the best gain reaches 1R, don't give back more than
        # 20% of it (warning at 15%). Adaptive: on small gains it allows at least a normal day's move
        # (1 ATR) of breathing room, and it never drops below the buy price.
        gain_peak = peak - p["avg_price"]
        armed = atr_entry > 0 and gain_peak >= k * atr_entry
        lock = warn_lvl = None
        giveback = (peak - close) / gain_peak if gain_peak > 0 else 0.0
        if armed:
            lock = max(p["avg_price"], min(p["avg_price"] + (1 - GIVEBACK_ACT) * gain_peak, peak - atr))
            warn_lvl = max(p["avg_price"], min(p["avg_price"] + (1 - GIVEBACK_WARN) * gain_peak, peak - 0.75 * atr))
        stop = max(initial, trailing, lock or 0.0, close * 0.01)
        days_held = int(len(since)) - 1 if len(since) else 0
        r_mult = (close - p["avg_price"]) / (k * atr_entry) if atr_entry else 0.0
        risk_gbp = max(0.0, (close - stop) / close) * p["value"]
        risk_total += risk_gbp
        h.update({"category": cat, "signal": r["signal"], "stop": round(stop, 2),
                  "composite": float(r["composite"]), "atr": atr, "top_pick": bool(r.get("top_pick", False)),
                  "close": close, "sma20": float(r["sma20"]),
                  "stop_kind": ("profit lock" if lock and lock >= max(initial, trailing)
                                else "trailing" if plan.get("trailing") and trailing > initial else "initial"),
                  "peak": round(peak, 4), "peak_gain_pct": round(gain_peak / p["avg_price"], 4) if p["avg_price"] else 0.0,
                  "giveback": round(giveback, 3), "lock": round(lock, 4) if lock else None,
                  "lock_warn": round(warn_lvl, 4) if warn_lvl else None, "lock_armed": bool(armed),
                  "stop_gap": round(stop / close - 1, 4), "days_held": days_held,
                  "r_multiple": round(r_mult, 2), "risk_to_stop": round(risk_gbp, 2),
                  "currency": r["currency"], "next_earnings": r.get("next_earnings") or ""})

        reasons, action, headline = [], "hold", ""
        ext = close / float(r["sma20"]) - 1 if r["sma20"] else 0.0
        target = plan.get("target_r")
        # --- exit
        if armed and close <= lock:
            action, headline = "exit", (f"Pain threshold hit: gave back {giveback:.0%} of its best gain "
                                        f"(peak {peak:,.2f}). " + ("Lock in the rest" if giveback < 1
                                        else "The whole gain is gone: get out before it becomes a real loss"))
        elif close <= stop:
            action, headline = "exit", f"Closed below its {h['stop_kind']} stop ({stop:,.2f})"
        elif r["signal"] == EXIT:
            action, headline = "exit", "Signal turned to Exit: weak chart and weak fundamentals"
        elif r["signal"] == AVOID and pnl_pct < 0:
            action, headline = "exit", "Signal is Avoid and the position is losing: the reason for owning it has weakened"
        elif days_held >= plan.get("time_limit", 15) and r_mult < 0.5 and r["signal"] not in (BUY, TIGHT):
            action, headline = "exit", f"No real progress after {days_held} trading days (the tested plan sells after {plan.get('time_limit', 15)})"
        # --- trim
        elif target and r_mult >= target:
            action, headline = "trim", f"Reached its target ({target}× the risk): take some profit and raise the stop to your buy price"
        elif weight > MAX_WEIGHT:
            action, headline = "trim", f"It's {weight:.0%} of your portfolio: one stock this size can do real damage"
        elif r["rsi"] >= 80 and ext > 0.25:
            action, headline = "trim", f"Very stretched (RSI {r['rsi']:.0f}, {ext:.0%} above its 20-day average): consider taking some profit"
        # --- add
        elif (pnl_pct > 0 and r["signal"] in (BUY, TIGHT, WATCH) and ext <= 0.10
              and weight < MAX_ADD_WEIGHT and r["signal"] != EARN and r["tech_score"] >= 2):
            action, headline = "add", "In profit, still a buy-type chart and not stretched: adding is reasonable"
        else:
            headline = "Nothing to do"
            if pnl_pct <= 0 and r["signal"] in (BUY, TIGHT, WATCH):
                reasons.append("Rule: never add to a losing position, however good the chart looks.")
            elif r.get("buy_below"):          # only useful when adding is allowed at all
                reasons.append(f"Stretched: wait for it to drop below {r['buy_below']:g} before adding.")

        if armed and close <= warn_lvl and action != "exit":
            h["pain_warning"] = True
            reasons.insert(0, f"⚠️ Pain warning: it has given back {giveback:.0%} of its best gain. "
                              f"It sells at {lock:,.2f} (the profit lock) if it keeps falling.")
            if action == "hold":
                headline = f"Pain warning: gave back {giveback:.0%} of its best gain"
        elif armed:
            reasons.append(f"Profit lock armed at {lock:,.2f}: keeps at least {1 - GIVEBACK_ACT:.0%} of the best gain "
                           f"(peak {peak:,.2f}, given back {max(giveback, 0):.0%} so far).")
        if r["signal"] == EARN or (r.get("next_earnings") and 0 <= (date.fromisoformat(r["next_earnings"]) - today).days <= 7):
            when = date.fromisoformat(r["next_earnings"]).strftime("%a %-d %b") if r.get("next_earnings") else "soon"
            reasons.append(f"Results due {when}: decide now whether to hold through them. They can move the price 10%+ either way.")
            earnings.append(t)
        gap = "already broken" if close <= stop else f"{h['stop_gap']:+.1%} away"
        reasons.append(f"Stop {stop:,.2f} ({gap}); held {days_held} trading days; {r_mult:+.1f}R so far "
                       f"(R = the amount risked at the start).")
        h.update({"action": action, "headline": headline, "reasons": reasons})
        out.append(h)

    order = {"exit": 0, "trim": 1, "add": 2, "hold": 3}
    out.sort(key=lambda x: (order[x["action"]], -x["value"]))
    cats = sorted(({"category": c, "weight": round(w, 4)} for c, w in by_cat.items()), key=lambda x: -x["weight"])
    warnings = [f"{c['weight']:.0%} of your portfolio is in {c['category']}" for c in cats if c["weight"] > MAX_CATEGORY]
    ai_share = sum(c["weight"] for c in cats if c["category"] != "Not scanned")
    return {
        "date": today.isoformat(), "total": round(total, 2), "invested": round(invested, 2),
        "cash": round(cash, 2), "pnl": round(sum(p["pnl"] for p in positions), 2),
        "risk_to_stops": round(risk_total, 2), "risk_pct": round(risk_total / total, 4),
        "ai_share": round(ai_share, 4), "categories": cats, "warnings": warnings,
        "earnings": earnings, "holdings": out,
        "bar": max((h_.index[-1] for h_ in hists.values() if len(h_)), default=pd.Timestamp(today)).date().isoformat(),
        "stops": {h["ticker"]: h.get("stop") for h in out if h.get("stop")},
    }


# ---------- encryption: the dashboard is public, so the portfolio is stored scrambled ----------

ITERATIONS = 600_000


def encrypt(obj: dict, passphrase: str) -> dict:
    """AES-256-GCM with a key derived from your passphrase (PBKDF2-SHA256, 600k rounds).
    The dashboard decrypts it in your browser; the passphrase never leaves your phone."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS).derive(passphrase.encode())
    data = AESGCM(key).encrypt(iv, json.dumps(obj).encode(), None)
    b64 = lambda b: base64.b64encode(b).decode()
    return {"v": 1, "iter": ITERATIONS, "salt": b64(salt), "iv": b64(iv), "data": b64(data)}


def decrypt(blob: dict, passphrase: str) -> dict:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    d = lambda s: base64.b64decode(s)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=d(blob["salt"]), iterations=blob["iter"]).derive(passphrase.encode())
    return json.loads(AESGCM(key).decrypt(d(blob["iv"]), d(blob["data"]), None))


def alert_lines(pf: dict) -> list[str]:
    """For the phone alert: tickers and actions only, no amounts (ntfy topics are not truly private)."""
    icon = {"exit": "🔴 EXIT", "trim": "🟡 TRIM", "add": "🟢 ADD?", "hold": "⚪ HOLD"}
    lines = ["📌 YOUR PORTFOLIO"]
    for h in pf["holdings"]:
        if h["action"] != "hold" or h.get("pain_warning") or any("Results due" in x for x in h["reasons"]):
            extra = " ⚠️ results soon" if h["ticker"] in pf["earnings"] else ""
            tag = "🟠 PAIN" if h.get("pain_warning") and h["action"] == "hold" else icon[h["action"]]
            lines.append(f"{tag} {h['ticker']}: {h['headline']}{extra}")
    holds = [h["ticker"] for h in pf["holdings"] if h["action"] == "hold" and not h.get("pain_warning")
             and h["ticker"] not in pf["earnings"]]
    if holds:
        lines.append("⚪ Hold: " + ", ".join(holds))
    lines += [f"⚠️ {w}" for w in pf["warnings"]]
    if any(h["action"] == "add" for h in pf["holdings"]):
        lines.append("ADD? = a candidate: today's plan decides which buys get funded, in order of conviction.")
    lines.append("Details: unlock My portfolio on the dashboard.")
    return lines


def mark_stop_hit(h: dict, low: float) -> None:
    """The stop was touched: from here on every part of the card says the same thing."""
    stop = h["stop"]
    h.update({"action": "exit", "stop_hit": True, "stop_hit_at": round(low, 4),
              "headline": f"Hit its stop: fell to {low:,.2f}, stop {stop:,.2f}. The plan is to sell",
              "reasons": ["The scanner can't sell for you: it only reads your account. If you still hold this, "
                          "the sale is yours to make in Trading 212.",
                          "A price that recovers after touching the stop doesn't cancel it. The trade plan was tested that way."]})
    h.pop("pain_warning", None)


def carry_stop_hits(pf: dict, prev: dict, hists: dict) -> dict:
    """Evening scan: a stop touched during the day stays hit, even if the close recovered or the
    daytime checks never ran. Uses the stops that were in force before this scan."""
    old = {h["ticker"]: h for h in prev.get("holdings", [])}
    since = pd.Timestamp(prev.get("bar") or prev.get("date") or "2100-01-01")
    for h in pf["holdings"]:
        o = old.get(h["ticker"])
        if not o or not o.get("stop") or h.get("sleeve") == "core" or o.get("opened") != h.get("opened"):
            continue
        low = o.get("stop_hit_at")
        hist = hists.get(h["ticker"])
        if low is None and hist is not None:
            bars = hist[(hist.index > since) & (hist.index.strftime("%Y-%m-%d") > str(h.get("opened") or "")[:10])]
            if len(bars) and float(bars["Low"].min()) <= o["stop"]:
                low = float(bars["Low"].min())
        if low is not None:
            h["stop"] = o["stop"]
            if h.get("close"):
                h["stop_gap"] = round(h["stop"] / h["close"] - 1, 4)
            mark_stop_hit(h, low)
    order = {"exit": 0, "trim": 1, "add": 2, "hold": 3}
    pf["holdings"].sort(key=lambda x: (order.get(x["action"], 3), -x["value"]))
    # sold after the prices in this scan: still waiting for a fresh score
    held = {h["ticker"] for h in pf["holdings"]}
    pf["sold"] = [s for s in prev.get("sold", []) if s["ticker"] not in held and s["date"] > pf.get("bar", "")]
    pf["stops"] = {h["ticker"]: h.get("stop") for h in pf["holdings"] if h.get("stop")}
    return pf


def refresh_intraday(pf: dict, live: dict, latest: dict, renamed: dict, core_etf: str, now_iso: str,
                     yahoo: dict | None = None, lows: dict | None = None) -> dict:
    """Hourly: bring last night's portfolio up to date with Trading 212 (positions, prices, cash).

    Stops, signals and headlines stay from the evening scan, which has the full price history.
    Positions bought today get a basic entry until the evening scan checks them properly;
    sold positions drop out. A holding now at or below its stop is flagged to sell.
    """
    old = {h["ticker"]: h for h in pf.get("holdings", [])}
    summ = live.get("summary") or {}
    positions = live.get("positions") or []
    invested = sum(p["value"] for p in positions)
    cash = _num(summ, "free") or _num(summ, "available") or 0.0
    total = _num(summ, "total") or (invested + cash) or 1.0
    out = []
    for p in positions:
        t = renamed.get(p["ticker"], p["ticker"])
        pnl_pct = p["pnl"] / p["cost"] if p["cost"] else 0.0
        h = dict(old[t]) if t in old else {
            "ticker": t, "name": p["name"], "opened": p["opened"], "action": "hold",
            "headline": "New today: full checks after the evening scan",
            "reasons": ["Bought since the last evening scan. Stops and signals are worked out tonight."],
            "category": "Core ETF" if t == core_etf else "New today",
            "sleeve": "core" if t == core_etf else "swing", "new_today": True,
        }
        if t not in old and t in (latest.get("stocks") or {}):
            st = latest["stocks"][t]
            h.update({"stop": st.get("stop"), "signal": st.get("signal", ""), "currency": st.get("currency")})
        h.update({"quantity": p["quantity"], "avg_price": p["avg_price"], "price": p["price"],
                  "value": round(p["value"], 2), "pnl": round(p["pnl"], 2), "pnl_pct": round(pnl_pct, 4),
                  "weight": round(p["value"] / total, 4)})
        stop, px = h.get("stop"), (yahoo or {}).get(t)
        if stop and px and h.get("sleeve") != "core":
            h["stop_gap"] = round(stop / px - 1, 4)
            # today's low counts too, so a dip between two checks isn't missed (not for shares bought today:
            # the low may have come before you bought)
            low = px if str(p.get("opened") or "")[:10] >= now_iso[:10] else min(px, (lows or {}).get(t) or px)
            if low <= stop and not h.get("stop_hit"):
                mark_stop_hit(h, low)
            elif not h.get("stop_hit"):
                h["reasons"] = [re.sub(r"^Stop ([\d,.]+) \([^)]*\); (held \d+ trading days); .*$",
                                       lambda m: f"Stop {m[1]} ({stop / px - 1:+.1%} from the {px:,.2f} price at the last check); {m[2]}.", x)
                                for x in h.get("reasons", [])]
        out.append(h)
    # sold since the last evening scan: last night's score is out of date for you, so no buy until the next scan
    held = {h["ticker"] for h in out}
    sold = {s["ticker"]: s["date"] for s in pf.get("sold", [])}
    sold.update({t: now_iso[:10] for t, h in old.items() if t not in held and h.get("sleeve") != "core"})
    pf["sold"] = [{"ticker": t, "date": d} for t, d in sorted(sold.items()) if t not in held]
    order = {"exit": 0, "trim": 1, "add": 2, "hold": 3}
    out.sort(key=lambda x: (order.get(x["action"], 3), -x["value"]))
    cats = {}
    for h in out:
        cats[h.get("category", "Other")] = cats.get(h.get("category", "Other"), 0) + h["value"] / total
    def risk_of(h):
        px = (yahoo or {}).get(h["ticker"]) or h.get("close")
        return max(0.0, (px - h["stop"]) / px) * h["value"] if px else 0.0
    risk = sum(risk_of(h) for h in out if h.get("stop") and h.get("sleeve") != "core")
    pf.update({"holdings": out, "total": round(total, 2), "invested": round(invested, 2), "cash": round(cash, 2),
               "pnl": round(sum(p["pnl"] for p in positions), 2), "risk_to_stops": round(risk, 2),
               "risk_pct": round(risk / total, 4),
               "categories": [{"category": c, "weight": round(w, 4)} for c, w in sorted(cats.items(), key=lambda x: -x[1])],
               "core_value": round(sum(h["value"] for h in out if h.get("sleeve") == "core"), 2),
               "swing_value": round(sum(h["value"] for h in out if h.get("sleeve") != "core"), 2),
               "stops": {h["ticker"]: h.get("stop") for h in out if h.get("stop")},
               "updated": now_iso})
    return pf
