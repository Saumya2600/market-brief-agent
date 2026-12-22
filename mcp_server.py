"""MCP server for the stock research agent.

MCP (Model Context Protocol) is a free, open protocol. It lets one program
offer tools to another program (an MCP client) in a standard way.

This file exposes the same 8 read-only tools from agent.py as MCP tools:

  get_market_regime, get_quote, get_news, get_top_movers,
  compare_tickers, get_fundamentals, get_technicals, rank_sector

It also exposes the research note system prompt as an MCP prompt:
research_prompt.

Every tool has a title and safety hints (annotations):
  readOnlyHint=True, destructiveHint=False, idempotentHint=True,
  openWorldHint=True. It only reads outside data and changes nothing.

Two transports:

  stdio (default) - the client starts this file as a subprocess and talks on
  stdin/stdout. No port, no server to host. Claude Desktop and the trading
  bot use this mode.

  Streamable HTTP - a public HTTPS server for remote MCP clients (Claude web,
  Grok, ChatGPT, Gemini). Run it with --http (or MCP_TRANSPORT=http) and set
  PORT if the host asks for one. The endpoint is /mcp and GET / is a health
  check.

An MCP client normally starts this file for you. To run it by hand:
    python mcp_server.py                 # stdio
    python mcp_server.py --http          # http://0.0.0.0:8000/mcp
    PORT=8765 python mcp_server.py --http

Check it:
    python check_mcp.py

Use it from the trading bot repo (stdio):
    .venv\\Scripts\\python.exe tools\\mcp_research.py list
    .venv\\Scripts\\python.exe tools\\mcp_research.py "Rank the top 3 defense stocks."

Safety: the same as agent.py. Every tool only reads data. There is no order
tool and no file write. The HTTP mode has no login, because the data is public
and read-only. Anyone with the URL can call the tools with the host's free API
quota.
"""

import os
import sys

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import JSONResponse

import agent as plain

WEBSITE = "https://github.com/Saumya2600/market-brief-agent"


def wants_http() -> bool:
    """True when the server must use Streamable HTTP instead of stdio."""
    if "--http" in sys.argv[1:]:
        return True
    return os.getenv("MCP_TRANSPORT", "").strip().lower() in ("http", "streamable-http")


HTTP_MODE = wants_http()

mcp = FastMCP(
    "market-brief-agent",
    instructions=(
        "Read-only stock research tools. Data comes from free Alpaca and Yahoo Finance. "
        "The score is a data score, not a prediction. Not financial advice."
    ),
    website_url=WEBSITE,
    log_level="WARNING",  # keep stderr quiet; stdout is the MCP channel
    # HTTP mode is public behind HTTPS (for example Render). The MCP SDK adds a
    # localhost-only Host check when host is 127.0.0.1, which would reject the
    # public domain with 421; host 0.0.0.0 turns that local check off.
    host=os.getenv("MCP_HOST", "0.0.0.0") if HTTP_MODE else "127.0.0.1",
    port=int(os.getenv("PORT", "8000")),
    stateless_http=HTTP_MODE,
    json_response=HTTP_MODE,
)


def _read_only(title: str) -> ToolAnnotations:
    """Safety hints for a read-only tool: no side effects, reads outside data."""
    return ToolAnnotations(
        title=title,
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    )


def _safe(func, *args):
    """Run one tool and always return a dict, so the client gets a clear result."""
    try:
        return func(*args)
    except Exception as exc:  # same as the plain agent: send the error, do not crash
        return {"error": f"{type(exc).__name__}: {exc}"}


@mcp.tool(title="Get Market Regime", annotations=_read_only("Get Market Regime"))
def get_market_regime() -> dict:
    """Get the US market regime (bull, caution, bear or unknown) from SPY, and the buy limits the trading bot uses."""
    return _safe(plain.get_market_regime)


@mcp.tool(title="Get Stock Quote", annotations=_read_only("Get Stock Quote"))
def get_quote(ticker: str) -> dict:
    """Get the latest price, previous close, change percent and day range for one stock ticker."""
    return _safe(plain.get_quote, ticker)


@mcp.tool(title="Get Stock News", annotations=_read_only("Get Stock News"))
def get_news(ticker: str, limit: int = 3) -> dict:
    """Get recent news headlines for one stock ticker. Limit is 1 to 5."""
    return _safe(plain.get_news, ticker, limit)


@mcp.tool(title="Get Top Movers", annotations=_read_only("Get Top Movers"))
def get_top_movers(limit: int = 5) -> dict:
    """Get the top gaining and losing US stocks today. Limit is 1 to 10."""
    return _safe(plain.get_top_movers, limit)


@mcp.tool(title="Compare Two Stocks", annotations=_read_only("Compare Two Stocks"))
def compare_tickers(ticker_a: str, ticker_b: str) -> dict:
    """Compare two stocks today: each price and change percent, and which one is up more."""
    return _safe(plain.compare_tickers, ticker_a, ticker_b)


@mcp.tool(title="Get Fundamentals", annotations=_read_only("Get Fundamentals"))
def get_fundamentals(ticker: str) -> dict:
    """Get company fundamentals for one stock from Yahoo Finance: sector, market cap, P/E, forward P/E, PEG, debt, margins, growth, analyst view."""
    return _safe(plain.get_fundamentals, ticker)


@mcp.tool(title="Get Technicals", annotations=_read_only("Get Technicals"))
def get_technicals(ticker: str) -> dict:
    """Get price trend facts for one stock from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend."""
    return _safe(plain.get_technicals, ticker)


@mcp.tool(title="Rank Sector", annotations=_read_only("Rank Sector"))
def rank_sector(sector: str, limit: int = 5) -> dict:
    """Rank stocks in one sector by a data score 0-100. Sectors: defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials. Limit is 1 to 8."""
    return _safe(plain.rank_sector, sector, limit)


@mcp.prompt()
def research_prompt() -> str:
    """System prompt for the stock research assistant. Use it with the research tools."""
    return plain.SYSTEM_PROMPT


@mcp.custom_route("/", methods=["GET"])
async def health(request):
    """Small health check for the host (Render) and for people who open the URL."""
    return JSONResponse({
        "name": "market-brief-agent",
        "status": "ok",
        "transport": "streamable-http",
        "mcp_endpoint": "/mcp",
        "read_only": True,
        "tools": len(plain.TOOLS),
    })


if __name__ == "__main__":
    if HTTP_MODE:
        # Remote mode: public HTTPS behind a host (for example Render).
        # Stateless JSON replies keep it simple and robust when a free host
        # restarts the process or a client reconnects.
        mcp.run(transport="streamable-http")
    else:
        mcp.run()  # stdio transport by default
