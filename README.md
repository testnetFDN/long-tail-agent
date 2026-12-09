# Long Tail — Solana Token Due-Diligence Agent

**Live demo:** https://long-tail-agent.testnetfdn.workers.dev (Cloudflare Worker port in `worker/` — same UI and API as the Python server below)

An AI-ready diligence agent that answers one question for any Solana token:
**"What am I looking at, and what could hurt me?"** — with every figure pulled
live from CoinGecko (GeckoTerminal onchain data + CoinGecko public API),
and written up as a sourced memo.

## How CoinGecko API is used

- **GeckoTerminal token endpoint** (`GET /api/v2/networks/solana/tokens/{mint}`) —
  name, symbol, decimals, price, FDV, market cap, 24h volume, `coingecko_coin_id`.
  Keyless path of the CoinGecko onchain API (the `/onchain/...` route on
  `api.coingecko.com` requires a key; `api.geckoterminal.com` serves the same
  data keyless).
- **GeckoTerminal pools endpoint** (`GET .../tokens/{mint}/pools`) — top pool by
  USD reserve = the liquidity figure in the memo.
- **CoinGecko `simple/price`** (`GET /api/v3/simple/price?ids={coingecko_coin_id}`)
  — USD price, 24h change, market cap, cross-checked against GeckoTerminal.
- **GeckoTerminal token info** (`GET .../tokens/{mint}/info`) — mint/freeze
  authority flags, holder distribution (top-10 %), GT score, honeypot flag.
- **GeckoTerminal pool OHLCV + trades** (`GET .../pools/{pool}/ohlcv`,
  `.../pools/{pool}/trades`) — clickable candlestick chart (6m/1h/6h/12h/24h),
  1h/6h/12h/24h window stats, live trade tape.
- **CoinGecko `/global`, `coins/markets`, `market_chart`** — dashboard global
  market strip, Solana-ecosystem market explorer, 7d charts.
- Optional: set `COINGECKO_API_KEY` (Demo) and the agent sends
  `x-cg-demo-api-key`; with a Pro key it can be pointed at
  `https://pro-api.coingecko.com/api/v3` (see `.env.example`).
- No figure is ever stated from memory: if a call fails, the memo lists it
  under DATA WARNINGS instead of inventing a number.

## How Solana is used

- The subject of the analysis is a **Solana mint address** (default demo:
  Wrapped SOL `So11111111111111111111111111111111111111112`).
- Mint/freeze authority flags come from CoinGecko-side GeckoTerminal token
  info — no raw Solana RPC calls. Retained authorities are the strongest
  risk flags in the verdict.
- GeckoTerminal's Solana network data (pools, DEX liquidity) is onchain Solana
  market data.

## Run

Web app (recommended):

```bash
cp .env.example .env   # optional: COINGECKO_API_KEY for higher limits
python3 server.py --port 8787
# open http://127.0.0.1:8787/ — paste any Solana mint and press "Analyze token"
```

CLI (same engine, writes `memo.md` + `memo.html`):

```bash
python3 agent.py So11111111111111111111111111111111111111112
# or any Solana token mint:
python3 agent.py <MINT_ADDRESS>
```

Output: terminal report + `memo.md` + `memo.html` (same verdict, every figure
sourced). Python 3 standard library only — nothing to install.

## Cloudflare Worker deployment

`worker/index.js` is a JavaScript port of `server.py` + `agent.py` (identical
`/api/*` JSON shapes and the same frontend), so the app stays online without
a local server:

```bash
cd worker
npx wrangler login   # unset CLOUDFLARE_API_TOKEN/CF_ACCOUNT_ID first if set
npx wrangler deploy  # serves https://long-tail-agent.<account>.workers.dev
# optional secret for higher CoinGecko limits:
npx wrangler secret put COINGECKO_API_KEY
```

Note: when re-embedding an updated `PAGE` from `server.py` into
`worker/index.js`, keep the JSON-escaped page string in sync with the
Python server.

## Risk verdict logic

Flags are computed from live data only (verdict = worst flag level):

- **HIGH** — mint authority and/or freeze authority still retained (supply can
  be minted / balances frozen after you buy).
- **MEDIUM** — top-pool liquidity < $50K, |24h move| ≥ 20%, or top-10 holders
  control ≥ 30% of supply.
- **LOW** — none of the above (a very-low-volume note may still appear).

Data: CoinGecko API (attributed in every memo). Research tool — not financial advice.

## Screenshots

![Wrapped SOL — Lower risk verdict](screenshots/01-wrapped-sol.jpg)

![USD Coin — High risk verdict, mint/freeze authorities retained](screenshots/02-usdc-high-risk.jpg)

## Demo video

`demo.mp4` in this repo (32-second trailer cut; a public YouTube/Loom/X link will be added to this README when uploaded for submission).

## Attribution

Market data: **CoinGecko API** (GeckoTerminal onchain endpoints + CoinGecko `simple/price`, `/global`, `coins/markets`), attributed on every memo and in-app result, per the CoinGecko attribution guide.

## Built during the hackathon

Built from scratch during the Long Tail hackathon (December 2026) for the CoinGecko “AI Agents with CoinGecko Data” track. No API keys are committed — the key is read from `COINGECKO_API_KEY` in `.env` (see `.env.example`).

