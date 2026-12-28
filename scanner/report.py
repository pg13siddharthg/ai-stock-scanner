"""Outputs: the dashboard page, the CSV for the tracking sheet, the history log and the ntfy alert."""
import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from .signals import BUY, EARN, EXIT, TIGHT

log = logging.getLogger("scanner")
TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def write_dashboard(df: pd.DataFrame, meta: dict, path: str) -> None:
    payload = {"meta": meta, "rows": json.loads(df.to_json(orient="records"))}
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    template = TEMPLATE.read_text(encoding="utf-8")
    Path(path).write_text(template.replace("__DATA__", data), encoding="utf-8")
    log.info("Dashboard written to %s", path)
    # the redesign preview: same data and code, new layout (index.html is unchanged)
    try:
        from . import preview
        fonts = Path(path).parent / "fonts"
        fonts.mkdir(exist_ok=True)
        (fonts / "inter.woff2").write_bytes((Path(__file__).parent / "assets" / "inter.woff2").read_bytes())
        Path(path).with_name("preview.html").write_text(preview.build(template).replace("__DATA__", data), encoding="utf-8")
        from . import preview_light
        Path(path).with_name("preview-light.html").write_text(preview_light.build(template).replace("__DATA__", data), encoding="utf-8")
    except Exception as e:      # the preview must never break the real dashboard
        log.warning("Preview not written: %s", e)


def write_results_csv(df: pd.DataFrame, path: str, today: date) -> None:
    """Same column names as the Universe tab, so it lines up with the sheet."""
    out = pd.DataFrame({
        "Ticker": df["ticker"],
        "Fund score (−3 to +3)": df["fund_score"],
        "Tech score (−5 to +5)": df["tech_score"],
        "Composite (−10 to +10)": df["composite"],
        "Rank in category": df["rank_category"],
        "Overall rank": df["rank_overall"],
        "Signal": df["signal"],
        "Next earnings": df["next_earnings"],
        "Last updated": today.isoformat(),
    })
    out.to_csv(path, index=False, encoding="utf-8-sig")


def append_history(df: pd.DataFrame, path: str, today: date) -> None:
    h = df[["ticker", "close", "fund_score", "tech_score", "composite", "signal", "top_pick"]].copy()
    h.insert(0, "date", today.isoformat())
    p = Path(path)
    if p.exists():
        old = pd.read_csv(p)
        old = old[old["date"] != today.isoformat()]  # re-running a day replaces it
        h = pd.concat([old, h], ignore_index=True)
    p.parent.mkdir(exist_ok=True)
    h.to_csv(p, index=False)


def _line(r) -> str:
    bt = ""
    ev = r.get("evidence") or {}
    if ev.get("trades", 0) >= 15:
        bt = f" | this plan on its past setups: {ev['avg_r']:+.2f}R avg ({ev['trades']} trades)"
    why = ", ".join(r["tech_reason"].split(", ")[:2])
    return f"{r['ticker']} {r['composite']:+.1f}: {why}{bt}"


def alert_text(df: pd.DataFrame, meta: dict, holdings: dict | None = None) -> tuple[str, str]:
    """(title, body) for the phone notification. Kept short on purpose."""
    d = date.fromisoformat(meta["run_date"]).strftime("%-d %b")
    # one answer per stock: anything you own is covered by your portfolio lines, never by a buy list
    owned = set((holdings or {}).get("_owned", []))
    all_picks, everything = df[df["top_pick"]], df
    df = df[~df["ticker"].isin(owned)]
    picks = df[df["top_pick"]]
    buys = df[(df["signal"] == BUY) & ~df["top_pick"]]
    tight = df[df["signal"] == TIGHT]
    earn = df[df["signal"] == EARN]
    exits = df[df["signal"] == EXIT]
    df = everything
    ch = (meta.get("changes") or {}).get("items", [])
    new_tops = [i for i in ch if i["kind"] == "top_in"]
    if new_tops:
        title = f"AI scan {d}: {len(new_tops)} new top pick{'s' if len(new_tops) != 1 else ''}"
    else:
        title = f"AI scan {d}: {len(picks)} top pick{'s' if len(picks) != 1 else ''}, {len(ch) or 'no'} change{'s' if len(ch) != 1 else ''}"
    if len(earn):
        title += f", {len(earn)} earnings soon"
    if meta.get("demo"):
        title = "[DEMO] " + title

    lines = []
    mood = meta.get("mood") or {}
    if mood:
        icon = {"risk-on": "☀️", "neutral": "⛅", "risk-off": "🌧️"}[mood["state"]]
        lines.append(f"{icon} MARKET: {mood['line']}")
    hl = meta.get("health") or {}
    if hl.get("edge") is not None:
        icon = {"working": "✅", "weak": "➖", "failing": "⚠️"}.get(hl["state"], "")
        lines.append(f"{icon} CHART SIGNALS: {hl['line']} (last 3 months: {hl['edge'] * 100:+.2f}% per 10 days vs the average stock)")
    if mood or hl:
        lines.append("")
    if holdings and "_lines" in holdings:
        lines += holdings["_lines"]
        lines.append("")
    elif holdings:
        lines += holdings_lines(df, holdings)
        lines.append("")
    if (meta.get("changes") or {}).get("previous"):
        if ch:
            lines.append("🆕 WHAT CHANGED SINCE LAST SCAN")
            icon = {"top_in": "⭐", "up": "⬆️", "top_out": "↘️", "down": "⬇️", "earnings": "⚠️", "new": "➕"}
            lines += [f"{icon[i['kind']]} {i['text']}{' (yours: see your plan above)' if i.get('ticker') in owned else ''}" for i in ch[:8]]
            if len(ch) > 8:
                lines.append(f"…and {len(ch) - 8} more on the dashboard")
        else:
            lines.append("🆕 No changes since the last scan.")
        lines.append("")
    if len(picks):
        lines.append("⭐ TOP PICKS (passed every check)")
        lines += [_line(r) for _, r in picks.iterrows()]
    else:
        if meta.get("pause_reason"):
            lines.append(f"Top picks paused: {meta['pause_reason']}.")
        else:
            lines.append("Today's top picks are all stocks you own: follow your plan above." if len(all_picks) else
                         "No stock passed every check today. No trade is better than a weak one.")
    if len(buys):
        lines.append("🟢 Other buy setups: " + ", ".join(buys["ticker"].head(6)))
    near = df[df["buy_below"].notna() & ~df["ticker"].isin(owned)] if "buy_below" in df else df.iloc[0:0]
    if len(near):
        lines.append("📍 Strong but stretched, buy below: " + ", ".join(
            f"{r.ticker} < {r.buy_below:g}{'p' if r.currency == 'GBp' else ''}" for r in near.head(6).itertuples()))
    if len(tight):
        lines.append("🟡 Tight-stop trades: " + ", ".join(tight["ticker"].head(6)))
    if len(earn):
        lines.append("⚠️ Earnings within a week: " + ", ".join(
            f"{r.ticker} ({date.fromisoformat(r.next_earnings).strftime('%-d %b')})"
            for r in earn.head(6).itertuples()))
    if len(exits):
        lines.append("🔴 Exit / avoid: " + ", ".join(exits["ticker"].head(6)))
    lines.append("🏆 Top 5: " + ", ".join(df["ticker"].head(5)))
    lc = (meta.get("engine") or {}).get("last_check") or {}
    if lc.get("date") == meta["run_date"]:
        lines.append(f"🧠 Engine retrained: {'new weights adopted (v' + str(meta['engine'].get('version')) + ')' if lc.get('promoted') else 'kept current weights'}")
    if meta.get("skipped"):
        lines.append("No data for: " + ", ".join(meta["skipped"][:8]))
    stale = meta.get("latest_bar") and (
        date.fromisoformat(meta["run_date"]) - date.fromisoformat(meta["latest_bar"])).days > 4
    if stale:
        lines.append(f"⚠️ Latest prices are from {meta['latest_bar']}: data may be stale.")
    return title, "\n".join(lines)


def holdings_lines(df: pd.DataFrame, holdings: dict) -> list[str]:
    from .signals import AVOID, EXIT
    out = ["📌 YOUR HOLDINGS"]
    by = df.set_index("ticker")
    for t, entry in holdings.items():
        if t not in by.index:
            out.append(f"{t}: not in the scan list (add it to universe.csv to track it)")
            continue
        r = by.loc[t]
        warn = r["signal"] in (AVOID, EXIT) or r["close"] <= r["stop"] * 1.03
        pl = f", {(r['close'] / entry - 1) * 100:+.1f}% since you bought" if entry else ""
        gap = (r["stop"] / r["close"] - 1) * 100
        out.append(f"{'⚠️' if warn else '✅'} {t}: {r['signal'].split(' ', 1)[-1]}{pl}; stop {r['stop']:g} ({gap:+.1f}%)")
    return out


def weekly_text(df: pd.DataFrame, meta: dict, history_path: str) -> tuple[str, str]:
    """Friday evening wrap: how this week's picks did, the week's movers and what's coming."""
    d = date.fromisoformat(meta["run_date"])
    lines = []
    try:
        h = pd.read_csv(history_path)
        h["top_pick"] = h.get("top_pick", False)
        h["top_pick"] = h["top_pick"].fillna(False).astype(str).str.lower().isin(["true", "1"])
        week = h[(pd.to_datetime(h["date"]) > pd.Timestamp(d) - pd.Timedelta(days=7)) & h["top_pick"]]
    except FileNotFoundError:
        week = pd.DataFrame()
    now = df.set_index("ticker")["close"]
    if len(week):
        first = week.sort_values("date").groupby("ticker").first()
        lines.append("⭐ THIS WEEK'S TOP PICKS (since first picked)")
        rets = []
        for t, r in first.iterrows():
            if t in now.index:
                ret = (now[t] / r["close"] - 1) * 100
                rets.append(ret)
                lines.append(f"{t}: {ret:+.1f}% (picked {date.fromisoformat(r['date']).strftime('%a')})")
        if rets:
            avg_all = df["chg_5d"].mean()
            lines.append(f"Average {sum(rets) / len(rets):+.1f}% vs {avg_all:+.1f}% for the average stock this week")
    else:
        lines.append("No top picks this week.")
    lines.append("")
    best, worst = df.nlargest(3, "chg_5d"), df.nsmallest(3, "chg_5d")
    lines.append("📈 Best this week: " + ", ".join(f"{r.ticker} {r.chg_5d:+.1f}%" for r in best.itertuples()))
    lines.append("📉 Worst this week: " + ", ".join(f"{r.ticker} {r.chg_5d:+.1f}%" for r in worst.itertuples()))
    soon = df[df["next_earnings"] != ""]
    soon = soon[pd.to_datetime(soon["next_earnings"]) <= pd.Timestamp(d) + pd.Timedelta(days=10)]
    if len(soon):
        lines.append("🗓️ Results next week: " + ", ".join(
            f"{r.ticker} ({date.fromisoformat(r.next_earnings).strftime('%a %-d')})"
            for r in soon.sort_values("next_earnings").itertuples()))
    mood = meta.get("mood") or {}
    if mood:
        lines.append(f"🌡️ Market mood going into next week: {mood['state']}")
    e = meta.get("engine") or {}
    lines.append(f"🧠 Engine: version {e.get('version', 0)}" + (f", next retrain after {e['trained']}" if e.get("trained") else ""))
    sc = meta.get("scorecard") or {}
    top = next((g for g in sc.get("groups", []) if g["group"].startswith("⭐") and g.get("n10")), None)
    if top:
        lines.append(f"📊 Scorecard so far: top picks {top['vs10']:+.2f}% vs the average stock over 10 days ({top['n10']} calls)")
    return f"Weekly wrap, w/e {d.strftime('%-d %b')}", "\n".join(lines)


def send_text(topic: str, title: str, body: str, meta: dict) -> None:
    headers = {"Title": title.encode("ascii", "ignore").decode(), "Tags": "calendar"}
    if meta.get("dashboard_url"):
        headers["Click"] = meta["dashboard_url"]
    try:
        requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), headers=headers,
                      timeout=20).raise_for_status()
    except requests.RequestException as e:
        log.error("ntfy message failed: %s", e)


def send_ntfy(df: pd.DataFrame, meta: dict, topic: str, holdings: dict | None = None) -> None:
    title, body = alert_text(df, meta, holdings)
    headers = {"Title": title.encode("ascii", "ignore").decode(), "Tags": "chart_with_upwards_trend"}
    if any(i["kind"] == "top_in" for i in (meta.get("changes") or {}).get("items", [])):
        headers["Priority"] = "high"  # new top pick: worth a louder buzz
    if meta.get("dashboard_url"):
        headers["Click"] = meta["dashboard_url"]
        headers["Actions"] = f"view, Open dashboard, {meta['dashboard_url']}"
    try:
        r = requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"),
                          headers=headers, timeout=20)
        r.raise_for_status()
        log.info("ntfy alert sent")
    except requests.RequestException as e:
        log.error("ntfy alert failed: %s", e)
