"""Read-only link to your Trading 212 account (Invest or Stocks ISA).

It only ever READS: open positions and the account summary. There is no code here that places,
changes or cancels orders, and the API key should be created with read permissions only
(Portfolio and Account data), so even a leaked key couldn't trade.

Settings (GitHub secrets):
    T212_API_KEY, T212_API_SECRET    from Trading 212: Settings > API (Beta) > Generate API key
"""
import base64
import logging
import os
import time

import requests

log = logging.getLogger("scanner")
BASE = "https://live.trading212.com/api/v0"


def _auth() -> dict | None:
    key, secret = os.environ.get("T212_API_KEY", "").strip(), os.environ.get("T212_API_SECRET", "").strip()
    if not key:
        return None
    if secret:
        token = base64.b64encode(f"{key}:{secret}".encode()).decode()
        return {"Authorization": f"Basic {token}"}
    return {"Authorization": key}  # older single-key format


def _get(path: str, headers: dict):
    for attempt in range(3):
        r = requests.get(BASE + path, headers=headers, timeout=20)
        if r.status_code == 429:  # rate limited: wait and retry
            time.sleep(6)
            continue
        if r.status_code == 401:
            raise PermissionError("Trading 212 rejected the API key (401). Check T212_API_KEY / T212_API_SECRET, "
                                  "and that the key was made in the ISA or Invest account you want to read.")
        if r.status_code == 403:
            raise PermissionError("The API key is missing a permission (403). Tick 'Portfolio' and 'Account data'.")
        r.raise_for_status()
        return r.json()
    raise RuntimeError("Trading 212 kept rate-limiting the request")


def to_yahoo(t212_ticker: str) -> str:
    """AAPL_US_EQ -> AAPL; RRl_EQ -> RR.L (London listings end in a lower-case l)."""
    base = t212_ticker.split("_")[0]
    if t212_ticker.endswith("_US_EQ"):
        return base.replace(".", "-")
    if base.endswith("l") and base[:-1].isupper():
        return base[:-1] + ".L"
    return base


def fetch() -> dict | None:
    """Positions and account summary, or None if no key is set. Raises on a bad key."""
    headers = _auth()
    if headers is None:
        return None
    positions = _get("/equity/positions", headers)
    time.sleep(1.2)
    try:
        summary = _get("/equity/account/summary", headers)
    except Exception as e:  # the summary is nice to have, not essential
        log.warning("Trading 212 account summary unavailable: %s", e)
        summary = {}
    out = []
    for p in positions:
        inst = p.get("instrument") or {}
        w = p.get("walletImpact") or {}
        out.append({
            "t212": inst.get("ticker", ""), "ticker": to_yahoo(inst.get("ticker", "")),
            "name": inst.get("name", ""), "currency": inst.get("currency", ""),
            "quantity": float(p.get("quantity") or 0),
            "avg_price": float(p.get("averagePricePaid") or 0),
            "price": float(p.get("currentPrice") or 0),
            "opened": (p.get("createdAt") or "")[:10],
            "value": float(w.get("currentValue") or 0),
            "cost": float(w.get("totalCost") or 0),
            "pnl": float(w.get("unrealizedProfitLoss") or 0),
            "account_ccy": w.get("currency", "GBP"),
        })
    return {"positions": out, "summary": summary}
