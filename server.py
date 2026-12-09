#!/usr/bin/env python3
"""Long Tail web app — paste a Solana mint, get a live CoinGecko-backed memo.

Run:  python3 server.py [--port 8787]
Then open http://127.0.0.1:8787/
Stdlib only. All market figures are fetched live per request via agent.analyze().
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import analyze, fetch_price, DEFAULT_MINT

_cache = {}

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long Tail — Solana token due-diligence</title>
<style>
  :root{
    --bg:#f4f6f8; --surface:#ffffff; --ink:#101828; --muted:#5b6b7c;
    --line:#dde4ea; --accent:#0f766e; --accent-dark:#115e59;
    --ok:#12805c; --ok-bg:#e6f4ef; --warn:#b54708; --warn-bg:#fdf0e2;
    --bad:#b42318; --bad-bg:#fdecea; --radius:14px;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
    font-size:15px;line-height:1.5;-webkit-font-smoothing:antialiased}
  .topbar{background:var(--surface);border-bottom:1px solid var(--line)}
  .topbar-in{max-width:1040px;margin:0 auto;padding:16px 24px;display:flex;justify-content:space-between;align-items:baseline;gap:16px}
  .brand{font-size:22px;font-weight:800;letter-spacing:-0.02em}
  .brand span{color:var(--accent)}
  .topbar .src-note{font-size:13px;color:var(--muted)}
  main{max-width:1040px;margin:0 auto;padding:36px 24px 64px}
  h1{font-size:34px;line-height:1.15;letter-spacing:-0.02em;margin:0 0 10px;max-width:22ch}
  .lede{color:var(--muted);margin:0 0 28px;max-width:62ch}
  .search{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:22px}
  label{display:block;font-weight:600;margin-bottom:8px}
  .row{display:flex;gap:10px;flex-wrap:wrap}
  input{flex:1 1 420px;background:#fff;border:1px solid #c4cfda;border-radius:10px;
    padding:13px 14px;font:inherit;font-variant-numeric:tabular-nums;color:var(--ink)}
  input:focus{outline:2px solid var(--accent);outline-offset:1px;border-color:transparent}
  button.primary{background:var(--accent);color:#fff;border:0;border-radius:10px;
    padding:13px 26px;font:inherit;font-weight:700;cursor:pointer;
    transition:background-color .18s cubic-bezier(0.22,1,0.36,1),transform .18s cubic-bezier(0.22,1,0.36,1)}
  button.primary:hover{background:var(--accent-dark)}
  button.primary:disabled{opacity:.55;cursor:wait}
  .presets{margin-top:12px;font-size:13px;color:var(--muted)}
  .presets button{background:none;border:0;color:var(--accent);font:inherit;font-weight:600;cursor:pointer;padding:2px 4px}
  .presets button:hover{text-decoration:underline}
  #status{color:var(--bad);margin:16px 2px 0;min-height:1.4em;font-weight:600}
  #status:empty{margin:0}
  .result{margin-top:28px;opacity:0;transform:translateY(8px);
    transition:opacity .24s cubic-bezier(0.22,1,0.36,1),transform .24s cubic-bezier(0.22,1,0.36,1)}
  .result.show{opacity:1;transform:none}
  .token-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 18px;background:var(--surface);
    border:1px solid var(--line);border-bottom:0;border-radius:var(--radius) var(--radius) 0 0;padding:24px 28px 8px}
  .token-name{font-size:28px;font-weight:800;letter-spacing:-0.02em}
  .token-sym{color:var(--muted);font-weight:600}
  .price{margin-left:auto;font-size:28px;font-weight:800;font-variant-numeric:tabular-nums}
  .chg{font-weight:700;font-variant-numeric:tabular-nums}
  .chg.up{color:var(--ok)} .chg.down{color:var(--bad)} .chg.na{color:var(--muted);font-weight:500}
  .mint-line{padding:0 28px 20px;background:var(--surface);color:var(--muted);font-size:13px;word-break:break-all}
  .verdict{border-radius:var(--radius);padding:22px 28px;margin:18px 0}
  .verdict .v-word{font-size:30px;font-weight:800;letter-spacing:-0.02em;line-height:1.15}
  .verdict .v-sum{margin-top:6px}
  .verdict.ok{background:var(--ok-bg);color:#0b4f39}
  .verdict.warn{background:var(--warn-bg);color:#7a2e04}
  .verdict.bad{background:var(--bad-bg);color:#7a1a12}
  section.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:24px 28px;margin:18px 0}
  h2{font-size:19px;margin:0 0 16px;letter-spacing:-0.01em}
  .stats{display:grid;grid-template-columns:repeat(5,1fr);gap:0}
  .stat{padding:4px 18px;border-left:1px solid var(--line)}
  .stat:first-child{border-left:0;padding-left:0}
  .stat .k{font-size:13px;color:var(--muted);margin-bottom:4px}
  .stat .v{font-size:19px;font-weight:700;font-variant-numeric:tabular-nums}
  .auth-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:14px 0;border-top:1px solid var(--line)}
  .auth-row:first-of-type{border-top:0}
  .auth-name{font-weight:700;min-width:170px}
  .pill{display:inline-flex;align-items:center;gap:7px;font-size:13px;font-weight:700;
    padding:4px 12px;border-radius:999px}
  .pill::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
  .pill.ok{background:var(--ok-bg);color:var(--ok)}
  .pill.bad{background:var(--bad-bg);color:var(--bad)}
  .addr{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;color:var(--muted);word-break:break-all}
  ul.flags{margin:0;padding-left:22px}
  ul.flags li{margin:8px 0}
  .tag{font-weight:800;font-size:13px}
  .tag.HIGH{color:var(--bad)} .tag.MEDIUM{color:var(--warn)} .tag.LOW{color:var(--ok)}
  .warnings{background:var(--warn-bg);border-radius:var(--radius);padding:16px 24px;color:#7a2e04}
  .warnings ul{margin:8px 0;padding-left:20px}
  footer{color:var(--muted);font-size:13px;margin-top:26px}
  footer a{color:var(--accent)}
  button.ghost{background:transparent;color:var(--accent);border:1.5px solid var(--accent);
    border-radius:10px;padding:13px 20px;font:inherit;font-weight:700;cursor:pointer;
    transition:background-color .18s cubic-bezier(0.22,1,0.36,1)}
  button.ghost:hover{background:#e6f4ef}
  button.ghost.on{background:var(--accent);color:#fff}
  .chart svg{width:100%;height:auto;display:block}
  .chart-cap{display:flex;justify-content:space-between;color:var(--muted);font-size:13px;margin-top:8px;font-variant-numeric:tabular-nums}
  .score-row{display:grid;grid-template-columns:170px 1fr 44px;align-items:center;gap:14px;padding:9px 0;border-top:1px solid var(--line)}
  .score-row:first-of-type{border-top:0}
  .score-name{font-weight:600}
  .bar{height:10px;background:#e8edf2;border-radius:999px;overflow:hidden}
  .bar>i{display:block;height:100%;border-radius:999px}
  .score-num{font-weight:800;text-align:right;font-variant-numeric:tabular-nums}
  .watch-live{color:var(--muted);font-size:13px;margin-top:10px;min-height:1.3em}
  .watch-live.alert{color:var(--warn);font-weight:700}
  @media (max-width:760px){
    .stats{grid-template-columns:repeat(2,1fr)}
    .stat{border-left:0;padding:10px 0}
    .price{margin-left:0}
    .row{flex-direction:column}
    button.primary{width:100%}
  }
  @media (prefers-reduced-motion: reduce){
    *{transition:none !important}
  }
</style></head><body>
<header class="topbar"><div class="topbar-in">
  <div class="brand">Long<span>Tail</span></div>
  <div class="src-note">Live data · CoinGecko API</div>
</div></header>
<main>
  <h1>Is this Solana token safe to research?</h1>
  <p class="lede">Paste a mint address and get a sourced diligence memo in seconds: price, liquidity, and the authorities that can still change the token after you buy it.</p>

  <div class="search">
    <form id="f">
      <label for="addr">Solana mint address</label>
      <div class="row">
        <input id="addr" value="__DEFAULT_MINT__" spellcheck="false" autocomplete="off">
        <button class="primary" id="go" type="submit">Analyze token</button>
        <button class="ghost" id="watch" type="button">Watch price</button>
      </div>
    </form>
    <div class="watch-live" id="watch-status"></div>
    <div class="presets">Try:
      <button type="button" data-a="So11111111111111111111111111111111111111112">Wrapped SOL</button>
      <button type="button" data-a="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v">USDC</button>
    </div>
    <div id="status" role="status"></div>
  </div>

  <div id="out"></div>
</main>
<script>
const $ = id => document.getElementById(id);
const fmt = v => v == null ? 'n/a' :
  v >= 1e9 ? '$' + (v/1e9).toFixed(2) + 'B' :
  v >= 1e6 ? '$' + (v/1e6).toFixed(2) + 'M' :
  v >= 1e3 ? '$' + (v/1e3).toFixed(1) + 'K' :
  v >= 1 ? '$' + v.toFixed(2) : '$' + v.toFixed(4);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const shortAddr = a => a ? (a.length > 14 ? a.slice(0, 8) + '…' + a.slice(-4) : a) : '';

function verdictSummary(r){
  const top = r.top_pool || {};
  if (r.verdict === 'HIGH RISK')
    return 'Mint and/or freeze authority is still retained, so supply or balances can change after purchase. Treat issuer control as a live risk.';
  if (r.verdict === 'MEDIUM RISK')
    return 'Authorities look contained, but market conditions around this token need a closer look before acting.';
  return 'Mint and freeze authorities are revoked' + (top.reserve_usd ? ' and the top pool holds ' + fmt(top.reserve_usd) + ' in liquidity.' : '.') + ' Still do your own research before buying.';
}

function chartSvg(r){
  const s = r.chart_series || [];
  if (s.length < 2) return '';
  const min = Math.min(...s), max = Math.max(...s), range = (max - min) || 1;
  const pts = s.map((v, i) => (8 + i * (624 / (s.length - 1))).toFixed(1) + ',' + (172 - (v - min) / range * 164).toFixed(1)).join(' ');
  const chg = r.chart_change_pct;
  return '<section class="panel chart"><h2>Price history (7 days, hourly)</h2>' +
    '<svg viewBox="0 0 640 180" role="img" aria-label="7 day price chart">' +
    '<polygon fill="rgba(15,118,110,0.12)" points="' + pts + ' 632,180 8,180"/>' +
    '<polyline fill="none" stroke="#0f766e" stroke-width="2.5" points="' + pts + '"/></svg>' +
    '<div class="chart-cap"><span>' + fmt(s[0]) + '</span><span>' +
    (chg == null ? '' : (chg >= 0 ? '+' : '') + chg.toFixed(2) + '% over chart window') +
    '</span><span>' + fmt(s[s.length - 1]) + '</span></div>' +
    '<p style="color:var(--muted);font-size:13px;margin:8px 0 0">Source: GeckoTerminal pool OHLCV' +
    (r.chart_pool ? ' · ' + esc(r.chart_pool) : '') + '</p></section>';
}

function scoresHtml(r){
  const sc = r.scores || {};
  const rows = [['Liquidity', sc.liquidity], ['Authority safety', sc.authority], ['Volatility calm', sc.volatility]];
  if (!rows.some(([, v]) => v != null)) return '';
  const color = v => v == null ? '#c4cfda' : v >= 70 ? 'var(--ok)' : v >= 40 ? 'var(--warn)' : 'var(--bad)';
  return '<section class="panel"><h2>Risk scorecard</h2>' + rows.map(([name, v]) =>
    '<div class="score-row"><span class="score-name">' + name + '</span>' +
    '<span class="bar"><i style="width:' + (v == null ? 0 : v) + '%;background:' + color(v) + '"></i></span>' +
    '<span class="score-num">' + (v == null ? 'n/a' : v) + '</span></div>').join('') + '</section>';
}

function authRow(label, addr){
  const ok = !addr;
  return '<div class="auth-row"><span class="auth-name">' + label + '</span>' +
    '<span class="pill ' + (ok ? 'ok' : 'bad') + '">' + (ok ? 'Revoked' : 'Retained') + '</span>' +
    (addr ? '<span class="addr" title="' + esc(addr) + '">' + esc(shortAddr(addr)) + '</span>' : '') + '</div>';
}

async function run(address){
  $('go').disabled = true;
  $('go').textContent = 'Analyzing…';
  $('status').textContent = 'Querying live CoinGecko (GeckoTerminal) and Solana RPC…';
  $('out').innerHTML = '';
  try{
    const res = await fetch('/api/analyze', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({address})});
    const r = await res.json();
    if(!res.ok) throw new Error(r.error || ('HTTP ' + res.status));
    currentCgId = r.coingecko_coin_id || null; watchBase = null;
    $('status').textContent = '';
    const top = r.top_pool || {};
    const vCls = r.verdict === 'HIGH RISK' ? 'bad' : r.verdict === 'MEDIUM RISK' ? 'warn' : 'ok';
    const vWord = r.verdict === 'HIGH RISK' ? 'High risk' : r.verdict === 'MEDIUM RISK' ? 'Medium risk' : 'Lower risk';
    const chg = r.change_24h_pct;
    const chgHtml = chg == null ? '<span class="chg na">24h n/a</span>'
      : '<span class="chg ' + (chg >= 0 ? 'up' : 'down') + '">' + (chg >= 0 ? '+' : '') + chg.toFixed(2) + '% (24h)</span>';
    const stats = [
      ['Fully diluted value', fmt(r.fdv_usd)],
      ['Market cap', fmt(r.market_cap_usd)],
      ['Volume (24h)', fmt(r.volume_24h_usd)],
      ['Top pool reserve', fmt(top.reserve_usd)],
      ['Decimals', r.decimals == null ? 'n/a' : r.decimals],
    ];
    const links = [];
    if (r.coingecko_coin_id) links.push('<a href="https://www.coingecko.com/en/coins/' + r.coingecko_coin_id + '" target="_blank" rel="noopener">CoinGecko coin page</a>');
    links.push('<a href="https://www.geckoterminal.com/solana/tokens/' + r.address + '" target="_blank" rel="noopener">GeckoTerminal token</a>');
    links.push('<a href="https://solscan.io/token/' + r.address + '" target="_blank" rel="noopener">Solscan mint</a>');
    $('out').innerHTML =
      '<div class="result show">' +
      '<div class="token-head"><span class="token-name">' + esc(r.name) + '</span><span class="token-sym">' + esc(r.symbol) + '</span>' +
        '<span class="price">' + fmt(r.price_usd) + '</span>' + chgHtml + '</div>' +
      '<div class="mint-line">Mint ' + esc(r.address) + (r.categories && r.categories.length ? '<br>Categories: ' + esc(r.categories.join(' · ')) : '') + '</div>' +
      '<div class="verdict ' + vCls + '"><div class="v-word">Verdict: ' + vWord + '</div><div class="v-sum">' + verdictSummary(r) + '</div></div>' +
      '<section class="panel"><h2>Market snapshot</h2><div class="stats">' +
        stats.map(([k,v]) => '<div class="stat"><div class="k">' + k + '</div><div class="v">' + v + '</div></div>').join('') +
      '</div>' +
      (top.name ? '<p style="color:var(--muted);margin:14px 0 0">Top pool: ' + esc(top.name) + (top.dex ? ' · ' + esc(top.dex) : '') + '</p>' : '') +
      '</section>' +
      chartSvg(r) + scoresHtml(r) +
      '<section class="panel"><h2>Token authorities</h2>' +
        authRow('Mint authority', r.mint_authority) +
        authRow('Freeze authority', r.freeze_authority) +
      '</section>' +
      '<section class="panel"><h2>Risk flags</h2><ul class="flags">' +
        r.flags.map(f => '<li><span class="tag ' + f[0] + '">[' + f[0] + ']</span> ' + esc(f[1]) + '</li>').join('') +
      '</ul></section>' +
      (r.errors.length ? '<div class="warnings"><b>Data warnings</b><ul>' + r.errors.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul></div>' : '') +
      '<footer>Generated ' + esc(r.generated_at) + ' · Sources: ' + links.join(' · ') +
      ' · Market data: CoinGecko API · Research only, not financial advice.</footer>' +
      '</div>';
  }catch(e){
    $('status').textContent = 'Error: ' + e.message;
  }finally{
    $('go').disabled = false;
    $('go').textContent = 'Analyze token';
  }
}
let currentCgId = null, watchTimer = null, watchBase = null;
$('watch').addEventListener('click', () => {
  const btn = $('watch');
  if (watchTimer) {
    clearInterval(watchTimer); watchTimer = null; watchBase = null;
    btn.textContent = 'Watch price'; btn.classList.remove('on');
    $('watch-status').textContent = ''; $('watch-status').classList.remove('alert');
    return;
  }
  if (!currentCgId) { $('watch-status').textContent = 'Run an analysis first, then start watching its price.'; return; }
  btn.textContent = 'Stop watching'; btn.classList.add('on');
  const poll = async () => {
    try {
      const d = await (await fetch('/api/price?ids=' + encodeURIComponent(currentCgId))).json();
      const p = d[currentCgId] && d[currentCgId].usd;
      if (p == null) return;
      if (watchBase == null) { watchBase = p; $('watch-status').textContent = 'Watching live price · baseline $' + p.toFixed(4); return; }
      const delta = (p / watchBase - 1) * 100;
      const el = $('watch-status');
      el.textContent = 'Live $' + p.toFixed(4) + ' · ' + (delta >= 0 ? '+' : '') + delta.toFixed(2) + '% since watch started';
      el.classList.toggle('alert', Math.abs(delta) >= 1);
    } catch (e) { /* next poll retries */ }
  };
  poll();
  watchTimer = setInterval(poll, 15000);
});
$('f').addEventListener('submit', ev => { ev.preventDefault(); run($('addr').value.trim()); });
document.querySelectorAll('.presets button').forEach(b => b.addEventListener('click', () => { $('addr').value = b.dataset.a; run(b.dataset.a); }));
run('__DEFAULT_MINT__');
</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.replace("__DEFAULT_MINT__", DEFAULT_MINT).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            self._json(200, {"ok": True})
        elif self.path.startswith("/api/price"):
            self._price()
        else:
            self._json(404, {"error": "not found"})

    def _price(self):
        import re
        from urllib.parse import parse_qs, urlparse

        ids = (parse_qs(urlparse(self.path).query).get("ids") or [""])[0]
        if not re.fullmatch(r"[a-z0-9-]{1,64}", ids or ""):
            self._json(400, {"error": "invalid ids"})
            return
        try:
            self._json(200, fetch_price(ids))
        except Exception as e:
            self._json(502, {"error": str(e)})

    def do_POST(self):
        if self.path != "/api/analyze":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode() or "{}")
            address = (payload.get("address") or "").strip() or DEFAULT_MINT
            now = time.time()
            hit = _cache.get(address)
            if hit and now - hit[0] < 60:
                self._json(200, hit[1])
                return
            result = analyze(address)
            _cache[address] = (now, result)
            self._json(200, result)
        except Exception as e:
            self._json(500, {"error": str(e)})

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Long Tail app on http://{args.host}:{args.port}/")
    srv.serve_forever()


if __name__ == "__main__":
    main()
