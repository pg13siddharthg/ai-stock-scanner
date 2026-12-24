"""Made-up prices and fundamentals, so you can preview the dashboard and alert without
any internet access:  python -m scanner.main --demo

Nothing here is real market data.
"""
import zlib
from datetime import date, timedelta

import numpy as np
import pandas as pd


def _series(seed: int, days: int = 2600) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    drift = rng.normal(0.0004, 0.0006)
    vol = rng.uniform(0.012, 0.035)
    # a few regime shifts so trends and pullbacks appear
    regime = np.repeat(rng.normal(0, 0.0015, days // 100 + 1), 100)[:days]
    rets = rng.normal(drift + regime, vol)
    close = 100 * np.exp(np.cumsum(rets))
    high = close * (1 + np.abs(rng.normal(0, vol / 2, days)))
    low = close * (1 - np.abs(rng.normal(0, vol / 2, days)))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, vol / 4, days))
    volume = rng.lognormal(15, 0.35, days) * (1 + 3 * np.abs(rets))
    return pd.DataFrame(
        {"Open": open_, "High": np.maximum.reduce([high, open_, close]),
         "Low": np.minimum.reduce([low, open_, close]), "Close": close, "Volume": volume},
        index=idx,
    )


def get_prices(tickers: list[str]) -> dict[str, pd.DataFrame]:
    return {t: _series(zlib.crc32(t.encode())) for t in tickers}


def get_benchmark(name: str) -> pd.Series:
    return _series(zlib.crc32(name.encode()))["Close"]


def get_fundamentals(tickers: list[str]) -> dict[str, dict]:
    out = {}
    for t in tickers:
        rng = np.random.default_rng(zlib.crc32(t.encode()) + 7)
        f = {
            "eps_rev_up30": int(rng.integers(0, 6)),
            "eps_rev_down30": int(rng.integers(0, 5)),
            "eps_trend_change_pct": round(float(rng.normal(0.5, 4)), 1),
            "last_surprise_pct": round(float(rng.normal(3, 8)), 1),
            "upgrades30": int(rng.integers(0, 3)),
            "downgrades30": int(rng.integers(0, 3)),
            "target_upside_pct": round(float(rng.normal(12, 15)), 1),
            "insider_net_pct_6m": round(float(rng.normal(-3, 5)), 2),
        }
        rev = float(rng.uniform(2e9, 60e9))
        g = float(rng.normal(0.18, 0.2))
        f["profile"] = {
            "sector": "Technology", "industry": "Demo industry", "recommendationKey": "buy",
            "financialCurrency": "GBP" if t.endswith(".L") else "USD",
            "longBusinessSummary": "Demo company. This text would be the business description "
                                   "from Yahoo Finance: what the company sells, to whom and where.",
            "marketCap": rev * float(rng.uniform(3, 20)), "totalRevenue": rev,
            "revenueGrowth": g, "earningsGrowth": float(rng.normal(0.2, 0.3)),
            "grossMargins": float(rng.uniform(0.3, 0.8)), "operatingMargins": float(rng.uniform(-0.05, 0.45)),
            "profitMargins": float(rng.uniform(-0.05, 0.35)), "returnOnEquity": float(rng.uniform(-0.1, 0.5)),
            "forwardPE": float(rng.uniform(12, 70)), "trailingPE": float(rng.uniform(15, 90)),
            "trailingPegRatio": float(rng.uniform(0.6, 3)), "priceToSalesTrailing12Months": float(rng.uniform(2, 25)),
            "enterpriseToEbitda": float(rng.uniform(8, 50)), "freeCashflow": rev * float(rng.uniform(-0.05, 0.3)),
            "totalCash": rev * float(rng.uniform(0.1, 1)), "totalDebt": rev * float(rng.uniform(0, 0.8)),
            "debtToEquity": float(rng.uniform(0, 150)), "recommendationMean": float(rng.uniform(1.4, 3)),
            "numberOfAnalystOpinions": int(rng.integers(3, 50)),
            "targetLowPrice": 80.0, "targetMeanPrice": 120.0, "targetHighPrice": 160.0,
            "fiftyTwoWeekLow": 70.0, "fiftyTwoWeekHigh": 150.0, "beta": float(rng.uniform(0.7, 2.2)),
            "eps_growth_next_year": float(rng.normal(0.18, 0.15)),
            "rev_growth_next_year": float(rng.normal(0.15, 0.1)),
        }
        q_rev = rev / 4
        f["quarters"] = []
        gm, om = float(rng.uniform(0.4, 0.75)), float(rng.uniform(0.05, 0.3))
        for i, q in enumerate(["Dec 24", "Mar 25", "Jun 25", "Sep 25", "Dec 25", "Mar 26", "Jun 26", "Sep 26"]):
            r_ = q_rev * (1 + g) ** ((i - 7) / 4) * float(rng.uniform(0.95, 1.05))
            om_i = om + (i - 4) * float(rng.normal(0.004, 0.004))
            f["quarters"].append({"q": q, "rev": r_, "op": r_ * om_i, "net": r_ * om_i * 0.8, "gp": r_ * gm,
                                  "eps": round(r_ * om_i * 0.8 / 2.5e8, 2)})
        f["years"] = []
        for i, y in enumerate(["2022", "2023", "2024", "2025"]):
            r_ = rev * (1 + g) ** (i - 3)
            f["years"].append({"y": y, "rev": r_, "gp": r_ * gm, "op": r_ * (om - (3 - i) * 0.02),
                               "net": r_ * (om - (3 - i) * 0.02) * 0.8, "eps": round(r_ * om * 0.8 / 1e9, 2),
                               "fcf": r_ * (om - 0.03)})
        if rng.random() < 0.12:
            f["next_earnings"] = (date.today() + timedelta(days=int(rng.integers(1, 7)))).isoformat()
        out[t] = f
    return out


def portfolio(tickers: list[str]) -> dict:
    """A made-up Trading 212 portfolio, for previewing the My portfolio tab (passphrase: demo)."""
    prices = get_prices(tickers)
    rng = np.random.default_rng(42)
    picks = [tickers[i] for i in (0, 4, 11)] + ["INTC", "SMGB.L"]
    out = []
    for t in picks:
        df = prices[t] if t in prices else _series(zlib.crc32(t.encode()))
        days_ago = int(rng.integers(8, 90))
        avg = float(df["Close"].iloc[-days_ago - 1])
        cur = float(df["Close"].iloc[-1])
        fx = 1 if t == "SMGB.L" else 100 if t.endswith(".L") else 1.27   # the ETF is priced in pounds
        target = 380.0 if t == "SMGB.L" else float(rng.uniform(120, 260))      # a ~£2,000 play pot
        qty = round(target * fx / avg, 4)
        cost, value = qty * avg / fx, qty * cur / fx
        out.append({"t212": t, "ticker": t, "name": t, "currency": "GBP" if t == "SMGB.L" else "GBX" if t.endswith(".L") else "USD",
                    "quantity": qty, "avg_price": round(avg, 2), "price": round(cur, 2),
                    "opened": str(df.index[-days_ago - 1].date()), "value": round(value, 2),
                    "cost": round(cost, 2), "pnl": round(value - cost, 2), "account_ccy": "GBP"})
    return {"positions": out, "summary": {"cash": {"free": 900.0}, "totalValue": None}}
