"""Daily AI stock scan.

    python -m scanner.main                  # real data from Yahoo Finance
    python -m scanner.main --demo           # made-up data, works offline
    python -m scanner.main --no-alert       # skip the phone notification

Reads universe.csv, scores every stock marked in_scan, and writes:
    docs/index.html     the dashboard (GitHub Pages serves this folder)
    docs/results.csv    today's scores, for pasting into your tracking sheet
    data/history.csv    every day's scores, appended
and sends a short ntfy notification if the NTFY_TOPIC setting exists.
"""
import argparse
import logging
import os
from datetime import date
from pathlib import Path

import pandas as pd

from . import backtest, changes, engine, fundamental, report, scorecard, signals, technical
from .data import BENCHMARKS, parse_date

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("scanner")


def load_universe(path: str) -> pd.DataFrame:
    u = pd.read_csv(path)
    u["in_scan"] = u["in_scan"].astype(str).str.upper().isin(["TRUE", "YES", "Y", "1"])
    return u[u["in_scan"]].reset_index(drop=True)


def demo_changes(df: pd.DataFrame) -> dict:
    t = df["ticker"].tolist()
    return {"previous": "demo", "items": [
        {"ticker": t[0], "kind": "top_in", "text": f"{t[0]} is a new top pick (was Watch)"},
        {"ticker": t[3], "kind": "up", "text": f"{t[3]} upgraded: Watch → Tight-stop trade"},
        {"ticker": t[-1], "kind": "down", "text": f"{t[-1]} downgraded: No action → Avoid"}]}


def demo_scorecard() -> dict:
    return {"days": 0, "demo": True}


def run(args) -> pd.DataFrame:
    universe = load_universe(args.universe)
    tickers = universe["ticker"].tolist()
    log.info("Scanning %d stocks", len(tickers))

    if args.demo:
        from . import demo
        prices = demo.get_prices(tickers)
        bench = {m: demo.get_benchmark(b) for m, b in BENCHMARKS.items()}
        funds = demo.get_fundamentals(tickers)
    else:
        from . import data
        prices = data.get_prices(tickers)
        bp = data.get_prices(list(BENCHMARKS.values()))
        bench = {m: bp[b]["Close"] for m, b in BENCHMARKS.items() if b in bp}
        funds = data.get_fundamentals(list(prices), force=args.refresh_fundamentals)

    today = date.today()
    # 1. indicators and the five technical parts for every stock
    hists = {u["ticker"]: technical.score_history(prices[u["ticker"]], bench.get(u["market"]))
             for _, u in universe.iterrows() if u["ticker"] in prices}

    # 2. the learning engine: retrain about monthly, then score with its current weights
    model = engine.load()
    if engine.due(model, force=args.retrain) and not args.demo:
        model = engine.retrain(hists, model)
    elif args.demo and args.retrain:
        model = engine.retrain(hists, model)
    weights = model["weights"]
    for h in hists.values():
        h["tech_score"] = technical.combine(h, weights)

    rows, skipped = [], [t for t in tickers if t not in prices]
    for _, u in universe.iterrows():
        t = u["ticker"]
        if t not in prices:
            continue
        hist = hists[t]
        last = hist.iloc[-1]
        if pd.isna(last["tech_score"]):
            skipped.append(t)
            continue
        f = funds.get(t, {})
        fund_score, fund_reasons, fund_found = fundamental.score(f)
        nxt = parse_date(f.get("next_earnings"))
        tech_score = float(last["tech_score"])
        bt = backtest.setup_stats(hist)
        close, prev = float(last["Close"]), float(hist["Close"].iloc[-2])
        stop = close - 2 * float(last["atr"])
        rows.append({
            "ticker": t, "company": u["company"], "category": u["category"],
            "market": u["market"], "ai_exposure": u.get("ai_exposure", ""),
            "currency": "GBp" if u["market"] == "UK" else "USD",
            "close": round(close, 2), "chg_1d": round((close / prev - 1) * 100, 2),
            "chg_20d": round(float(hist["Close"].pct_change(20).iloc[-1]) * 100, 1),
            "fund_score": fund_score, "fund_inputs": fund_found,
            "tech_score": tech_score,
            "composite": signals.composite(fund_score, tech_score),
            "signal": signals.decide(fund_score, tech_score, nxt, today),
            "next_earnings": nxt.isoformat() if nxt else "",
            "rsi": round(float(last["rsi"]), 0),
            "sma20": round(float(last["sma20"]), 2),
            "sma50": None if pd.isna(last["sma50"]) else round(float(last["sma50"]), 2),
            "sma200": None if pd.isna(last["sma200"]) else round(float(last["sma200"]), 2),
            "rel_vol": None if pd.isna(last["rel_vol"]) else round(float(last["rel_vol"]), 2),
            "profile": f.get("profile") or {}, "quarters": f.get("quarters") or [],
            "fund_fetched": f.get("fetched", ""),
            "stop": round(stop, 2), "stop_pct": round((stop / close - 1) * 100, 1),
            "tech_reason": technical.describe(last),
            "fund_reason": "; ".join(fund_reasons) or "no analyst data",
            "parts": {k[2:]: float(last[k]) for k in
                      ["t_trend", "t_macd", "t_momentum", "t_volume", "t_relative"]},
            "bt_bucket": bt.get("bucket"), "bt_cases": bt.get("cases", 0),
            "bt_win": bt.get("win_rate"), "bt_avg": bt.get("avg_ret"),
            "bt_base": bt.get("base_win_rate"),
            "spark": [round(float(x), 2) for x in hist["Close"].tail(60)],
            "last_bar": hist.index[-1].date().isoformat(),
        })

    df = signals.add_ranks(signals.apply_quality_gate(pd.DataFrame(rows)))
    df = df.sort_values(["rank_overall", "ticker"]).reset_index(drop=True)
    # category medians, so each stock's valuation and growth can be compared with its peers
    peer_keys = ["forwardPE", "priceToSalesTrailing12Months", "revenueGrowth",
                 "operatingMargins", "grossMargins", "enterpriseToEbitda"]
    prof = pd.DataFrame([{**{k: (p or {}).get(k) for k in peer_keys}, "category": c}
                         for p, c in zip(df["profile"], df["category"])])
    medians = {c: {k: (None if pd.isna(v) else round(float(v), 3)) for k, v in g[peer_keys]
                   .apply(pd.to_numeric, errors="coerce").median().items()}
               for c, g in prof.groupby("category")}
    diff = demo_changes(df) if args.demo else changes.compare(df, "data/history.csv", today.isoformat())
    kinds = {i["ticker"]: i["kind"] for i in diff["items"]}
    df["change"] = df["ticker"].map(kinds).fillna("")
    if not args.demo:
        report.append_history(df, "data/history.csv", today)
    card = scorecard.build("data/history.csv", prices) if not args.demo else demo_scorecard()
    meta = {
        "engine": {k: model.get(k) for k in ("version", "weights", "trained", "promoted_on",
                                               "last_check", "history")},
        "scorecard": card,
        "changes": diff,
        "peer_medians": medians,
        "run_date": today.isoformat(), "demo": args.demo, "scanned": len(df),
        "skipped": skipped, "latest_bar": df["last_bar"].max() if len(df) else "",
        "dashboard_url": os.environ.get("DASHBOARD_URL", ""),
    }
    if skipped:
        log.warning("Skipped (no usable data): %s", ", ".join(skipped))

    Path("docs").mkdir(exist_ok=True)
    report.write_dashboard(df, meta, "docs/index.html")
    report.write_results_csv(df, "docs/results.csv", today)
    topic = os.environ.get("NTFY_TOPIC")
    if topic and not args.no_alert:
        report.send_ntfy(df, meta, topic)
    else:
        log.info("Alert not sent (no NTFY_TOPIC set, or --no-alert)")
        print(report.alert_text(df, meta)[1])
    return df


def main():
    p = argparse.ArgumentParser(description="Daily AI stock scanner")
    p.add_argument("--demo", action="store_true", help="use made-up data (offline)")
    p.add_argument("--no-alert", action="store_true", help="do not send the phone alert")
    p.add_argument("--refresh-fundamentals", action="store_true", help="ignore the weekly cache")
    p.add_argument("--retrain", action="store_true", help="retrain the learning engine now")
    p.add_argument("--universe", default="universe.csv")
    run(p.parse_args())


if __name__ == "__main__":
    main()
