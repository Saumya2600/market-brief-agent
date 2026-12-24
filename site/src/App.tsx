import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { BorderBeam } from 'border-beam';
import { ThinkingOrb } from 'thinking-orbs';
import { BotAvatar } from 'bot-avatars';

import { Badge } from './components/ui/badge';
import { NumberTicker } from './components/ui/number-ticker';
import { TextReveal } from './components/ui/text-reveal';
import { ToolCallCard } from './components/ui/tool-call-card';
import { ElasticMesh } from './components/drops/elastic-mesh';

const MCP_URL = 'https://market-brief-agent.onrender.com/mcp';
const REPO_URL = 'https://github.com/Saumya2600/market-brief-agent';
const BOT_URL = 'https://sam-research-trading.vercel.app/';
const DEMO_URL = 'https://x.com/SammyPro26/status/2135814954758320487';
const ARTICLE_URL =
  'https://dev.to/saumya2600/sams-market-research-agent-a-free-read-only-stock-research-mcp-server-3b95';

/* ------------------------------------------------------------------ */
/* Content                                                             */
/* ------------------------------------------------------------------ */

const STEPS = [
  {
    n: '01',
    name: 'Claude',
    path: 'Plugins → Add → Add custom connector',
    note: 'Paste the URL. Give the connector a name, for example "Market Research".',
  },
  {
    n: '02',
    name: 'Grok',
    path: 'grok.com/connectors → New Connector → Custom',
    note: 'Paste the URL. No key, no account on our side.',
  },
  {
    n: '03',
    name: 'Gemini',
    path: 'Connected Apps → add the server',
    note: 'Paste the URL. Then ask your question in plain words.',
  },
];

type Tool = { name: string; tag: string; desc: string; isNew?: boolean };

const TOOLS: Tool[] = [
  {
    name: 'get_market_regime',
    tag: 'Regime',
    desc: 'SPY trend as bull, caution, bear or unknown, plus the buy limits the bot uses.',
  },
  {
    name: 'get_quote',
    tag: 'Price',
    desc: 'Latest price, previous close, change percent and day range for one ticker.',
  },
  {
    name: 'get_news',
    tag: 'News',
    desc: 'Recent headlines for one ticker from the Alpaca news API.',
  },
  {
    name: 'get_top_movers',
    tag: 'Market',
    desc: 'Top gaining and losing US stocks today.',
  },
  {
    name: 'compare_tickers',
    tag: 'Price',
    desc: 'Two tickers side by side: price, change percent, and which one is up more.',
  },
  {
    name: 'get_fundamentals',
    tag: 'Company',
    desc: 'Sector, market cap, P/E, forward P/E, PEG, debt, margins, growth and analyst view.',
  },
  {
    name: 'get_technicals',
    tag: 'Chart',
    desc: '20/50/200-day averages, RSI, ATR, 52-week range and volume trend.',
  },
  {
    name: 'rank_sector',
    tag: 'Sector',
    desc: 'Rank stocks in one sector by a data score from 0 to 100.',
  },
  {
    name: 'get_research_brief',
    tag: 'Brief',
    desc: 'One stock in one call: regime, snapshot, fundamentals, technicals, news and a data score.',
  },
  {
    name: 'get_watchlist_snapshot',
    tag: 'List',
    desc: 'Up to 20 tickers in one call: price, change percent and day range for each.',
  },
  {
    name: 'check_risk',
    tag: 'Risk',
    isNew: true,
    desc: 'A read-only risk view for 2 to 10 tickers: sector exposure, high and low price correlations, ATR volatility, distance from the 200-day average and the current regime limits. Optional weights set the share of each ticker.',
  },
];

const RISK_TICKS = [
  'Sector mix, with the top sector as a share of the list',
  'Highest and lowest pair correlations (60 daily returns)',
  'ATR volatility and distance from the 200-day average',
  'Plain notes, for example “Technology is 66.6% of the list.”',
];

const PROOF = [
  {
    n: '01',
    title: 'Claude + checks',
    desc: 'Claude custom connector screenshots, a real tool reply, and 17/17 MCP checks passing.',
    cta: 'Open the proof',
    href: `${REPO_URL}#proof-that-it-works`,
  },
  {
    n: '02',
    title: 'Official MCP Registry',
    desc: 'Listed as io.github.Saumya2600/market-brief-agent, version 1.1.0.',
    cta: 'Open the registry',
    href: 'https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.Saumya2600/market-brief-agent',
  },
  {
    n: '03',
    title: 'mcpservers.org',
    desc: 'Approved and listed on mcpservers.org.',
    cta: 'View the listing',
    href: 'https://mcpservers.org/servers/saumya2600/market-brief-agent',
  },
  {
    n: '04',
    title: 'Sam’s Lab dashboard',
    desc: 'The trading bot behind the research brain: picks, reasoning, paper portfolio and history.',
    cta: 'Open the dashboard',
    href: BOT_URL,
  },
];

/* ------------------------------------------------------------------ */
/* Small parts                                                         */
/* ------------------------------------------------------------------ */

function ArrowIcon({ up = false }: { up?: boolean }) {
  return (
    <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" focusable="false" className="arrow-icon">
      {up ? (
        <path d="M4.5 11.5 11.5 4.5M5.6 4.5h5.9v5.9" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="square" />
      ) : (
        <path d="M2.5 8h10.2M9 4.3 12.8 8 9 11.7" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="square" />
      )}
    </svg>
  );
}

function CopyIcon({ copied }: { copied: boolean }) {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      {copied ? (
        <path d="M2.8 8.6 6.2 12l7-8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="square" />
      ) : (
        <>
          <rect x="5.2" y="5.2" width="8" height="8" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <path d="M10.8 3.2H3.2v7.6" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </>
      )}
    </svg>
  );
}

async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      /* fall through */
    }
  }
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } catch {
    ok = false;
  }
  area.remove();
  return ok;
}

function useCopy() {
  const [status, setStatus] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<number | null>(null);

  const copy = useCallback(async () => {
    const ok = await copyText(MCP_URL);
    setStatus(ok ? 'copied' : 'failed');
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setStatus('idle'), 2200);
  }, []);

  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current);
    },
    [],
  );

  return { status, copy };
}

function CopyButton({ className = '', label = 'Copy' }: { className?: string; label?: string }) {
  const { status, copy } = useCopy();
  const text = status === 'copied' ? 'Copied' : status === 'failed' ? 'Try again' : label;
  return (
    <button
      type="button"
      className={`${className}${status === 'copied' ? ' is-copied' : ''}`}
      onClick={async () => {
        await copy();
      }}
    >
      <span className="copy-icon-wrap">
        <CopyIcon copied={status === 'copied'} />
      </span>
      <span aria-live="polite">{text}</span>
    </button>
  );
}

function CopyField({ dark = false }: { dark?: boolean }) {
  const { status, copy } = useCopy();
  const label = status === 'copied' ? 'Copied' : status === 'failed' ? 'Copy failed' : 'Copy';

  return (
    <div className={`copyfield-wrap${dark ? ' is-dark' : ''}`}>
      <BorderBeam size="md" colorVariant={dark ? 'sunset' : 'mono'} theme={dark ? 'dark' : 'light'} strength={0.85} duration={2.8} borderRadius={2}>
        <div className="endpoint">
          <span className="endpoint-tag">MCP URL</span>
          <code>{MCP_URL}</code>
          <button
            type="button"
            className={`copy-btn${status === 'copied' ? ' is-copied' : ''}`}
            onClick={() => {
              void copy();
            }}
            aria-label="Copy MCP server URL"
          >
            <CopyIcon copied={status === 'copied'} />
            <span>{label}</span>
          </button>
        </div>
      </BorderBeam>
      <p className="copy-status" role="status" aria-live="polite">
        {status === 'copied' ? 'URL copied. Paste it into your MCP client.' : status === 'failed' ? 'Copy failed. Select the URL and copy it by hand.' : ''}
      </p>
    </div>
  );
}

function SectionHead({
  index,
  kicker,
  title,
  children,
}: {
  index: string;
  kicker: string;
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="sec-head" data-reveal>
      <p className="sec-index">
        <span className="sec-index-num">{index}</span>
        <span className="sec-index-rule" aria-hidden="true" />
        <span className="sec-index-kicker">{kicker}</span>
      </p>
      <TextReveal as="h2" className="sec-title" text={title} by="word" stagger={24} duration={620} />
      {children ? <p className="sec-lede">{children}</p> : null}
    </header>
  );
}

/* ------------------------------------------------------------------ */
/* Hero desk: the agent at work                                        */
/* ------------------------------------------------------------------ */

const CALL_REGIME = {
  regime: 'caution',
  spy_price: 728.62,
  spy_200d: 736.41,
  drawdown_pct: -6.48,
  max_positions: 3,
  as_of: '2026-12-23T20:05:11Z',
  source: 'Yahoo Finance',
};

const CALL_QUOTE = {
  ticker: 'AMD',
  price: 478.87,
  change_pct: -5.16,
  day_low: 463.01,
  day_high: 478.9,
  as_of: '2026-12-23T20:05:12Z',
  source: 'Alpaca IEX',
};

const CALL_RISK = {
  tickers: ['AMD', 'NVDA', 'XOM'],
  top_sector: 'Technology',
  top_weight_pct: 66.6,
  top_correlation: { pair: 'AMD / NVDA', value: 0.57 },
  regime: 'caution',
  notes: ['Technology is 66.6% of the list.', 'NVDA is 29.0% below its 200-day average.'],
  as_of: '2026-12-23T20:05:13Z',
  source: 'Yahoo Finance',
};

function AgentDesk() {
  return (
    <aside className="desk" aria-label="Example agent run with read-only tools">
      <div className="desk-bar">
        <div className="desk-agent">
          <span className="desk-avatar">
            <BotAvatar type="droid" state="working" size={46} theme="light" face="mouth" />
          </span>
          <span className="desk-agent-text">
            <strong>Sam’s research agent</strong>
            <small>example run · 2026-12-23 UTC</small>
          </span>
        </div>
        <span className="desk-live">
          <ThinkingOrb state="searching" size={20} theme="light" />
          <span>calling tools</span>
        </span>
      </div>

      <figure className="desk-mesh">
        <ElasticMesh
          className="mesh"
          color1="#fbf8f1"
          color2="#d8cbb0"
          highlight="#ffffff"
          showGrid
          gridDensity={20}
          gridOpacity={0.2}
          gridColor="#16140f"
          stiffness={0.06}
          damping={0.24}
          grabRadius={0.55}
          pull={0.35}
          wobble={4}
          tilt={9}
          shading={0.42}
          resolution={28}
          borderRadius={0}
        />
        <figcaption>
          <span className="mesh-label">
            <span className="mesh-dot" aria-hidden="true" />
            Fig. 01 · Market surface
          </span>
          <span className="mesh-hint">Three.js · move or drag to stretch</span>
        </figcaption>
      </figure>

      <div className="desk-calls">
        <ToolCallCard
          name="get_market_regime"
          summary="Regime: caution · SPY 728.62"
          status="success"
          duration={412}
          args={{}}
          result={CALL_REGIME}
        />
        <ToolCallCard
          name="get_quote"
          summary="AMD $478.87 · −5.16%"
          status="success"
          duration={268}
          args={{ ticker: 'AMD' }}
          result={CALL_QUOTE}
        />
        <ToolCallCard
          name="check_risk"
          summary="3 tickers · Technology 66.6%"
          status="success"
          duration={1180}
          args={{ tickers: ['AMD', 'NVDA', 'XOM'] }}
          result={CALL_RISK}
        />
      </div>

      <p className="desk-foot">
        <span>Click a call to open its arguments and reply.</span>
        <span className="desk-foot-note">Example data. Not a live quote.</span>
      </p>
    </aside>
  );
}

/* ------------------------------------------------------------------ */
/* Sections                                                            */
/* ------------------------------------------------------------------ */

function ReplyCard() {
  return (
    <figure className="reply" aria-label="Example reply from the live server">
      <figcaption className="reply-bar">
        <span className="reply-dot" aria-hidden="true" />
        Example reply · 2026-12-23 UTC
      </figcaption>
      <pre>
        <span className="t-dim"># tool 1</span>
        {'\n'}
        <span className="t-key">get_market_regime</span>()
        {'\n'}
        {'  '}regime <span className="t-punc">=</span> <span className="t-amber">caution</span>
        {'\n'}
        {'  '}SPY <span className="t-punc">728.62</span> · 200-day <span className="t-punc">736.41</span> · drawdown <span className="t-down">−6.48%</span>
        {'\n\n'}
        <span className="t-dim"># tool 2</span>
        {'\n'}
        <span className="t-key">get_quote</span>(<span className="t-str">"AMD"</span>)
        {'\n'}
        {'  '}price <span className="t-punc">478.87</span> · change <span className="t-down">−5.16%</span>
        {'\n'}
        {'  '}day range <span className="t-punc">463.01</span> to <span className="t-punc">478.90</span>
        {'\n\n'}
        <span className="t-dim"># reply</span>
        {'\n'}
        Market regime is caution. SPY is 6.48% below its
        {'\n'}
        200-day average. AMD trades at 478.87, down 5.16%.
      </pre>
    </figure>
  );
}

function HealthPanel() {
  return (
    <div className="health" data-reveal>
      <div className="health-copy">
        <p className="micro">Live health</p>
        <p>
          UptimeRobot pings this page every 5 minutes. Check the current state yourself in{' '}
          <a href="/health" target="_blank" rel="noopener">
            the JSON
          </a>
          .
        </p>
        <p className="health-meta">GET /health · JSON · no login</p>
      </div>
      <pre className="health-json" aria-label="Health check example">
        <code>
          {'{\n'}
          {'  "name": "Sam\'s Market Research Agent",\n'}
          {'  "status": "ok",\n'}
          {'  "read_only": true,\n'}
          {'  "tools": 11\n'}
          {'}'}
        </code>
      </pre>
    </div>
  );
}

export default function App() {
  const root = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) return;
    gsap.registerPlugin(ScrollTrigger);

    const ctx = gsap.context(() => {
      const hero = gsap.utils.toArray<HTMLElement>('[data-hero]');
      if (hero.length) {
        gsap.set(hero, { opacity: 0, y: 26 });
        gsap
          .timeline({ defaults: { ease: 'power3.out', duration: 0.85 }, delay: 0.08 })
          .to(hero, { opacity: 1, y: 0, stagger: 0.075, clearProps: 'transform,opacity' });
      }

      gsap.utils.toArray<HTMLElement>('[data-reveal]').forEach((el) => {
        gsap.from(el, {
          opacity: 0,
          y: 24,
          duration: 0.8,
          ease: 'power3.out',
          clearProps: 'transform,opacity',
          scrollTrigger: { trigger: el, start: 'top 88%', once: true },
        });
      });

      const bars = gsap.utils.toArray<HTMLElement>('.risk-bar > i');
      if (bars.length) {
        gsap.set(bars, { scaleX: 0 });
        ScrollTrigger.create({
          trigger: '.risk-sheet',
          start: 'top 78%',
          once: true,
          onEnter: () =>
            gsap.to(bars, {
              scaleX: 1,
              duration: 1.05,
              ease: 'power3.out',
              stagger: 0.14,
              clearProps: 'transform',
            }),
        });
      }
    }, root);

    return () => ctx.revert();
  }, []);

  return (
    <div ref={root} className="page">
      <a className="skip" href="#main">
        Skip to content
      </a>

      <header className="nav">
        <div className="wrap nav-inner">
          <a className="brand" href="#top" aria-label="Sam's Market Research Agent, back to top">
            <span className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 32 32" width="26" height="26">
                <rect width="32" height="32" rx="4" fill="#16140f" />
                <path d="M7 21l5-6 4 3 8-9" fill="none" stroke="#f1ece0" strokeWidth="2.4" strokeLinecap="square" />
                <circle cx="24" cy="9" r="2.3" fill="#e0451c" />
              </svg>
            </span>
            <span className="brand-name">
              Sam’s Market Research <em>Agent</em>
            </span>
          </a>

          <nav className="nav-links" aria-label="Sections">
            <a href="#connect">Connect</a>
            <a href="#tools">Tools</a>
            <a href="#risk">Risk check</a>
            <a href="#demo">Demo</a>
            <a href="#proof">Proof</a>
          </nav>

          <div className="nav-actions">
            <a className="nav-gh" href={REPO_URL} target="_blank" rel="noopener">
              GitHub <ArrowIcon up />
            </a>
            <CopyButton className="btn btn-solid btn-sm" label="Copy URL" />
          </div>
        </div>
      </header>

      <main id="main">
        {/* ---------------- Hero ---------------- */}
        <section className="hero" id="top">
          <div className="wrap hero-grid">
            <div className="hero-copy">
              <div className="hero-kicker" data-hero>
                <Badge tone="success" size="md" dot live>
                  Server online
                </Badge>
                <span className="hero-kicker-note">Free · Read-only · No API key</span>
              </div>

              <h1 className="hero-title" data-hero>
                <span className="hero-line">Stock research</span>
                <span className="hero-line hero-line-italic">your AI can use.</span>
              </h1>

              <p className="hero-lede" data-hero>
                Sam’s Market Research Agent is a free, read-only MCP server. Add one URL to Claude, Grok or Gemini and ask
                for research briefs, quotes, sector ranks, risk checks and the market regime.
              </p>

              <div className="hero-copyfield" data-hero>
                <CopyField />
              </div>

              <div className="hero-actions" data-hero>
                <a className="btn btn-solid" href="#connect">
                  Connect in 30 seconds
                  <ArrowIcon />
                </a>
                <a className="text-link" href={REPO_URL} target="_blank" rel="noopener">
                  View source <ArrowIcon up />
                </a>
              </div>

              <dl className="facts" data-hero>
                <div className="fact">
                  <dd>
                    <NumberTicker value={11} duration={900} />
                  </dd>
                  <dt>read-only tools</dt>
                </div>
                <div className="fact">
                  <dd>0</dd>
                  <dt>order tools</dt>
                </div>
                <div className="fact">
                  <dd>0</dd>
                  <dt>API keys or signup</dt>
                </div>
                <div className="fact">
                  <dd className="fact-word">Free</dd>
                  <dt>on Render</dt>
                </div>
              </dl>
            </div>

            <div className="hero-side" data-hero>
              <AgentDesk />
            </div>
          </div>
        </section>

        {/* ---------------- 01 Connect ---------------- */}
        <section className="section" id="connect" aria-label="Connect">
          <div className="wrap">
            <SectionHead index="01" kicker="Connect" title="One URL. No install.">
              Add the server as a custom connector. Then ask a question in plain words.
            </SectionHead>

            <ol className="steps" data-reveal>
              {STEPS.map((s) => (
                <li className="step" key={s.n}>
                  <span className="step-num">{s.n}</span>
                  <h3>{s.name}</h3>
                  <p className="step-path">{s.path}</p>
                  <p className="step-note">{s.note}</p>
                </li>
              ))}
            </ol>

            <div className="prompt-grid" data-reveal>
              <div className="prompt-copy">
                <p className="micro">Try this prompt</p>
                <blockquote>“Get the market regime and a quote for AMD.”</blockquote>
                <p>
                  The agent calls the tools, reads the reply and writes a short answer. Every reply carries{' '}
                  <code>as_of</code> and <code>source</code>.
                </p>
              </div>
              <ReplyCard />
            </div>

            <p className="fine" data-reveal>
              The free Render service sleeps when idle. UptimeRobot pings it every 5 minutes. After a long idle period the
              first call can take up to 50 seconds. Wait for the answer, then ask again.
            </p>
          </div>
        </section>

        {/* ---------------- 02 Tools ---------------- */}
        <section className="section section-alt" id="tools" aria-label="Tools">
          <div className="wrap">
            <SectionHead index="02" kicker="The tools" title="Eleven ways to read the market.">
              Every tool is read-only. The server cannot place orders or change files. There is no login.
            </SectionHead>

            <ol className="tool-index" data-reveal>
              {TOOLS.map((t, i) => (
                <li className={`tool-row${t.isNew ? ' tool-row-new' : ''}`} key={t.name}>
                  <span className="tool-num">{String(i + 1).padStart(2, '0')}</span>
                  <span className="tool-name">
                    {t.name}
                    {t.isNew ? (
                      <Badge tone="warning" size="sm" dot className="tool-new">
                        New
                      </Badge>
                    ) : null}
                  </span>
                  <span className="tool-desc">{t.desc}</span>
                  <span className="tool-tag">{t.tag}</span>
                </li>
              ))}
            </ol>

            <p className="fine" data-reveal>
              Data comes from the free Alpaca data API (IEX feed) and Yahoo Finance. A score is a data score, not a
              prediction and not a buy signal.
            </p>
          </div>
        </section>

        {/* ---------------- 03 Risk ---------------- */}
        <section className="section" id="risk" aria-label="Risk check">
          <div className="wrap risk-layout">
            <div className="risk-copy">
              <SectionHead index="03" kicker="New · check_risk" title="Is your watchlist too concentrated?" />
              <p className="risk-lede" data-reveal>
                Give 2 to 10 tickers. The tool uses the same regime limits as the trading bot and shows where the risk
                sits.
              </p>
              <ul className="ticks" data-reveal>
                {RISK_TICKS.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>

            <div className="risk-sheet" data-reveal aria-label="Example check_risk output for AMD, NVDA and XOM">
              <div className="risk-sheet-head">
                <code>
                  check_risk(<span className="t-str">["AMD", "NVDA", "XOM"]</span>)
                </code>
                <span className="risk-weight">equal weights</span>
              </div>

              <div className="risk-block">
                <p className="micro">Sector exposure</p>
                <div className="risk-bar-row">
                  <span className="risk-bar-name">Technology</span>
                  <span className="risk-bar">
                    <i style={{ width: '66.6%' }} />
                  </span>
                  <span className="risk-bar-val">66.6%</span>
                </div>
                <div className="risk-bar-row">
                  <span className="risk-bar-name">Energy</span>
                  <span className="risk-bar">
                    <i className="is-alt" style={{ width: '33.3%' }} />
                  </span>
                  <span className="risk-bar-val">33.3%</span>
                </div>
              </div>

              <div className="risk-stats">
                <div className="risk-stat">
                  <p className="micro">Top correlation</p>
                  <strong>
                    <NumberTicker value={0.57} format={{ minimumFractionDigits: 2, maximumFractionDigits: 2 }} />
                  </strong>
                  <span>AMD · NVDA</span>
                </div>
                <div className="risk-stat">
                  <p className="micro">Market regime</p>
                  <strong className="risk-stat-word">caution</strong>
                  <span>max 3 positions</span>
                </div>
                <div className="risk-stat">
                  <p className="micro">Risk per trade</p>
                  <strong>
                    <NumberTicker value={2.5} format={{ minimumFractionDigits: 1, maximumFractionDigits: 1 }} />%
                  </strong>
                  <span>bot limit</span>
                </div>
              </div>

              <p className="risk-note">NVDA is 29.0% below its 200-day average. 1 of 3 tickers is below that line.</p>
              <p className="risk-disclaimer">
                Example output. Read-only risk view from current data. Not a prediction and not a buy signal.
              </p>
            </div>
          </div>
        </section>

        {/* ---------------- 04 Demo ---------------- */}
        <section className="section section-alt" id="demo" aria-label="Demo">
          <div className="wrap">
            <SectionHead index="04" kicker="30 second demo" title="See it answer a real question." />
            <div className="video-shell" data-reveal>
              <video
                controls
                preload="metadata"
                playsInline
                poster="/media/claude-regime-and-quote.png"
                width={1920}
                height={1080}
              >
                <source src="/media/demo.mp4" type="video/mp4" />
                Your browser cannot play the video. <a href={DEMO_URL}>Watch it on X</a>.
              </video>
            </div>
            <p className="fine fine-center" data-reveal>
              A 30-second screen recording. The same demo is on{' '}
              <a href={DEMO_URL} target="_blank" rel="noopener">
                X
              </a>{' '}
              and in the{' '}
              <a href={ARTICLE_URL} target="_blank" rel="noopener">
                dev.to article
              </a>
              .
            </p>
          </div>
        </section>

        {/* ---------------- 05 Proof ---------------- */}
        <section className="section" id="proof" aria-label="Proof">
          <div className="wrap">
            <SectionHead index="05" kicker="Proof" title="Live, listed, and open.">
              Check the server, the registry entry and the code yourself.
            </SectionHead>

            <div className="proof-list" data-reveal>
              {PROOF.map((p) => (
                <a className="proof-row" key={p.n} href={p.href} target="_blank" rel="noopener">
                  <span className="proof-num">{p.n}</span>
                  <span className="proof-body">
                    <strong>{p.title}</strong>
                    <span>{p.desc}</span>
                  </span>
                  <span className="proof-cta">
                    {p.cta} <ArrowIcon up />
                  </span>
                </a>
              ))}
            </div>

            <HealthPanel />
          </div>
        </section>

        {/* ---------------- CTA ---------------- */}
        <section className="cta" aria-label="Try it">
          <div className="wrap cta-inner">
            <p className="cta-kicker" data-reveal>
              Read-only · No signup · Free on Render
            </p>
            <h2 className="cta-title" data-reveal>
              Try it with <em>one question.</em>
            </h2>
            <p className="cta-lede" data-reveal>
              Add the URL as a custom connector, then ask: “Get the market regime and a quote for AMD.”
            </p>
            <div className="cta-field" data-reveal>
              <CopyField dark />
            </div>
          </div>
        </section>
      </main>

      <footer className="footer">
        <div className="wrap footer-inner">
          <p>
            Sam’s Market Research Agent · read-only · it cannot trade · <strong>Not financial advice.</strong>
          </p>
          <nav className="footer-links" aria-label="Links">
            <a href={REPO_URL} target="_blank" rel="noopener">
              GitHub
            </a>
            <a href={ARTICLE_URL} target="_blank" rel="noopener">
              dev.to
            </a>
            <a href={DEMO_URL} target="_blank" rel="noopener">
              X
            </a>
            <a href={BOT_URL} target="_blank" rel="noopener">
              Sam’s Lab
            </a>
          </nav>
        </div>
      </footer>
    </div>
  );
}
