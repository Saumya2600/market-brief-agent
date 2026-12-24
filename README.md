# Sam's Market Research Agent

## Connect in 30 seconds

The MCP server is live, free, and needs no API key:

```
https://market-brief-agent.onrender.com/mcp
```

Open **https://market-brief-agent.onrender.com/** in a browser for a short landing page with the tool list, setup steps and demo video. JSON clients and monitors keep getting the health JSON from `GET /`.

The open source trading dashboard that uses these tools is at **https://sam-research-trading.vercel.app/** ([Stock-Trading-Bot](https://github.com/Saumya2600/Stock-Trading-Bot)).

1. Claude: Plugins → Add → Add custom connector. Paste the URL.
2. Grok: grok.com/connectors → New Connector → Custom. Paste the URL.
3. Gemini: Connected Apps → add the URL.

Ask one question:

> Get the market regime and a quote for AMD.

Example reply from the live server (2026-12-23 UTC):

```
get_market_regime()        -> regime: caution (SPY below its 200-day average)
                              SPY 728.62, 200-day 736.41, drawdown -6.48%
                              bot limits: max 3 positions, 2.5% risk, 1 new buy
get_quote(ticker="AMD")    -> price 478.87, previous close 504.91, change -5.16%
                              day range 463.01 to 478.90
```

The server runs on a free Render plan. An UptimeRobot monitor pings the health page every 5 minutes, so the service stays awake most of the time. After a Render restart or a long idle period, the first call can still take up to 50 seconds. Wait for the answer, then ask again.

It is read-only. There is no order tool. Not financial advice.

Also in the Official MCP Registry as `io.github.Saumya2600/market-brief-agent`, and listed on mcpservers.org.

[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/saumya2600/market-brief-agent)

## Proof that it works

Added in Claude on 2026-12-23. The first time Claude calls a tool, click **Always allow**.

**1. Custom connector is connected in Claude**

![Claude custom connector connected](docs/media/claude-connector.png)

**2. Claude calls the server tools and writes the answer**

Prompt: `Get the market regime and a quote for AMD.`

![Claude calls get_market_regime and get_quote](docs/media/claude-regime-and-quote.png)

Another Claude chat that calls `get_quote` for AMD:

![Claude quote answer for AMD](docs/media/claude-chat-quote-amd.png)

**3. `check_mcp.py` passes 17/17, and the live health page returns 11 tools**

![check_mcp.py 17/17 PASS and live health JSON](docs/media/checks-pass.png)

**4. Listed in the Official MCP Registry**

![Official MCP Registry entry](docs/media/mcp-registry.png)

## What this is

A small read-only AI agent in plain Python. You ask for a market brief or a stock research note (for example "Research AMD"). The agent decides which tools to call, runs them, reads the result, and writes a short answer.

No framework, no trading, no file changes. It only fetches data.

## What it does

Tools the agent can call:

| Tool | What it returns |
|---|---|
| `get_market_regime` | SPY trend as `bull`, `caution`, `bear` or `unknown`, plus buy limits |
| `get_quote` | Latest price, previous close, change percent, day range for one ticker |
| `get_news` | Recent news headlines for one ticker |
| `get_top_movers` | Top gaining and losing US stocks today |
| `compare_tickers` | Two tickers side by side: price, change percent, and which one is up more |
| `get_fundamentals` | Company facts from Yahoo Finance: sector, market cap, P/E, forward P/E, PEG, debt, margins, growth, analyst view |
| `get_technicals` | Price trend from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend |
| `rank_sector` | Rank stocks in one sector (defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials) by a data score 0-100 |
| `get_research_brief` | One stock in one call: market regime, price snapshot, fundamentals, technicals, recent news and a data score 0-100 |
| `get_watchlist_snapshot` | Several tickers in one call (up to 20): price, change percent and day range for each. Empty uses a default watchlist of 8 large US stocks |
| `check_risk` | Read-only risk view for 2 to 10 tickers: sector exposure, high and low price correlations, ATR volatility, distance from the 200-day average and the bot's regime limits. Optional weights set the share of each ticker |

Every tool reply has `as_of` (UTC time, or the exact trade or bar time when the data has one) and `source` (where the data came from). Errors use plain words, for example `not a valid ticker: 'XYZ!'` or `unknown sector: space. Pick one of: ...`. Limits are clamped to their allowed range, so `limit: 99` returns the maximum.

Data comes from the free Alpaca data API (IEX feed) and Yahoo Finance (`yfinance`, free, no key). The model is Google Gemini on the free tier. It tries these models in order and moves to the next one when a model is out of quota or fails: `gemini-helium` → `gemini-3.8-flash` → `gemini-3.5-flash-lite`.

## Research note

Ask `Research AMD`. The agent calls `get_quote`, `get_fundamentals`, `get_technicals`, `get_news` and `get_market_regime`, then writes a note with these parts. For a full brief in one step, call `get_research_brief(ticker)`: it returns the same facts and a data score in one reply.

1. Snapshot (price, change, sector, market cap)
2. Valuation (P/E, forward P/E, PEG, debt/equity, margin; cheap / fair / expensive)
3. Trend (price vs 20/50/200-day averages, RSI, 52-week range, volume)
4. Catalysts (recent headlines)
5. Bull case
6. Bear case
7. Risks and what to check next
8. Score 0-100 with one line of reasoning

Every answer ends with "Not financial advice."

## Sector ranking

Ask `Best defense stocks` or `Rank defense stocks`. The agent calls `rank_sector`, which checks every ticker in that sector and gives each one a score from 0 to 100:

- Trend (35): price vs 20/50/200-day averages, RSI
- Momentum (15): 20-day and 60-day change, volume trend
- Fundamentals (35): profit margin, revenue and earnings growth, debt, PEG / P/E
- Analyst view (15): analyst recommendation and target price upside

The answer shows the ranked table, the top pick, the weak points and what to check next. The score uses current data only. It does not predict future prices and it is not a buy signal.

Sectors: `defense`, `tech`, `semiconductors`, `banks`, `energy`, `healthcare`, `consumer`, `industrials`. Simple aliases work too: `defence`, `chips`, `oil`, `banks`, `health`, `retail`.

## Risk check

Ask `Is my watchlist too concentrated?` or `Check the risk of NVDA, AMD and XOM`. The agent calls `check_risk` and returns:

- Sector exposure in percent, and the top sector
- Pair correlations from the last 60 daily returns (highest 5 and lowest 3)
- ATR volatility as a percent of price, and distance from the 200-day average
- The current regime's buy limits, and plain notes (for example a sector over 40% of the list, or more names than the bot's limit)

You can give weights, for example `weights: [50, 30, 20]`. Empty weights use equal shares. Every row has `weight_pct`. The result is a read-only risk view from current data. It is not a prediction and not a buy signal.

## MCP server

`mcp_server.py` offers the same 11 tools as MCP tools, plus the research prompt as an MCP prompt (`research_prompt`). MCP (Model Context Protocol) is a free, open protocol. An MCP client starts `mcp_server.py` as a subprocess and calls the tools over stdin/stdout (stdio). No port and no hosting needed. The server is read-only, the same as the agent. Each tool has a title and safety hints: read-only, not destructive, idempotent, and open-world (it reads outside data).

It can also run as a remote server over Streamable HTTP. That is the transport remote clients (Claude web, Grok, ChatGPT, Gemini) use. The endpoint is `/mcp`. In a browser, `GET /` serves the landing page built into `web/`; `GET /health`, and `GET /` from a JSON client or monitor, return the health JSON. The page source is a small React 19 + Vite app in `site/`, built into `web/` (no CDN: fonts, scripts and styles come from the same host). Rebuild it with `cd site && npm install && npm run build`. It uses free UI pieces: affectUI (MIT), HorizonX Drops Elastic Mesh (MIT) and libraries.dev packages (MIT).

```
python mcp_server.py                 # serves stdio; an MCP client normally starts it for you
python mcp_server.py --http          # Streamable HTTP at http://127.0.0.1:8000/mcp
PORT=8765 python mcp_server.py --http
python check_mcp.py                  # starts the server, lists the tools, calls several tools
```

An MCP client config looks like this:

```json
{
  "mcpServers": {
    "market-brief-agent": {
      "command": "C:/myProj/market-brief-agent/.venv/Scripts/python.exe",
      "args": ["C:/myProj/market-brief-agent/mcp_server.py"]
    }
  }
}
```

Use it from the trading bot repo (`tools/mcp_research.py`):

```
cd C:\myProj\Stock-Trading-Bot\Stock-Trading-Bot
.venv\Scripts\python.exe tools\mcp_research.py list
.venv\Scripts\python.exe tools\mcp_research.py call get_quote ticker=AMD
.venv\Scripts\python.exe tools\mcp_research.py call rank_sector sector=defense limit=3
.venv\Scripts\python.exe tools\mcp_research.py model=gemini-3.5-flash-lite "Rank the top 3 defense stocks."
```

`mcp_research.py` finds the server with `RESEARCH_MCP_DIR` (default: the `market-brief-agent` folder next to the trading bot folder) and `RESEARCH_MCP_PYTHON` (default: `market-brief-agent/.venv`). It cannot trade and does not touch the bot data.

The bot explainer (`tools/bot_explainer.py`) also loads these tools over MCP. It keeps its own bot tools, and adds `get_quote`, `get_news`, `get_top_movers`, `compare_tickers`, `get_fundamentals`, `get_technicals` and `rank_sector`. If the server is not found, the log shows `[research MCP off]` and the bot tools still work.

### Remote MCP server (free hosting on Render)

`render.yaml` defines a free Render web service that runs `python mcp_server.py --http`.

1. Push this repo to GitHub.
2. In Render, choose **New → Blueprint**, connect this repo, and apply `render.yaml`.
3. Enter `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` in the Render settings. `GOOGLE_API_KEY` is not needed.
4. After deploy, open the service URL. `GET /` returns `status: ok`. The MCP URL is `https://market-brief-agent.onrender.com/mcp`.

Free Render services sleep when idle. An UptimeRobot monitor pings `GET /` every 5 minutes, so the service stays awake most of the time. A cold start can still happen after a Render restart or a longer idle period, and then the first call is slow. There is no login on the HTTP mode, because the tools are read-only and use public data. Anyone with the URL can call them with the host's free API quota, so the HTTP mode has two guards:

- **Short cache:** a result stays in memory for 30 seconds to 30 minutes, by tool (quote 30 s, sector rank 300 s, fundamentals 1800 s). Repeat calls return the same result and do not call the data APIs again. Errors are not cached.
- **Per-IP rate limit:** each IP can send 60 requests per 60 seconds. More requests get HTTP 429 with `{"error": "rate_limited", ...}` and a `Retry-After` header. `GET /` is never limited, so uptime monitors always work.

Both live in memory and reset when the process restarts. Set `MCP_RATE_LIMIT` and `MCP_RATE_WINDOW` to change the limit (`MCP_RATE_LIMIT=0` turns it off). The live service uses a free UptimeRobot monitor on `https://market-brief-agent.onrender.com/` every 5 minutes. To copy this setup, add a free uptime monitor on that URL every 5 to 10 minutes.

Add the URL as a custom connector in Claude (Plugins → Add → Add custom connector), Grok (`grok.com/connectors` → New Connector → Custom), or Gemini (Connected Apps).

### Official MCP Registry

`server.json` is the registry entry for the remote server. After you know the Render URL, set it in `server.json` under `remotes`, then publish:

```
mcp-publisher login github
mcp-publisher publish
```

Install `mcp-publisher` from https://modelcontextprotocol.io/registry/quickstart. The name `io.github.Saumya2600/market-brief-agent` is proven by your GitHub login. Check it with:

```
curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.Saumya2600/market-brief-agent"
```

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
python agent.py "Research AMD"
python agent.py "Brief me on NVDA and MSFT"
python agent.py model=gemini-3.5-flash-lite "Research AMD"   # pick the first model
python agent.py "Best defense stocks"                        # sector ranking
```

Same agent with LangChain:

```
python agent_langchain.py                              # chat mode; remembers earlier questions
python agent_langchain.py "Research AMD"                # one question, then stop
python agent_langchain.py "Brief me on NVDA and MSFT"   # one question, then stop
python agent_langchain.py model=gemini-3.5-flash-lite "Research AMD"   # pick the first model
```

With `model=<name>`, the chosen model is tried first. The other default models stay as fallback.

## Checks

Run the check list before you trust a new tool or prompt:

```
python check_agent.py model=gemini-3.5-flash-lite
```

It asks the plain agent 6 questions, checks each answer with a simple rule, and checks that no trading tool exists. See `CHECKLIST.md` for the full manual list.

Example log:

```
[step 1] tool call: get_market_regime({})
[step 1] tool call: get_quote({"ticker": "AMD"})
[step 1] tool call: get_fundamentals({"ticker": "AMD"})
[step 1] tool call: get_technicals({"ticker": "AMD"})
[step 1] tool call: get_news({"ticker": "AMD", "limit": 3})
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
mcp_server.py       # MCP server: the same 11 read-only tools and the prompt (stdio or HTTP)
check_mcp.py        # MCP check: starts the server, lists tools, calls several tools
web/                # built landing page served at GET / (JS, CSS, fonts, og.png)
site/               # landing page source (React 19 + Vite; npm run build writes to web/)
docs/media/         # proof screenshots and the 47-second demo video (with voice)
render.yaml         # free Render web service for the Streamable HTTP MCP server
server.json         # Official MCP Registry entry for the remote server
Dockerfile          # container for Glama's automated checks (runs the stdio server)
.dockerignore
market_regime.py    # SPY trend -> regime and buy limits
config.py           # loads API keys from .env
requirements.txt
.env.example
```
