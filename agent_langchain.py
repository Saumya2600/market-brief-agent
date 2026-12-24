"""Stock research agent - the same agent built with LangChain.

Compare with agent.py:

  agent.py (plain Python)          agent_langchain.py (LangChain)
  ---------------------------------  ---------------------------------
  TOOLS dict + DECLARATIONS list     @tool functions (docstring = description)
  hand-written for-loop              create_agent() builds the loop
  execute_tool() + contents list     agent.invoke() does it all
  call_model() retry logic           ModelRetryMiddleware
  MAX_STEPS check in the loop        ModelCallLimitMiddleware

The tools and system prompt come from agent.py, so both versions do the same job.
Still read-only: no order tools.

Run it:
    python agent_langchain.py                         # chat mode (remembers earlier questions)
    python agent_langchain.py "Research AMD"          # one question, then stop
    python agent_langchain.py model=gemini-3.5-flash-lite "Research AMD"   # pick the first model
"""

import json
import sys
from datetime import datetime

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ModelFallbackMiddleware,
    ModelRetryMiddleware,
)
from langchain.messages import AIMessage, HumanMessage, ToolMessage
from langchain.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

import agent as plain
from config import GOOGLE_API_KEY

# Model fallback chain. If one model fails or runs out of quota (HTTP 429),
# the agent moves to the next model in the list.
MODELS = ["gemini-helium", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
MAX_STEPS = 6


# ---------------------------------------------------------------------------
# Tools: one decorator turns a normal Python function into a tool.
# @tool reads the name, the type hints (arguments) and the docstring (description).
# ---------------------------------------------------------------------------

@tool
def get_market_regime() -> dict:
    """Get the current US market regime (bull, caution, bear or unknown) from SPY, and the buy limits the trading bot uses."""
    return plain.get_market_regime()


@tool
def get_quote(ticker: str) -> dict:
    """Get the latest price, previous close, change percent and day range for one stock ticker."""
    try:
        return plain.get_quote(ticker)
    except Exception as exc:  # same as the plain version: send the error to the model
        return {"error": plain._error_text(exc)}


@tool
def get_news(ticker: str, limit: int = 3) -> dict:
    """Get recent news headlines for one stock ticker. Limit is 1 to 5."""
    try:
        return plain.get_news(ticker, limit)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def get_top_movers(limit: int = 5) -> dict:
    """Get the top gainers and losers in the US stock market. Limit is 1 to 10."""
    try:
        return plain.get_top_movers(limit)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def compare_tickers(ticker_a: str, ticker_b: str) -> dict:
    """Compare two stocks today: each price and change percent, and which one is up more."""
    try:
        return plain.compare_tickers(ticker_a, ticker_b)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def get_fundamentals(ticker: str) -> dict:
    """Get company fundamentals for one stock from Yahoo Finance: sector, market cap, P/E, PEG, debt, margins, growth, analyst view."""
    try:
        return plain.get_fundamentals(ticker)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def get_technicals(ticker: str) -> dict:
    """Get price trend facts for one stock from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend."""
    try:
        return plain.get_technicals(ticker)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def rank_sector(sector: str, limit: int = 5) -> dict:
    """Rank stocks in one sector by a data score 0-100. Sectors: defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials. Limit is 1 to 8."""
    try:
        return plain.rank_sector(sector, limit)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def get_research_brief(ticker: str) -> dict:
    """Get a full research brief for one stock in one call: market regime, price snapshot, fundamentals, technicals, recent news and a data score 0-100."""
    try:
        return plain.get_research_brief(ticker)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def get_watchlist_snapshot(tickers: list[str] | str | None = None) -> dict:
    """Get a price snapshot for several stocks in one call: price, change percent and day range for each. Up to 20 tickers. Leave empty for a default watchlist."""
    try:
        return plain.get_watchlist_snapshot(tickers)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


@tool
def check_risk(tickers: list[str] | str | None = None, weights: list[float] | str | None = None) -> dict:
    """Get a read-only risk view for 2 to 10 stocks: sector exposure, high and low correlations, ATR volatility, distance from 200-day average and regime limits. Optional weights. Empty tickers uses a default watchlist."""
    try:
        return plain.check_risk(tickers, weights)
    except Exception as exc:
        return {"error": plain._error_text(exc)}


TOOLS = [
    get_market_regime,
    get_quote,
    get_news,
    get_top_movers,
    compare_tickers,
    get_fundamentals,
    get_technicals,
    rank_sector,
    get_research_brief,
    get_watchlist_snapshot,
    check_risk,
]


def make_model(name):
    """Create one Gemini chat model. Retries are handled by the middleware, not the client."""
    return ChatGoogleGenerativeAI(
        model=name,
        google_api_key=GOOGLE_API_KEY,
        timeout=30,  # seconds; stop a hung request
        max_retries=0,  # no hidden retries; ModelRetryMiddleware below does the retries
    )


def quota_error(exc):
    """True when Gemini says the free quota is used up (HTTP 429)."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    text = str(exc).lower()
    return code == 429 or "resource_exhausted" in text or "429" in text


def build_agent(model_names=None):
    """Build the LangChain agent once."""
    chain = list(model_names or MODELS)
    models = [make_model(name) for name in chain]
    return create_agent(
        model=models[0],
        tools=TOOLS,
        system_prompt=plain.SYSTEM_PROMPT,
        middleware=[
            # Stop after MAX_STEPS model calls.
            ModelCallLimitMiddleware(run_limit=MAX_STEPS, exit_behavior="end"),
            # If one model fails or runs out of quota, try the next model.
            # Order matters: the first middleware is the outer layer.
            ModelFallbackMiddleware(*models[1:]),
            # Retry busy model replies (HTTP 5xx) on the same model.
            # Quota errors (429) skip the retry and go straight to fallback.
            # on_failure="error" is needed: it raises the error after the last retry,
            # so ModelFallbackMiddleware can catch it and try the next model.
            ModelRetryMiddleware(
                max_retries=3,
                retry_on=lambda exc: not quota_error(exc),
                on_failure="error",
                initial_delay=1.0,
                backoff_factor=2.0,
            ),
        ],
    )


def message_text(msg):
    """Get the text of a message as a plain string."""
    text = getattr(msg, "text", None)
    if isinstance(text, str):
        return text.strip()
    content = msg.content
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    return str(content or "").strip()


def show_messages(messages):
    """Print the model steps, tool calls and tool results. Return the final answer."""
    step = 0
    answer = None
    for msg in messages:
        if isinstance(msg, HumanMessage):
            continue
        if isinstance(msg, AIMessage):
            step += 1
            text = message_text(msg)
            if msg.tool_calls:
                if text:
                    print(f"[step {step}] model says: {text[:200]}")
                for call in msg.tool_calls:
                    print(f"[step {step}] tool call: {call['name']}({json.dumps(call['args'])})")
            else:
                answer = text
                print(f"--- final answer (step {step}) ---\n{answer}")
        elif isinstance(msg, ToolMessage):
            content = msg.text if isinstance(getattr(msg, "text", None), str) else msg.content
            print(f"[step {step}] tool result: {str(content)[:300]}")
    return answer


def run_agent(question, models=None):
    """Answer one question and return the answer."""
    if not GOOGLE_API_KEY:
        print("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
        return None

    started = datetime.now()
    chain = list(models or MODELS)
    agent = build_agent(chain)

    print(f"Models: {' -> '.join(chain)} | tools: {', '.join(t.name for t in TOOLS)} | max steps: {MAX_STEPS}")
    print(f"Question: {question}\n")

    # invoke() runs the loop for us and returns the full message history.
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    answer = show_messages(result["messages"])

    print(f"\nDone in {(datetime.now() - started).total_seconds():.1f}s")
    return answer


def chat(models=None):
    """Talk with the agent in a loop. It remembers earlier questions in the same chat."""
    if not GOOGLE_API_KEY:
        print("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
        return

    chain = list(models or MODELS)
    agent = build_agent(chain)
    print(f"Models: {' -> '.join(chain)} | tools: {', '.join(t.name for t in TOOLS)} | max steps: {MAX_STEPS}")
    print("Chat mode. Type 'exit' to stop.\n")

    history = []  # the whole conversation, so the agent can read earlier turns
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in ("exit", "quit"):
            break

        started = datetime.now()
        history.append(HumanMessage(content=question))
        before = len(history) - 1  # do not print the older turns again
        result = agent.invoke({"messages": history})
        messages = result["messages"]
        show_messages(messages[before:])
        history = messages  # keep all messages for the next question
        print(f"Done in {(datetime.now() - started).total_seconds():.1f}s\n")


if __name__ == "__main__":
    question, models = plain.parse_args(sys.argv[1:])
    if question:
        run_agent(question, models)  # one question, then stop
    else:
        chat(models)  # no question given: start chat mode
