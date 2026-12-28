"""The hourly watch: a light check during market hours, between the full evening scans.

It does NOT re-score anything. Scores are built on daily closing prices (and that's what the
learning engine tested), so re-scoring on a half-finished day would make signals flicker.
Instead, every hour it checks for events worth knowing about right away:

  🛑 a holding or top pick has hit its stop
  ↘️ a holding has fallen below its 20-day average
  📉📈 a holding or top pick has moved 4%+ today
  ⚡ any stock in the list has moved 8%+ today
  🌧️ the Nasdaq-100 is down 2%+ today

Each event is sent once per day. It also writes docs/live.json, so the dashboard shows prices
from the last hour. Yahoo's free prices can be up to ~15 minutes late, and GitHub may start
runs late, so treat this as an early warning. Stop-loss orders at your broker are the real
protection.

    python -m scanner.watch            # real prices
    python -m scanner.watch --demo     # made-up prices, no alert sent
"""
import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .main import parse_holdings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("watch")

LATEST = Path("data/latest.json")
STATE = Path("data/watch_state.json")
LIVE = Path("docs/live.json")
MOVE_WATCHED, MOVE_ANY, MARKET_DROP = 4.0, 8.0, -2.0


def live_prices(tickers: list[str]) -> tuple[dict[str, float], dict[str, float]]:
    """Latest price and today's low for each ticker that has traded today, from 15-minute bars.
    A market that hasn't opened gives nothing, so an old close is never shown as live. Runs quietly: the Actions log
    is public, so a holding's ticker must never be printed there."""
    import contextlib, io
    import yfinance as yf
    from .data import _Quiet
    with _Quiet(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return _live(yf, tickers)


def _live(yf, tickers):

    raw = yf.download(tickers, period="2d", interval="15m", group_by="ticker",
                      auto_adjust=True, threads=True, progress=False)
    out, lows, today = {}, {}, datetime.now(timezone.utc).date()
    for t in tickers:
        try:
            d = (raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw).dropna(subset=["Close"])
            d = d[[x.date() == today for x in d.index]]
            if len(d):
                out[t], lows[t] = float(d["Close"].iloc[-1]), float(d["Low"].min())
        except (KeyError, TypeError):
            pass
    return out, lows


def check(latest: dict, prices: dict[str, float], holdings: dict, qqq_prev: float | None,
          lows: dict | None = None, bought_today: set = frozenset()) -> list[dict]:
    stocks = latest["stocks"]
    picks = {t for t, v in stocks.items() if v.get("top_pick")}
    watched = set(holdings) | picks
    events = []
    for t, p in prices.items():
        s = stocks.get(t)
        if not s:
            continue
        p = round(p, 2)
        move = (p / s["close"] - 1) * 100
        who = "your holding" if t in holdings else "top pick" if t in picks else None
        low = p if t in bought_today else min(p, round((lows or {}).get(t, p), 2))
        if who and low <= s["stop"]:
            todo = " Sell it in Trading 212 if you still hold it." if t in holdings else ""
            events.append({"key": f"{t}:stop", "text": f"🛑 {t} ({who}) hit its stop {s['stop']:g}: low {low:g}, now {p:g} ({move:+.1f}% today).{todo}"})
        elif t in holdings and p < s["sma20"] <= s["close"]:
            events.append({"key": f"{t}:sma20", "text": f"↘️ {t} (your holding) fell below its 20-day average {s['sma20']:g}: now {p:g}"})
        if who and abs(move) >= MOVE_WATCHED:
            events.append({"key": f"{t}:move{'up' if move > 0 else 'down'}",
                           "text": f"{'📈' if move > 0 else '📉'} {t} ({who}) {move:+.1f}% today, at {p:g}"})
        elif not who and abs(move) >= MOVE_ANY:
            events.append({"key": f"{t}:big", "text": f"⚡ {t} {move:+.1f}% today, at {p:g}"})
    q = prices.get("QQQ")
    if q and qqq_prev:
        qm = (q / qqq_prev - 1) * 100
        if qm <= MARKET_DROP:
            events.append({"key": "market:drop", "text": f"🌧️ Nasdaq-100 {qm:+.1f}% today: the market is selling off. Check your stops."})
    return events


def run(args):
    if not LATEST.exists():
        log.info("No daily scan yet (data/latest.json missing): nothing to watch")
        return
    latest = json.loads(LATEST.read_text())
    holdings = parse_holdings(os.environ.get("HOLDINGS", ""))
    # your Trading 212 holdings, with the trailing stops worked out at the last evening scan
    pf_path, passphrase = Path("docs/portfolio.enc.json"), os.environ.get("PORTFOLIO_PASSPHRASE", "")
    pf = None
    if pf_path.exists() and passphrase and not args.demo:
        try:
            from .portfolio import decrypt
            pf = decrypt(json.loads(pf_path.read_text()), passphrase)
            for h in pf["holdings"]:
                holdings.setdefault(h["ticker"], h.get("avg_price"))
                if not h.get("stop"):
                    continue
                if h["ticker"] in latest["stocks"]:
                    latest["stocks"][h["ticker"]]["stop"] = h["stop"]
                elif h.get("close"):  # a holding outside the list: its levels live only in the encrypted file
                    latest["stocks"][h["ticker"]] = {"close": h["close"], "stop": h["stop"], "sma20": h.get("sma20") or 0,
                                                     "signal": h.get("signal", ""), "top_pick": False, "private": True}
        except Exception as e:
            log.warning("Couldn't read the portfolio file: %s", e)
    live = None
    if not args.demo and os.environ.get("T212_API_KEY"):
        try:
            from . import t212
            live = t212.fetch()
            from .main import RENAMED
            for p_ in (live or {}).get("positions", []):
                holdings.setdefault(RENAMED.get(p_["ticker"], p_["ticker"]), p_["avg_price"])  # anything bought today

        except Exception as e:
            log.warning("Trading 212: %s", e)
    tickers = sorted(set(latest["stocks"]) | set(holdings) | {"QQQ"})

    if args.demo:
        import numpy as np
        rng = np.random.default_rng(0)
        prices = {t: v["close"] * (1 + rng.normal(0, 0.03)) for t, v in latest["stocks"].items()}
        prices["QQQ"], qqq_prev, lows = 97.0, 100.0, {}
    else:
        prices, lows = live_prices(tickers)
        qqq_prev = latest.get("qqq_close")
        if qqq_prev is None:
            from .data import get_prices
            q = get_prices(["QQQ"], period="3mo").get("QQQ")
            qqq_prev = float(q["Close"].iloc[-2]) if q is not None and len(q) > 1 else None

    now = datetime.now(timezone.utc)
    # keep the dashboard's portfolio current through the day (still encrypted; nothing printed).
    # Stops are checked against the same Yahoo prices they were set from, so units always match.
    if live and pf is not None and passphrase:
        try:
            from . import core
            from .main import RENAMED
            from .portfolio import encrypt, refresh_intraday
            pf = refresh_intraday(pf, live, latest, RENAMED, core.ETF, now.isoformat(timespec="minutes"), prices, lows)
            pf_path.write_text(json.dumps(encrypt(pf, passphrase)))
            log.info("Portfolio refreshed from Trading 212")
        except Exception as e:
            log.warning("Portfolio refresh skipped: %s", type(e).__name__)
    LIVE.parent.mkdir(exist_ok=True)
    LIVE.write_text(json.dumps({
        "updated": now.isoformat(timespec="minutes"), "scan_date": latest["date"],
        "prices": {t: {"p": round(p, 2), "chg": round((p / latest["stocks"][t]["close"] - 1) * 100, 2)}
                   for t, p in prices.items() if t in latest["stocks"] and not latest["stocks"][t].get("private")},
    }))

    today = now.date().isoformat()
    bought = {h["ticker"] for h in (pf or {}).get("holdings", []) if str(h.get("opened") or "")[:10] >= today}
    events = check(latest, prices, holdings, qqq_prev, lows, bought)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    import hashlib
    h_ = lambda k: hashlib.sha256((k + passphrase + today).encode()).hexdigest()[:16]  # no tickers in a public file
    sent = set(state.get(today, []))
    new = [e for e in events if h_(e["key"]) not in sent]
    STATE.write_text(json.dumps({today: sorted(sent | {h_(e["key"]) for e in new})}))
    log.info("%d events, %d new", len(events), len(new))  # counts only, never tickers
    if not new:
        return
    body = "\n".join(e["text"] for e in new)
    topic = os.environ.get("NTFY_TOPIC")
    if args.demo:
        print(body)
        return
    if not topic:
        log.info("No NTFY_TOPIC set: alert not sent")  # never print holdings into the public log
        return
    headers = {"Title": f"Intraday: {len(new)} alert{'s' if len(new) != 1 else ''}",
               "Tags": "rotating_light",
               "Priority": "high" if any(":stop" in e["key"] for e in new) else "default"}
    if os.environ.get("DASHBOARD_URL"):
        headers["Click"] = os.environ["DASHBOARD_URL"]
    try:
        requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), headers=headers,
                      timeout=20).raise_for_status()
    except requests.RequestException as e:
        log.error("ntfy alert failed: %s", e)


def main():
    p = argparse.ArgumentParser(description="Hourly watch between daily scans")
    p.add_argument("--demo", action="store_true")
    run(p.parse_args())


if __name__ == "__main__":
    main()
