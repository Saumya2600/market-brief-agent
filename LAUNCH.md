# Launch pack

Ready-to-post text and the directory steps for the market-brief-agent MCP server.

- MCP URL: `https://market-brief-agent.onrender.com/mcp`
- Registry name: `io.github.Saumya2600/market-brief-agent`
- Repo: `https://github.com/Saumya2600/market-brief-agent`

## Short description (use in every directory)

Name: Market Brief Agent

Description: Read-only stock research MCP server. One-call research brief, watchlist snapshot, quotes, news, fundamentals, technicals, sector ranks and a market regime from SPY. No API key, no signup, no order tool.

Tags: stocks, finance, market-data, research, read-only

## Directory status

| Directory | Submit at | Status |
|---|---|---|
| Official MCP Registry | `mcp-publisher publish` | Done. Status `active`, version 1.0.0 |
| Glama | https://glama.ai/mcp/servers → Add MCP Server | First submission rejected: no LICENSE file. Added MIT `LICENSE` and resubmitted on 2026-12-23 (tab "Runs from source", repo URL). Waiting for review. Glama emails a Dockerfile request for its safety and quality checks; only servers that pass are indexed for search |
| mcpservers.org | https://mcpservers.org/submit | Submitted on 2026-12-23 (Finance, free plan, no authentication). Review within 2 weeks; email notification on approval |
| mcp.so | https://mcp.so/submit?type=server | Not submitted. The form offers paid packages only: Standard $69 or Launch Boost $99. No free route. Skip it to stay at zero spend |
| PulseMCP | https://pulsemcp.com/submit | Submissions are paused. It imports from the Official MCP Registry, so the entry should appear when it reopens |
| Smithery | https://smithery.ai/new | Enter the public HTTPS URL, then finish the checklist. Needs login |
| awesome-mcp-servers | https://github.com/punkpeye/awesome-mcp-servers/blob/main/CONTRIBUTING.md | Pull request with one line. Needs a Glama listing and badge first |

Note: wong2/awesome-mcp-servers does not take pull requests. punkpeye/awesome-mcp-servers does. Remote-only servers go to `punkpeye/awesome-remote-mcp-servers`.

After Glama lists the server, add the Glama badge to the README, then open the pull request. The line goes in the finance section, in alphabetical order:

```
- [Saumya2600/market-brief-agent](https://github.com/Saumya2600/market-brief-agent) [![Glama](https://glama.ai/mcp/servers/Saumya2600/market-brief-agent/badge)](https://glama.ai/mcp/servers/Saumya2600/market-brief-agent) 🐍 ☁️ 🍎 🪟 🐧 - Read-only stock research: quotes, news, fundamentals, technicals, sector ranks and market regime.
```

Check the exact badge URL and the permitted emoji list in the contributing guide before you submit.

## 20 to 30 second demo recording

Before you record: open the server once (`curl https://market-brief-agent.onrender.com/`). This wakes it, so the first call in the video is fast.

1. Open Claude, Grok or Gemini on the connectors page.
2. Add a custom connector and paste `https://market-brief-agent.onrender.com/mcp`. Save.
3. Open a new chat and type: `Get the market regime and a quote for AMD.`
4. Show the tool call and the reply. Point at `caution` and the AMD price.
5. End on the README or a title card: "Read-only stock research MCP. No API key. No order tool."

Record with Xbox Game Bar (Win + G) or the Snipping Tool (Win + Shift + R). Cut pauses. Keep one real answer in the frame.

## Posts

### LinkedIn

Most stock MCP servers wrap one price API. Mine is the research brain of a real trading bot, now public and free.

10 read-only tools: research brief in one call, watchlist snapshot, quotes, news, fundamentals, technicals, sector ranks, market regime.
No API key. No signup. No order tool. It cannot trade.

Add this URL as a connector in Claude, Grok or Gemini:
https://market-brief-agent.onrender.com/mcp

Listed in the Official MCP Registry as io.github.Saumya2600/market-brief-agent.
Try it and tell me which tool you want next. Not financial advice.

### X

I made my trading bot's research brain public as an MCP server.

10 read-only tools. One-call research brief, watchlist snapshot, market regime + sector ranks. No API key. No signup. No order tool.

Add it in Claude, Grok or Gemini:
https://market-brief-agent.onrender.com/mcp

In the Official MCP Registry. Not financial advice.

### r/mcp

Title: I published a free read-only stock research MCP server (no API key, no signup)

Body:
I built a stock research agent for my own trading bot. I turned its tools into a remote MCP server and published it in the Official MCP Registry. It is free and has no auth.

- Streamable HTTP at https://market-brief-agent.onrender.com/mcp
- 10 read-only tools: research brief in one call, watchlist snapshot, market regime from SPY, quote, news, top movers, compare, fundamentals, technicals, sector rank
- Safety hints on every tool (readOnlyHint, destructiveHint false, idempotentHint, openWorldHint)
- No order tool. It cannot trade.
- Source: https://github.com/Saumya2600/market-brief-agent

It runs on a free Render plan, so the first call after idle can take up to 50 seconds. Data comes from free Alpaca and Yahoo Finance. The sector score is a data score, not a prediction. Not financial advice.

Try it and reply with the tool you want next.

### r/ClaudeAI

Title: Free read-only stock research connector for Claude (custom connector URL, no signup)

Body:
I made a small MCP server from my stock research agent. To use it: Settings → Connectors → Add → Add custom connector, then paste:

https://market-brief-agent.onrender.com/mcp

Try: "Get the market regime and a quote for AMD."

What it does: market regime (bull / caution / bear from SPY), stock quote, news, top movers, compare two tickers, fundamentals, technicals, sector rank, a one-call research brief, and a watchlist snapshot. All read-only. There is no order tool and no login.

The free host sleeps when idle, so the first call can take up to 50 seconds. Source and details: https://github.com/Saumya2600/market-brief-agent. Not financial advice.

Try it and tell me which tool you want next.

### Show HN

Title: Show HN: Read-only stock research MCP server, free and no API key

Body:
I built a stock research agent for a trading bot side project. I exposed its tools over MCP as a remote Streamable HTTP server and listed it in the Official MCP Registry.

It has 10 read-only tools: research brief in one call, watchlist snapshot, market regime from SPY, quote, news, top movers, compare two tickers, fundamentals, technicals, and sector rank. Every tool carries read-only annotations. There is no order tool. The host is a free Render service, so the first request after idle can take up to 50 seconds. Data comes from the free Alpaca and Yahoo Finance APIs.

Code: https://github.com/Saumya2600/market-brief-agent
Endpoint: https://market-brief-agent.onrender.com/mcp

I would like feedback on the tool design and the safety hints. Not financial advice.

### Dev.to article

Title: I made my trading bot's research brain a public MCP server

Opening:
My trading bot has a research agent that checks the market regime, quotes, fundamentals and technicals before it trades. I did not want to give anyone my trading bot. I did want to share the research part. So I added a Streamable HTTP mode to the MCP server, hosted it free on Render, and published it in the Official MCP Registry with `mcp-publisher`.

Then cover, in short sections:
1. Why read-only: no order tool, safety hints on each tool, public data only.
2. The 10 tools and what each returns.
3. How the server works: stdio by default, `--http` for Streamable HTTP, stateless JSON, one health route.
4. The two problems I hit: a 421 Invalid Host header on Render, and a free host that sleeps.
5. How to connect it: the URL and one example prompt.
6. What I want to build next.

End with: Try it and reply with the tool you want next. Not financial advice.

### MCP Discord (one short message)

I published a free read-only stock research MCP server: one-call research brief, watchlist snapshot, market regime, quotes, fundamentals, technicals, sector ranks. Streamable HTTP, no auth, no order tool. Endpoint: https://market-brief-agent.onrender.com/mcp — source: https://github.com/Saumya2600/market-brief-agent. First call after idle can take up to 50s (free host). Feedback welcome.
