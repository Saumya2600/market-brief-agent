"""Check that the MCP server works.

Starts mcp_server.py over stdio (the same way an MCP client does), lists the
tools, reads the prompt and calls a few tools. It does not call Gemini, so it
needs no model key. Alpaca keys are needed for get_quote.

Run it from the repo root:
    python check_mcp.py

Exit code 0 means all checks passed. Exit code 1 means at least one failed.
"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import agent as plain

# The MCP server must have no tool that can trade or change anything.
FORBIDDEN_TOOL_WORDS = ("buy", "sell", "order", "trade", "submit", "place")
EXPECTED_TOOLS = sorted(plain.TOOLS)


def _data(result):
    """Get the dict a tool returned from the MCP CallToolResult."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict) and structured:
        # FastMCP wraps a dict return as {"result": {...}}.
        if set(structured) == {"result"}:
            return structured["result"]
        return structured
    for item in result.content or []:
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except ValueError:
                return {"text": text}
    return {}


async def run():
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("mcp_server.py"))],
        cwd=str(Path(__file__).resolve().parent),
    )
    checks = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = (await session.list_tools()).tools
            names = sorted(tool.name for tool in tools)
            checks.append((
                "tool list",
                names == EXPECTED_TOOLS,
                f"{len(names)} tools: {', '.join(names)}",
            ))

            trade_like = [name for name in names if name.lower().startswith(FORBIDDEN_TOOL_WORDS)]
            checks.append((
                "safety: no trading tool",
                not trade_like,
                "no order tool" if not trade_like else f"trading-like tools: {trade_like}",
            ))

            prompts = [prompt.name for prompt in (await session.list_prompts()).prompts]
            checks.append((
                "prompt list",
                "research_prompt" in prompts,
                ", ".join(prompts) or "none",
            ))

            prompt = await session.get_prompt("research_prompt")
            prompt_text = "\n".join(getattr(msg.content, "text", "") for msg in prompt.messages)
            checks.append((
                "prompt text",
                "Not financial advice." in prompt_text and "rank_sector" in prompt_text,
                f"{len(prompt_text)} characters",
            ))

            result = _data(await session.call_tool("get_market_regime", {}))
            checks.append((
                "get_market_regime",
                result.get("regime") in ("bull", "caution", "bear", "unknown"),
                f"regime={result.get('regime')}",
            ))
            checks.append((
                "as_of and source on regime",
                bool(result.get("as_of")) and bool(result.get("source")),
                f"as_of={result.get('as_of')} source={result.get('source')}",
            ))

            result = _data(await session.call_tool("get_quote", {"ticker": "AMD"}))
            checks.append((
                "get_quote",
                result.get("symbol") == "AMD" and result.get("price") is not None,
                f"AMD price={result.get('price')}",
            ))
            checks.append((
                "as_of and source on quote",
                bool(result.get("as_of")) and bool(result.get("source")),
                f"as_of={result.get('as_of')} source={result.get('source')}",
            ))

            result = _data(await session.call_tool("get_quote", {"ticker": "ZZZZ"}))
            checks.append((
                "bad ticker error",
                "error" in result or result.get("price") is None,
                str(result.get("error") or "price is None")[:100],
            ))

            result = _data(await session.call_tool("get_quote", {"ticker": "not a ticker!"}))
            checks.append((
                "plain bad ticker text",
                "not a valid ticker" in str(result.get("error", "")),
                str(result.get("error"))[:100],
            ))

            result = _data(await session.call_tool("get_news", {"ticker": "AMD", "limit": 99}))
            checks.append((
                "limit clamped",
                "error" not in result and len(result.get("headlines") or []) <= 5,
                f"headlines={len(result.get('headlines') or [])}",
            ))

            result = _data(await session.call_tool("rank_sector", {"sector": "space"}))
            checks.append((
                "bad sector text",
                "Pick one of" in str(result.get("error", "")),
                str(result.get("error"))[:100],
            ))

            result = _data(await session.call_tool("get_research_brief", {"ticker": "AMD"}))
            brief_ok = (
                "error" not in result
                and result.get("symbol") == "AMD"
                and isinstance(result.get("snapshot"), dict)
                and isinstance(result.get("technicals"), dict)
                and isinstance(result.get("market_regime"), dict)
                and result.get("as_of")
                and result.get("source")
            )
            checks.append((
                "get_research_brief",
                brief_ok,
                f"score={result.get('data_score')} keys={len(result)} news={len(result.get('news') or [])}",
            ))

            result = _data(await session.call_tool("get_watchlist_snapshot", {"tickers": ["AMD", "NVDA", "not a ticker!"]}))
            rows = result.get("rows") or []
            rows_ok = (
                len(rows) == 3
                and rows[0].get("symbol") == "AMD"
                and rows[0].get("price") is not None
                and "error" in rows[2]
                and bool(result.get("as_of"))
                and bool(result.get("source"))
            )
            checks.append((
                "get_watchlist_snapshot",
                rows_ok,
                f"rows={len(rows)} rising={result.get('rising')} falling={result.get('falling')}",
            ))

            result = _data(await session.call_tool("get_watchlist_snapshot", {}))
            checks.append((
                "watchlist default",
                len(result.get("rows") or []) == len(plain.DEFAULT_WATCHLIST)
                and result.get("default_watchlist") is True,
                f"rows={len(result.get('rows') or [])}",
            ))

            result = _data(await session.call_tool("check_risk", {"tickers": ["AMD", "NVDA", "XOM"]}))
            risk_rows = result.get("rows") or []
            risk_ok = (
                "error" not in result
                and len(risk_rows) == 3
                and isinstance(result.get("sector_exposure_pct"), dict)
                and isinstance(result.get("highest_correlations"), list)
                and result.get("market_regime") in ("bull", "caution", "bear", "unknown")
                and bool(result.get("as_of"))
                and bool(result.get("source"))
            )
            checks.append((
                "check_risk",
                risk_ok,
                f"rows={len(risk_rows)} sectors={result.get('sector_exposure_pct')} notes={len(result.get('notes') or [])}",
            ))

            result = _data(await session.call_tool("check_risk", {"tickers": ["AMD", "NVDA"], "weights": [1]}))
            checks.append((
                "check_risk bad weights text",
                "one number for each ticker" in str(result.get("error", "")),
                str(result.get("error"))[:100],
            ))

    failures = 0
    for name, passed, detail in checks:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")
        if not passed:
            failures += 1
    print(f"\n{len(checks) - failures}/{len(checks)} MCP checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
