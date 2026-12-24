"""Stock research agent - plain Python, no framework.

How the agent loop works (read this top to bottom):

1. You describe your tools to the model (name, purpose, arguments).
2. You send the user question + tool list to Gemini.
3. Gemini can answer directly, OR ask for a tool call ("run get_market_regime").
4. Your code runs the real Python function and sends the result back to Gemini.
5. Gemini reads the result and either calls another tool or writes the final answer.
6. You stop the loop after MAX_STEPS so a confused model cannot run forever.

Safety: every tool here is READ-ONLY (fetch data). This agent cannot place
orders and cannot change any file.

Run it:
    python agent.py
    python agent.py "Research AMD"
    python agent.py "Brief me on NVDA"
"""

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx
import requests
import yfinance as yf
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY, GOOGLE_API_KEY
from market_regime import fetch_market_regime, limits_for

# Model fallback chain. If one model is out of quota (HTTP 429) or stays busy (5xx),
# the agent moves to the next model in the list.
MODELS = ["gemini-helium", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
MAX_STEPS = 6
MODEL_ATTEMPTS = 3
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

SYSTEM_PROMPT = """You are a read-only stock research assistant for US stocks.
Use the tools to get facts before you state anything. Never invent prices, numbers, fundamentals or news. If a tool returns an error, say so.
You cannot place orders and you cannot change files. If asked to trade, say you cannot.
When the user asks you to research a stock (for example "Research AMD"), call get_quote, get_fundamentals, get_technicals and get_news, and also get_market_regime. Then write a short research note with these parts:
1. Snapshot: price, change today, sector and market cap.
2. Valuation: trailing P/E, forward P/E, PEG, debt to equity, profit margin. Say if it looks cheap, fair or expensive.
3. Trend: price vs the 20, 50 and 200-day averages, RSI, 52-week range, and volume trend.
4. Catalysts: recent headlines and what they mean.
5. Bull case: two or three points from the data.
6. Bear case: two or three points from the data.
7. Risks and what to check next.
8. Score: a number from 0 to 100 with one line of reasoning.
If the user asks for a quick brief, a comparison, a top movers list or any other short answer, give the short version with the same tools.
To get all facts for one stock in one step, call get_research_brief(ticker). It returns the market regime, snapshot, fundamentals, technicals, news and a data score in one reply.
For a list of stocks or a watchlist, call get_watchlist_snapshot(tickers). It returns one row per ticker.
When the user asks about risk, concentration or diversification for a list of stocks (for example "is my watchlist too risky?"), call check_risk(tickers, weights). It returns sector exposure, high and low price correlations, volatility, distance from the 200-day average and the current regime limits. Say that it is a read-only risk view from current data, not a prediction or a buy signal.
When the user asks which stocks in a sector are good, or asks to rank a sector (for example "best defense stocks" or "rank defense stocks"), call rank_sector with the sector name. Then write:
1. Market context: the regime in one line.
2. A ranked table: rank, ticker, price, score out of 100, and one short reason.
3. Top pick: why it scored highest, using the tool data.
4. Lowest ranked: the main weak point.
5. What to check next.
Use only the scores from the tool. Say that the score comes from current data and does not predict future prices or guarantee gains. Do not say a stock will go up. If the user asks for "good options to buy", give the ranking as research and say it is not a buy recommendation.
Every answer, long or short, must end with this exact line: "Not financial advice."
"""


# ---------------------------------------------------------------------------
# Tools: normal Python functions. Each one is small and read-only.
# ---------------------------------------------------------------------------

def _alpaca_headers():
    return {
        "Apca-Api-Key-Id": ALPACA_API_KEY or "",
        "Apca-Api-Secret-Key": ALPACA_SECRET_KEY or "",
    }


def clean_symbol(ticker):
    if ticker is None or str(ticker).strip() == "":
        raise ValueError("ticker is missing. Use a stock symbol, for example AMD.")
    symbol = str(ticker).strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise ValueError(
            f"not a valid ticker: {ticker!r}. Use 1 to 10 letters, for example AMD or BRK.B."
        )
    return symbol


def _whole(value, default):
    """Turn a limit into a whole number. Text that is not a number uses the default."""
    if isinstance(value, bool):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _clamp(value, default, low, high):
    """Keep a limit inside low..high. A missing or odd value uses the default."""
    return max(low, min(_whole(value, default), high))


def _error_text(exc):
    """Short, plain words for an error, so a user or model can read it."""
    if isinstance(exc, requests.RequestException):
        return "the data provider did not answer. Try again in a moment."
    text = str(exc).strip()
    if isinstance(exc, (ValueError, RuntimeError)) and text:
        return text
    return f"{type(exc).__name__}: {text}" if text else type(exc).__name__


def get_market_regime():
    """SPY trend -> bull / caution / bear / unknown, plus buy limits."""
    info = fetch_market_regime()
    limits = limits_for(info.get("regime", "unknown"))
    return {
        "regime": info.get("regime"),
        "reason": info.get("reason"),
        "spy_price": info.get("price"),
        "spy_sma50": info.get("sma_fast"),
        "spy_sma200": info.get("sma_slow"),
        "drawdown_pct": info.get("drawdown_pct"),
        "limits_for_bot": limits,
    }


def get_quote(ticker):
    """Latest IEX price, previous close and day range for one ticker."""
    symbol = clean_symbol(ticker)
    res = requests.get(
        f"https://data.alpaca.markets/v2/stocks/{symbol}/snapshot",
        params={"feed": "iex"},
        headers=_alpaca_headers(),
        timeout=10,
    )
    if not res.ok:
        raise RuntimeError(f"Alpaca snapshot HTTP {res.status_code} for {symbol}")
    snap = res.json() or {}
    trade = snap.get("latestTrade") or {}
    prev = snap.get("prevDailyBar") or {}
    day = snap.get("dailyBar") or {}
    price = trade.get("p")
    prev_close = prev.get("c")
    change_pct = None
    if price and prev_close:
        change_pct = round((price / prev_close - 1) * 100, 2)
    return {
        "symbol": symbol,
        "price": price,
        "previous_close": prev_close,
        "change_pct": change_pct,
        "day_high": day.get("h"),
        "day_low": day.get("l"),
        "day_volume": day.get("v"),
        "as_of": trade.get("t"),
    }


def get_news(ticker, limit=3):
    """Recent news headlines for one ticker from Alpaca's free news API."""
    symbol = clean_symbol(ticker)
    count = _clamp(limit, 3, 1, 5)
    res = requests.get(
        "https://data.alpaca.markets/v1beta1/news",
        params={"symbols": symbol, "limit": count, "sort": "desc"},
        headers=_alpaca_headers(),
        timeout=10,
    )
    if not res.ok:
        raise RuntimeError(f"Alpaca news HTTP {res.status_code} for {symbol}")
    items = (res.json() or {}).get("news") or []
    return {
        "symbol": symbol,
        "headlines": [
            {
                "headline": item.get("headline"),
                "source": item.get("source"),
                "created_at": item.get("created_at"),
                "summary": (item.get("summary") or "")[:200] or None,
            }
            for item in items
        ],
    }


def get_top_movers(limit=5):
    """Top gaining and losing US stocks today from Alpaca's free screener."""
    count = _clamp(limit, 5, 1, 10)
    res = requests.get(
        "https://data.alpaca.markets/v1beta1/screener/stocks/movers",
        params={"top": count},
        headers=_alpaca_headers(),
        timeout=10,
    )
    if not res.ok:
        raise RuntimeError(f"Alpaca movers HTTP {res.status_code}")
    data = res.json() or {}
    return {
        "gainers": [
            {
                "symbol": item.get("symbol"),
                "price": item.get("price"),
                "percent_change": item.get("percent_change"),
            }
            for item in (data.get("gainers") or [])
        ],
        "losers": [
            {
                "symbol": item.get("symbol"),
                "price": item.get("price"),
                "percent_change": item.get("percent_change"),
            }
            for item in (data.get("losers") or [])
        ],
    }


def compare_tickers(ticker_a, ticker_b):
    """Compare two stocks today: which one is up more, and by how much."""
    a = get_quote(ticker_a)
    b = get_quote(ticker_b)
    change_a = a.get("change_pct")
    change_b = b.get("change_pct")
    leader = None
    diff_pct = None
    if change_a is not None and change_b is not None:
        diff_pct = round(change_a - change_b, 2)
        if diff_pct > 0:
            leader = a.get("symbol")
        elif diff_pct < 0:
            leader = b.get("symbol")
    return {
        "a": {"symbol": a.get("symbol"), "price": a.get("price"), "change_pct": change_a},
        "b": {"symbol": b.get("symbol"), "price": b.get("price"), "change_pct": change_b},
        "leader": leader,
        "diff_pct": diff_pct,
    }


def _num(value, digits=2):
    """Round a number, and turn NaN, infinity or text into None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return round(number, digits)


def _pct(value, digits=1):
    """Turn a ratio like 0.25 into 25.0 (percent)."""
    number = _num(value, digits + 2)
    return round(number * 100, digits) if number is not None else None


def get_fundamentals(ticker):
    """Company facts for one stock from Yahoo Finance (free, no key): valuation, debt, margins, growth."""
    symbol = clean_symbol(ticker)
    info = yf.Ticker(symbol).info or {}
    if not (info.get("longName") or info.get("shortName") or info.get("marketCap") or info.get("sector")):
        raise RuntimeError(f"no fundamentals found for {symbol}")
    return {
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "market_cap": info.get("marketCap"),
        "trailing_pe": _num(info.get("trailingPE")),
        "forward_pe": _num(info.get("forwardPE")),
        "peg_ratio": _num(info.get("pegRatio") or info.get("trailingPegRatio")),
        "price_to_book": _num(info.get("priceToBook")),
        "debt_to_equity_pct": _num(info.get("debtToEquity")),
        "current_ratio": _num(info.get("currentRatio")),
        "profit_margin_pct": _pct(info.get("profitMargins")),
        "revenue_growth_pct": _pct(info.get("revenueGrowth")),
        "earnings_growth_pct": _pct(info.get("earningsGrowth")),
        "dividend_yield_pct": _num(info.get("dividendYield")),
        "beta": _num(info.get("beta")),
        "analyst_recommendation": info.get("recommendationKey"),
        "target_mean_price": _num(info.get("targetMeanPrice")),
        "fifty_two_week_high": _num(info.get("fiftyTwoWeekHigh")),
        "fifty_two_week_low": _num(info.get("fiftyTwoWeekLow")),
        "business_summary": (info.get("longBusinessSummary") or "")[:400] or None,
    }


def _daily_bars(symbol, days=400):
    """Daily bars from Alpaca's free data API (IEX feed), oldest first."""
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    res = requests.get(
        f"https://data.alpaca.markets/v2/stocks/{symbol}/bars",
        params={
            "timeframe": "1Day",
            "start": str(start),
            "end": str(end),
            "limit": 1000,
            "feed": "iex",
            "adjustment": "split",
        },
        headers=_alpaca_headers(),
        timeout=10,
    )
    if not res.ok:
        raise RuntimeError(f"Alpaca bars HTTP {res.status_code} for {symbol}")
    return (res.json() or {}).get("bars") or []


def _sma(closes, window):
    if len(closes) < window:
        return None
    return sum(closes[-window:]) / window


def _rsi(closes, period=14):
    """RSI from the last 'period' daily changes. 70 and above is overbought, 30 and below is oversold."""
    if len(closes) <= period:
        return None
    gains = 0.0
    losses = 0.0
    for i in range(len(closes) - period, len(closes)):
        change = closes[i] - closes[i - 1]
        if change >= 0:
            gains += change
        else:
            losses -= change
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return round(100 - 100 / (1 + rs), 1)


def _atr(highs, lows, closes, period=14):
    """Average true range: how much the stock moves in one day, in dollars."""
    if len(closes) <= period:
        return None
    ranges = []
    for i in range(len(closes) - period, len(closes)):
        ranges.append(
            max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            )
        )
    return sum(ranges) / len(ranges)


def get_technicals(ticker):
    """Price trend for one stock from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend."""
    symbol = clean_symbol(ticker)
    bars = _daily_bars(symbol)
    closes, highs, lows, volumes = [], [], [], []
    for bar in bars:
        if not isinstance(bar, dict) or bar.get("c") is None:
            continue
        close = float(bar["c"])
        closes.append(close)
        highs.append(float(bar.get("h") or close))
        lows.append(float(bar.get("l") or close))
        volumes.append(float(bar.get("v") or 0))
    if len(closes) < 30:
        raise RuntimeError(f"not enough daily bars for {symbol}: got {len(closes)}")

    price = closes[-1]
    year = closes[-252:]
    high_52w = max(year)
    low_52w = min(year)
    sma20 = _sma(closes, 20)
    sma50 = _sma(closes, 50)
    sma200 = _sma(closes, 200)
    atr14 = _atr(highs, lows, closes, 14)
    avg_volume_20 = sum(volumes[-20:]) / min(20, len(volumes))
    avg_volume_5 = sum(volumes[-5:]) / min(5, len(volumes))

    def change(days):
        if len(closes) <= days:
            return None
        return round((price / closes[-1 - days] - 1) * 100, 2)

    return {
        "symbol": symbol,
        "as_of": bars[-1].get("t") if isinstance(bars[-1], dict) else None,
        "bars": len(closes),
        "price": round(price, 2),
        "sma20": _num(sma20),
        "sma50": _num(sma50),
        "sma200": _num(sma200),
        "above_sma20": (price >= sma20) if sma20 is not None else None,
        "above_sma50": (price >= sma50) if sma50 is not None else None,
        "above_sma200": (price >= sma200) if sma200 is not None else None,
        "sma50_above_sma200": (sma50 >= sma200) if (sma50 is not None and sma200 is not None) else None,
        "rsi14": _rsi(closes),
        "atr14": _num(atr14),
        "atr_pct_of_price": round(atr14 / price * 100, 2) if atr14 else None,
        "change_20d_pct": change(20),
        "change_60d_pct": change(60),
        "high_52w": _num(high_52w),
        "low_52w": _num(low_52w),
        "drawdown_from_52w_high_pct": round((price / high_52w - 1) * 100, 2) if high_52w else None,
        "volume_5d_vs_20d": round(avg_volume_5 / avg_volume_20, 2) if avg_volume_20 else None,
    }


# Sector -> ticker list. Small hand-picked lists so the free data APIs stay fast.
SECTORS = {
    "defense": ["LMT", "RTX", "NOC", "GD", "LHX", "HII", "TDG", "BA"],
    "tech": ["AAPL", "MSFT", "NVDA", "GOOGL", "META", "ORCL", "CRM", "ADBE"],
    "semiconductors": ["NVDA", "AMD", "INTC", "AVGO", "MU", "QCOM", "TXN", "ADI"],
    "banks": ["JPM", "BAC", "WFC", "C", "GS", "MS", "USB", "SCHW"],
    "energy": ["XOM", "CVX", "COP", "SLB", "EOG", "OXY", "PSX", "MPC"],
    "healthcare": ["UNH", "JNJ", "LLY", "PFE", "ABBV", "MRK", "TMO", "AMGN"],
    "consumer": ["AMZN", "TSLA", "WMT", "COST", "HD", "MCD", "NKE", "PG"],
    "industrials": ["CAT", "DE", "HON", "GE", "UPS", "UNP", "MMM", "ETN"],
}

SECTOR_ALIASES = {
    "defence": "defense",
    "aerospace": "defense",
    "aerospace and defense": "defense",
    "technology": "tech",
    "software": "tech",
    "chips": "semiconductors",
    "semis": "semiconductors",
    "semiconductor": "semiconductors",
    "bank": "banks",
    "banking": "banks",
    "financials": "banks",
    "financial": "banks",
    "oil": "energy",
    "oil and gas": "energy",
    "health": "healthcare",
    "pharma": "healthcare",
    "retail": "consumer",
    "consumer discretionary": "consumer",
    "consumer staples": "consumer",
    "industrial": "industrials",
}


STATIC_SECTOR_LABELS = {
    "semiconductors": "Technology",
    "tech": "Technology",
    "defense": "Industrials",
    "industrials": "Industrials",
    "banks": "Financial Services",
    "energy": "Energy",
    "healthcare": "Healthcare",
    "consumer": "Consumer Cyclical",
}


def _fallback_sector(symbol):
    """Sector name from the hand-picked SECTORS lists, used when Yahoo fails."""
    for key, symbols in SECTORS.items():
        if symbol in symbols:
            return STATIC_SECTOR_LABELS.get(key, key.title())
    return None


def _resolve_sector(sector):
    """Turn 'Defence stocks' or 'chips' into a key in SECTORS. Return None if unknown."""
    text = str(sector or "").strip().lower().replace("&", "and")
    text = " ".join(text.replace("-", " " ).replace("_", " ").split())
    for tail in (" stocks", " shares", " companies", " sector"):
        if text.endswith(tail):
            text = text[: -len(tail)].strip()
    if text in SECTOR_ALIASES:
        text = SECTOR_ALIASES[text]
    if text in SECTORS:
        return text
    for alias, key in SECTOR_ALIASES.items():
        if alias in text:
            return key
    for key in SECTORS:
        if key in text and len(key) >= 4:
            return key
    return None


def _score_stock(fund, tech):
    """Data score 0-100 for one stock: trend 35, momentum 15, fundamentals 35, analyst view 15.
    The score describes current data only. It is not a prediction."""
    fund = fund or {}
    tech = tech or {}
    points = {"trend": 0, "momentum": 0, "fundamentals": 0, "analyst": 0}
    strengths, weaknesses = [], []
    price = tech.get("price")

    # Trend (max 35)
    if tech.get("above_sma200") is True:
        points["trend"] += 10
        strengths.append("above 200-day average")
    elif tech.get("above_sma200") is False:
        weaknesses.append("below 200-day average")
    if tech.get("above_sma50") is True:
        points["trend"] += 8
        strengths.append("above 50-day average")
    elif tech.get("above_sma50") is False:
        weaknesses.append("below 50-day average")
    if tech.get("above_sma20") is True:
        points["trend"] += 5
    elif tech.get("above_sma20") is False:
        weaknesses.append("below 20-day average")
    if tech.get("sma50_above_sma200") is True:
        points["trend"] += 7
    rsi = tech.get("rsi14")
    if rsi is not None:
        if 45 <= rsi <= 70:
            points["trend"] += 5
        elif rsi > 70:
            weaknesses.append(f"RSI {rsi} (overbought)")
        elif rsi < 30:
            weaknesses.append(f"RSI {rsi} (oversold)")

    # Momentum (max 15)
    ch60 = tech.get("change_60d_pct")
    if ch60 is not None:
        if ch60 > 0:
            points["momentum"] += 6
            strengths.append(f"up {ch60}% in 60 days")
        else:
            weaknesses.append(f"{ch60}% in 60 days")
    ch20 = tech.get("change_20d_pct")
    if ch20 is not None and ch20 > 0:
        points["momentum"] += 4
    vol = tech.get("volume_5d_vs_20d")
    if vol is not None and vol > 1.0:
        points["momentum"] += 5
        strengths.append("volume rising")

    # Fundamentals (max 35)
    margin = fund.get("profit_margin_pct")
    if margin is not None:
        if margin > 20:
            points["fundamentals"] += 8
            strengths.append(f"profit margin {margin}%")
        elif margin > 10:
            points["fundamentals"] += 5
            strengths.append(f"profit margin {margin}%")
        elif margin > 0:
            points["fundamentals"] += 2
        else:
            weaknesses.append("negative profit margin")
    rev = fund.get("revenue_growth_pct")
    if rev is not None:
        if rev > 10:
            points["fundamentals"] += 5
            strengths.append(f"revenue growth {rev}%")
        elif rev > 0:
            points["fundamentals"] += 2
        elif rev < 0:
            weaknesses.append(f"revenue falling {rev}%")
    eps = fund.get("earnings_growth_pct")
    if eps is not None:
        if eps > 10:
            points["fundamentals"] += 5
            strengths.append(f"earnings growth {eps}%")
        elif eps > 0:
            points["fundamentals"] += 2
        elif eps < 0:
            weaknesses.append(f"earnings falling {eps}%")
    debt = fund.get("debt_to_equity_pct")
    if debt is not None:
        if debt < 50:
            points["fundamentals"] += 6
        elif debt < 100:
            points["fundamentals"] += 4
        elif debt < 200:
            points["fundamentals"] += 1
        else:
            weaknesses.append(f"high debt to equity {debt}%")
    peg = fund.get("peg_ratio")
    fpe = fund.get("forward_pe")
    tpe = fund.get("trailing_pe")
    if peg is not None and 0 < peg < 1.5:
        points["fundamentals"] += 11
        strengths.append(f"PEG {peg} (low)")
    elif peg is not None and 0 < peg < 2.5:
        points["fundamentals"] += 7
    elif fpe is not None and 0 < fpe < 20:
        points["fundamentals"] += 6
        strengths.append(f"forward P/E {fpe} (low)")
    elif tpe is not None and 0 < tpe < 30:
        points["fundamentals"] += 4
    elif tpe is not None and tpe < 0:
        weaknesses.append("negative earnings")

    # Analyst view (max 15)
    rec = str(fund.get("analyst_recommendation") or "").lower()
    if rec == "strong_buy":
        points["analyst"] += 9
        strengths.append("analyst view: strong buy")
    elif rec == "buy":
        points["analyst"] += 7
        strengths.append("analyst view: buy")
    elif rec == "hold":
        points["analyst"] += 3
    elif rec in ("sell", "strong_sell"):
        weaknesses.append("analyst view: " + rec.replace("_", " "))
    target = fund.get("target_mean_price")
    upside = None
    if target and price:
        upside = round((target / price - 1) * 100, 1)
        if upside > 15:
            points["analyst"] += 6
            strengths.append(f"analyst target {upside}% above price")
        elif upside > 5:
            points["analyst"] += 4
            strengths.append(f"analyst target {upside}% above price")
        elif upside > 0:
            points["analyst"] += 2
        elif upside < -5:
            weaknesses.append(f"analyst target {upside}% below price")

    score = max(0, min(100, int(round(sum(points.values())))))
    return {
        "score": score,
        "points": points,
        "target_upside_pct": upside,
        "strengths": strengths[:3],
        "weaknesses": weaknesses[:3],
    }


def _sector_one(symbol):
    """Fetch fundamentals and technicals for one symbol. Errors are kept, not raised."""
    errors = []
    fund = tech = None
    try:
        fund = get_fundamentals(symbol)
    except Exception as exc:
        errors.append(f"fundamentals: {exc}")
    try:
        tech = get_technicals(symbol)
    except Exception as exc:
        errors.append(f"technicals: {exc}")
    return symbol, fund, tech, errors


def rank_sector(sector, limit=5):
    """Rank stocks in one sector by a data score (0-100). See SECTORS for the sector names."""
    key = _resolve_sector(sector)
    if not key:
        given = str(sector or "").strip() or "(empty)"
        return {
            "error": (
                f"unknown sector: {given}. Pick one of: {', '.join(sorted(SECTORS))}."
            ),
            "available_sectors": sorted(SECTORS),
        }
    symbols = SECTORS[key]
    count = _clamp(limit, 5, 1, len(symbols))

    with ThreadPoolExecutor(max_workers=len(symbols)) as pool:
        results = list(pool.map(_sector_one, symbols))

    rows, skipped = [], []
    for symbol, fund, tech, errors in results:
        if fund is None and tech is None:
            skipped.append({"symbol": symbol, "errors": errors})
            continue
        scored = _score_stock(fund, tech)
        fund = fund or {}
        tech = tech or {}
        rows.append({
            "symbol": symbol,
            "name": fund.get("name"),
            "price": tech.get("price"),
            "score": scored["score"],
            "points": scored["points"],
            "analyst_recommendation": fund.get("analyst_recommendation"),
            "target_upside_pct": scored["target_upside_pct"],
            "trailing_pe": fund.get("trailing_pe"),
            "forward_pe": fund.get("forward_pe"),
            "peg_ratio": fund.get("peg_ratio"),
            "rsi14": tech.get("rsi14"),
            "change_20d_pct": tech.get("change_20d_pct"),
            "change_60d_pct": tech.get("change_60d_pct"),
            "above_sma200": tech.get("above_sma200"),
            "strengths": scored["strengths"],
            "weaknesses": scored["weaknesses"],
        })

    rows.sort(key=lambda row: (-row["score"], row["symbol"]))
    ranking = [dict(row, rank=index) for index, row in enumerate(rows[:count], 1)]
    try:
        regime = get_market_regime().get("regime")
    except Exception:
        regime = None
    return {
        "sector": key,
        "universe_size": len(symbols),
        "top": count,
        "market_regime": regime,
        "ranking": ranking,
        "skipped": skipped,
        "note": "Score 0-100 from current trend, momentum, fundamentals and analyst data only. It is not a prediction and not a buy signal.",
    }


def get_research_brief(ticker):
    """One-call research brief for one stock: market regime, snapshot, fundamentals, technicals, news and a data score."""
    symbol = clean_symbol(ticker)
    errors = []

    def step(label, func, *args):
        try:
            return func(*args)
        except Exception as exc:
            errors.append(f"{label}: {_error_text(exc)}")
            return None

    regime = step("market regime", get_market_regime)
    quote = step("quote", get_quote, symbol)
    fundamentals = step("fundamentals", get_fundamentals, symbol)
    technicals = step("technicals", get_technicals, symbol)
    news = step("news", get_news, symbol, 3)

    if quote is None and fundamentals is None and technicals is None:
        return {
            "symbol": symbol,
            "error": f"no data found for {symbol}. " + "; ".join(errors),
            "errors": errors,
        }

    snapshot = None
    if quote is not None:
        snapshot = {
            "price": quote.get("price"),
            "change_pct": quote.get("change_pct"),
            "previous_close": quote.get("previous_close"),
            "day_high": quote.get("day_high"),
            "day_low": quote.get("day_low"),
            "as_of": quote.get("as_of"),
        }
    brief = {
        "symbol": symbol,
        "market_regime": regime,
        "snapshot": snapshot,
        "fundamentals": fundamentals,
        "technicals": technicals,
        "news": (news or {}).get("headlines") if news else None,
    }
    if fundamentals is not None or technicals is not None:
        scored = _score_stock(fundamentals, technicals)
        brief.update({
            "data_score": scored["score"],
            "score_points": scored["points"],
            "target_upside_pct": scored["target_upside_pct"],
            "strengths": scored["strengths"],
            "weaknesses": scored["weaknesses"],
        })
    else:
        brief["data_score"] = None
    brief["errors"] = errors
    brief["note"] = (
        "Data score 0-100 from current trend, momentum, fundamentals and analyst data only. "
        "It is not a prediction and not a buy signal. Not financial advice."
    )
    return brief


# Used by get_watchlist_snapshot when the caller gives no tickers.
DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AMD"]
WATCHLIST_MAX = 20


def _parse_tickers(tickers):
    """Turn a list or comma-separated text into a clean list of ticker strings."""
    if isinstance(tickers, str):
        # Free text: split on commas, spaces or semicolons.
        parts = re.split(r"[,\s;]+", tickers)
    elif isinstance(tickers, (list, tuple, set)):
        # A list: each item is one ticker. A bad item stays one error row.
        parts = [str(item) for item in tickers]
    else:
        parts = []
    symbols = []
    for part in parts:
        symbol = part.strip().upper()
        if symbol and symbol not in symbols:
            symbols.append(symbol)
    return symbols


def _watchlist_one(symbol):
    """Quote snapshot for one symbol. A bad ticker becomes an error row, not a crash."""
    try:
        quote = get_quote(symbol)
    except Exception as exc:
        return {"symbol": symbol, "error": _error_text(exc)}
    return {
        "symbol": quote.get("symbol"),
        "price": quote.get("price"),
        "change_pct": quote.get("change_pct"),
        "previous_close": quote.get("previous_close"),
        "day_high": quote.get("day_high"),
        "day_low": quote.get("day_low"),
        "as_of": quote.get("as_of"),
    }


def get_watchlist_snapshot(tickers=None):
    """Snapshot for a list of tickers in one call: price, change percent and day range for each. Up to 20 tickers. Empty uses a default watchlist."""
    symbols = _parse_tickers(tickers)
    used_default = not symbols
    if used_default:
        symbols = list(DEFAULT_WATCHLIST)
    truncated = len(symbols) > WATCHLIST_MAX
    symbols = symbols[:WATCHLIST_MAX]
    with ThreadPoolExecutor(max_workers=min(8, len(symbols))) as pool:
        rows = list(pool.map(_watchlist_one, symbols))
    known = [row for row in rows if "error" not in row and row.get("change_pct") is not None]
    return {
        "count": len(rows),
        "rising": sum(1 for row in known if row["change_pct"] > 0),
        "falling": sum(1 for row in known if row["change_pct"] < 0),
        "unchanged": sum(1 for row in known if row["change_pct"] == 0),
        "default_watchlist": used_default,
        "truncated": truncated,
        "max_tickers": WATCHLIST_MAX,
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# Risk check: a read-only risk view for a short list of tickers.
# ---------------------------------------------------------------------------

RISK_MIN_TICKERS = 2
RISK_MAX_TICKERS = 10


def _parse_weights(weights, count):
    """Turn weights (list or comma text) into a list of count non-negative numbers."""
    if isinstance(weights, str):
        parts = [p for p in re.split(r"[,\s;]+", weights) if p]
    elif isinstance(weights, (list, tuple)):
        parts = list(weights)
    else:
        parts = []
    if len(parts) != count:
        raise ValueError(
            f"weights needs one number for each ticker: {count} numbers, got {len(parts)}."
        )
    numbers = []
    for item in parts:
        if isinstance(item, bool):
            raise ValueError("weights must be numbers, not true/false.")
        try:
            number = float(item)
        except (TypeError, ValueError):
            raise ValueError(f"weights must be numbers, got {item!r}.")
        if number != number or number in (float("inf"), float("-inf")) or number < 0:
            raise ValueError("weights must be zero or more.")
        numbers.append(number)
    if sum(numbers) <= 0:
        raise ValueError("weights must add up to more than zero.")
    return numbers


def _risk_one(symbol):
    """Bars and sector for one symbol. Errors are kept, not raised."""
    row = {"symbol": symbol}
    errors = []
    closes = []
    try:
        bars = _daily_bars(symbol)
        highs, lows = [], []
        for bar in bars:
            if not isinstance(bar, dict) or bar.get("c") is None:
                continue
            close = float(bar["c"])
            closes.append(close)
            highs.append(float(bar.get("h") or close))
            lows.append(float(bar.get("l") or close))
        if len(closes) < 30:
            raise RuntimeError(f"not enough daily bars for {symbol}: got {len(closes)}")
        price = closes[-1]
        sma200 = _sma(closes, 200)
        atr14 = _atr(highs, lows, closes, 14)
        row.update({
            "price": round(price, 2),
            "atr_pct_of_price": round(atr14 / price * 100, 2) if atr14 else None,
            "above_sma200": (price >= sma200) if sma200 is not None else None,
            "distance_from_sma200_pct": (
                round((price / sma200 - 1) * 100, 2) if sma200 else None
            ),
        })
    except Exception as exc:
        errors.append(f"bars: {_error_text(exc)}")
    try:
        fund = get_fundamentals(symbol)
        row["sector"] = fund.get("sector") or _fallback_sector(symbol) or "unknown"
    except Exception as exc:
        # Yahoo may refuse calls from a free host IP. Use the small static
        # sector list so the sector mix still works for common tickers.
        row["sector"] = _fallback_sector(symbol) or "unknown"
        errors.append(f"fundamentals: {_error_text(exc)}")
    row["_closes"] = closes
    if errors:
        row["errors"] = errors
    return row


def _daily_returns(closes, days=60):
    """Simple daily returns from the last 'days' closes."""
    values = closes[-(days + 1):]
    return [
        values[i] / values[i - 1] - 1
        for i in range(1, len(values))
        if values[i - 1]
    ]


def _correlation(a, b):
    """Pearson correlation of two return lists, or None when there is too little data."""
    count = min(len(a), len(b))
    if count < 20:
        return None
    a, b = a[-count:], b[-count:]
    mean_a = sum(a) / count
    mean_b = sum(b) / count
    cov = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    var_a = sum((x - mean_a) ** 2 for x in a)
    var_b = sum((y - mean_b) ** 2 for y in b)
    if var_a == 0 or var_b == 0:
        return None
    return round(cov / ((var_a ** 0.5) * (var_b ** 0.5)), 2)


def check_risk(tickers=None, weights=None):
    """Read-only risk view for 2 to 10 tickers: sector exposure, pair correlation, ATR volatility, distance from the 200-day average and the bot's regime limits. Empty tickers uses the default watchlist."""
    symbols = _parse_tickers(tickers)
    used_default = not symbols
    if used_default:
        symbols = list(DEFAULT_WATCHLIST)
    truncated = len(symbols) > RISK_MAX_TICKERS
    symbols = symbols[:RISK_MAX_TICKERS]
    if len(symbols) < RISK_MIN_TICKERS:
        return {
            "error": 'check_risk needs at least 2 tickers, for example ["AMD", "NVDA"].'
        }

    if weights in (None, "", []):
        numbers = [1.0] * len(symbols)
        weighting = "equal"
    else:
        try:
            numbers = _parse_weights(weights, len(symbols))
        except ValueError as exc:
            return {"error": str(exc)}
        weighting = "given"
    total = sum(numbers)
    weight_pct = [round(number / total * 100, 1) for number in numbers]

    skipped = []
    clean_symbols = []
    clean_weights = []
    for symbol, pct in zip(symbols, weight_pct):
        try:
            clean_symbols.append(clean_symbol(symbol))
            clean_weights.append(pct)
        except ValueError as exc:
            skipped.append({"symbol": symbol, "error": _error_text(exc)})

    if clean_symbols:
        with ThreadPoolExecutor(max_workers=min(6, len(clean_symbols))) as pool:
            results = list(pool.map(_risk_one, clean_symbols))
    else:
        results = []

    rows, series = [], []
    for row, pct in zip(results, clean_weights):
        closes = row.pop("_closes", [])
        if row.get("price") is None:
            skipped.append({
                "symbol": row["symbol"],
                "error": "; ".join(row.get("errors") or ["no price data"]),
            })
            continue
        series.append((row["symbol"], _daily_returns(closes)))
        rows.append({
            "symbol": row["symbol"],
            "sector": row.get("sector") or "unknown",
            "price": row.get("price"),
            "weight_pct": pct,
            "atr_pct_of_price": row.get("atr_pct_of_price"),
            "above_sma200": row.get("above_sma200"),
            "distance_from_sma200_pct": row.get("distance_from_sma200_pct"),
        })

    if not rows:
        return {
            "error": "no price data found for these tickers.",
            "skipped": skipped,
        }

    pairs = []
    for i in range(len(series)):
        for j in range(i + 1, len(series)):
            corr = _correlation(series[i][1], series[j][1])
            if corr is not None:
                pairs.append({"pair": [series[i][0], series[j][0]], "correlation": corr})
    highest = sorted(pairs, key=lambda item: -item["correlation"])[:5]
    lowest = sorted(pairs, key=lambda item: item["correlation"])[:3]

    sector_totals = {}
    for row in rows:
        sector = row["sector"]
        sector_totals[sector] = round(sector_totals.get(sector, 0) + row["weight_pct"], 1)
    sector_exposure = dict(sorted(sector_totals.items(), key=lambda item: -item[1]))
    top_sector = None
    if sector_exposure:
        name = next(iter(sector_exposure))
        top_sector = {"sector": name, "weight_pct": sector_exposure[name]}

    regime_info = None
    bot_limits = None
    try:
        market = get_market_regime()
        regime_info = market.get("regime")
        limits = market.get("limits_for_bot") or {}
        bot_limits = dict(limits)
        if bot_limits.get("risk_per_trade") is not None:
            bot_limits["risk_per_trade_pct"] = round(bot_limits["risk_per_trade"] * 100, 2)
    except Exception:
        pass

    notes = []
    if top_sector and top_sector["weight_pct"] >= 40:
        notes.append(f"{top_sector['sector']} is {top_sector['weight_pct']}% of the list.")
    if highest and highest[0]["correlation"] >= 0.7:
        pair = highest[0]["pair"]
        notes.append(
            f"{pair[0]} and {pair[1]} move together (correlation {highest[0]['correlation']})."
        )
    below = sum(1 for row in rows if row.get("above_sma200") is False)
    if below:
        notes.append(f"{below} of {len(rows)} tickers are below their 200-day average.")
    if bot_limits:
        max_positions = bot_limits.get("max_positions")
        if max_positions == 0:
            notes.append(
                f"Market regime is {regime_info}; the bot's limits allow 0 new positions."
            )
        elif max_positions and len(rows) > max_positions:
            notes.append(
                f"This list has {len(rows)} names. The bot's {regime_info} limits allow {max_positions} positions."
            )

    return {
        "count": len(rows),
        "weighting": weighting,
        "truncated": truncated,
        "max_tickers": RISK_MAX_TICKERS,
        "default_watchlist": used_default,
        "rows": rows,
        "sector_exposure_pct": sector_exposure,
        "top_sector": top_sector,
        "highest_correlations": highest,
        "lowest_correlations": lowest,
        "market_regime": regime_info,
        "bot_limits": bot_limits,
        "notes": notes,
        "skipped": skipped,
        "note": (
            "Read-only risk view from current data. Correlation uses the last 60 daily returns. "
            "It is not a prediction and not a buy signal. Not financial advice."
        ),
    }


# Where each tool gets its data. Every reply carries this as "source".
TOOL_SOURCES = {
    "get_market_regime": "Alpaca IEX daily bars (SPY)",
    "get_quote": "Alpaca IEX snapshot",
    "get_news": "Alpaca news API",
    "get_top_movers": "Alpaca IEX screener",
    "compare_tickers": "Alpaca IEX snapshot",
    "get_fundamentals": "Yahoo Finance (yfinance)",
    "get_technicals": "Alpaca IEX daily bars",
    "rank_sector": "Alpaca IEX bars and Yahoo Finance (yfinance)",
    "get_research_brief": "Alpaca IEX and Yahoo Finance (yfinance)",
    "get_watchlist_snapshot": "Alpaca IEX snapshot",
    "check_risk": "Alpaca IEX daily bars and Yahoo Finance (yfinance)",
}


def _utc_now():
    """Current UTC time in a short ISO form, for the "as_of" field."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp(name, func):
    """Wrap a tool so every dict reply has as_of (UTC time) and source (data origin).

    A tool that already knows the exact data time (quote trade time, last bar
    time) keeps it; the others get the time of this call.
    """

    def run(*args, **kwargs):
        result = func(*args, **kwargs)
        if isinstance(result, dict):
            result = dict(result)
            if not result.get("as_of"):
                result["as_of"] = _utc_now()
            result.setdefault("source", TOOL_SOURCES.get(name, "Alpaca and Yahoo Finance"))
        return result

    run.__name__ = name
    run.__doc__ = func.__doc__
    return run


get_market_regime = _stamp("get_market_regime", get_market_regime)
get_quote = _stamp("get_quote", get_quote)
get_news = _stamp("get_news", get_news)
get_top_movers = _stamp("get_top_movers", get_top_movers)
compare_tickers = _stamp("compare_tickers", compare_tickers)
get_fundamentals = _stamp("get_fundamentals", get_fundamentals)
get_technicals = _stamp("get_technicals", get_technicals)
rank_sector = _stamp("rank_sector", rank_sector)
get_research_brief = _stamp("get_research_brief", get_research_brief)
get_watchlist_snapshot = _stamp("get_watchlist_snapshot", get_watchlist_snapshot)
check_risk = _stamp("check_risk", check_risk)


# Map the tool name the model uses -> the real Python function.
TOOLS = {
    "get_market_regime": get_market_regime,
    "get_quote": get_quote,
    "get_news": get_news,
    "get_top_movers": get_top_movers,
    "compare_tickers": compare_tickers,
    "get_fundamentals": get_fundamentals,
    "get_technicals": get_technicals,
    "rank_sector": rank_sector,
    "get_research_brief": get_research_brief,
    "get_watchlist_snapshot": get_watchlist_snapshot,
    "check_risk": check_risk,
}


# ---------------------------------------------------------------------------
# Tool descriptions: this is all Gemini sees when it decides what to call.
# ---------------------------------------------------------------------------

DECLARATIONS = [
    types.FunctionDeclaration(
        name="get_market_regime",
        description="Get the current US market regime (bull, caution, bear or unknown) from SPY, and the buy limits the trading bot uses.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="get_quote",
        description="Get the latest price, previous close, change percent and day range for one stock ticker.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker": types.Schema(type=types.Type.STRING, description="Stock ticker, for example NVDA"),
            },
            required=["ticker"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_news",
        description="Get recent news headlines for one stock ticker.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker": types.Schema(type=types.Type.STRING, description="Stock ticker, for example NVDA"),
                "limit": types.Schema(type=types.Type.INTEGER, description="How many headlines, 1 to 5"),
            },
            required=["ticker"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_top_movers",
        description="Get the top gaining and losing US stocks today.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "limit": types.Schema(type=types.Type.INTEGER, description="How many movers, 1 to 10"),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="compare_tickers",
        description="Compare two stocks today: each price and change percent, and which one is up more.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker_a": types.Schema(type=types.Type.STRING, description="First stock ticker, for example NVDA"),
                "ticker_b": types.Schema(type=types.Type.STRING, description="Second stock ticker, for example AMD"),
            },
            required=["ticker_a", "ticker_b"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_fundamentals",
        description="Get company fundamentals for one stock from Yahoo Finance: name, sector, market cap, trailing P/E, forward P/E, PEG, price-to-book, debt to equity (percent), current ratio, profit margin, revenue and earnings growth, dividend yield, beta, analyst recommendation, mean target price, 52-week high and low, and a short business summary.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker": types.Schema(type=types.Type.STRING, description="Stock ticker, for example AMD"),
            },
            required=["ticker"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_technicals",
        description="Get price trend facts for one stock from daily bars: price, 20/50/200-day averages, RSI(14), ATR(14), 20-day and 60-day change percent, 52-week high and low, drawdown from the 52-week high, and 5-day vs 20-day volume.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker": types.Schema(type=types.Type.STRING, description="Stock ticker, for example AMD"),
            },
            required=["ticker"],
        ),
    ),
    types.FunctionDeclaration(
        name="rank_sector",
        description="Rank stocks in one sector by a data score from 0 to 100 (trend 35, momentum 15, fundamentals 35, analyst view 15). Sectors: defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials. Use for questions like 'best defense stocks'.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "sector": types.Schema(type=types.Type.STRING, description="Sector name, for example defense"),
                "limit": types.Schema(type=types.Type.INTEGER, description="How many top stocks to return, 1 to 8"),
            },
            required=["sector"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_research_brief",
        description="Get a full research brief for one stock in one call: market regime, price snapshot, fundamentals, technicals, recent news and a data score from 0 to 100. Use this instead of calling the single tools when the user asks for one full brief.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "ticker": types.Schema(type=types.Type.STRING, description="Stock ticker, for example AMD"),
            },
            required=["ticker"],
        ),
    ),
    types.FunctionDeclaration(
        name="get_watchlist_snapshot",
        description="Get a snapshot for several stocks in one call: price, change percent and day range for each ticker. Use for a watchlist. Up to 20 tickers. If no tickers are given, uses a default watchlist of 8 large US stocks.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "tickers": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(type=types.Type.STRING),
                    description="Stock tickers, for example [\"NVDA\", \"AMD\"]. Up to 20.",
                ),
            },
        ),
    ),
    types.FunctionDeclaration(
        name="check_risk",
        description="Read-only risk check for 2 to 10 stock tickers in one call: sector exposure, highest and lowest price correlations (last 60 daily returns), ATR volatility, distance from the 200-day average, and the current market regime's buy limits. Use for questions like 'is my watchlist too concentrated?' or 'check the risk of NVDA, AMD and XOM'. Optional weights set the share of each ticker; empty weights use equal shares.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "tickers": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(type=types.Type.STRING),
                    description="Stock tickers, for example [\"NVDA\", \"AMD\"]. Up to 10.",
                ),
                "weights": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(type=types.Type.NUMBER),
                    description="Optional positive numbers, one per ticker, for example [50, 30, 20]. Empty means equal weights.",
                ),
            },
        ),
    ),
]


# ---------------------------------------------------------------------------
# The agent loop
# ---------------------------------------------------------------------------

def _text_parts(response):
    """Collect only the text parts of a reply (a reply can mix text and tool calls)."""
    parts = []
    for candidate in response.candidates or []:
        content = candidate.content
        for part in (content.parts if content else []) or []:
            if getattr(part, "text", None):
                parts.append(part.text)
    return "\n".join(parts).strip()


def call_model(client, contents, config, state):
    """Call Gemini. Retry busy errors on the same model, and move to the next model when one runs out of quota or stays busy."""
    attempt = 0
    models = state["models"]
    while True:
        model = models[state["index"]]
        try:
            return client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except (genai_errors.APIError, httpx.TimeoutException) as exc:
            code = getattr(exc, "code", None)
            timed_out = isinstance(exc, httpx.TimeoutException)
            busy = timed_out or code in (500, 502, 503, 504)
            label = "timeout" if timed_out else f"HTTP {code}"
            if busy and attempt < MODEL_ATTEMPTS:
                attempt += 1
                wait = 2 ** attempt
                print(f"[model busy: {model} {label}] retry {attempt}/{MODEL_ATTEMPTS} in {wait}s...")
                time.sleep(wait)
                continue
            # Quota used up (429), model not found (404), or still busy after retries: try the next model.
            if not (busy or code in (404, 429)):
                raise
            if state["index"] + 1 >= len(models):
                raise
            state["index"] += 1
            attempt = 0
            print(f"[fallback: {model} failed ({label})] switching to {models[state['index']]}")


def execute_tool(name, args):
    """Run one tool and always return a dict, so the model gets a clear result."""
    func = TOOLS.get(name)
    if not func:
        return {"error": f"unknown tool: {name}"}
    try:
        return func(**(args or {}))
    except Exception as exc:  # tell the model about the error instead of crashing
        return {"error": _error_text(exc)}


def parse_args(argv):
    """Read an optional 'model=<name>' from the command line. Return (question, models)."""
    models = list(MODELS)
    words = []
    for word in argv:
        if word.startswith("model="):
            chosen = word.split("=", 1)[1].strip()
            if chosen:
                # Chosen model first, then the other defaults as fallback.
                models = [chosen] + [m for m in MODELS if m != chosen]
        else:
            words.append(word)
    return " ".join(words).strip(), models


def run_agent(question, models=None):
    if not GOOGLE_API_KEY:
        print("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
        return None

    # Stop a hung request after 30 seconds (the value is in milliseconds).
    client = genai.Client(
        api_key=GOOGLE_API_KEY,
        http_options=types.HttpOptions(timeout=30_000),
    )
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(function_declarations=DECLARATIONS)],
        temperature=0.2,
    )
    # The "contents" list is the whole conversation, including tool calls and results.
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]

    chain = list(models or MODELS)
    print(f"Models: {' -> '.join(chain)} | tools: {', '.join(TOOLS)} | max steps: {MAX_STEPS}")
    print(f"Question: {question}\n")

    state = {"index": 0, "models": chain}  # index moves forward on fallback
    for step in range(1, MAX_STEPS + 1):
        response = call_model(client, contents, config, state)
        calls = response.function_calls or []

        if not calls:
            # No tool call means the model is done. This is the final answer.
            answer = _text_parts(response)
            print(f"--- final answer (step {step}) ---\n{answer}")
            return answer

        # Add the model's tool-call turn to the conversation.
        contents.append(response.candidates[0].content)
        thought = _text_parts(response)
        if thought:
            print(f"[step {step}] model says: {thought[:200]}")

        tool_parts = []
        for call in calls:
            args = dict(call.args or {})
            print(f"[step {step}] tool call: {call.name}({json.dumps(args)})")
            result = execute_tool(call.name, args)
            print(f"[step {step}] tool result: {json.dumps(result, default=str)[:300]}")
            # Send the result back to the model as a function response.
            tool_parts.append(
                types.Part.from_function_response(
                    name=call.name,
                    response={"result": result},
                )
            )
        contents.append(types.Content(role="user", parts=tool_parts))

    print(f"Stopped: reached MAX_STEPS ({MAX_STEPS}) without a final answer.")
    return None


if __name__ == "__main__":
    default_question = (
        "Give me today's market brief. What is the regime, and what is happening with NVDA?"
    )
    question, models = parse_args(sys.argv[1:])
    question = question or default_question
    started = datetime.now()
    run_agent(question, models)
    print(f"\nDone in {(datetime.now() - started).total_seconds():.1f}s")
