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

import json

from . import core as sleeve_core
from . import changes, core_paper, engine, paper, fundamental, market, portfolio, report, research, scorecard, signals, technical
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


RENAMED = {"YNDX": "NBIS"}  # Yandex N.V. became Nebius Group


def prune_csv(path: str, allowed: set) -> None:
    """Remove rows for tickers outside the public list (e.g. a private holding) from a public file."""
    p = Path(path)
    if p.exists():
        d = pd.read_csv(p)
        if "ticker" in d and (~d["ticker"].isin(allowed)).any():
            d[d["ticker"].isin(allowed)].to_csv(p, index=False)


def analyst_trajectory(points: int = 13) -> dict:
    """The weekly fundamentals snapshots, per stock: how the analysts' view has moved over time."""
    path = Path("data/fundamentals_history.csv")
    if not path.exists():
        return {}
    try:
        h = pd.read_csv(path)
    except Exception:
        return {}
    keep = ["targetMeanPrice", "eps_growth_next_year", "recommendationMean", "forwardPE"]
    h = h[["date", "ticker"] + [k for k in keep if k in h.columns]].dropna(subset=["date"])
    h["date"] = h["date"].astype(str).str[:10]
    out = {}
    for t, g in h.groupby("ticker"):
        g = g.drop_duplicates("date", keep="last").sort_values("date").tail(points)
        out[t] = [{k: (None if pd.isna(v) else (round(float(v), 4) if k != "date" else v)) for k, v in r.items() if k != "ticker"}
                  for r in g.to_dict("records")]
    return out


def run(args) -> pd.DataFrame:
    universe = load_universe(args.universe)

    # your Trading 212 positions (read-only). Holdings outside the list are scanned too,
    # but kept out of every test so they can't bias the research.
    t212_data, t212_error = None, ""
    if args.demo:
        from . import demo as _demo
        t212_data = _demo.portfolio(universe["ticker"].tolist())
    else:
        try:
            from . import t212
            t212_data = t212.fetch()
        except Exception as e:
            t212_error = str(e)
            log.error("Trading 212: %s", e)
    extras = []
    if t212_data:
        known = set(universe["ticker"])
        by_name = {str(c).lower().split(" (")[0]: t for t, c in zip(universe["ticker"], universe["company"])}
        for p_ in t212_data["positions"]:
            t_ = RENAMED.get(p_["ticker"], p_["ticker"])
            if t_ not in known:  # Trading 212 sometimes keeps an old ticker: match on the company name
                nm = (p_["name"] or "").lower()
                t_ = next((t for c, t in by_name.items() if c and (nm.startswith(c) or c.startswith(nm[:12]) and len(nm) >= 6)), t_)
            p_["ticker"] = t_
            if p_["ticker"] == sleeve_core.ETF:   # the core ETF: public data, handled by core.py, not scored as a stock
                continue
            if p_["ticker"] and p_["ticker"] not in known:
                extras.append(p_["ticker"])
                universe = pd.concat([universe, pd.DataFrame([{
                    "ticker": p_["ticker"], "company": p_["name"] or p_["ticker"], "category": "Your other holdings",
                    "market": "UK" if p_["ticker"].endswith(".L") else "US", "ai_exposure": "", "in_scan": True}])],
                    ignore_index=True)
                known.add(p_["ticker"])
    tickers = universe["ticker"].tolist()
    log.info("Scanning %d stocks", len(tickers))

    if args.demo:
        from . import demo
        prices = demo.get_prices(tickers)
        bench = {m: demo.get_benchmark(b) for m, b in BENCHMARKS.items()}
        funds = demo.get_fundamentals(tickers)
        indexes = {s: demo.get_benchmark(s) for s in market.MOOD_INDEX}
        indexes["^VIX"] = indexes["^VIX"] * 0 + 16.5
        indexes["GBPUSD=X"] = indexes["GBPUSD=X"] * 0 + 1.27
        etf_px = demo.get_prices([sleeve_core.ETF]).get(sleeve_core.ETF)
    else:
        from . import data
        public = [t for t in tickers if t not in extras]
        prices = data.get_prices(public)
        if extras:  # your other holdings: fetched quietly, never logged, cached or saved publicly
            prices.update(data.get_prices(extras, quiet=True))
        bp = data.get_prices(sorted(set(BENCHMARKS.values()) | set(market.MOOD_INDEX)))
        bench = {m: bp[b]["Close"] for m, b in BENCHMARKS.items() if b in bp}
        indexes = {sym: df_["Close"] for sym, df_ in bp.items()}
        funds = data.get_fundamentals([t for t in prices if t not in extras], force=args.refresh_fundamentals)
        etf_px = data.get_prices([sleeve_core.ETF]).get(sleeve_core.ETF)
        for t_ in extras:
            if t_ in prices:
                funds[t_] = data.fetch_fundamentals(t_, quiet=True)

    today = date.today()
    # Yahoo sometimes drops the newest session for a while. Never replace newer results with older ones.
    newest = pd.Series([p.index[-1] for t_, p in prices.items() if t_ not in extras]).mode()
    newest = newest.iloc[-1].date().isoformat() if len(newest) else ""
    if not args.demo and newest < last_bar_saved():
        log.warning("Yahoo's prices stop at %s, older than the last scan (%s). Nothing changed; try again later.",
                    newest, last_bar_saved())
        return None
    # 1. indicators and the five technical parts for every stock
    hists = {u["ticker"]: technical.score_history(prices[u["ticker"]], bench.get(u["market"]))
             for _, u in universe.iterrows() if u["ticker"] in prices}
    core = {t: h for t, h in hists.items() if t not in extras}  # research uses the list only

    # 2. the learning engine: retrain about monthly, then score with its current weights
    model = engine.load()
    before = model.get("trained")
    first_10y = not model.get("audit")  # first run with 10 years of history: retrain on all of it
    if (engine.due(model, force=args.retrain or first_10y) and not args.demo) or (args.demo and args.retrain):
        model = engine.retrain(core, model)
    weights = model["weights"]
    for h in hists.values():
        h["tech_score"] = technical.combine(h, weights)

    # 3. test the scanner's own rules (monthly, alongside the engine) and check signal health (daily)
    cats = dict(zip(universe["ticker"], universe["category"]))
    frame = research.build_frame(core, weights, cats)
    health = research.health(frame)
    stale_research = not (model.get("plan_test") or {}).get("r_quantiles")  # re-test once with costs + next-day entry
    if model.get("trained") != before or not model.get("audit") or not model.get("lab") or stale_research or args.demo:
        log.info("Testing the rules and the trade plan on history...")
        model["audit"] = research.audit(frame, indexes, research.breadth_series(core))
        model["plan_test"] = research.plan_test(core, frame, (model.get("plan_test") or {}).get("plan"),
                                                dict(zip(universe["ticker"], universe["market"])))
        model["lab"] = {"momentum": research.momentum_lab(core),
                        "mood_timing": research.mood_timing_lab(core, indexes)}
        model["research_date"] = today.isoformat()
        if not args.demo:
            engine.save(model)
    rules = {k: v["verdict"] != "hurts" for k, v in (model.get("audit") or {}).get("rules", {}).items()}
    plan = (model.get("plan_test") or {}).get("plan") or dict(research.DEFAULT_PLAN)
    log.info("Signal health: %s; rules off: %s; plan %s", health["state"],
             [k for k, on in rules.items() if not on] or "none", plan)

    markets = dict(zip(universe["ticker"], universe["market"]))
    evidence = research.ticker_evidence(hists, plan, markets)

    mood = market.read(indexes, core)
    caps = {"mood": mood["max_picks"] if rules.get("market_mood", True) else 5,
            "health": health.get("cap", 5) if rules.get("health_pause", True) else 5}
    max_picks = min(caps.values())
    pause_reason = ("chart signals have been failing lately" if caps["health"] == 0
                    else "the market is risk-off" if caps["mood"] == 0 else "")
    fx = indexes.get("GBPUSD=X")
    fx_gbpusd = round(float(fx.dropna().iloc[-1]), 4) if fx is not None and len(fx.dropna()) else 1.27
    log.info("Market mood: %s (%+d)", mood["state"], mood["score"])

    fund_hist = analyst_trajectory()
    etf = sleeve_core.status(etf_px)
    rows, skipped = [], [t for t in tickers if t not in prices and t not in extras]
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
        close, prev = float(last["Close"]), float(hist["Close"].iloc[-2])
        stop = close - plan["stop_mult"] * float(last["atr"])
        rows.append({
            "ticker": t, "company": u["company"], "category": u["category"],
            "market": u["market"], "ai_exposure": u.get("ai_exposure", ""),
            "currency": "GBp" if u["market"] == "UK" else "USD",
            "close": round(close, 2), "chg_1d": round((close / prev - 1) * 100, 2),
            "chg_5d": round(float(hist["Close"].pct_change(5).iloc[-1]) * 100, 1),
            "chg_20d": round(float(hist["Close"].pct_change(20).iloc[-1]) * 100, 1),
            "atr": round(float(last["atr"]), 2),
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
            "profile": f.get("profile") or {}, "quarters": f.get("quarters") or [], "years": f.get("years") or [],
            "fund_hist": fund_hist.get(t, []),
            "fund_fetched": f.get("fetched", ""),
            "stop": round(stop, 2), "stop_pct": round((stop / close - 1) * 100, 1),
            "tech_reason": technical.describe(last),
            "fund_reason": "; ".join(fund_reasons) or "no analyst data",
            "evidence": evidence.get(t) or {},
            "tw": technical.workings(hist, bench.get(u["market"]), weights),
            "fw": fundamental.breakdown(f),
            "fund_raw": {k: f.get(k) for k in ("eps_rev_up30", "eps_rev_down30", "eps_trend_change_pct",
                                              "last_surprise_pct", "upgrades30", "downgrades30",
                                              "target_upside_pct", "insider_net_pct_6m")},
            "parts": {k[2:]: float(last[k]) for k in
                      ["t_trend", "t_macd", "t_momentum", "t_volume", "t_relative"]},
            "spark": [round(float(x), 2) for x in hist["Close"].tail(60)],
            "last_bar": hist.index[-1].date().isoformat(),
        })

    df_all = pd.DataFrame(rows)
    is_extra = df_all["ticker"].isin(extras)
    df = signals.add_ranks(signals.apply_quality_gate(df_all[~is_extra].reset_index(drop=True),
                                                      max_picks, rules, pause_reason))
    # your other holdings get signals for the private portfolio view only: no ranks, no top picks
    held_extra = (signals.apply_quality_gate(df_all[is_extra].reset_index(drop=True), 0, rules, "")
                  if is_extra.any() else df_all.iloc[0:0])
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
        allowed = set(df["ticker"])
        prune_csv("data/history.csv", allowed | set(universe.loc[~universe["ticker"].isin(extras), "ticker"]))
        prune_csv("data/fundamentals_history.csv", set(universe.loc[~universe["ticker"].isin(extras), "ticker"]))
        report.append_history(df, "data/history.csv", today)
    card = scorecard.build("data/history.csv", prices) if not args.demo else demo_scorecard()
    papers = paper.update(df, hists, plan, today, save=not args.demo)
    # swing trades earn their place: after 30 finished paper trades with an average at or below 0R, new swing buys pause
    swing_paused = bool(papers.get("closed", 0) >= 30 and (papers.get("avg_r") or 0) <= 0)
    core_bench = core_paper.update({t: hists[t] for t in df["ticker"] if t in hists},
                                   dict(zip(universe["ticker"], universe["market"])), fx, today, save=not args.demo)
    meta = {
        "engine": {k: model.get(k) for k in ("version", "weights", "trained", "promoted_on",
                                               "last_check", "history")},
        "scorecard": card, "paper": papers, "swing_paused": swing_paused, "core_bench": core_bench, "costs": research.COSTS, "ceiling_atr": research.CEILING_ATR,
        "weights": weights, "core_etf": etf, "tw_rules": technical.WORKINGS_RULES, "fw_rules": fundamental.BREAKDOWN_RULES,
        "mood": mood, "fx_gbpusd": fx_gbpusd, "health": health, "max_picks": max_picks,
        "pause_reason": pause_reason, "rules": rules, "plan": plan,
        "audit": model.get("audit"), "plan_test": model.get("plan_test"), "lab": model.get("lab"),
        "research_date": model.get("research_date"),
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
    try:                          # a year of closes for the light preview's charts (public list only)
        from . import preview_light
        preview_light.write_history(hists, {t: m for t, m in zip(df["ticker"], df["market"])},
                                    (sleeve_core.ETF, etf_px), Path("docs/history.json"))
    except Exception as e:
        log.warning("Chart history not written: %s", type(e).__name__)
    report.write_results_csv(df, "docs/results.csv", today)
    if not args.demo:
        q = indexes.get("QQQ")
        write_latest(df, mood, today, float(q.dropna().iloc[-1]) if q is not None and len(q.dropna()) else None)

    # holdings come from a GitHub secret, so they only ever appear in your private alert
    holdings = parse_holdings(os.environ.get("HOLDINGS", ""))
    pf_lines = None
    if t212_data:
        pf = portfolio.manage(t212_data, pd.concat([df, held_extra], ignore_index=True), hists, plan, today)
        enc = Path("docs/portfolio.enc.json")
        passphrase = os.environ.get("PORTFOLIO_PASSPHRASE", "") or ("demo" if args.demo else "")
        prev_pf = {}
        try:
            prev_pf = portfolio.decrypt(json.loads(enc.read_text()), passphrase) if passphrase else {}
        except Exception:
            pass
        pf = sleeve_core.manage(pf, etf, {sleeve_core.ETF: etf_px} if etf_px is not None else {})
        pf = portfolio.carry_stop_hits(pf, prev_pf, hists)
        pf_lines = portfolio.alert_lines(pf)
        if passphrase:
            # a private daily record of the account value (for the goal tracker), carried inside the
            # encrypted file: read last night's copy, add today, encrypt again
            prev_hist = prev_pf.get("history", [])
            day = {"date": today.isoformat(), "total": pf["total"], "invested": pf["invested"], "cash": pf["cash"]}
            pf["history"] = [d for d in prev_hist if d.get("date") != day["date"]][-750:] + [day]
            Path("docs/portfolio.enc.json").write_text(json.dumps(portfolio.encrypt(pf, passphrase)))
        else:
            log.warning("No PORTFOLIO_PASSPHRASE set: portfolio shown in alerts only, not on the dashboard")
    elif t212_error:
        pf_lines = ["📌 YOUR PORTFOLIO", f"⚠️ Couldn't read Trading 212: {t212_error}"]
    if pf_lines:
        holdings = {"_lines": pf_lines, "_owned": [h["ticker"] for h in pf["holdings"]] if t212_data else []}
    weekly = args.weekly or today.weekday() == 4  # Friday evening: weekly wrap
    topic = os.environ.get("NTFY_TOPIC")
    if topic and not args.no_alert:
        report.send_ntfy(df, meta, topic, holdings)
        if weekly:
            report.send_text(topic, *report.weekly_text(df, meta, "data/history.csv"), meta)
    else:
        log.info("Alert not sent (no NTFY_TOPIC set, or --no-alert)")
        # the Actions log is public: only print your holdings in demo mode
        print(report.alert_text(df, meta, holdings if args.demo else None)[1])
        if weekly:
            print("\n----- weekly wrap -----\n" + "\n".join(report.weekly_text(df, meta, "data/history.csv")))
    return df


def parse_holdings(raw: str) -> dict:
    """'NVDA@120.5, MU, REL.L@2450' -> {'NVDA': 120.5, 'MU': None, 'REL.L': 2450.0}"""
    out = {}
    for part in raw.replace(";", ",").replace("\n", ",").split(","):
        part = part.strip().upper()
        if not part:
            continue
        t, _, entry = part.partition("@")
        try:
            out[t.strip()] = float(entry) if entry.strip() else None
        except ValueError:
            out[t.strip()] = None
    return out


def last_bar_saved() -> str:
    try:
        return json.loads(Path("data/latest.json").read_text()).get("latest_bar", "")
    except Exception:
        return ""


def write_latest(df: pd.DataFrame, mood: dict, today: date, qqq_close: float | None) -> None:
    """What the hourly watch needs: each stock's last close, stop, 20-day average and signal."""
    stocks = {r.ticker: {"close": r.close, "stop": r.stop, "sma20": r.sma20, "signal": r.signal,
                         "top_pick": bool(r.top_pick), "currency": r.currency}
              for r in df.itertuples()}
    Path("data").mkdir(exist_ok=True)
    Path("data/latest.json").write_text(json.dumps(
        {"date": today.isoformat(), "latest_bar": str(df["last_bar"].max()) if len(df) else "", "mood": mood["state"], "qqq_close": qqq_close, "stocks": stocks}, indent=0))


def main():
    p = argparse.ArgumentParser(description="Daily AI stock scanner")
    p.add_argument("--demo", action="store_true", help="use made-up data (offline)")
    p.add_argument("--no-alert", action="store_true", help="do not send the phone alert")
    p.add_argument("--refresh-fundamentals", action="store_true", help="ignore the weekly cache")
    p.add_argument("--retrain", action="store_true", help="retrain the learning engine now")
    p.add_argument("--weekly", action="store_true", help="also send the weekly wrap (normally Fridays)")
    p.add_argument("--universe", default="universe.csv")
    run(p.parse_args())


if __name__ == "__main__":
    main()
