"""Technical score from -5 to +5, built from five parts worth -1 to +1 each.

The scoring works on the whole price history at once (one score per day), so the
same code drives both today's reading and the backtest.

  1. Trend      price vs 50-day average, and 50-day vs 200-day average
  2. MACD       histogram above/below zero and whether it is growing
  3. Momentum   RSI zone and direction, with a penalty when stretched above 70
  4. Volume     on-balance volume vs its average, confirmed by the day's volume
  5. Relative   20-day return vs the benchmark (QQQ for US, FTSE 250 for UK)
"""
import numpy as np
import pandas as pd

from .indicators import add_all


def _trend(d: pd.DataFrame) -> pd.Series:
    above50 = d["Close"] > d["sma50"]
    golden = d["sma50"] > d["sma200"]
    score = np.select(
        [above50 & golden, ~above50 & ~golden, above50 & ~golden, ~above50 & golden],
        [1.0, -1.0, 0.5, -0.5],
        default=0.0,
    )
    out = pd.Series(score, index=d.index)
    # recent listings have no 200-day average yet: judge the trend on the 50-day (or 20-day) alone
    short = pd.Series(np.where(d["Close"] > d["sma50"].fillna(d["sma20"]), 0.5, -0.5), index=d.index)
    out = out.where(d["sma200"].notna(), short)
    return out.where(d["sma50"].notna() | d["sma20"].notna())


def _macd(d: pd.DataFrame) -> pd.Series:
    h = d["macd_hist"]
    rising = h > h.shift(1)
    score = np.select(
        [(h > 0) & rising, h > 0, (h < 0) & ~rising, h < 0],
        [1.0, 0.5, -1.0, -0.5],
        default=0.0,
    )
    return pd.Series(score, index=d.index).where(h.notna())


def _momentum(d: pd.DataFrame) -> pd.Series:
    r = d["rsi"]
    rising = r > r.shift(3)
    score = np.select(
        [
            r >= 75,                         # very stretched: pullback risk
            r >= 70,                         # stretched
            (r >= 50) & rising,              # healthy momentum
            (r >= 40) & rising,              # recovering
            (r < 40) & rising,               # bouncing off oversold
            (r < 40) & ~rising,              # still falling
            (r < 50) & ~rising,              # weakening
        ],
        [-0.5, 0.0, 1.0, 0.5, 0.5, -1.0, -0.5],
        default=0.0,
    )
    return pd.Series(score, index=d.index).where(r.notna())


def _volume(d: pd.DataFrame) -> pd.Series:
    obv_up = d["obv"] > d["obv_ma20"]
    up_day = d["Close"] > d["Close"].shift(1)
    heavy = d["rel_vol"] > 1.2
    score = np.select(
        [obv_up & up_day & heavy, obv_up, ~obv_up & ~up_day & heavy, ~obv_up],
        [1.0, 0.5, -1.0, -0.5],
        default=0.0,
    )
    return pd.Series(score, index=d.index).where(d["obv_ma20"].notna())


def _relative(d: pd.DataFrame, bench_close: pd.Series | None) -> pd.Series:
    if bench_close is None or bench_close.empty:
        return pd.Series(0.0, index=d.index)
    bench = bench_close.reindex(d.index).ffill()
    diff = d["Close"].pct_change(20) - bench.pct_change(20)
    # +/-3% outperformance or more = full point, scaled linearly in between
    return (diff / 0.03).clip(-1, 1).round(2)


PARTS = ["t_trend", "t_macd", "t_momentum", "t_volume", "t_relative"]
EQUAL_WEIGHTS = {p: 1.0 for p in PARTS}


def combine(d: pd.DataFrame, weights: dict | None = None) -> pd.Series:
    """Weighted sum of the parts, kept on the -5 to +5 scale. The learning engine sets the weights."""
    w = weights or EQUAL_WEIGHTS
    total = sum(d[p] * w.get(p, 1.0) for p in PARTS)
    return total.where(d[PARTS].notna().all(axis=1)).clip(-5, 5).round(1)


def score_history(prices: pd.DataFrame, bench_close: pd.Series | None = None,
                  weights: dict | None = None) -> pd.DataFrame:
    """Indicators plus each score part and the total, one row per day."""
    d = add_all(prices)
    d["t_trend"] = _trend(d)
    d["t_macd"] = _macd(d)
    d["t_momentum"] = _momentum(d)
    d["t_volume"] = _volume(d)
    d["t_relative"] = _relative(d, bench_close)
    d["tech_score"] = combine(d, weights)
    return d


def describe(row: pd.Series) -> str:
    """A short plain-English reason for today's technical reading."""
    bits = []
    if pd.isna(row.get("sma200")):
        bits.append(f"new listing, {'above' if row['t_trend'] > 0 else 'below'} its recent average")
    elif row["t_trend"] >= 1:
        bits.append("uptrend (above 50 & 200DMA)")
    elif row["t_trend"] <= -1:
        bits.append("downtrend")
    elif row["t_trend"] > 0:
        bits.append("above 50DMA but below 200DMA")
    else:
        bits.append("below 50DMA in a longer uptrend")
    bits.append(f"RSI {row['rsi']:.0f}")
    if row["t_macd"] >= 1:
        bits.append("MACD strengthening")
    elif row["t_macd"] <= -1:
        bits.append("MACD weakening")
    if row["rel_vol"] >= 1.5:
        bits.append(f"volume {row['rel_vol']:.1f}x")
    if row["t_relative"] >= 0.7:
        bits.append("beating benchmark")
    elif row["t_relative"] <= -0.7:
        bits.append("lagging benchmark")
    return ", ".join(bits)


WORKINGS_RULES: dict = {}


def workings(h: pd.DataFrame, bench_close: pd.Series | None, weights: dict) -> list[dict]:
    """Each technical part written out: the raw values it looked at, the rule it met, its points,
    the learned weight and what it contributed to the score. For the Workings tab."""
    last, prev, ago3 = h.iloc[-1], h.iloc[-2], h.iloc[-4]
    w = {p: float(weights.get(p, 1.0)) for p in PARTS}
    f2 = lambda v: None if pd.isna(v) else round(float(v), 2)
    rows = []

    def add(part, label, inputs, rule):
        WORKINGS_RULES[part] = (label, rule)  # rule text is the same for every stock: sent once, not per row
        pts = float(last[part]) if pd.notna(last[part]) else 0.0
        rows.append({"part": part, "inputs": inputs, "points": pts,
                     "weight": round(w[part], 2), "contribution": round(pts * w[part], 2)})

    add("t_trend", "Trend", {"Price": f2(last["Close"]), "50-day average": f2(last["sma50"]),
                             "200-day average": f2(last["sma200"])},
        "price above the 50-day AND 50-day above the 200-day +1; both below −1; price above 50-day but 50-day "
        "below 200-day +0.5; the reverse −0.5. New listings without a 200-day: above the recent average +0.5, below −0.5")
    add("t_macd", "Momentum (MACD)", {"MACD histogram today": f2(last["macd_hist"]), "Yesterday": f2(prev["macd_hist"])},
        "above zero and growing +1; above zero but shrinking +0.5; below zero and falling −1; below zero but recovering −0.5")
    add("t_momentum", "Heat (RSI)", {"RSI today": f2(last["rsi"]), "RSI 3 days ago": f2(ago3["rsi"])},
        "75+ −0.5 (overheated); 70–75 0; 50–70 and rising +1; 40–50 and rising +0.5; under 40 and rising +0.5; "
        "under 40 and falling −1; under 50 and falling −0.5")
    add("t_volume", "Volume", {"On-balance volume vs its 20-day average": "above" if last["obv"] > last["obv_ma20"] else "below",
                               "Today's volume vs normal": f"{f2(last['rel_vol'])}×",
                               "Up day?": bool(last["Close"] > prev["Close"])},
        "OBV above its average, an up day on 1.2× normal volume or more +1; OBV above its average +0.5; "
        "OBV below its average, a down day on heavy volume −1; OBV below its average −0.5")
    ret = h["Close"].pct_change(20).iloc[-1]
    b = None
    if bench_close is not None and len(bench_close):
        bb = bench_close.reindex(h.index).ffill()
        b = bb.pct_change(20).iloc[-1]
    add("t_relative", "Versus the market", {"Stock, last 20 days": f"{ret * 100:+.1f}%" if pd.notna(ret) else None,
                                            "Benchmark, last 20 days": f"{b * 100:+.1f}%" if b is not None and pd.notna(b) else None},
        "beating the benchmark by 3%+ +1, lagging by 3%+ −1, in between a share of a point")
    return rows
