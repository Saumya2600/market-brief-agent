"""Market brief agent - the same agent built with LangChain.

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
    python agent_langchain.py
    python agent_langchain.py "Brief me on NVDA"
"""

import json
import sys
from datetime import datetime

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware
from langchain.messages import AIMessage, HumanMessage, ToolMessage
from langchain.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI

import agent as plain
from config import GOOGLE_API_KEY

MODEL = "gemini-2.5-flash"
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
        return {"error": f"{type(exc).__name__}: {exc}"}


@tool
def get_news(ticker: str, limit: int = 3) -> dict:
    """Get recent news headlines for one stock ticker. Limit is 1 to 5."""
    try:
        return plain.get_news(ticker, limit)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


TOOLS = [get_market_regime, get_quote, get_news]


def build_agent():
    """Build the LangChain agent once."""
    model = ChatGoogleGenerativeAI(
        model=MODEL,
        google_api_key=GOOGLE_API_KEY,
    )
    return create_agent(
        model=model,
        tools=TOOLS,
        system_prompt=plain.SYSTEM_PROMPT,
        middleware=[
            # Stop after MAX_STEPS model calls.
            ModelCallLimitMiddleware(run_limit=MAX_STEPS, exit_behavior="end"),
            # Retry busy or rate-limited model replies (HTTP 429/5xx).
            ModelRetryMiddleware(max_retries=3, initial_delay=1.0, backoff_factor=2.0),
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


def run_agent(question):
    if not GOOGLE_API_KEY:
        print("GOOGLE_API_KEY is not set. Copy .env.example to .env and add your keys.")
        return None

    started = datetime.now()
    agent = build_agent()

    print(f"Model: {MODEL} | tools: {', '.join(t.name for t in TOOLS)} | max steps: {MAX_STEPS}")
    print(f"Question: {question}\n")

    # invoke() runs the loop for us and returns the full message history.
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    messages = result["messages"]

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

    print(f"\nDone in {(datetime.now() - started).total_seconds():.1f}s")
    return answer


if __name__ == "__main__":
    default_question = (
        "Give me today's market brief. What is the regime, and what is happening with NVDA?"
    )
    question = " ".join(sys.argv[1:]).strip() or default_question
    run_agent(question)
