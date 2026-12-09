# Long Tail — 3-minute demo video script

Live app: https://long-tail-agent.testnetfdn.workers.dev
Narration: English, natural voice (no pitch effects). Total target: ~3:00.
Word count ≈ 440 (≈145 wpm).

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:15 | Title card: "Long Tail — Solana token due diligence" over dashboard | "Every Solana token looks safe from its chart alone. Long Tail answers one question for any token: what am I looking at, and what could hurt me? Every number comes live from the CoinGecko API. Nothing is guessed, and nothing is invented." |
| 0:15–0:40 | Dashboard: global market strip, SOL cards, 7-day chart, trending + fresh pools | "This is the terminal. Global market cap, volume and Bitcoin dominance come from CoinGecko's global endpoint. On the left, the highest-mover and the freshest screened pools. Everything on this page is fetched live, in this moment, from CoinGecko data." |
| 0:40–1:10 | Market explorer → click SOL row → Coin Detail opens | "Fifty Solana-ecosystem coins, ranked by market cap. Click any coin and you get its full profile: price, market cap, all-time high, circulating supply, categories, and seven days of price action, all sourced." |
| 1:10–1:40 | Coin Detail: click a candle (detail line appears), click 6h timeframe, scroll to live trades | "The candlestick chart prices the token from its deepest Solana pool on GeckoTerminal. Click any candle for its open, high, low, close and volume. Switch timeframes from six minutes to twenty-four hours. Below, the live trade tape refreshes every twenty seconds." |
| 1:40–2:05 | Security flags panel + scorecard + holder stat | "Then the part charts don't show. Mint and freeze authority, honeypot flag and the GeckoTerminal score come from token info. Holder concentration tells us how much supply the top ten wallets control. Wrapped SOL scores well on authority, but its top holders still trigger a medium-risk flag. The data decides, not the narrative." |
| 2:05–2:30 | Due diligence: analyze USDC by ticker, verdict renders | "Type any ticker or mint address. Long Tail resolves it through CoinGecko search, pulls price, liquidity, authority flags and holder data, and writes a verdict with a sourced memo you can download as Markdown or JSON." |
| 2:30–2:50 | New pool scout (Pass/Caution cards) + Trending table | "The scout screens fresh Solana pools automatically: retained authority means caution, revoked authority with real liquidity means pass. Trending shows what is moving right now, with reserves and volume behind every move." |
| 2:50–3:00 | Mobile view: hamburger menu opens, tap Trending; closing card with live URL | "And it works on mobile, with a menu built for small screens. Long Tail: live CoinGecko data, on-chain Solana checks, every figure traceable. Try it now at the link below." |

## Production notes

- Record the real app at 1440×900; use the Cloudflare URL so the demo
  matches what judges open.
- Clicks to sync: SOL row in Market explorer (~0:45), one candle click
  (~1:15), 6h timeframe (~1:25), USDC analyze submit (~2:05), hamburger
  tap (~2:52).
- Figures change live — narration intentionally avoids quoting specific
  prices.
- Captions: burn the narration script above as English subtitles.
