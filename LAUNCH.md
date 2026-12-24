# Launch pack

Ready-to-post text and the directory steps for the market-brief-agent MCP server.

- MCP URL: `https://market-brief-agent.onrender.com/mcp`
- Registry name: `io.github.Saumya2600/market-brief-agent`
- Repo: `https://github.com/Saumya2600/market-brief-agent`

## Posted (2026-12-23)

| Site | Status |
|---|---|
| dev.to | Published: https://dev.to/saumya2600/sams-market-research-agent-a-free-read-only-stock-research-mcp-server-3b95 (tags: mcp, ai, python, opensource; marked AI-assisted; 30 s demo video embedded from the X post). Old post deleted on 2026-12-23 |
| Demo video | `docs/media/demo.mp4` was replaced on 2026-12-24: a 47-second 1080p30 demo with voice (edge-tts `en-US-AndrewNeural`). It shows the new landing page, the tools, the risk check, and a real Claude reply. The X post and the dev.to embed above still show the older 30 s silent slideshow |
| X | Published 2026-12-23: https://x.com/SammyPro26/status/2135814954758320487 (30 s demo video, name Sam's Market Research Agent) |
| Reddit r/mcp | Posted with `showcase` flair: https://www.reddit.com/r/mcp/comments/1yrwo4m/i_published_a_free_readonly_stock_research_mcp/ - Reddit removed the post with its filters and then locked the account. Appeal at https://www.reddit.com/appeals. Do not make a new account or use a VPN to get around it. Do not post the r/ClaudeAI text until the appeal is resolved |
| Hacker News | Blocked: Show HN is restricted for new accounts right now (news.ycombinator.com/showlim). Build some history on the site first, then try again |

## Short description (use in every directory)

Name: Sam's Market Research Agent

Description: Read-only stock research MCP server. One-call research brief, watchlist snapshot, quotes, news, fundamentals, technicals, sector ranks and a market regime from SPY. No API key, no signup, no order tool.

Tags: stocks, finance, market-data, research, read-only

## Directory status

| Directory | Submit at | Status |
|---|---|---|
| Official MCP Registry | `mcp-publisher publish` | Done. Status `active`, version 1.1.0, title "Sam's Market Research Agent" |
| Glama | https://glama.ai/mcp/servers → Add MCP Server | First submission rejected: no LICENSE file. Added MIT `LICENSE` and resubmitted on 2026-12-23 (tab "Runs from source", repo URL). Waiting for review. Glama emails a Dockerfile request for its safety and quality checks; only servers that pass are indexed for search |
| mcpservers.org | https://mcpservers.org/submit | Approved. Live at https://mcpservers.org/servers/saumya2600/market-brief-agent (listed as "Market Brief Agent", the old name). Badge added to README |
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

### X (posted 2026-12-23 with the 30 s demo video)

https://x.com/SammyPro26/status/2135814954758320487

Sam's Market Research Agent is a free, read-only MCP server.

Research brief, watchlist snapshot, market regime, quotes, news, fundamentals, technicals, sector ranks.
No API key. No signup. No order tool.

Claude, Grok or Gemini:
https://market-brief-agent.onrender.com/mcp

Not financial advice.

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

Title: Sam's Market Research Agent: a free, read-only stock research MCP server

Tags: mcp, ai, python, opensource

Body (paste as markdown):

```markdown
My trading bot has a research agent. Before it trades, the agent checks the market regime, quotes, fundamentals and technicals. I did not want to give anyone my trading bot. I did want to share the research part.

So I added a Streamable HTTP mode to its MCP server, hosted it free on Render, and published it in the Official MCP Registry as **Sam's Market Research Agent**.

Try it now. Add this URL as a custom connector in Claude, Grok or Gemini:

https://market-brief-agent.onrender.com/mcp

30 second demo:

{% embed https://x.com/SammyPro26/status/2135814954758320487 %}

## 1. Why read-only

The server has no order tool. It cannot trade. It only reads public market data and returns text.

Every tool has safety hints: readOnlyHint, destructiveHint false, idempotentHint and openWorldHint. A client can see at once that a tool changes nothing.

The data is public: free Alpaca data (IEX feed) and Yahoo Finance. There is no login and no API key for the client.

## 2. The 10 tools

- get_market_regime: SPY trend as bull, caution or bear, plus buy limits
- get_quote: last price, previous close, change percent, day range
- get_news: recent headlines for one ticker
- get_top_movers: top gaining and losing US stocks today
- compare_tickers: two tickers side by side
- get_fundamentals: sector, market cap, P/E, PEG, debt, margins, growth, analyst view
- get_technicals: 20/50/200-day averages, RSI, ATR, 52-week range, volume trend
- rank_sector: rank stocks in one sector by a data score from 0 to 100
- get_research_brief: one stock in one call (regime, quote, fundamentals, technicals, news, score)
- get_watchlist_snapshot: up to 20 tickers in one call, or a default list of 8 large US stocks

Every reply has as_of (UTC time) and source. Errors use plain words. Limits are clamped to the allowed range.

The sector score is a data score, not a prediction and not a buy signal.

## 3. How the server works

It is the same MCP server I used before. It runs over stdio by default, so a local MCP client can start it as a subprocess. One flag starts Streamable HTTP instead:

    python mcp_server.py --http

The HTTP mode is stateless JSON. The MCP endpoint is /mcp. GET / is a small health route that returns status ok.

The tools are plain Python functions in agent.py. mcp_server.py calls the same functions, so the agent and the MCP server never drift apart.

## 4. Two problems I hit

Problem 1: 421 Invalid Host header on Render. The host name in the request did not match what the server expected. I fixed the host check.

Problem 2: a free host that sleeps. The free Render service sleeps when idle. The first call after idle can take up to 50 seconds. I added an uptime monitor to ping the health route every 5 minutes, so it stays awake most of the time.

I also added a short cache and a per-IP rate limit. A quote stays in memory for 30 seconds. A sector rank stays for 5 minutes. Each IP can send 60 requests per 60 seconds. GET / is never limited, so the monitor always works.

## 5. How to connect it

- Claude: Settings -> Connectors -> Add -> Add custom connector. Paste the URL.
- Grok: grok.com/connectors -> New Connector -> Custom. Paste the URL.
- Gemini: Connected Apps -> add the URL.

Then ask: "Get the market regime and a quote for AMD."

Repo: https://github.com/Saumya2600/market-brief-agent
Registry entry: io.github.Saumya2600/market-brief-agent

## 6. What I want to build next

- Output schemas for each tool, so clients can parse the replies
- A method resource that lists the server's tools
- A test that builds the Dockerfile in CI

Try it and reply with the tool you want next. Not financial advice.
```

### MCP Discord (one short message)

I published a free read-only stock research MCP server: one-call research brief, watchlist snapshot, market regime, quotes, fundamentals, technicals, sector ranks. Streamable HTTP, no auth, no order tool. Endpoint: https://market-brief-agent.onrender.com/mcp — source: https://github.com/Saumya2600/market-brief-agent. First call after idle can take up to 50s (free host). Feedback welcome.
