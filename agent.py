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
    symbol = str(ticker or "").strip().upper()
    if not SYMBOL_RE.match(symbol):
        raise ValueError(f"bad ticker symbol: {ticker!r}")
    return symbol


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
    count = max(1, min(int(limit or 3), 5))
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
    count = max(1, min(int(limit or 5), 10))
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


# Map the tool name the model uses -> the real Python function.
TOOLS = {
    "get_market_regime": get_market_regime,
    "get_quote": get_quote,
    "get_news": get_news,
    "get_top_movers": get_top_movers,
    "compare_tickers": compare_tickers,
    "get_fundamentals": get_fundamentals,
    "get_technicals": get_technicals,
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
        return {"error": f"{type(exc).__name__}: {exc}"}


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
