"""Market regime helper for the market brief agent.

Reads SPY daily closes from Alpaca's free data API and maps the trend to one of
four regimes:

  bull    - SPY above its 50-day and 200-day averages
  caution - SPY below its 200-day average, or 50-day below 200-day, or SPY 10%
            or more off its one-year high
  bear    - SPY below its 200-day average and 50-day below 200-day
  unknown - not enough history or the lookup failed; uses caution limits
"""
from datetime import datetime, timedelta, timezone

import requests

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY

FAST_DAYS = 50
SLOW_DAYS = 200
YEAR_DAYS = 252
CAUTION_DRAWDOWN_PCT = -10.0

REGIME_LIMITS = {
    "bull": {"max_positions": 5, "risk_per_trade": 0.05, "max_new_buys": 5},
    "caution": {"max_positions": 3, "risk_per_trade": 0.025, "max_new_buys": 1},
    "bear": {"max_positions": 0, "risk_per_trade": 0.0, "max_new_buys": 0},
    "unknown": {"max_positions": 3, "risk_per_trade": 0.025, "max_new_buys": 1},
}


def _empty(reason):
    return {
        "regime": "unknown",
        "reason": reason,
        "price": None,
        "sma_fast": None,
        "sma_slow": None,
        "drawdown_pct": None,
    }


def classify_regime(closes):
    """Turn a list of SPY daily closes (oldest first) into a regime."""
    prices = []
    for value in closes or []:
        try:
            price = float(value)
        except (TypeError, ValueError):
            continue
        if price > 0:
            prices.append(price)

    if len(prices) < SLOW_DAYS:
        return _empty(f"need {SLOW_DAYS} daily SPY closes, got {len(prices)}")

    price = prices[-1]
    sma_fast = sum(prices[-FAST_DAYS:]) / FAST_DAYS
    sma_slow = sum(prices[-SLOW_DAYS:]) / SLOW_DAYS
    year_high = max(prices[-YEAR_DAYS:])
    drawdown_pct = round((price / year_high - 1) * 100, 2) if year_high > 0 else 0.0

    above_slow = price >= sma_slow
    fast_above_slow = sma_fast >= sma_slow

    if not above_slow and not fast_above_slow:
        regime = "bear"
        reason = "SPY below its 200-day average and 50-day below 200-day"
    elif not above_slow or not fast_above_slow or drawdown_pct <= CAUTION_DRAWDOWN_PCT:
        regime = "caution"
        parts = []
        if not above_slow:
            parts.append("SPY below its 200-day average")
        if not fast_above_slow:
            parts.append("50-day below 200-day")
        if drawdown_pct <= CAUTION_DRAWDOWN_PCT:
            parts.append(f"SPY {abs(drawdown_pct):.1f}% off its one-year high")
        reason = "; ".join(parts)
    else:
        regime = "bull"
        reason = "SPY above its 50-day and 200-day averages"

    return {
        "regime": regime,
        "reason": reason,
        "price": round(price, 2),
        "sma_fast": round(sma_fast, 2),
        "sma_slow": round(sma_slow, 2),
        "drawdown_pct": drawdown_pct,
    }


def limits_for(regime):
    """Return the buy limits for a regime. Unknown regimes get caution limits."""
    return REGIME_LIMITS.get(regime, REGIME_LIMITS["unknown"])


def fetch_market_regime(timeout=8):
    """Fetch SPY daily bars from Alpaca and classify the market regime.

    The free Alpaca plan serves daily bars only with the IEX feed and an
    explicit start date; a bare limit query returns zero bars.
    """
    try:
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=400)
        res = requests.get(
            "https://data.alpaca.markets/v2/stocks/SPY/bars",
            params={
                "timeframe": "1Day",
                "start": str(start),
                "end": str(end),
                "limit": 1000,
                "feed": "iex",
                "adjustment": "split",
            },
            headers={
                "Apca-Api-Key-Id": ALPACA_API_KEY,
                "Apca-Api-Secret-Key": ALPACA_SECRET_KEY,
            },
            timeout=timeout,
        )
        if not res.ok:
            raise RuntimeError(f"HTTP {res.status_code}")
        payload = res.json() if res.text.strip() else {}
        bars = payload.get("bars") or []
        closes = [b.get("c") for b in bars if isinstance(b, dict)]
        return classify_regime(closes)
    except Exception as e:
        return _empty(f"SPY regime lookup failed: {e}")
