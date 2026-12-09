# Due-diligence memo — Wrapped SOL (SOL)

- Generated: 2026-12-09T09:36:24+00:00
- Mint: `So11111111111111111111111111111111111111112`

```text
TOKEN: Wrapped SOL (SOL)
Mint: So11111111111111111111111111111111111111112
Price (live): $60.2680
FDV: $835.46M  Market cap: $835.52M
Volume 24h: $2.19B  Top pool reserve: n/a (?, ?)
Mint authority: none (revoked)
Freeze authority: none (revoked)

RISK FLAGS:
  [LOW] No authority/liquidity red flags in the live data fetched.

VERDICT: LOWER RISK
DATA WARNINGS:
  - GeckoTerminal pools endpoint failed: The read operation timed out
```

Sources: CoinGecko/GeckoTerminal live API (`/api/v2/networks/solana/tokens/{address}`, `.../pools`), CoinGecko `simple/price`, Solana RPC `getAccountInfo` (jsonParsed). Every figure above came from those calls at run time — nothing from memory.

_Research memo only, not financial advice._
