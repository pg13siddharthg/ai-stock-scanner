"""Made-up prices and fundamentals, so you can preview the dashboard and alert without
any internet access:  python -m scanner.main --demo

Nothing here is real market data.
"""
import zlib
from datetime import date, timedelta

import numpy as np
import pandas as pd


def _series(seed: int, days: int = 1000) -> pd.DataFrame:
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
        if rng.random() < 0.12:
            f["next_earnings"] = (date.today() + timedelta(days=int(rng.integers(1, 7)))).isoformat()
        out[t] = f
    return out
