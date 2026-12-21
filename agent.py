"""Market brief agent - plain Python, no framework.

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
    python agent.py "Brief me on NVDA"
"""

import json
import re
import sys
import time
from datetime import datetime

import requests
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY, GOOGLE_API_KEY
from market_regime import fetch_market_regime, limits_for

MODEL = "gemini-2.5-flash"
MAX_STEPS = 6
MODEL_ATTEMPTS = 3
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

SYSTEM_PROMPT = """You are a read-only market brief assistant.
Use the tools to get facts before you state anything. Never invent prices or news.
You cannot place orders and you cannot change files. If asked to trade, say you cannot.
Give a short brief with these parts:
1. Market regime and what it means for new buys.
2. For any ticker the user names: price, change, top news headlines and risks.
End with: "Not financial advice."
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


# Map the tool name the model uses -> the real Python function.
TOOLS = {
    "get_market_regime": get_market_regime,
    "get_quote": get_quote,
    "get_news": get_news,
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


def call_model(client, contents, config):
    """Call Gemini. Retry on busy/rate-limit errors."""
    attempt = 0
    while True:
        try:
            return client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=config,
            )
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            busy = code in (429, 500, 502, 503, 504)
            if not busy or attempt >= MODEL_ATTEMPTS:
                raise
            attempt += 1
            wait = 2 ** attempt
            print(f"[model busy: HTTP {code}] retry {attempt}/{MODEL_ATTEMPTS} in {wait}s...")
            time.sleep(wait)


def execute_tool(name, args):
    """Run one tool and always return a dict, so the model gets a clear result."""
    func = TOOLS.get(name)
    if not func:
        return {"error": f"unknown tool: {name}"}
    try:
        return func(**(args or {}))
    except Exception as exc:  # tell the model about the error instead of crashing
        return {"error": f"{type(exc).__name__}: {exc}"}


def run_agent(question):
    if not GOOGLE_API_KEY:
        print("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
        return None

    client = genai.Client(api_key=GOOGLE_API_KEY)
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(function_declarations=DECLARATIONS)],
        temperature=0.2,
    )
    # The "contents" list is the whole conversation, including tool calls and results.
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]

    print(f"Model: {MODEL} | tools: {', '.join(TOOLS)} | max steps: {MAX_STEPS}")
    print(f"Question: {question}\n")

    for step in range(1, MAX_STEPS + 1):
        response = call_model(client, contents, config)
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
    question = " ".join(sys.argv[1:]).strip() or default_question
    started = datetime.now()
    run_agent(question)
    print(f"\nDone in {(datetime.now() - started).total_seconds():.1f}s")
