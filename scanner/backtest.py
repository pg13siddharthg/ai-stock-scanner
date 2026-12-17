"""How did today's kind of technical setup work out in the past, for this stock?

For each stock we look back over ~3 years of daily technical scores, put each day in a
bucket (bullish >= +2, bearish <= -2, otherwise neutral) and measure what the price did
over the following N trading days. The alert then says, for example,
"bullish setups: 5-day win rate 61% over 84 cases".

Only the technical side is tested: free data has no history of analyst estimates,
so the fundamental score cannot be backtested honestly.
"""
import pandas as pd


def bucket(score: float) -> str:
    if pd.isna(score):
        return "n/a"
    return "bullish" if score >= 2 else "bearish" if score <= -2 else "neutral"


def setup_stats(hist: pd.DataFrame, horizon: int = 5, lookback_days: int = 756) -> dict:
    """Stats for the bucket today's score falls in. hist comes from technical.score_history."""
    h = hist.dropna(subset=["tech_score"]).tail(lookback_days + horizon).copy()
    if len(h) < 120:
        return {"bucket": bucket(hist["tech_score"].iloc[-1]), "cases": 0}
    h["fwd_ret"] = h["Close"].shift(-horizon) / h["Close"] - 1
    h["bucket"] = h["tech_score"].map(bucket)
    today_bucket = h["bucket"].iloc[-1]
    past = h.dropna(subset=["fwd_ret"])
    same = past[past["bucket"] == today_bucket]
    if same.empty:
        return {"bucket": today_bucket, "cases": 0}
    base_up = (past["fwd_ret"] > 0).mean()
    return {
        "bucket": today_bucket,
        "cases": int(len(same)),
        "win_rate": round(float((same["fwd_ret"] > 0).mean()) * 100, 0),
        "avg_ret": round(float(same["fwd_ret"].mean()) * 100, 1),
        "base_win_rate": round(float(base_up) * 100, 0),  # any random day, for comparison
    }
