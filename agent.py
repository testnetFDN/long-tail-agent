#!/usr/bin/env python3
"""Long Tail — Solana token due-diligence agent (library + CLI).

Fetches LIVE data only:
  - CoinGecko / GeckoTerminal (token, pools, price, FDV, volume)
  - CoinGecko public API (simple/price by coingecko id, when available)
  - GeckoTerminal token info (mint/freeze authority flags, holder distribution, GT score)

Every figure is traced to the call that produced it. Nothing from memory.
"""
import argparse
import html
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

GT_BASE = "https://api.geckoterminal.com/api/v2"
CG_BASE = "https://api.coingecko.com/api/v3"
SOLANA_RPC = "https://api.mainnet-beta.solana.com"
DEFAULT_MINT = "So11111111111111111111111111111111111111112"  # Wrapped SOL (verified live)

UA = {"User-Agent": "long-tail-diligence-agent/1.0"}


def http_json(url, method="GET", body=None, headers=None):
    import time as _time
    import urllib.error as _err
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(2):
        req = urllib.request.Request(url, data=data, method=method, headers={**UA, **(headers or {})})
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except _err.HTTPError as e:
            if e.code == 429 and attempt == 0:
                _time.sleep(6)
                continue
            raise


def cg_headers():
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if key:
        return {"x-cg-demo-api-key": key}
    return {}


def fetch_token(address):
    return http_json(f"{GT_BASE}/networks/solana/tokens/{address}")


def fetch_pools(address):
    return http_json(f"{GT_BASE}/networks/solana/tokens/{address}/pools?page=1")


def fetch_price(coin_id):
    qs = urllib.parse.urlencode({
        "ids": coin_id, "vs_currencies": "usd",
        "include_24hr_change": "true", "include_market_cap": "true",
    })
    return http_json(f"{CG_BASE}/simple/price?{qs}", headers=cg_headers())


def _parse_ohlcv(data):
    rows = (data.get("data") or {}).get("attributes", {}).get("ohlcv_list") or []
    out = []
    for r in reversed(rows):  # GT returns newest first
        try:
            out.append([int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])])
        except Exception:
            continue
    return out


def fetch_ohlcv_rows(pool_address, timeframe="hour", limit=168):
    """Raw OHLCV rows [[ts,o,h,l,c,v], ...] chronological for a GT pool."""
    base = f"{GT_BASE}/networks/solana/pools/{pool_address}/ohlcv/{timeframe}"
    try:
        data = http_json(f"{base}?currency=usd&limit={limit}")
    except Exception:
        data = http_json(f"{base}?limit={limit}")
    return _parse_ohlcv(data)


def fetch_ohlcv(pool_address):
    """Hourly OHLCV closes (USD) for a GeckoTerminal pool (keyless route)."""
    return [r[4] for r in fetch_ohlcv_rows(pool_address, "hour", 168)]


def aggregate_rows(rows, n):
    if n <= 1:
        return rows
    out = []
    for i in range(0, len(rows), n):
        g = rows[i:i + n]
        if not g:
            continue
        out.append([g[0][0], g[0][1], max(x[2] for x in g), min(x[3] for x in g), g[-1][4], sum(x[5] for x in g)])
    return out


def fetch_candles(pool_address, tf="1h"):
    """Candles for UI timeframes: 6m (minute aggregate), 1h, 6h/12h/24h (hourly grouped)."""
    if tf == "6m":
        base = f"{GT_BASE}/networks/solana/pools/{pool_address}/ohlcv/minute"
        try:
            data = http_json(f"{base}?currency=usd&aggregate=6&limit=80")
            return _parse_ohlcv(data)
        except Exception:
            return aggregate_rows(fetch_ohlcv_rows(pool_address, "minute", 480), 6)
    if tf in ("6h", "12h", "24h"):
        n = int(tf[:-1])
        return aggregate_rows(fetch_ohlcv_rows(pool_address, "hour", 24 * n), n)
    return fetch_ohlcv_rows(pool_address, "hour", 168)


def fetch_pool_trades(pool_address, mint=None, limit=15):
    """Latest pool trades (GeckoTerminal). Fields parsed defensively across plan variants."""
    data = http_json(f"{GT_BASE}/networks/solana/pools/{pool_address}/trades")
    out = []
    for t in (data.get("data") or [])[:limit]:
        a = t.get("attributes") or {}

        def num(v):
            try:
                return float(v)
            except Exception:
                return None

        if mint and a.get("from_token_address") == mint:
            price = num(a.get("price_from_in_usd"))
        elif mint and a.get("to_token_address") == mint:
            price = num(a.get("price_to_in_usd"))
        else:
            price = num(a.get("price_from_in_usd") or a.get("price_from_token_price_usd") or a.get("price_usd"))
        out.append({
            "kind": a.get("kind"),
            "price_usd": price,
            "amount_usd": num(a.get("volume_in_usd") or a.get("amount_usd")),
            "from_amount": a.get("from_token_amount") or a.get("volume_from_amount") or a.get("from_amount"),
            "to_amount": a.get("to_token_amount") or a.get("volume_to_amount") or a.get("to_amount"),
            "timestamp": a.get("block_timestamp") or a.get("timestamp"),
            "maker": a.get("tx_from_address") or a.get("user_address") or a.get("from_address") or a.get("maker"),
        })
    return out


def fetch_global():
    """CoinGecko global market stats (keyless-safe)."""
    d = http_json(f"{CG_BASE}/global", headers=cg_headers())
    dat = d.get("data") or {}

    def num(v):
        try:
            return float(v)
        except Exception:
            return None

    return {
        "total_market_cap_usd": num((dat.get("total_market_cap") or {}).get("usd")),
        "volume_24h_usd": num((dat.get("total_volume") or {}).get("usd")),
        "btc_dominance": num((dat.get("market_cap_percentage") or {}).get("btc")),
        "eth_dominance": num((dat.get("market_cap_percentage") or {}).get("eth")),
        "active_coins": dat.get("active_cryptocurrencies"),
        "markets": dat.get("markets"),
    }


def fetch_coin_details(coin_id):
    qs = urllib.parse.urlencode({
        "localization": "false", "tickers": "false", "market_data": "true",
        "community_data": "false", "developer_data": "false",
    })
    return http_json(f"{CG_BASE}/coins/{coin_id}?{qs}", headers=cg_headers())


def fetch_token_info(address):
    """GeckoTerminal token info (keyless): mint/freeze authority flags, holder
    distribution, GT score, honeypot flag — all CoinGecko-side data."""
    data = http_json(f"{GT_BASE}/networks/solana/tokens/{address}/info")
    return (data.get("data") or {}).get("attributes") or {}


def fmt_usd(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1e9:
        return f"${v/1e9:.2f}B"
    if v >= 1e6:
        return f"${v/1e6:.2f}M"
    if v >= 1e3:
        return f"${v/1e3:.1f}K"
    return f"${v:.4f}"


def analyze(address):
    """Run the full live diligence for one Solana mint. Returns a plain dict
    (JSON-serializable) used by both the CLI and the web app."""
    errors = []
    token_data, pools_data, price_data, mint_info = {}, {}, {}, {}
    try:
        token_data = fetch_token(address).get("data", {})
    except Exception as e:
        errors.append(f"GeckoTerminal token endpoint failed: {e}")
    try:
        pools_data = fetch_pools(address)
    except Exception as e:
        errors.append(f"GeckoTerminal pools endpoint failed: {e}")

    attrs = token_data.get("attributes", {}) if isinstance(token_data, dict) else {}
    cg_id = attrs.get("coingecko_coin_id") or (((token_data.get("relationships") or {}).get("coingecko_coin_id") or {}).get("data") or {}).get("id")
    if cg_id:
        try:
            price_data = fetch_price(cg_id)
        except Exception as e:
            errors.append(f"CoinGecko simple/price failed: {e}")
    token_info = {}
    try:
        token_info = fetch_token_info(address)
    except Exception as e:
        errors.append(f"GeckoTerminal token info failed: {e}")

    pools = pools_data.get("data", []) if isinstance(pools_data, dict) else []

    def reserve(p):
        try:
            return float(p["attributes"]["reserve_in_usd"])
        except Exception:
            return 0.0

    pools_sorted = sorted(pools, key=reserve, reverse=True)
    top = pools_sorted[0]["attributes"] if pools_sorted else {}

    def _retained(v):
        if isinstance(v, bool):
            return v
        return True if str(v).lower() in ("yes", "true") else (False if str(v).lower() in ("no", "false") else None)

    _honey_raw = token_info.get("is_honeypot")
    if _honey_raw is None:
        _honey_raw = token_info.get("honeypot")
    is_honeypot = _retained(_honey_raw)

    mint_auth = _retained(token_info.get("mint_authority"))
    freeze_auth = _retained(token_info.get("freeze_authority"))
    info = {"decimals": token_info.get("decimals", attrs.get("decimals")),
            "supply": attrs.get("normalized_total_supply") or attrs.get("total_supply")}

    price_entry = price_data.get(cg_id, {}) if cg_id else {}
    price = price_entry.get("usd", attrs.get("price_usd"))
    chg24 = price_entry.get("usd_24h_change")
    vol24 = (attrs.get("volume_usd") or {}).get("h24")
    reserve_top = top.get("reserve_in_usd")

    # Chart pool: deepest pool whose base token IS this mint, so its OHLCV
    # (currency=usd) prices this token, not its quote partner.
    chart_pool_addr = None
    chart_pool_name = None
    for p in pools_sorted:
        bt = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id", "")
        if bt.endswith(address):
            chart_pool_addr = p["id"].split("_", 1)[1] if "_" in p.get("id", "") else p.get("id")
            chart_pool_name = p["attributes"].get("name")
            break
    closes = []
    hourly_rows = []
    trades = []
    windows = {}
    if chart_pool_addr:
        try:
            hourly_rows = fetch_ohlcv_rows(chart_pool_addr, "hour", 168)
            closes = [r[4] for r in hourly_rows]
        except Exception as e:
            errors.append(f"GeckoTerminal OHLCV failed: {e}")
    if not hourly_rows and cg_id:
        # Fallback: this token is always the quote side of its pools (e.g.
        # USDC vs SOL), so no pool prices it as base. Build hourly candles
        # from CoinGecko market_chart prices instead.
        try:
            qs = urllib.parse.urlencode({"vs_currency": "usd", "days": 7})
            mc = http_json(f"{CG_BASE}/coins/{cg_id}/market_chart?{qs}", headers=cg_headers())
            vols = {int(ts // 3600000): float(v) for ts, v in (mc.get("total_volumes") or [])}
            buckets = {}
            for ts_ms, pr in (mc.get("prices") or []):
                buckets.setdefault(int(ts_ms // 3600000), []).append(float(pr))
            prev = None
            for k in sorted(buckets):
                vals = buckets[k]
                close = vals[-1]
                open_ = prev if prev is not None else vals[0]
                hourly_rows.append([k * 3600, open_, max(open_, close), min(open_, close), close, vols.get(k, 0.0)])
                prev = close
            closes = [r[4] for r in hourly_rows]
            if hourly_rows and not chart_pool_name:
                chart_pool_name = "CoinGecko market_chart"
        except Exception as e:
            errors.append(f"CoinGecko market_chart fallback failed: {e}")
    # Trades tape: base pool if found, else deepest pool holding this mint as quote.
    trades_pool = chart_pool_addr
    if not trades_pool:
        for p in pools_sorted:
            qt = (((p.get("relationships") or {}).get("quote_token") or {}).get("data") or {}).get("id", "")
            if qt.endswith(address):
                trades_pool = p["id"].split("_", 1)[1] if "_" in p.get("id", "") else p.get("id")
                break
    if trades_pool:
        try:
            trades = fetch_pool_trades(trades_pool, address)
        except Exception as e:
            errors.append(f"GeckoTerminal trades unavailable: {e}")
    for label, n in (("1h", 1), ("6h", 6), ("12h", 12), ("24h", 24)):
        if len(hourly_rows) > n:
            try:
                windows[label] = {
                    "pct": round((hourly_rows[-1][4] / hourly_rows[-1 - n][4] - 1) * 100, 2),
                    "volume_usd": round(sum(r[5] for r in hourly_rows[-n:]), 2),
                }
            except Exception:
                pass
    coin_details = {}
    if cg_id:
        try:
            coin_details = fetch_coin_details(cg_id)
        except Exception as e:
            errors.append(f"CoinGecko coin details failed: {e}")
    categories = coin_details.get("categories") or []
    homepage = (((coin_details.get("links") or {}).get("homepage") or [None])[0])
    det_md = coin_details.get("market_data") or {}
    ath_usd = (det_md.get("ath") or {}).get("usd")
    ath_change_pct = (det_md.get("ath_change_percentage") or {}).get("usd")
    circ_supply = det_md.get("circulating_supply")
    max_supply = det_md.get("max_supply")
    market_rank = coin_details.get("market_cap_rank")
    coin_image = (coin_details.get("image") or {}).get("large")
    def _pct(key):
        v = det_md.get(key)
        return v.get("usd") if isinstance(v, dict) else v
    changes = {
        "h1": _pct("price_change_percentage_1h_in_currency"),
        "d7": _pct("price_change_percentage_7d_in_currency"),
        "d30": _pct("price_change_percentage_30d_in_currency"),
    }
    holders = None
    _h = token_info.get("holders") or {}
    _dist = _h.get("distribution_percentage") or {}
    def _f(v):
        try:
            return float(v)
        except Exception:
            return None
    if _h:
        holders = {"count": _h.get("count"), "top10_pct": _f(_dist.get("top_10")), "top1_pct": None, "accounts": []}

    flags = []
    if mint_auth:
        flags.append(["HIGH", f"Mint authority retained ({str(mint_auth)[:8]}…) — supply can still be minted."])
    if freeze_auth:
        flags.append(["HIGH", f"Freeze authority retained ({str(freeze_auth)[:8]}…) — balances can be frozen."])
    if reserve_top is not None:
        try:
            if float(reserve_top) < 50_000:
                flags.append(["MEDIUM", f"Top pool liquidity is thin ({fmt_usd(reserve_top)} reserve)."])
        except Exception:
            pass
    if chg24 is not None:
        try:
            if abs(float(chg24)) >= 20:
                flags.append(["MEDIUM", f"24h price move is extreme ({float(chg24):+.1f}%)."])
        except Exception:
            pass
    if vol24 is not None:
        try:
            if float(vol24) < 10_000:
                flags.append(["LOW", f"24h volume is very low ({fmt_usd(vol24)})."])
        except Exception:
            pass
    if holders and holders.get("top10_pct") is not None and holders["top10_pct"] >= 30:
        flags.append(["MEDIUM", f"Top 10 holders control {holders['top10_pct']:.1f}% of circulating supply (concentration risk)."])
    if not flags:
        flags.append(["LOW", "No authority/liquidity red flags in the live data fetched."])

    levels = [f[0] for f in flags]
    verdict = "HIGH RISK" if "HIGH" in levels else ("MEDIUM RISK" if "MEDIUM" in levels else "LOWER RISK")

    import math
    import statistics
    try:
        liq_score = max(0, min(100, round((math.log10(max(float(reserve_top), 1.0)) - 3) / 6 * 100))) if reserve_top is not None else None
    except Exception:
        liq_score = 0
    if mint_auth is None and freeze_auth is None:
        auth_score = None
    elif mint_auth and freeze_auth:
        auth_score = 0
    elif mint_auth:
        auth_score = 25
    elif freeze_auth:
        auth_score = 50
    else:
        auth_score = 100
    chart_change_pct = None
    vol_score = None
    if len(closes) >= 2:
        try:
            chart_change_pct = round((closes[-1] / closes[0] - 1) * 100, 2)
        except Exception:
            chart_change_pct = None
        rets = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes)) if closes[i - 1]]
        if len(rets) >= 4:
            vol_score = max(0, min(100, round(100 - statistics.pstdev(rets) * 100 * 12)))

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    pools_list = []
    _base_pools = [p for p in pools_sorted
                   if ((((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id", "")).endswith(address)]
    for _p in (_base_pools or pools_sorted)[:5]:
        _a = _p.get("attributes", {}) or {}
        pools_list.append({
            "name": _a.get("name"), "dex": _a.get("dex_id"),
            "reserve_usd": num(_a.get("reserve_in_usd")),
            "volume_24h_usd": num((_a.get("volume_usd") or {}).get("h24")),
            "price_change_24h_pct": num((_a.get("price_change_percentage") or {}).get("h24")),
            "base_symbol": _a.get("base_token_symbol"), "quote_symbol": _a.get("quote_token_symbol"),
            "pool_address": (_p.get("id") or "").split("_", 1)[1] if "_" in (_p.get("id") or "") else _p.get("id"),
        })

    name = attrs.get("name") or coin_details.get("name") or "?"
    symbol = attrs.get("symbol") or str(coin_details.get("symbol") or "?").upper()
    return {
        "address": address,
        "name": name,
        "symbol": symbol,
        "price_usd": num(price),
        "change_24h_pct": num(chg24),
        "fdv_usd": num(attrs.get("fdv_usd")),
        "market_cap_usd": num(attrs.get("market_cap_usd")) or num(price_entry.get("usd_market_cap")),
        "volume_24h_usd": num(vol24),
        "top_pool": {
            "name": top.get("name"), "dex": top.get("dex_id"),
            "reserve_usd": num(reserve_top), "price_usd": num(top.get("price_usd")),
        } if pools_sorted else None,
        "pools": pools_list,
        "decimals": info.get("decimals"),
        "supply": info.get("supply"),
        "mint_authority": mint_auth,
        "freeze_authority": freeze_auth,
        "coingecko_coin_id": cg_id,
        "flags": flags,
        "verdict": verdict,
        "errors": errors,
        "categories": categories,
        "homepage": homepage,
        "chart_series": [round(c, 6) for c in closes],
        "chart_change_pct": chart_change_pct,
        "chart_pool": chart_pool_name,
        "chart_pool_address": chart_pool_addr,
        "ohlcv_hourly": hourly_rows[-48:],
        "windows": windows,
        "trades": trades,
        "scores": {"liquidity": liq_score, "authority": auth_score, "volatility": vol_score},
        "ath_usd": ath_usd, "ath_change_pct": ath_change_pct,
        "circulating_supply": circ_supply, "max_supply": max_supply,
        "market_cap_rank": market_rank, "image": coin_image,
        "changes": changes, "holders": holders,
        "gt_score": token_info.get("gt_score"),
        "gt_verified": token_info.get("gt_verified"),
        "is_honeypot": is_honeypot,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def render_text(r):
    lines = []
    lines.append(f"TOKEN: {r['name']} ({r['symbol']})")
    lines.append(f"Mint: {r['address']}")
    lines.append(f"Price (live): {fmt_usd(r['price_usd']) if r['price_usd'] is not None else 'n/a'}")
    if r["change_24h_pct"] is not None:
        lines.append(f"24h change: {r['change_24h_pct']:+.2f}%  [CoinGecko simple/price]")
    lines.append(f"FDV: {fmt_usd(r['fdv_usd'])}  Market cap: {fmt_usd(r['market_cap_usd'])}")
    top = r["top_pool"] or {}
    lines.append(f"Volume 24h: {fmt_usd(r['volume_24h_usd'])}  Top pool reserve: {fmt_usd(top.get('reserve_usd'))} ({top.get('name','?')}, {top.get('dex','?')})")
    lines.append(f"Mint authority: {r['mint_authority'] or 'none (revoked)'}")
    lines.append(f"Freeze authority: {r['freeze_authority'] or 'none (revoked)'}")
    lines.append("")
    lines.append("RISK FLAGS:")
    for lvl, text in r["flags"]:
        lines.append(f"  [{lvl}] {text}")
    lines.append("")
    lines.append(f"VERDICT: {r['verdict']}")
    if r["errors"]:
        lines.append("DATA WARNINGS:")
        lines += [f"  - {e}" for e in r["errors"]]
    return "\n".join(lines)


def fetch_market_chart(coin_id, days=7):
    """CoinGecko market_chart: [[[ts_ms, price], ...]] for the link. Keyless-safe."""
    qs = urllib.parse.urlencode({"vs_currency": "usd", "days": days})
    data = http_json(f"{CG_BASE}/coins/{coin_id}/market_chart?{qs}", headers=cg_headers())
    return data.get("prices") or []


def fetch_sol_overview():
    """SOL headline stats from CoinGecko coin details (market_data)."""
    qs = urllib.parse.urlencode({
        "localization": "false", "tickers": "false", "market_data": "true",
        "community_data": "false", "developer_data": "false", "sparkline": "false",
    })
    det = http_json(f"{CG_BASE}/coins/solana?{qs}", headers=cg_headers())
    md = det.get("market_data") or {}
    return {
        "price_usd": (md.get("current_price") or {}).get("usd"),
        "change_24h_pct": md.get("price_change_percentage_24h_in_currency", {}).get("usd")
        if isinstance(md.get("price_change_percentage_24h_in_currency"), dict)
        else md.get("price_change_percentage_24h"),
        "market_cap_usd": (md.get("market_cap") or {}).get("usd"),
        "volume_24h_usd": (md.get("total_volume") or {}).get("usd"),
        "ath_usd": (md.get("ath") or {}).get("usd"),
        "ath_change_pct": (md.get("ath_change_percentage") or {}).get("usd"),
    }




def fetch_market(page=1, per_page=50):
    """Top Solana-ecosystem coins (CoinGecko markets, sparkline included)."""
    qs = urllib.parse.urlencode({
        "vs_currency": "usd", "category": "solana-ecosystem",
        "order": "market_cap_desc", "per_page": per_page, "page": page,
        "sparkline": "true", "price_change_percentage": "1h,24h,7d",
    })
    rows = http_json(f"{CG_BASE}/coins/markets?{qs}", headers=cg_headers())
    if not isinstance(rows, list):
        return []
    out = []
    for c in rows:
        out.append({
            "id": c.get("id"), "symbol": (c.get("symbol") or "").upper(),
            "name": c.get("name"), "image": c.get("image"),
            "rank": c.get("market_cap_rank"), "price_usd": c.get("current_price"),
            "change_1h_pct": c.get("price_change_percentage_1h_in_currency"),
            "change_24h_pct": c.get("price_change_percentage_24h"),
            "change_7d_pct": c.get("price_change_percentage_7d_in_currency"),
            "market_cap_usd": c.get("market_cap"),
            "volume_24h_usd": c.get("total_volume"),
            "sparkline": ((c.get("sparkline_in_7d") or {}).get("price") or []),
        })
    return out


def resolve_ticker(query):
    """Resolve a ticker/symbol or partial name to a Solana mint via CoinGecko search.

    Returns dict(address, name, symbol, coingecko_coin_id). Raises ValueError with a
    human-readable message when nothing Solana-based is found.
    """
    q = (query or "").strip()
    if not q:
        raise ValueError("empty query")
    import re
    if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", q):
        return {"address": q, "name": q[:8] + "…", "symbol": "?", "coingecko_coin_id": None}
    qs = urllib.parse.urlencode({"query": q})
    data = http_json(f"{CG_BASE}/search?{qs}", headers=cg_headers())
    coins = data.get("coins") or []
    # Prefer exact symbol matches first, then rank order.
    coins.sort(key=lambda c: (0 if (c.get("symbol") or "").upper() == q.upper() else 1,
                              c.get("market_cap_rank") or 10**9))
    for c in coins[:3]:
        cid = c.get("id")
        if not cid:
            continue
        try:
            det = fetch_coin_details(cid)
        except Exception:
            continue
        platforms = det.get("platforms") or {}
        addr = platforms.get("solana")
        if addr:
            return {
                "address": addr, "name": det.get("name") or c.get("name"),
                "symbol": (det.get("symbol") or c.get("symbol") or "?").upper(),
                "coingecko_coin_id": cid,
            }
    raise ValueError(f"No Solana token found for '{q}'. Try the full mint address.")


def _pool_row(p, mint_info_cache=None):
    a = p.get("attributes", {}) or {}
    rel = p.get("relationships", {}) or {}
    bt_id = (((rel.get("base_token") or {}).get("data") or {}).get("id") or "")
    qt_id = (((rel.get("quote_token") or {}).get("data") or {}).get("id") or "")
    base_addr = bt_id.split("_", 1)[1] if "_" in bt_id else bt_id
    quote_addr = qt_id.split("_", 1)[1] if "_" in qt_id else qt_id

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    row = {
        "pool_address": (p.get("id") or "").split("_", 1)[1] if "_" in (p.get("id") or "") else p.get("id"),
        "name": a.get("name"),
        "base_symbol": a.get("base_token_symbol"),
        "base_address": base_addr or None,
        "quote_symbol": a.get("quote_token_symbol"),
        "quote_address": quote_addr or None,
        "reserve_usd": num(a.get("reserve_in_usd")),
        "volume_24h_usd": num((a.get("volume_usd") or {}).get("h24")),
        "fdv_usd": num(a.get("fdv_usd")),
        "created_at": a.get("pool_created_at"),
        "price_change_24h_pct": num((a.get("price_change_percentage") or {}).get("h24")),
        "price_changes": {k: num(v) for k, v in (a.get("price_change_percentage") or {}).items()} if isinstance(a.get("price_change_percentage"), dict) else {},
        "mint_authority": None,
        "freeze_authority": None,
        "screen": "unknown",
    }
    # Authority screen on the base mint (cached per analyze-batch by caller dict).
    if base_addr and mint_info_cache is not None:
        if base_addr not in mint_info_cache:
            try:
                tinfo = fetch_token_info(base_addr)

                def _ret(v):
                    return True if str(v).lower() == "yes" else (False if str(v).lower() == "no" else None)

                mint_info_cache[base_addr] = (_ret(tinfo.get("mint_authority")), _ret(tinfo.get("freeze_authority")))
            except Exception:
                mint_info_cache[base_addr] = (None, None)
        ma, fa = mint_info_cache[base_addr]
        row["mint_authority"] = ma
        row["freeze_authority"] = fa
        if ma or fa:
            row["screen"] = "caution"
        elif ma is False and (row["reserve_usd"] or 0) >= 10_000:
            row["screen"] = "pass"
        else:
            row["screen"] = "caution"
    return row


def fetch_new_pools(limit=8):
    """Latest Solana pools, screened: deepest first, base-mint authority checked."""
    data = http_json(f"{GT_BASE}/networks/solana/new_pools?page=1")
    pools = data.get("data") or []

    def reserve(p):
        try:
            return float(p["attributes"]["reserve_in_usd"])
        except Exception:
            return 0.0

    pools = sorted(pools, key=reserve, reverse=True)[:limit]
    cache = {}
    return [_pool_row(p, cache) for p in pools]


def fetch_trending(limit=10):
    """Trending Solana pools right now (GeckoTerminal), deepest first."""
    data = http_json(f"{GT_BASE}/networks/solana/trending_pools?page=1")
    pools = data.get("data") or []

    def reserve(p):
        try:
            return float(p["attributes"]["reserve_in_usd"])
        except Exception:
            return 0.0

    pools = sorted(pools, key=reserve, reverse=True)[:limit]
    return [_pool_row(p, None) for p in pools]


def write_memo(r, out_dir):
    report = render_text(r)
    ts = r["generated_at"]
    memo_md = (
        f"# Due-diligence memo — {r['name']} ({r['symbol']})\n\n"
        f"- Generated: {ts}\n- Mint: `{r['address']}`\n\n```text\n{report}\n```\n\n"
        "Sources: CoinGecko/GeckoTerminal live API (`/api/v2/networks/solana/tokens/{address}`, "
        "`.../pools`), CoinGecko `simple/price`, GeckoTerminal token info. "
        "Every figure above came from those calls at run time — nothing from memory.\n\n"
        "_Research memo only, not financial advice._\n"
    )
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "memo.md"), "w") as f:
        f.write(memo_md)

    rows_data = [
        ("Token", f"{r['name']} ({r['symbol']})"), ("Mint", r["address"]),
        ("Price (live)", fmt_usd(r["price_usd"]) if r["price_usd"] is not None else "n/a"),
        ("24h change", f"{r['change_24h_pct']:+.2f}%" if r["change_24h_pct"] is not None else "n/a"),
        ("FDV", fmt_usd(r["fdv_usd"])), ("Market cap", fmt_usd(r["market_cap_usd"])),
        ("Volume 24h", fmt_usd(r["volume_24h_usd"])),
        ("Top pool", f"{(r['top_pool'] or {}).get('name','?')} — reserve {fmt_usd((r['top_pool'] or {}).get('reserve_usd'))}"),
        ("Mint authority", str(r["mint_authority"] or "none (revoked)")),
        ("Freeze authority", str(r["freeze_authority"] or "none (revoked)")),
    ]
    rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{html.escape(v)}</td></tr>" for k, v in rows_data)
    flag_rows = "".join(f"<li><b>[{lvl}]</b> {html.escape(t)}</li>" for lvl, t in r["flags"])
    color = {"HIGH RISK": "#ff3b30", "MEDIUM RISK": "#ff9f0a", "LOWER RISK": "#30d158"}[r["verdict"]]
    memo_html = f"""<!doctype html><html><head><meta charset="utf-8"><title>Memo — {html.escape(r['symbol'])}</title>
<style>body{{background:#050505;color:#e8e8e8;font-family:ui-monospace,Menlo,monospace;padding:32px}}
h1{{color:#ff2a1f;letter-spacing:2px}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #333;padding:8px 12px;text-align:left}}td:first-child{{color:#9a9a9a;width:34%}}
.verdict{{font-size:28px;color:{color};border:2px solid {color};padding:12px;margin:16px 0}}
.src{{color:#777;font-size:12px}}</style></head><body>
<h1>LONG TAIL // DUE-DILIGENCE MEMO</h1>
<div class="verdict">VERDICT: {r['verdict']}</div>
<table>{rows}</table>
<h2 style="color:#ff2a1f">Risk flags</h2><ul>{flag_rows}</ul>
<p class="src">Generated {ts} · Sources: CoinGecko/GeckoTerminal live API. Research memo only — not financial advice.</p>
</body></html>"""
    with open(os.path.join(out_dir, "memo.html"), "w") as f:
        f.write(memo_html)


def main():
    ap = argparse.ArgumentParser(description="Solana token due-diligence agent (CoinGecko live data)")
    ap.add_argument("address", nargs="?", default=DEFAULT_MINT, help="Solana mint/token address")
    ap.add_argument("--out-dir", default=".", help="where to write memo.md / memo.html")
    args = ap.parse_args()

    print("=" * 64)
    print(" LONG TAIL // TOKEN DUE-DILIGENCE AGENT")
    print(" Querying live CoinGecko (GeckoTerminal) ...")
    print("=" * 64)
    r = analyze(args.address)
    print(render_text(r))
    write_memo(r, args.out_dir)
    print(f"\nWrote memo.md and memo.html to {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
