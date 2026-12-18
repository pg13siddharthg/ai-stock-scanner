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
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", data)
    Path(path).write_text(html, encoding="utf-8")
    log.info("Dashboard written to %s", path)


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
    if r["bt_cases"] and r["bt_win"] is not None:
        bt = f" | past 5d win {r['bt_win']:.0f}% ({r['bt_cases']})"
    why = ", ".join(r["tech_reason"].split(", ")[:2])
    return f"{r['ticker']} {r['composite']:+.1f}: {why}{bt}"


def alert_text(df: pd.DataFrame, meta: dict) -> tuple[str, str]:
    """(title, body) for the phone notification. Kept short on purpose."""
    d = date.fromisoformat(meta["run_date"]).strftime("%-d %b")
    picks = df[df["top_pick"]]
    buys = df[(df["signal"] == BUY) & ~df["top_pick"]]
    tight = df[df["signal"] == TIGHT]
    earn = df[df["signal"] == EARN]
    exits = df[df["signal"] == EXIT]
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
    if (meta.get("changes") or {}).get("previous"):
        if ch:
            lines.append("🆕 WHAT CHANGED SINCE LAST SCAN")
            icon = {"top_in": "⭐", "up": "⬆️", "top_out": "↘️", "down": "⬇️", "earnings": "⚠️", "new": "➕"}
            lines += [f"{icon[i['kind']]} {i['text']}" for i in ch[:8]]
            if len(ch) > 8:
                lines.append(f"…and {len(ch) - 8} more on the dashboard")
        else:
            lines.append("🆕 No changes since the last scan.")
        lines.append("")
    if len(picks):
        lines.append("⭐ TOP PICKS (passed every check)")
        lines += [_line(r) for _, r in picks.iterrows()]
    else:
        lines.append("No stock passed every check today. No trade is better than a weak one.")
    if len(buys):
        lines.append("🟢 Other buy setups: " + ", ".join(buys["ticker"].head(6)))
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


def send_ntfy(df: pd.DataFrame, meta: dict, topic: str) -> None:
    title, body = alert_text(df, meta)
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
