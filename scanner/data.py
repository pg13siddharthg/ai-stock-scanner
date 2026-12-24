"""Gets prices and fundamentals from Yahoo Finance (free, no API key) via the yfinance library.

yfinance is not an official Yahoo product. It works well for this, but Yahoo sometimes
changes its pages and a field goes missing. Every fundamental lookup below is wrapped so a
missing field just counts as "no data" instead of crashing the scan.

Fundamentals change slowly, so they are cached in data/fundamentals_cache.json and only
refreshed when the cache is more than FUNDAMENTALS_MAX_AGE_DAYS old.
"""
import json
import logging
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

log = logging.getLogger("scanner")

BENCHMARKS = {"US": "QQQ", "UK": "^FTMC"}  # Nasdaq-100 ETF, FTSE 250 index
FUNDAMENTALS_MAX_AGE_DAYS = 6
MIN_DAYS = 40  # recent listings (e.g. IPOs this year) are scored once they have ~2 months of prices
CACHE_PATH = Path("data/fundamentals_cache.json")
CACHE_VERSION = 3  # bump when new fields are added, so the cache refreshes once

# Business profile shown on the Fundamentals tab (not part of the score)
PROFILE_NUMBERS = [
    "marketCap", "totalRevenue", "revenueGrowth", "earningsGrowth",
    "grossMargins", "operatingMargins", "profitMargins", "returnOnEquity",
    "forwardPE", "trailingPE", "trailingPegRatio", "priceToSalesTrailing12Months",
    "enterpriseToEbitda", "freeCashflow", "totalCash", "totalDebt", "debtToEquity",
    "recommendationMean", "numberOfAnalystOpinions", "targetLowPrice", "targetMeanPrice",
    "targetHighPrice", "fiftyTwoWeekLow", "fiftyTwoWeekHigh", "beta", "dividendYield",
]
PROFILE_TEXT = ["sector", "industry", "recommendationKey", "financialCurrency", "longBusinessSummary"]


# ---------- prices ----------

class _Quiet:
    """Silence logging (ours and yfinance's) while fetching private holdings: the GitHub Actions log
    of a public repository can be read by anyone, so their tickers must never appear in it."""
    def __enter__(self):
        self.prev = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
    def __exit__(self, *a):
        logging.disable(self.prev)


def get_prices(tickers: list[str], period: str = "10y", quiet: bool = False) -> dict[str, pd.DataFrame]:
    """Daily OHLCV for each ticker, oldest first. Tickers that fail are left out."""
    if quiet:
        import contextlib, io
        with _Quiet(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return get_prices(tickers, period)
    import yfinance as yf

    def extract(raw, t):
        try:
            df = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
            df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
        except (KeyError, TypeError):
            return None
        return df if len(df) else None

    raw = yf.download(tickers, period=period, interval="1d", group_by="ticker",
                      auto_adjust=True, threads=True, progress=False)
    out = {}
    for t in tickers:
        df = extract(raw, t)
        if df is None:  # Yahoo sometimes drops a ticker from a big batch: try it on its own
            time.sleep(1)
            one = yf.download(t, period=period, interval="1d", group_by="ticker",
                              auto_adjust=True, threads=False, progress=False)
            df = extract(one, t)
        if df is None:
            log.warning("%s: no price data (delisted or wrong ticker?)", t)
        elif len(df) < MIN_DAYS:
            log.warning("%s: only %d days of prices, skipped", t, len(df))
        else:
            df.index = pd.to_datetime(df.index).tz_localize(None)
            out[t] = df
    return out


# ---------- fundamentals ----------

def _col(df: pd.DataFrame, *words: str):
    """First column whose name contains all the given words (case-insensitive)."""
    for c in df.columns:
        name = str(c).lower()
        if all(w.lower() in name for w in words):
            return c
    return None


def _row(df: pd.DataFrame, *labels: str):
    for lab in labels:
        if lab in df.index:
            return df.loc[lab]
    return df.iloc[0] if len(df) else None


def _plain(v):
    """numpy/pandas number -> plain float (or None), so the cache stores real numbers."""
    try:
        v = float(v)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _safe(fn, default=None):
    try:
        v = fn()
        return default if v is None else v
    except Exception as e:  # yfinance raises all sorts when Yahoo lacks a field
        log.debug("field missing: %s", e)
        return default


def fetch_fundamentals(ticker: str, quiet: bool = False) -> dict:
    if quiet:
        import contextlib, io
        with _Quiet(), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return fetch_fundamentals(ticker)
    import yfinance as yf

    t = yf.Ticker(ticker)
    f: dict = {"fetched": date.today().isoformat()}

    info = _safe(lambda: t.info, {}) or {}
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    target = info.get("targetMeanPrice")
    if price and target:
        f["target_upside_pct"] = round((target / price - 1) * 100, 1)
    f["forward_pe"] = info.get("forwardPE")
    f["analyst_count"] = info.get("numberOfAnalystOpinions")

    rev = _safe(lambda: t.eps_revisions)
    if isinstance(rev, pd.DataFrame) and not rev.empty:
        r = _row(rev, "0q", "+1q", "0y")
        up_c, down_c = _col(rev, "up", "30"), _col(rev, "down", "30")
        if r is not None:
            f["eps_rev_up30"] = _plain(r.get(up_c)) if up_c else None
            f["eps_rev_down30"] = _plain(r.get(down_c)) if down_c else None

    trend = _safe(lambda: t.eps_trend)
    if isinstance(trend, pd.DataFrame) and not trend.empty:
        r = _row(trend, "+1y", "0y")
        cur_c, ago_c = _col(trend, "current"), _col(trend, "30")
        if r is not None and cur_c and ago_c:
            cur, ago = r.get(cur_c), r.get(ago_c)
            if pd.notna(cur) and pd.notna(ago) and ago:
                f["eps_trend_change_pct"] = round((cur / ago - 1) * 100 * (1 if ago > 0 else -1), 1)

    eh = _safe(lambda: t.earnings_history)
    if isinstance(eh, pd.DataFrame) and not eh.empty:
        act_c, est_c = _col(eh, "actual"), _col(eh, "estimate")
        if act_c and est_c:
            last = eh.dropna(subset=[act_c, est_c]).sort_index().tail(1)
            if not last.empty:
                a, e = float(last[act_c].iloc[0]), float(last[est_c].iloc[0])
                if e:
                    f["last_surprise_pct"] = round((a - e) / abs(e) * 100, 1)

    ud = _safe(lambda: t.upgrades_downgrades)
    if isinstance(ud, pd.DataFrame) and not ud.empty:
        idx = pd.to_datetime(ud.index, errors="coerce")
        try:
            idx = idx.tz_localize(None)
        except TypeError:
            idx = idx.tz_convert(None)
        recent = ud[idx >= pd.Timestamp.today() - pd.Timedelta(days=30)]
        act = _col(ud, "action")
        if act:
            a = recent[act].astype(str).str.lower()
            f["upgrades30"], f["downgrades30"] = int((a == "up").sum()), int((a == "down").sum())
        else:
            f["upgrades30"], f["downgrades30"] = 0, 0

    ip = _safe(lambda: t.insider_purchases)
    if isinstance(ip, pd.DataFrame) and not ip.empty:
        label_c = ip.columns[0]
        mask = ip[label_c].astype(str).str.contains("% Net", case=False)
        shares_c = _col(ip, "shares")
        if mask.any() and shares_c:
            v = pd.to_numeric(ip.loc[mask, shares_c].iloc[0], errors="coerce")
            if pd.notna(v):
                # Yahoo gives this as a fraction (0.012 = 1.2%)
                f["insider_net_pct_6m"] = round(float(v) * 100, 2)

    # ---- business profile for the Fundamentals tab ----
    prof = {k: _plain(info.get(k)) for k in PROFILE_NUMBERS}
    for k in PROFILE_TEXT:
        v = info.get(k)
        prof[k] = str(v) if v else None
    if prof.get("longBusinessSummary") and len(prof["longBusinessSummary"]) > 700:
        cut = prof["longBusinessSummary"][:700]
        prof["longBusinessSummary"] = cut[: cut.rfind(". ") + 1] or cut
    for attr, key in (("earnings_estimate", "eps_growth_next_year"),
                      ("revenue_estimate", "rev_growth_next_year")):
        est = _safe(lambda a=attr: getattr(t, a))
        if isinstance(est, pd.DataFrame) and not est.empty and "+1y" in est.index:
            g = _col(est, "growth")
            if g:
                prof[key] = _plain(est.loc["+1y", g])
    f["profile"] = prof

    qis = _safe(lambda: t.quarterly_income_stmt)
    if isinstance(qis, pd.DataFrame) and not qis.empty:
        def line(*names):
            for n in names:
                if n in qis.index:
                    return qis.loc[n]
            return None
        rev_l, op_l, net_l = line("Total Revenue", "Operating Revenue"), line("Operating Income"), line("Net Income")
        gp_l, eps_l = line("Gross Profit"), line("Diluted EPS", "Basic EPS")
        quarters = []
        for col in sorted(qis.columns)[-8:]:
            q = {"q": pd.Timestamp(col).strftime("%b %y"), "d": pd.Timestamp(col).date().isoformat(),
                 "rev": _plain(rev_l[col]) if rev_l is not None else None,
                 "op": _plain(op_l[col]) if op_l is not None else None,
                 "net": _plain(net_l[col]) if net_l is not None else None,
                 "gp": _plain(gp_l[col]) if gp_l is not None else None,
                 "eps": _plain(eps_l[col]) if eps_l is not None else None}
            if q["rev"]:
                quarters.append(q)
        f["quarters"] = quarters

    # up to 4 years of annual results, for the long-term trajectory
    ais, acf = _safe(lambda: t.income_stmt), _safe(lambda: t.cashflow)
    if isinstance(ais, pd.DataFrame) and not ais.empty:
        def aline(df, *names):
            if not isinstance(df, pd.DataFrame):
                return None
            for n in names:
                if n in df.index:
                    return df.loc[n]
            return None
        a_rev, a_op, a_net = aline(ais, "Total Revenue", "Operating Revenue"), aline(ais, "Operating Income"), aline(ais, "Net Income")
        a_gp, a_eps, a_fcf = aline(ais, "Gross Profit"), aline(ais, "Diluted EPS", "Basic EPS"), aline(acf, "Free Cash Flow")
        years = []
        for col in sorted(ais.columns)[-4:]:
            g = lambda l: _plain(l[col]) if l is not None and col in l.index else None
            y = {"y": pd.Timestamp(col).strftime("%Y"), "rev": g(a_rev), "op": g(a_op), "net": g(a_net),
                 "gp": g(a_gp), "eps": g(a_eps), "fcf": g(a_fcf)}
            if y["rev"]:
                years.append(y)
        f["years"] = years

    f["v"] = CACHE_VERSION
    cal = _safe(lambda: t.calendar, {})
    dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
    if dates:
        upcoming = sorted(d for d in dates if isinstance(d, date) and d >= date.today())
        if upcoming:
            f["next_earnings"] = upcoming[0].isoformat()
    return f


def get_fundamentals(tickers: list[str], force: bool = False) -> dict[str, dict]:
    cache = json.loads(CACHE_PATH.read_text()) if CACHE_PATH.exists() else {}
    cutoff = (date.today() - timedelta(days=FUNDAMENTALS_MAX_AGE_DAYS)).isoformat()
    for i, t in enumerate(tickers):
        cached = cache.get(t, {})
        stale = force or cached.get("fetched", "") < cutoff or cached.get("v") != CACHE_VERSION
        # an earnings date that has passed means a new one is out: refresh early
        passed = cached.get("next_earnings", "9999") < date.today().isoformat()
        if stale or passed:
            log.info("fundamentals %d/%d: %s", i + 1, len(tickers), t)
            cache[t] = fetch_fundamentals(t)
            snapshot(t, cache[t])
            time.sleep(0.5)  # be gentle with Yahoo
    cache = {t: v for t, v in cache.items() if t in set(tickers)}  # public file: list stocks only
    CACHE_PATH.parent.mkdir(exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=1, default=str))
    return {t: cache.get(t, {}) for t in tickers}


SNAPSHOT_PATH = Path("data/fundamentals_history.csv")
SNAPSHOT_KEYS = ["eps_rev_up30", "eps_rev_down30", "eps_trend_change_pct", "last_surprise_pct",
                 "upgrades30", "downgrades30", "target_upside_pct", "insider_net_pct_6m"]
SNAPSHOT_PROFILE = ["forwardPE", "revenueGrowth", "earningsGrowth", "operatingMargins",
                    "recommendationMean", "targetMeanPrice", "eps_growth_next_year", "rev_growth_next_year"]


def snapshot(ticker: str, f: dict) -> None:
    """Keep every weekly fundamentals reading. Free data has no history of analyst estimates,
    so this file builds our own; in a few months the learning engine can test the fundamentals too."""
    row = {"date": f.get("fetched"), "ticker": ticker, **{k: f.get(k) for k in SNAPSHOT_KEYS},
           **{k: (f.get("profile") or {}).get(k) for k in SNAPSHOT_PROFILE}}
    SNAPSHOT_PATH.parent.mkdir(exist_ok=True)
    new = not SNAPSHOT_PATH.exists()
    pd.DataFrame([row]).to_csv(SNAPSHOT_PATH, mode="a", header=new, index=False)


def parse_date(s) -> date | None:
    try:
        return datetime.fromisoformat(str(s)).date()
    except (TypeError, ValueError):
        return None
