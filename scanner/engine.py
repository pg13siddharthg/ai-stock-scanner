"""The learning engine: re-weights the technical rules from history, and only keeps a change that
proves itself on periods it never saw.

How it learns
-------------
1. Replay. For every stock and every past day (about 3 years after warm-up) it takes the five
   technical parts (trend, MACD, momentum, volume, relative strength) and what the stock did over
   the next 10 trading days.
2. Judge against the crowd. The outcome is the stock's return MINUS the average return of all stocks
   in the list over the same 10 days. Our list is today's AI winners, so in hindsight almost any
   "buy" looks good (survivorship bias). Measuring against the list's own average removes that: a
   rule only earns credit if it picked the better stocks, not just stocks during a boom.
3. Re-weight, don't rebuild. It fits one weight per part (a small ridge regression), keeps every
   weight between 0.25 and 2, and rescales so the score still runs from -5 to +5. The rules stay the
   same readable rules; only their importance changes. No black box.
4. Walk forward. It trains on the past and tests on the next 6 months it hasn't seen, three times
   over (an "expanding window"). Each test asks: if we had bought the top 5 scores every 10 days,
   how much better than the average stock did they do?
5. Champion vs challenger. The new weights replace the current ones only if they beat them on
   average across the unseen periods AND in at least 2 of the 3. Otherwise the current weights stay.
   So the engine can get better, but it can't quietly get worse.

It retrains about once a month. Every version and its test results are kept in
data/engine_model.json, so you can see what changed and why. With ~10 years of history it
tests on six unseen 6-month periods and needs to win at least 4 of them.

What it can't learn (yet)
-------------------------
Free data has no history of analyst estimates, so the fundamental side can't be replayed. The
live scorecard (scorecard.py) measures it from the scanner's own daily records instead.
"""
import json
import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .technical import EQUAL_WEIGHTS, PARTS

log = logging.getLogger("scanner")

MODEL_PATH = Path("data/engine_model.json")
HORIZON = 10            # trading days ahead
RETRAIN_EVERY_DAYS = 28
TOP_N = 5
MIN_SCORE = 2.0         # only "bullish" scores count as picks in the replay
FOLDS = 6               # six unseen 6-month periods (needs ~4+ years of history before them)
FOLD_DAYS = 126         # ~6 months of trading days per unseen test period
W_MIN, W_MAX = 0.25, 2.0
PROMOTE_MARGIN = 0.0005  # +0.05% per 10 days: ignore ties and rounding


# ---------- data ----------

def build_panel(hists: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per stock per day: the five parts and the 10-day result vs the list average."""
    frames = []
    for t, h in hists.items():
        d = h[PARTS].copy()
        d["fwd"] = h["Close"].shift(-HORIZON) / h["Close"] - 1
        d["ticker"] = t
        frames.append(d.dropna())
    if not frames:
        return pd.DataFrame()
    panel = pd.concat(frames).rename_axis("date").reset_index()
    counts = panel.groupby("date")["ticker"].transform("count")
    panel = panel[counts >= 10]  # need a crowd to compare against
    panel["excess"] = panel["fwd"] - panel.groupby("date")["fwd"].transform("mean")
    return panel.sort_values(["date", "ticker"]).reset_index(drop=True)


# ---------- learning ----------

def fit_weights(train: pd.DataFrame) -> dict:
    """Ridge regression of the excess return on the five parts, turned into readable weights."""
    X = train[PARTS].to_numpy(float)
    y = train["excess"].to_numpy(float)
    X = X - X.mean(axis=0)
    y = y - y.mean()
    lam = 0.05 * len(X)
    beta = np.linalg.solve(X.T @ X + lam * np.eye(len(PARTS)), X.T @ y)
    if not np.any(beta > 0):
        return dict(EQUAL_WEIGHTS)
    # scale so the average positive weight is 1, then bound and rescale to keep the -5..+5 range
    pos = beta[beta > 0]
    w = beta / pos.mean()
    for _ in range(20):  # bound each weight, keep the total at 5 (so scores stay -5..+5)
        w = np.clip(w, W_MIN, W_MAX)
        w = w * len(PARTS) / w.sum()
    w = np.clip(w, W_MIN, W_MAX)
    return {p: round(float(v), 2) for p, v in zip(PARTS, w)}


def evaluate(weights: dict, test: pd.DataFrame) -> dict:
    """Replay: every 10 trading days buy the top 5 bullish scores, hold 10 days."""
    days = np.sort(test["date"].unique())[::HORIZON]
    t = test[test["date"].isin(days)].copy()
    t["score"] = sum(t[p] * weights[p] for p in PARTS)
    excess, raw, univ, hits, n = [], [], [], 0, 0
    for _, g in t.groupby("date"):
        picks = g[g["score"] >= MIN_SCORE].nlargest(TOP_N, "score")
        if picks.empty:
            continue
        excess.append(picks["excess"].mean())
        raw.append(picks["fwd"].mean())
        univ.append(g["fwd"].mean())
        hits += int((picks["excess"] > 0).sum())
        n += len(picks)
    if not excess:
        return {"excess": 0.0, "raw": 0.0, "universe": 0.0, "hit_rate": None, "trades": 0, "rounds": 0}
    return {
        "excess": round(float(np.mean(excess)), 4),
        "raw": round(float(np.mean(raw)), 4),
        "universe": round(float(np.mean(univ)), 4),
        "hit_rate": round(hits / n, 3),
        "trades": n,
        "rounds": len(excess),
    }


def walk_forward(panel: pd.DataFrame, champion: dict) -> dict:
    dates = np.sort(panel["date"].unique())
    folds = []
    for k in range(FOLDS, 0, -1):
        start = len(dates) - k * FOLD_DAYS
        if start < 250:  # need at least ~1 year to train on
            continue
        test_dates = dates[start:start + FOLD_DAYS]
        train = panel[panel["date"] < dates[start - HORIZON]]  # gap so no peeking
        test = panel[panel["date"].isin(test_dates)]
        challenger = fit_weights(train)
        folds.append({
            "period": f"{pd.Timestamp(test_dates[0]).date()} to {pd.Timestamp(test_dates[-1]).date()}",
            "challenger": evaluate(challenger, test),
            "champion": evaluate(champion, test),
            "equal": evaluate(EQUAL_WEIGHTS, test),
        })
    return {"folds": folds}


# ---------- model file ----------

def save(model: dict) -> None:
    MODEL_PATH.parent.mkdir(exist_ok=True)
    MODEL_PATH.write_text(json.dumps(model, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def load() -> dict:
    if MODEL_PATH.exists():
        try:
            return json.loads(MODEL_PATH.read_text())
        except json.JSONDecodeError:
            log.warning("engine model file unreadable, starting fresh")
    return {"version": 0, "weights": dict(EQUAL_WEIGHTS), "trained": None, "history": []}


def due(model: dict, force: bool = False) -> bool:
    if force or not model.get("trained"):
        return True
    return date.fromisoformat(model["trained"]) <= date.today() - timedelta(days=RETRAIN_EVERY_DAYS)


def retrain(hists: dict[str, pd.DataFrame], model: dict) -> dict:
    panel = build_panel(hists)
    if panel.empty or panel["date"].nunique() < 400:
        log.warning("engine: not enough history to learn from, keeping current weights")
        return model
    champion = model.get("weights") or dict(EQUAL_WEIGHTS)
    wf = walk_forward(panel, champion)
    folds = wf["folds"]
    ch = [f["challenger"]["excess"] for f in folds]
    cp = [f["champion"]["excess"] for f in folds]
    wins = sum(a > b for a, b in zip(ch, cp))
    promote = bool(bool(folds) and np.mean(ch) > np.mean(cp) + PROMOTE_MARGIN
               and wins >= len(folds) // 2 + 1)  # e.g. 2 of 3
    new_weights = fit_weights(panel[panel["date"] < np.sort(panel["date"].unique())[-HORIZON]])
    entry = {
        "date": date.today().isoformat(),
        "promoted": promote,
        "candidate_weights": new_weights,
        "folds": folds,
        "challenger_excess": round(float(np.mean(ch)), 4) if ch else None,
        "champion_excess": round(float(np.mean(cp)), 4) if cp else None,
        "wins": wins,
        "rows_learned_from": int(len(panel)),
        "stocks": int(panel["ticker"].nunique()),
        "period": f"{pd.Timestamp(panel['date'].min()).date()} to {pd.Timestamp(panel['date'].max()).date()}",
    }
    out = dict(model)
    out["trained"] = date.today().isoformat()
    out["last_check"] = entry
    out["history"] = (model.get("history") or [])[-23:] + [
        {k: entry[k] for k in ("date", "promoted", "challenger_excess", "champion_excess", "wins")}
        | {"weights": new_weights if promote else champion}]
    if promote:
        out["version"] = int(model.get("version", 0)) + 1
        out["weights"] = new_weights
        out["promoted_on"] = entry["date"]
        log.info("engine: promoted v%d %s", out["version"], new_weights)
    else:
        log.info("engine: kept v%d (challenger %.4f vs champion %.4f, %d wins)",
                 model.get("version", 0), entry["challenger_excess"] or 0, entry["champion_excess"] or 0, wins)
    MODEL_PATH.parent.mkdir(exist_ok=True)
    MODEL_PATH.write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    return out
