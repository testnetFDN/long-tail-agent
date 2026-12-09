#!/usr/bin/env python3
"""Long Tail — Solana token due-diligence agent (library + CLI).

Fetches LIVE data only:
  - CoinGecko / GeckoTerminal (token, pools, price, FDV, volume)
  - CoinGecko public API (simple/price by coingecko id, when available)
  - Solana RPC getAccountInfo (mint authority, freeze authority, supply)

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
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={**UA, **(headers or {})})
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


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


def fetch_ohlcv(pool_address):
    """Hourly OHLCV closes (USD) for a GeckoTerminal pool (keyless route)."""
    base = f"{GT_BASE}/networks/solana/pools/{pool_address}/ohlcv/hour"
    try:
        data = http_json(f"{base}?currency=usd&limit=168")
    except Exception:
        data = http_json(f"{base}?limit=168")
    rows = (data.get("data") or {}).get("attributes", {}).get("ohlcv_list") or []
    # GT returns newest first; reverse to chronological.
    rows = list(reversed(rows))
    closes = []
    for r in rows:
        try:
            closes.append(float(r[4]))
        except Exception:
            continue
    return closes


def fetch_coin_details(coin_id):
    qs = urllib.parse.urlencode({
        "localization": "false", "tickers": "false", "market_data": "false",
        "community_data": "false", "developer_data": "false",
    })
    return http_json(f"{CG_BASE}/coins/{coin_id}?{qs}", headers=cg_headers())


def fetch_mint_info(address):
    body = {
        "jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
        "params": [address, {"encoding": "jsonParsed"}],
    }
    return http_json(SOLANA_RPC, method="POST", body=body)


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
    cg_id = (((token_data.get("relationships") or {}).get("coingecko_coin_id") or {}).get("data") or {}).get("id")
    if cg_id:
        try:
            price_data = fetch_price(cg_id)
        except Exception as e:
            errors.append(f"CoinGecko simple/price failed: {e}")
    try:
        mint_info = fetch_mint_info(address)
    except Exception as e:
        errors.append(f"Solana RPC failed: {e}")

    pools = pools_data.get("data", []) if isinstance(pools_data, dict) else []

    def reserve(p):
        try:
            return float(p["attributes"]["reserve_in_usd"])
        except Exception:
            return 0.0

    pools_sorted = sorted(pools, key=reserve, reverse=True)
    top = pools_sorted[0]["attributes"] if pools_sorted else {}

    parsed = (((mint_info.get("result") or {}).get("value") or {}).get("data") or {}).get("parsed") or {}
    info = parsed.get("info", {}) if isinstance(parsed, dict) else {}
    mint_auth = info.get("mintAuthority")
    freeze_auth = info.get("freezeAuthority")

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
    if chart_pool_addr:
        try:
            closes = fetch_ohlcv(chart_pool_addr)
        except Exception as e:
            errors.append(f"GeckoTerminal OHLCV failed: {e}")
    coin_details = {}
    if cg_id:
        try:
            coin_details = fetch_coin_details(cg_id)
        except Exception as e:
            errors.append(f"CoinGecko coin details failed: {e}")
    categories = coin_details.get("categories") or []
    homepage = (((coin_details.get("links") or {}).get("homepage") or [None])[0])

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
    if not flags:
        flags.append(["LOW", "No authority/liquidity red flags in the live data fetched."])

    levels = [f[0] for f in flags]
    verdict = "HIGH RISK" if "HIGH" in levels else ("MEDIUM RISK" if "MEDIUM" in levels else "LOWER RISK")

    import math
    import statistics
    try:
        liq_score = max(0, min(100, round((math.log10(max(float(reserve_top), 1.0)) - 3) / 6 * 100))) if reserve_top is not None else 0
    except Exception:
        liq_score = 0
    if mint_auth and freeze_auth:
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

    name = attrs.get("name", "?")
    symbol = attrs.get("symbol", "?")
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
        "scores": {"liquidity": liq_score, "authority": auth_score, "volatility": vol_score},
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


def write_memo(r, out_dir):
    report = render_text(r)
    ts = r["generated_at"]
    memo_md = (
        f"# Due-diligence memo — {r['name']} ({r['symbol']})\n\n"
        f"- Generated: {ts}\n- Mint: `{r['address']}`\n\n```text\n{report}\n```\n\n"
        "Sources: CoinGecko/GeckoTerminal live API (`/api/v2/networks/solana/tokens/{address}`, "
        "`.../pools`), CoinGecko `simple/price`, Solana RPC `getAccountInfo` (jsonParsed). "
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
<p class="src">Generated {ts} · Sources: CoinGecko/GeckoTerminal live API + Solana RPC getAccountInfo. Research memo only — not financial advice.</p>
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
    print(" Querying live CoinGecko (GeckoTerminal) + Solana RPC ...")
    print("=" * 64)
    r = analyze(args.address)
    print(render_text(r))
    write_memo(r, args.out_dir)
    print(f"\nWrote memo.md and memo.html to {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
