"""MCP server for the stock research agent.

MCP (Model Context Protocol) is a free, open protocol. It lets one program
offer tools to another program (an MCP client) in a standard way.

This file exposes the same 11 read-only tools from agent.py as MCP tools:

  get_market_regime, get_quote, get_news, get_top_movers,
  compare_tickers, get_fundamentals, get_technicals, rank_sector,
  get_research_brief, get_watchlist_snapshot, check_risk

Every tool reply has "as_of" (UTC time) and "source" (where the data came from).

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
  PORT if the host asks for one. The endpoint is /mcp. Browsers get a small
  landing page at GET /; monitors, API clients and /health get JSON.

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

Two guards keep that free quota safe in HTTP mode:

  Short cache - a tool result is kept in memory for a short time (30 seconds
to 30 minutes, by tool). Repeat calls return the same result and do not call
Alpaca or Yahoo Finance again.

  Per-IP rate limit - each IP can send MCP_RATE_LIMIT requests per
MCP_RATE_WINDOW seconds (default 60 per 60). More requests get HTTP 429 with
a JSON message and a Retry-After header. GET / (the health check) is never
limited. The counters and the cache live in memory, so they reset when the
process restarts.
"""

import os
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from starlette.responses import FileResponse, JSONResponse, Response

import agent as plain

WEBSITE = "https://github.com/Saumya2600/market-brief-agent"
BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
MEDIA_DIR = BASE_DIR / "docs" / "media"
LANDING_MEDIA = {
    "demo.mp4",
    "claude-regime-and-quote.png",
    "claude-connector.png",
    "claude-chat-quote-amd.png",
    "checks-pass.png",
    "mcp-registry.png",
}


def _health_payload():
    return {
        "name": "Sam's Market Research Agent",
        "status": "ok",
        "transport": "streamable-http",
        "mcp_endpoint": "/mcp",
        "read_only": True,
        "tools": len(plain.TOOLS),
        "rate_limit": f"{RATE_LIMIT} requests per {RATE_WINDOW_SECONDS}s per IP",
        "cache_seconds": CACHE_TTL_SECONDS,
    }


def wants_http() -> bool:
    """True when the server must use Streamable HTTP instead of stdio."""
    if "--http" in sys.argv[1:]:
        return True
    return os.getenv("MCP_TRANSPORT", "").strip().lower() in ("http", "streamable-http")


HTTP_MODE = wants_http()

mcp = FastMCP(
    "Sam's Market Research Agent",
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
        return {"error": plain._error_text(exc)}


# How long one tool result stays in memory, in seconds.
CACHE_TTL_SECONDS = 60
CACHE_TTL_BY_TOOL = {
    "get_quote": 30,
    "compare_tickers": 30,
    "get_top_movers": 60,
    "get_news": 180,
    "get_market_regime": 300,
    "get_technicals": 300,
    "rank_sector": 300,
    "get_fundamentals": 1800,
    "get_research_brief": 60,
    "get_watchlist_snapshot": 30,
    "check_risk": 120,
}
CACHE_MAX_ITEMS = 1000


def _env_int(name: str, default: int, low: int = 0) -> int:
    """Read a whole number from the environment; fall back to the default."""
    try:
        return max(low, int(os.getenv(name, str(default))))
    except ValueError:
        return default


# Per-IP limit for the public HTTP mode.
RATE_LIMIT = _env_int("MCP_RATE_LIMIT", 60, 0)  # requests per IP per window; 0 turns it off
RATE_WINDOW_SECONDS = _env_int("MCP_RATE_WINDOW", 60, 1)

_cache = {}
_cache_lock = threading.Lock()


def _cache_key(value):
    """Make a cache key part hashable, so a list of tickers can be a key."""
    if isinstance(value, (list, tuple)):
        return tuple(_cache_key(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((str(k), _cache_key(v)) for k, v in value.items()))
    return value


def _cached(func, *args) -> dict:
    """Return a recent result for the same tool and arguments, or run the tool.

    Errors are not cached, so a failed upstream call is retried on the next call.
    """
    ttl = CACHE_TTL_BY_TOOL.get(func.__name__, CACHE_TTL_SECONDS)
    key = (func.__name__, tuple(_cache_key(arg) for arg in args))
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return dict(hit[1])
    result = _safe(func, *args)
    if isinstance(result, dict) and "error" not in result:
        with _cache_lock:
            if len(_cache) >= CACHE_MAX_ITEMS:
                for old in [k for k, (t, _) in _cache.items() if now - t >= CACHE_TTL_SECONDS]:
                    _cache.pop(old, None)
                if len(_cache) >= CACHE_MAX_ITEMS:
                    _cache.clear()
            _cache[key] = (now, dict(result))
    return result


def _client_ip(scope) -> str:
    """Client IP for the rate limit. On Render the last X-Forwarded-For value
    is added by the proxy, so a caller cannot fake it."""
    for name, value in scope.get("headers", []):
        if name.lower() == b"x-forwarded-for":
            parts = [p.strip() for p in value.decode("latin-1").split(",") if p.strip()]
            if parts:
                return parts[-1]
    client = scope.get("client")
    return client[0] if client else "unknown"


class RateLimitMiddleware:
    """Small per-IP request limit for the public endpoint.

    A fixed window per IP. GET / (health check) is never limited, so uptime
    monitors and health checks always get a reply.
    """

    def __init__(self, app):
        self.app = app
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    async def __call__(self, scope, receive, send):
        if (
            scope.get("type") != "http"
            or scope.get("path", "/") == "/"
            or RATE_LIMIT == 0
        ):
            await self.app(scope, receive, send)
            return

        ip = _client_ip(scope)
        now = time.monotonic()
        with self._lock:
            hits = self._hits[ip]
            while hits and now - hits[0] >= RATE_WINDOW_SECONDS:
                hits.popleft()
            allowed = len(hits) < RATE_LIMIT
            if allowed:
                hits.append(now)
            else:
                retry = max(1, int(RATE_WINDOW_SECONDS - (now - hits[0])) + 1)
            if len(self._hits) > 5000:
                for key in [k for k, q in self._hits.items() if not q]:
                    self._hits.pop(key, None)

        if allowed:
            await self.app(scope, receive, send)
            return

        reply = JSONResponse(
            {
                "error": "rate_limited",
                "message": (
                    f"Too many requests. Limit is {RATE_LIMIT} requests per "
                    f"{RATE_WINDOW_SECONDS} seconds per IP. Try again in {retry} seconds."
                ),
                "retry_after": retry,
            },
            status_code=429,
            headers={"Retry-After": str(retry)},
        )
        await reply(scope, receive, send)


def run_http():
    """Serve Streamable HTTP at /mcp, with the rate limit middleware."""
    import uvicorn

    app = mcp.streamable_http_app()
    app.add_middleware(RateLimitMiddleware)
    uvicorn.run(app, host=mcp.settings.host, port=mcp.settings.port, log_level="warning")


@mcp.tool(title="Get Market Regime", annotations=_read_only("Get Market Regime"))
def get_market_regime() -> dict:
    """Get the US market regime (bull, caution, bear or unknown) from SPY, and the buy limits the trading bot uses."""
    return _cached(plain.get_market_regime)


@mcp.tool(title="Get Stock Quote", annotations=_read_only("Get Stock Quote"))
def get_quote(ticker: str) -> dict:
    """Get the latest price, previous close, change percent and day range for one stock ticker."""
    return _cached(plain.get_quote, ticker)


@mcp.tool(title="Get Stock News", annotations=_read_only("Get Stock News"))
def get_news(ticker: str, limit: int = 3) -> dict:
    """Get recent news headlines for one stock ticker. Limit is 1 to 5."""
    return _cached(plain.get_news, ticker, limit)


@mcp.tool(title="Get Top Movers", annotations=_read_only("Get Top Movers"))
def get_top_movers(limit: int = 5) -> dict:
    """Get the top gaining and losing US stocks today. Limit is 1 to 10."""
    return _cached(plain.get_top_movers, limit)


@mcp.tool(title="Compare Two Stocks", annotations=_read_only("Compare Two Stocks"))
def compare_tickers(ticker_a: str, ticker_b: str) -> dict:
    """Compare two stocks today: each price and change percent, and which one is up more."""
    return _cached(plain.compare_tickers, ticker_a, ticker_b)


@mcp.tool(title="Get Fundamentals", annotations=_read_only("Get Fundamentals"))
def get_fundamentals(ticker: str) -> dict:
    """Get company fundamentals for one stock from Yahoo Finance: sector, market cap, P/E, forward P/E, PEG, debt, margins, growth, analyst view."""
    return _cached(plain.get_fundamentals, ticker)


@mcp.tool(title="Get Technicals", annotations=_read_only("Get Technicals"))
def get_technicals(ticker: str) -> dict:
    """Get price trend facts for one stock from daily bars: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend."""
    return _cached(plain.get_technicals, ticker)


@mcp.tool(title="Rank Sector", annotations=_read_only("Rank Sector"))
def rank_sector(sector: str, limit: int = 5) -> dict:
    """Rank stocks in one sector by a data score 0-100. Sectors: defense, tech, semiconductors, banks, energy, healthcare, consumer, industrials. Limit is 1 to 8."""
    return _cached(plain.rank_sector, sector, limit)


@mcp.tool(title="Get Research Brief", annotations=_read_only("Get Research Brief"))
def get_research_brief(ticker: str) -> dict:
    """Get a full research brief for one stock in one call: market regime, price snapshot, fundamentals, technicals, recent news and a data score 0-100. The score is not a prediction or a buy signal."""
    return _cached(plain.get_research_brief, ticker)


@mcp.tool(title="Get Watchlist Snapshot", annotations=_read_only("Get Watchlist Snapshot"))
def get_watchlist_snapshot(tickers: list[str] | str | None = None) -> dict:
    """Get a price snapshot for several stocks in one call: price, change percent and day range for each. Up to 20 tickers. Leave empty for a default watchlist of 8 large US stocks."""
    return _cached(plain.get_watchlist_snapshot, tickers)


@mcp.tool(title="Check Risk", annotations=_read_only("Check Risk"))
def check_risk(tickers: list[str] | str | None = None, weights: list[float] | str | None = None) -> dict:
    """Get a read-only risk view for 2 to 10 stocks in one call: sector exposure, high and low price correlations, ATR volatility, distance from the 200-day average and the current regime limits. Optional weights set the share of each ticker. Empty tickers uses a default watchlist of 8 large US stocks. Not a prediction or a buy signal."""
    return _cached(plain.check_risk, tickers, weights)


@mcp.prompt()
def research_prompt() -> str:
    """System prompt for the stock research assistant. Use it with the research tools."""
    return plain.SYSTEM_PROMPT


@mcp.custom_route("/", methods=["GET", "HEAD"])
async def health(request):
    """Health check for the host, landing page for browsers, JSON for clients."""
    accept = request.headers.get("accept", "").lower()
    wants_html = request.method == "GET" and "text/html" in accept
    html_file = WEB_DIR / "index.html"
    if wants_html and html_file.is_file():
        return FileResponse(
            html_file,
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache", "Vary": "Accept"},
        )
    return JSONResponse(_health_payload(), headers={"Vary": "Accept"})


@mcp.custom_route("/health", methods=["GET", "HEAD"])
async def health_json(request):
    """Always JSON, for uptime monitors and scripts."""
    return JSONResponse(_health_payload())


@mcp.custom_route("/static/{path:path}", methods=["GET"])
async def static_file(request):
    """Built landing page assets (JS, CSS and font files from the site folder)."""
    rel = str(request.path_params.get("path", "")).replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return Response("not found", status_code=404)
    target = (WEB_DIR / rel).resolve()
    try:
        target.relative_to(WEB_DIR)
    except ValueError:
        return Response("not found", status_code=404)
    if not target.is_file():
        return Response("not found", status_code=404)
    cache = "public, max-age=31536000, immutable" if rel.startswith("assets/") else "public, max-age=300"
    return FileResponse(target, headers={"Cache-Control": cache})


@mcp.custom_route("/media/{name}", methods=["GET"])
async def media_file(request):
    """Only the proof images and demo video used by the landing page."""
    name = str(request.path_params.get("name", ""))
    target = MEDIA_DIR / name
    if name not in LANDING_MEDIA or not target.is_file():
        return Response("not found", status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


if __name__ == "__main__":
    if HTTP_MODE:
        # Remote mode: public HTTPS behind a host (for example Render).
        # Stateless JSON replies keep it simple and robust when a free host
        # restarts the process or a client reconnects. run_http adds the
        # per-IP rate limit around the MCP app.
        run_http()
    else:
        mcp.run()  # stdio transport by default
