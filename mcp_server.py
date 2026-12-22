"""MCP server for the stock research agent.

MCP (Model Context Protocol) is a free, open protocol. It lets one program
offer tools to another program (an MCP client) in a standard way.

This file exposes the same 8 read-only tools from agent.py as MCP tools:

  get_market_regime, get_quote, get_news, get_top_movers,
  compare_tickers, get_fundamentals, get_technicals, rank_sector

It also exposes the research note system prompt as an MCP prompt:
research_prompt.

Transport: stdio. The client starts this file as a subprocess and talks to it
on stdin/stdout. No port, no server to host, no key for MCP.

An MCP client normally starts this file for you. To run it by hand:
    python mcp_server.py

Check it:
    python check_mcp.py

Use it from the trading bot repo:
    .venv\\Scripts\\python.exe tools\\mcp_research.py list
    .venv\\Scripts\\python.exe tools\\mcp_research.py "Rank the top 3 defense stocks."

Safety: the same as agent.py. Every tool only reads data. There is no order
tool and no file write.
"""

import agent as plain
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "market-brief-agent",
    instructions=(
        "Read-only stock research tools. Data comes from free Alpaca and Yahoo Finance. "
        "The score is a data score, not a prediction. Not financial advice."
    ),
    log_level="WARNING",  # keep stderr quiet; stdout is the MCP channel
)


def _safe(func, *args):
    """Run one tool and always return a dict, so the client gets a clear result."""
    try:
        return func(*args)
    except Exception as exc:  # same as the plain agent: send the error, do not crash
        return {"error": f"{type(exc).__name__}: {exc}"}


@mcp.tool()
def get_market_regime() -> dict:
    """Get the US market regime (bull, caution, bear or unknown) from SPY, and the buy limits the trading bot uses."""
    return _safe(plain.get_market_regime)


@mcp.tool()
def get_quote(ticker: str) -> dict:
    """Get the latest price, previous close, change percent and day range for one stock ticker."""
    return _safe(plain.get_quote, ticker)


@mcp.tool()
def get_news(ticker: str, limit: int = 3) -> dict:
    """Get recent news headlines for one stock ticker. Limit is 1 to 5."""
    return _safe(plain.get_news, ticker, limit)


@mcp.tool()
def get_top_movers(limit: int = 5) -> dict:
    """Get the top gaining and losing US stocks today. Limit is 1 to 10."""
    return _safe(plain.get_top_movers, limit)


@mcp.tool()
def compare_tickers(ticker_a: str, ticker_b: str) -> dict:
    """Compare two stocks today: each price and change percent, and which one is up more."""
    return _safe(plain.compare_tickers, ticker_a, ticker_b)


@mcp.tool()
def get_fundamentals(ticker: str) -> dict:
    """Get company fundamentals for one stock from Yahoo Finance: sector, market cap, P/E, forward P/E, PEG, debt, margins, growth, analyst view."""
    return _safe(plain.get_fundamentals, ticker)


@mcp.tool()
def get_technicals(ticker: str) -> dict:
    """Get price trend facts for one stock from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend."""
    return _safe(plain.get_technicals, ticker)


@mcp.tool()
def rank_sector(sector: str, limit: int = 5) -> dict:
    """Rank stocks in one sector by a data score 0-100. Sectors: defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials. Limit is 1 to 8."""
    return _safe(plain.rank_sector, sector, limit)


@mcp.prompt()
def research_prompt() -> str:
    """System prompt for the stock research assistant. Use it with the research tools."""
    return plain.SYSTEM_PROMPT


if __name__ == "__main__":
    mcp.run()  # stdio transport by default
