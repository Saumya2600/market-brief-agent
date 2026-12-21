# Market Brief Agent

A small read-only AI agent in plain Python. You ask for a market brief. The agent decides which tools to call, runs them, reads the result, and writes a short answer.

No framework, no trading, no file changes. It only fetches data.

## What it does

Tools the agent can call:

| Tool | What it returns |
|---|---|
| `get_market_regime` | SPY trend as `bull`, `caution`, `bear` or `unknown`, plus buy limits |
| `get_quote` | Latest price, previous close, change percent, day range for one ticker |
| `get_news` | Recent news headlines for one ticker |

Data comes from the free Alpaca data API (IEX feed). The model is Google Gemini (`gemini-2.5-flash`, free tier).

## How the agent loop works

1. Tools are normal Python functions. `TOOLS` maps name to function.
2. `DECLARATIONS` tells Gemini each tool's name, purpose and arguments. That is all the model sees.
3. `run_agent()` sends the question and the tool list to Gemini.
4. If Gemini asks for a tool call, `execute_tool()` runs the Python function and sends the JSON result back.
5. Gemini repeats steps 3-4 until it returns text with no tool call. That text is the final answer.
6. `MAX_STEPS = 6` stops the loop, so a confused model cannot run forever.

## Setup

Use Python 3.10 or newer.

```
python -m venv .venv
.venv\Scripts\activate        # Windows (PowerShell / cmd)
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your keys:

- `GOOGLE_API_KEY` from https://aistudio.google.com/apikey (free)
- `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` from your Alpaca paper account (free market data)

`.env` is git-ignored and must never be committed.

## Run

Plain Python loop (no framework):

```
python agent.py
python agent.py "Brief me on NVDA and MSFT"
```

Same agent with LangChain:

```
python agent_langchain.py
python agent_langchain.py "Brief me on NVDA and MSFT"
```

Example log:

```
[step 1] tool call: get_market_regime({})
[step 1] tool call: get_quote({"ticker": "NVDA"})
[step 1] tool result: {"regime": "caution", ...}
--- final answer (step 2) ---
...
```

## Safety

- All tools are read-only. The agent cannot place orders or edit files.
- Tickers are checked with a regex before any request.
- Tool errors are returned to the model as `{"error": ...}` instead of crashing.
- Busy or rate-limited model replies (HTTP 429/5xx) are retried up to 3 times.

## Plain Python vs LangChain

| Plain Python `agent.py` | LangChain `agent_langchain.py` |
|---|---|
| `TOOLS` dict + `DECLARATIONS` list | `@tool` functions; docstring = description |
| Hand-written `for` loop | `create_agent()` builds the loop |
| `execute_tool()` + `contents` list | `agent.invoke()` runs the loop |
| `call_model()` retry logic | `ModelRetryMiddleware` |
| `MAX_STEPS` check in the loop | `ModelCallLimitMiddleware` |

The tools and system prompt come from `agent.py`, so both versions do the same job.

## Project layout

```
agent.py            # tools, tool descriptions, agent loop, retry logic (plain Python)
agent_langchain.py  # same tools and agent with LangChain
market_regime.py    # SPY trend -> regime and buy limits
config.py           # loads API keys from .env
requirements.txt
.env.example
```
