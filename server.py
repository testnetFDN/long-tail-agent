#!/usr/bin/env python3
"""Long Tail web app — multi-view Solana diligence terminal.

Views: Dashboard · Due Diligence · New Pool Scout · Trending · Watchlist
Run:  python3 server.py [--port 8787]  →  http://127.0.0.1:8787/
Stdlib only. All market figures are fetched live per request via agent.py.
"""
import argparse
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from agent import (
    analyze, fetch_candles, fetch_coin_details, fetch_global, fetch_market,
    fetch_market_chart, fetch_new_pools, fetch_pool_trades, fetch_price,
    fetch_sol_overview, fetch_trending, resolve_ticker, DEFAULT_MINT,
)

_cache = {}


def cached(key, producer, ttl=60):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = producer()
    _cache[key] = (now, val)
    return val


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Long Tail — Solana risk terminal</title>
<style>
  :root{
    --bg:#eef1f4; --surface:#ffffff; --surface2:#f7f9fb; --raise:#ffffff;
    --line:#dde4ea; --ink:#101828; --muted:#5b6b7c;
    --accent:#0f766e; --ok:#0e7a5f; --ok-bg:#e6f4ef;
    --warn:#b54708; --warn-bg:#fdf0e2;
    --bad:#b42318; --bad-bg:#fdecea;
    --radius:16px;
  }
  *{box-sizing:border-box}
  body{margin:0;background-color:var(--bg);background-image:linear-gradient(rgba(16,24,40,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(16,24,40,.04) 1px,transparent 1px);background-size:44px 44px;
    color:var(--ink);
    font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
    font-size:15px;line-height:1.5;-webkit-font-smoothing:antialiased}
  .shell{display:grid;grid-template-columns:248px minmax(0,1fr);min-height:100vh}
  aside.sidebar{background:#ffffff;border-right:1px solid var(--line);
    padding:22px 16px;display:flex;flex-direction:column;gap:6px;position:sticky;top:0;height:100vh}
  .brand{display:flex;align-items:center;gap:11px;font-size:21px;font-weight:800;letter-spacing:-0.02em;padding:2px 8px 20px}
  .brand .mark{width:32px;height:32px;border-radius:9px;background:var(--accent);color:#ffffff;
    display:inline-flex;align-items:center;justify-content:center;font-size:17px;font-weight:900}
  .brand span{color:var(--accent)}
  .navbtn{display:flex;align-items:center;gap:11px;width:100%;text-align:left;background:transparent;border:0;
    color:var(--muted);padding:11px 12px;border-radius:10px;font:inherit;font-weight:600;cursor:pointer;
    transition:background-color .18s cubic-bezier(0.22,1,0.36,1),color .18s cubic-bezier(0.22,1,0.36,1)}
  .navbtn svg{width:18px;height:18px;flex:0 0 18px}
  .navbtn:hover{color:var(--ink)}
  .navbtn.active{background:rgba(15,118,110,.12);color:var(--ink)}
  .side-mini{margin-top:auto;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px}
  .side-mini .k{font-size:13px;color:var(--muted)}
  .side-mini .v{font-size:21px;font-weight:800;font-variant-numeric:tabular-nums;margin:2px 0}
  .side-mini .s{font-size:12.5px;color:var(--muted)}
  .side-note{font-size:12px;color:var(--muted);padding:12px 8px 0}
  main{padding:26px 30px 64px;max-width:1220px;width:100%;margin:0 auto;min-width:0}
  .toprow{display:flex;justify-content:space-between;align-items:flex-end;gap:18px;flex-wrap:wrap;margin-bottom:22px}
  .toprow h1{font-size:30px;line-height:1.15;letter-spacing:-0.02em;margin:0}
  .toprow .sub{color:var(--muted);margin-top:5px}
  .clock{text-align:right}
  .clock .t{font-size:20px;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:.02em}
  .clock .z{font-size:12.5px;color:var(--muted)}
  .view{display:none}
  .view.active{display:block}
  .lede{color:var(--muted);margin:0 0 24px;max-width:68ch}
  .panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:24px 28px;box-shadow:0 1px 2px rgba(16,24,40,.05),0 10px 28px rgba(16,24,40,.05)}
  .cards{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:18px}
  .card{background:var(--surface);box-shadow:0 1px 2px rgba(16,24,40,.05),0 10px 28px rgba(16,24,40,.05);border:1px solid var(--line);border-radius:var(--radius);padding:18px 20px}
  .card .k{font-size:13px;color:var(--muted);margin-bottom:5px}
  .card .v{font-size:24px;font-weight:800;letter-spacing:-0.01em;font-variant-numeric:tabular-nums}
  .card .s{font-size:13px;color:var(--muted);margin-top:3px}
  .card svg{width:100%;height:44px;display:block;margin-top:10px}
  .two{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}
  h2{font-size:18px;margin:0 0 14px;letter-spacing:-0.01em}
  .rowlink{display:flex;align-items:center;gap:14px;width:100%;text-align:left;background:none;border:0;
    border-top:1px solid var(--line);color:var(--ink);font:inherit;padding:13px 6px;cursor:pointer;border-radius:8px}
  .rowlink:first-of-type{border-top:0}
  .rowlink:hover{background:var(--surface2)}
  .rowlink .nm{font-weight:700}
  .rowlink .sub{color:var(--muted);font-size:13px}
  .rowlink .end{margin-left:auto;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
  .rank{width:26px;flex:0 0 26px;text-align:center;color:var(--muted);font-weight:800}
  .up{color:var(--ok);font-weight:700} .down{color:var(--bad);font-weight:700}
  .pill{display:inline-flex;align-items:center;gap:7px;font-size:12px;font-weight:700;padding:3px 11px;border-radius:999px;white-space:nowrap}
  .pill::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
  .pill.ok{background:var(--ok-bg);color:var(--ok)}
  .pill.bad{background:var(--bad-bg);color:var(--bad)}
  .pill.warn{background:var(--warn-bg);color:var(--warn)}
  .search{margin-bottom:20px}
  label{display:block;font-weight:700;margin-bottom:9px}
  .row{display:flex;gap:10px;flex-wrap:wrap}
  input{flex:1 1 420px;background:#ffffff;border:1px solid var(--line);border-radius:11px;
    padding:14px 16px;font:inherit;color:var(--ink);font-variant-numeric:tabular-nums}
  input:focus{outline:2px solid var(--accent);outline-offset:1px;border-color:transparent}
  button.primary{background:var(--accent);color:#ffffff;border:0;border-radius:11px;
    padding:14px 26px;font:inherit;font-weight:800;cursor:pointer;
    transition:background-color .18s cubic-bezier(0.22,1,0.36,1),transform .18s cubic-bezier(0.22,1,0.36,1)}
  button.primary:hover{background:#4ad6a5}
  button.primary:active{transform:translateY(1px)}
  button.primary:disabled{opacity:.55;cursor:wait}
  button.ghost{background:transparent;color:var(--accent);border:1.5px solid var(--accent);
    border-radius:11px;padding:13px 20px;font:inherit;font-weight:700;cursor:pointer;
    transition:background-color .18s cubic-bezier(0.22,1,0.36,1)}
  button.ghost:hover{background:#e6f4ef}
  button.ghost.on{background:var(--accent);color:#ffffff}
  .presets{margin-top:12px;font-size:13px;color:var(--muted)}
  .presets button{background:none;border:0;color:var(--accent);font:inherit;font-weight:700;cursor:pointer;padding:2px 4px}
  .presets button:hover{text-decoration:underline}
  #history{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
  .hchip{background:#ffffff;border:1px solid var(--line);color:var(--muted);border-radius:999px;
    padding:5px 13px;font:inherit;font-size:13px;cursor:pointer}
  .hchip:hover{color:var(--ink);border-color:var(--accent)}
  #status{color:#ff9a93;margin:14px 2px 0;min-height:1.4em;font-weight:600}
  #status:empty{margin:0}
  .watch-live{color:var(--muted);font-size:13px;margin-top:8px;min-height:1.3em}
  .watch-live.alert{color:var(--warn);font-weight:700}
  .result{opacity:0;transform:translateY(10px);
    transition:opacity .28s cubic-bezier(0.22,1,0.36,1),transform .28s cubic-bezier(0.22,1,0.36,1)}
  .result.show{opacity:1;transform:none}
  .token-head{display:flex;flex-wrap:wrap;align-items:center;gap:16px;padding:6px 2px 0}
  .coin{width:58px;height:58px;flex:0 0 58px;border-radius:50%;background:#e6f4ef;color:var(--accent);
    display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:900;
    border:1px solid rgba(15,118,110,.35)}
  .token-name{font-size:29px;font-weight:800;letter-spacing:-0.02em;line-height:1.15}
  .token-sym{color:var(--muted);font-weight:700;margin-left:8px}
  .mint-line{color:var(--muted);font-size:13px;word-break:break-all;margin-top:2px}
  .pricebox{margin-left:auto;text-align:right}
  .price{font-size:31px;font-weight:800;letter-spacing:-0.02em;font-variant-numeric:tabular-nums;line-height:1.1}
  .chg{font-weight:700;font-variant-numeric:tabular-nums}
  .chg.up{color:var(--ok)} .chg.down{color:var(--bad)} .chg.na{color:var(--muted);font-weight:500}
  .verdict{border-radius:var(--radius);padding:22px 26px;margin:20px 0;border:1px solid}
  .verdict .v-word{font-size:29px;font-weight:800;letter-spacing:-0.02em;line-height:1.15}
  .verdict .v-sum{margin-top:6px;max-width:72ch}
  .verdict.ok{background:var(--ok-bg);border-color:rgba(49,196,141,.45);color:#0b4f39}
  .verdict.warn{background:var(--warn-bg);border-color:rgba(232,163,61,.5);color:#7a2e04}
  .verdict.bad{background:var(--bad-bg);border-color:rgba(242,109,109,.5);color:#7a1a12}
  .cols{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;align-items:start}
  .col{display:flex;flex-direction:column;gap:18px;min-width:0}
  .chart svg{width:100%;height:auto;display:block}
  .chart-cap{display:flex;justify-content:space-between;color:var(--muted);font-size:13px;margin-top:8px;font-variant-numeric:tabular-nums}
  .stats{display:grid;grid-template-columns:repeat(3,1fr);gap:20px 24px}
  .stat .k{font-size:13px;color:var(--muted);margin-bottom:4px}
  .stat .v{font-size:20px;font-weight:750;font-variant-numeric:tabular-nums;letter-spacing:-0.01em}
  .gauge-wrap{display:block}
  .gauge-wrap>div:first-child{text-align:center}
  .gauge-num{font-size:34px;font-weight:900;text-align:center;font-variant-numeric:tabular-nums}
  .gauge-cap{text-align:center;color:var(--muted);font-size:12.5px;margin-top:-8px}
  .score-row{display:grid;grid-template-columns:118px 1fr 40px;align-items:center;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
  .score-row:first-of-type{border-top:0}
  .score-name{font-weight:600;font-size:14px}
  .bar{height:9px;background:#e3e9f0;border-radius:999px;overflow:hidden}
  .bar>i{display:block;height:100%;border-radius:999px;transition:width .5s cubic-bezier(0.22,1,0.36,1)}
  .score-num{font-weight:800;text-align:right;font-variant-numeric:tabular-nums}
  .auth-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:13px 0;border-top:1px solid var(--line)}
  .auth-row:first-of-type{border-top:0;padding-top:2px}
  .auth-name{font-weight:700;min-width:128px}
  .addr{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px;color:var(--muted);word-break:break-all}
  ul.flags{margin:0;padding-left:22px}
  ul.flags li{margin:8px 0}
  .tag{font-weight:800;font-size:13px}
  .tag.HIGH{color:var(--bad)} .tag.MEDIUM{color:var(--warn)} .tag.LOW{color:var(--ok)}
  .actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}
  .warnings{background:var(--warn-bg);border:1px solid rgba(232,163,61,.5);border-radius:var(--radius);padding:16px 24px;color:#7a2e04;margin-top:18px}
  .warnings ul{margin:8px 0;padding-left:20px}
  .poolcards{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
  .poolcard{background:var(--surface2);border:1px solid var(--line);border-radius:14px;padding:18px 20px;text-align:left;color:var(--ink);font:inherit;width:100%;cursor:pointer}
  .poolcard:hover{border-color:var(--accent)}
  .poolcard .nm{font-weight:800;font-size:17px}
  .poolcard .big{font-size:23px;font-weight:800;font-variant-numeric:tabular-nums;margin:8px 0 2px}
  .poolcard .sub{color:var(--muted);font-size:13px}
  .poolcard .foot{display:flex;justify-content:space-between;align-items:center;margin-top:12px;gap:10px}
  table{width:100%;border-collapse:collapse}
  th{color:var(--muted);font-weight:600;text-align:left;font-size:13px;padding:10px 12px;border-bottom:1px solid var(--line)}
  td{padding:12px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums;vertical-align:middle}
  tr:last-child td{border-bottom:0}
  .rm{background:none;border:0;color:var(--bad);font:inherit;font-weight:700;cursor:pointer}
  .empty{color:var(--muted);padding:18px 4px}
  footer{color:var(--muted);font-size:13px;margin-top:22px}
  footer a{color:var(--accent)}
  .tfbtn.tfon{border-color:var(--accent) !important;color:var(--accent) !important;background:rgba(15,118,110,.10)}
  .cand{cursor:pointer}
  .cand:hover{opacity:.72}
  .trade-row{display:grid;grid-template-columns:76px 70px 1fr auto;gap:10px;align-items:center;padding:9px 0;border-top:1px solid var(--line);font-variant-numeric:tabular-nums}
  .trade-row:first-of-type{border-top:0}
  .win-strip{display:flex;flex-wrap:wrap;gap:8px 22px;color:var(--muted);font-size:13px;margin-top:12px;font-variant-numeric:tabular-nums}
  .gstats{grid-template-columns:repeat(4,1fr)}
  @media (max-width:1000px){ .cols{grid-template-columns:1fr} .cards{grid-template-columns:repeat(2,1fr)} }
  @media (max-width:860px){
    .shell{grid-template-columns:1fr}
    aside.sidebar{position:sticky;top:0;z-index:60;height:auto;flex-direction:row;flex-wrap:wrap;align-items:center;padding:10px 14px;border-right:0;border-bottom:1px solid var(--line)}
    aside.sidebar.nav-open{box-shadow:0 18px 30px rgba(23,23,23,.14)}
    .brand{padding:0}
    aside.sidebar #menu-btn{display:inline-flex;align-items:center;gap:6px;margin-left:auto;background:#171717;color:#fff;border:0;border-radius:10px;padding:9px 14px;font:inherit;font-size:14px;font-weight:700;cursor:pointer}
    aside.sidebar .navbtn,aside.sidebar .navgroup,aside.sidebar .side-search,aside.sidebar .side-mini,aside.sidebar .side-note{display:none}
    aside.sidebar.nav-open .side-search{display:flex;flex:1 1 100%;margin:12px 0 2px}
    aside.sidebar.nav-open .navgroup{display:block;flex:1 1 100%;padding:12px 6px 6px}
    aside.sidebar.nav-open .navbtn{display:flex;width:100%;padding:13px 12px;border-radius:10px;animation:navdrop .18s ease both}
    aside.sidebar.nav-open .side-mini{display:block;flex:1 1 100%;margin-top:10px}
    @keyframes navdrop{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:none}}
    .kbd{display:none}
    main{padding:18px 14px 44px}
    .toprow h1{font-size:27px}
    .two{grid-template-columns:1fr}
    .poolcards{grid-template-columns:1fr}
    .pricebox{margin-left:0;text-align:left;width:100%}
  }
  @media (max-width:560px){
    .stats{grid-template-columns:repeat(2,1fr)}
    .gstats{grid-template-columns:repeat(2,1fr)}
    .cards{grid-template-columns:1fr}
    .row{flex-direction:column}
    button.primary,button.ghost{width:100%}
    .cmdbar{flex-wrap:wrap;padding:10px}
    .cmdbar input{flex:1 1 100%}
    .cmdbar button.primary{flex:1 1 100%}
    .toprow{flex-wrap:wrap}
    .clock{text-align:left}
    .trade-row{grid-template-columns:58px 54px 1fr auto;font-size:13px;gap:7px}
    #trend-list table,#wl-body table{display:block;overflow-x:auto}
    .token-name{font-size:24px}
    .verdict .v-word{font-size:22px}
    main{padding:16px 12px 44px}
    .gauge-wrap{grid-template-columns:1fr}
  }
  @media (prefers-reduced-motion: reduce){
    *{transition:none !important}
  }
  /* Cloudflare-inspired light theme */
  :root{--bg:#f7f7f5;--surface:#ffffff;--surface2:#f3f2ef;--line:#e7e5e0;--ink:#171717;--muted:#6f737a;--accent:#e8590c;--accent-dark:#c24e08}
  body{background-color:var(--bg);background-image:none}
  aside.sidebar{background:#ffffff}
  .brand .mark{background:#f6821f;color:#ffffff}
  .brand span:last-child{color:var(--accent)}
  .navbtn.active{background:#f1f0ec;color:var(--ink)}
  .panel,.card{box-shadow:none}
  .coin{background:#fff1e6;color:var(--accent);border-color:rgba(232,89,12,.35)}
  button.primary{background:#171717;color:#ffffff}
  button.primary:hover{background:#2e2e2e}
  button.ghost{background:#ffffff;color:var(--ink);border-color:#d8d5cf}
  button.ghost:hover{background:#f3f2ef}
  button.ghost.on{background:#171717;color:#ffffff;border-color:#171717}
  input{background:#ffffff}
  .toprow h1{color:#44484f;font-weight:600}
  .navgroup{font-size:13px;font-weight:600;color:var(--muted);padding:16px 12px 7px}
  .side-search{display:flex;align-items:center;gap:8px;border:1px solid var(--line);background:#fafafa;border-radius:10px;padding:9px 12px;margin:2px 4px 16px;color:var(--muted)}
  .side-search input{border:0;background:transparent;padding:0;flex:1;font-size:14px;min-width:0}
  .side-search input:focus{outline:none}
  .kbd{font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:5px;padding:1px 6px;background:#ffffff;white-space:nowrap}
  .cmdbar{display:flex;align-items:center;gap:10px;background:#ffffff;border:1px solid var(--line);border-radius:14px;padding:8px 8px 8px 18px;margin-bottom:18px;color:var(--muted)}
  .cmdbar input{border:0;flex:1;font-size:16px;padding:10px 2px;background:transparent;min-width:0}
  .cmdbar input:focus{outline:none}
  .viewlink{background:none;border:0;color:var(--accent);font:inherit;font-weight:700;cursor:pointer;padding:0}
  .viewlink:hover{text-decoration:underline}
  .pill.mut{background:var(--surface2);color:var(--muted)}
  #menu-btn{display:none}
  .hchip{border:1px solid var(--line);background:#fff;border-radius:999px;padding:5px 12px;font:inherit;font-size:13px;font-weight:600;cursor:pointer;color:var(--ink)}
  .hchip:hover{border-color:var(--accent);color:var(--accent)}
</style></head><body>
<div class="shell">
  <aside class="sidebar" id="sidebar">
    <div class="brand"><span class="mark">L</span>Long<span>Tail</span></div>
    <button type="button" id="menu-btn" aria-expanded="false" aria-controls="sidebar">☰ Menu</button>
    <div class="side-search"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/></svg><input id="side-q" placeholder="Quick search…" autocomplete="off"><span class="kbd">Ctrl K</span></div>
    <div class="navgroup">Overview</div>
    <button class="navbtn active" data-view="dashboard"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/></svg>Dashboard</button>
    <button class="navbtn" data-view="market"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v10M15 9.5c-.6-1-1.7-1.5-3-1.5-1.7 0-3 .9-3 2 0 2.7 6 1.8 6 4 0 1.1-1.3 2-3 2-1.3 0-2.4-.5-3-1.5"/></svg>Market explorer</button>
    <div class="navgroup">Analyze</div>
    <button class="navbtn" data-view="diligence"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/></svg>Due diligence</button>
    <button class="navbtn" data-view="scout"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/><circle cx="12" cy="12" r="4"/></svg>New pool scout</button>
    <button class="navbtn" data-view="trending"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/></svg>Trending</button>
    <div class="navgroup">Monitor</div>
    <button class="navbtn" data-view="watchlist"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="3"/></svg>Watchlist</button>
    <div class="side-mini">
      <div class="k">SOL / USD</div>
      <div class="v" id="side-sol">…</div>
      <div class="s" id="side-sol-sub">Connecting to CoinGecko…</div>
    </div>
    <div class="side-note">Live market data from the CoinGecko API.<br>Research only, not financial advice.</div>
  </aside>

  <main>
    <div class="toprow">
      <div>
        <h1 id="view-title">Dashboard</h1>
        <div class="sub" id="view-sub">Market overview, trending pools and fresh launches — live.</div>
      </div>
      <div class="clock"><div class="t" id="clock">--:--:--</div><div class="z">UTC · CoinGecko API</div></div>
    </div>

    <!-- ============ DASHBOARD ============ -->
    <section class="view active" id="view-dashboard">
      <form id="dash-f" class="cmdbar">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.5" y2="16.5"/></svg>
        <input id="dash-q" placeholder="Search any Solana token or ticker — try JUP" autocomplete="off">
        <span class="kbd">Ctrl K</span>
        <button class="primary" type="submit">Analyze</button>
      </form>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:10px">
        <h2 style="margin:0">Analytics</h2>
        <div style="display:flex;gap:10px;align-items:center"><span style="color:var(--muted);font-size:13px">Last 24 hours</span><button class="ghost" id="dash-refresh" type="button" style="padding:7px 14px">Refresh all</button></div>
      </div>
      <div class="cards">
        <div class="card"><div class="k">SOL price</div><div class="v" id="card-sol">…</div><div class="s" id="card-sol-sub">CoinGecko simple/price</div><svg id="spark" viewBox="0 0 300 60" preserveAspectRatio="none" aria-hidden="true"></svg></div>
        <div class="card"><div class="k">SOL market cap</div><div class="v" id="card-mc">…</div><div class="s">CoinGecko coin data</div></div>
        <div class="card"><div class="k">SOL volume (24h)</div><div class="v" id="card-vol">…</div><div class="s" id="card-ath">All-time high —</div></div>
        <div class="card"><div class="k">Watchlist</div><div class="v" id="card-watch">0</div><div class="s">tokens tracked live</div></div>
      </div>
      <section class="panel" style="margin-bottom:18px"><h2>SOL price — last 7 days</h2><div id="dash-chart"><p class="empty">Loading chart…</p></div></section>
      <section class="panel" style="margin-bottom:18px"><h2>Global market</h2><div class="stats gstats">
        <div class="stat"><div class="k">Total market cap</div><div class="v" id="g-mcap">…</div></div>
        <div class="stat"><div class="k">24h volume</div><div class="v" id="g-vol">…</div></div>
        <div class="stat"><div class="k">BTC dominance</div><div class="v" id="g-btc">…</div></div>
        <div class="stat"><div class="k">Active coins / markets</div><div class="v" id="g-active" style="font-size:16px">…</div></div>
      </div><p class="empty" style="font-size:13px;padding:0;margin-top:10px">Source: CoinGecko /global (live)</p></section>
      <div class="two">
        <section class="panel"><div style="display:flex;justify-content:space-between;align-items:center"><h2 style="margin:0">Trending on Solana</h2><button type="button" class="viewlink" id="dash-view-trending">View all ›</button></div><div id="dash-trending" style="margin-top:10px"><p class="empty">Loading live pools…</p></div></section>
        <section class="panel"><div style="display:flex;justify-content:space-between;align-items:center"><h2 style="margin:0">Fresh pools, screened</h2><button type="button" class="viewlink" id="dash-view-scout">View all ›</button></div><div id="dash-fresh" style="margin-top:10px"><p class="empty">Loading and checking mint authorities…</p></div></section>
      </div>
      <section class="panel" style="margin-top:18px"><h2>Watchlist &amp; recent analyses</h2><div id="dash-watch"><p class="empty">Loading your activity…</p></div></section>
    </section>

    <!-- ============ MARKET EXPLORER ============ -->
    <section class="view" id="view-market">
      <p class="lede" style="margin-top:0">Top Solana-ecosystem coins by market cap from CoinGecko, with 7-day sparklines. Click any row to open that coin's full profile.</p>
      <div class="panel">
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
          <input id="market-q" placeholder="Filter by name or symbol…" style="flex:1 1 260px">
          <span id="market-page-label" style="color:var(--muted)"></span>
          <button class="ghost" id="market-prev" type="button">← Prev</button>
          <button class="ghost" id="market-next" type="button">Next →</button>
        </div>
        <div id="market-body" style="margin-top:14px;overflow-x:auto"><p class="empty">Loading live market data…</p></div>
        <p class="empty" style="font-size:13px">Source: CoinGecko coins/markets (category: solana-ecosystem). Prices and changes are live at load time.</p>
      </div>
    </section>

    <!-- ============ COIN DETAIL ============ -->
    <section class="view" id="view-coin">
      <button class="ghost" id="coin-back" type="button" style="margin-bottom:14px;padding:8px 16px">← Back to Market explorer</button>
      <div id="coin-status" role="status" style="color:var(--muted);margin-bottom:10px"></div>
      <div id="coin-out"><p class="empty">Select a coin from Market explorer to see its full profile.</p></div>
    </section>

    <!-- ============ DUE DILIGENCE ============ -->
    <section class="view" id="view-diligence">
      <p class="lede" style="margin-top:0">Enter a mint address or a ticker (try SOL, USDC, JUP). The agent pulls live CoinGecko data and writes a sourced memo.</p>
      <div class="panel search">
        <form id="f">
          <label for="addr">Mint address or ticker</label>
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
          <button type="button" data-t="JUP">JUP by ticker</button>
        </div>
        <div id="history"></div>
        <div id="status" role="status"></div>
      </div>
      <div id="out"></div>
    </section>

    <!-- ============ SCOUT ============ -->
    <section class="view" id="view-scout">
      <p class="lede" style="margin-top:0">The newest Solana pools, ranked by liquidity. Every base mint is authority-checked live via GeckoTerminal token info: retained mint or freeze authority means <b>Caution</b>, revoked authorities with real liquidity means <b>Pass</b>.</p>
      <div class="panel">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
          <h2 style="margin:0">Latest pools, screened</h2>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="hchip scout-f" data-f="all" style="border-color:var(--accent);color:var(--accent)">All</button>
            <button type="button" class="hchip scout-f" data-f="pass">Pass</button>
            <button type="button" class="hchip scout-f" data-f="caution">Caution</button>
          </div>
          <button class="ghost" id="scout-refresh" type="button">Refresh</button>
        </div>
        <div id="scout-list"><p class="empty">Loading live pools…</p></div>
        <p class="empty" style="font-size:13px">Source: GeckoTerminal new pools + token-info authority checks. Click a pool to run full diligence on its base token.</p>
      </div>
    </section>

    <!-- ============ TRENDING ============ -->
    <section class="view" id="view-trending">
      <p class="lede" style="margin-top:0">Trending Solana pools right now with 24-hour price change from GeckoTerminal. Open any pool’s base token for the full diligence memo behind the move.</p>
      <div class="panel">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
          <h2 style="margin:0">Trending pools</h2>
          <select id="trend-sort" style="background:#ffffff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;font:inherit;color:var(--ink)">
            <option value="change">Sort: 24h change</option>
            <option value="reserve">Sort: reserve</option>
            <option value="volume">Sort: volume</option>
          </select>
          <button class="ghost" id="trend-refresh" type="button">Refresh</button>
        </div>
        <div id="trend-list" style="margin-top:14px"><p class="empty">Loading live pools…</p></div>
        <p class="empty" style="font-size:13px">Source: GeckoTerminal trending pools. Click a row to inspect its base token.</p>
      </div>
    </section>

    <!-- ============ WATCHLIST ============ -->
    <section class="view" id="view-watchlist">
      <p class="lede" style="margin-top:0">Tokens you added from diligence, repriced live every 15 seconds. A token turning amber has moved at least 2% since you added it.</p>
      <div class="panel">
        <div id="wl-body"><p class="empty">Nothing watched yet — run an analysis and choose “Add to watchlist”.</p></div>
        <p class="empty" style="font-size:13px" id="wl-updated"></p>
      </div>
    </section>
  </main>
</div>
<script>
const $ = id => document.getElementById(id);
const fmt = v => v == null ? 'n/a' :
  v >= 1e12 ? '$' + (v/1e12).toFixed(2) + 'T' :
  v >= 1e9 ? '$' + (v/1e9).toFixed(2) + 'B' :
  v >= 1e6 ? '$' + (v/1e6).toFixed(2) + 'M' :
  v >= 1e3 ? '$' + (v/1e3).toFixed(1) + 'K' :
  v >= 1 ? '$' + v.toFixed(2) : '$' + v.toFixed(4);
const fmtNum = v => v == null ? 'n/a' :
  v >= 1e9 ? (v/1e9).toFixed(2) + 'B' :
  v >= 1e6 ? (v/1e6).toFixed(2) + 'M' :
  v >= 1e3 ? (v/1e3).toFixed(1) + 'K' : String(Math.round(v * 100) / 100);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const shortAddr = a => a ? (a.length > 14 ? a.slice(0, 8) + '…' + a.slice(-4) : a) : '';
const pct = (v, d=2) => v == null ? 'n/a' : (v >= 0 ? '+' : '') + v.toFixed(d) + '%';
const chgCls = v => v == null ? 'na' : v >= 0 ? 'up' : 'down';

setInterval(() => { $('clock').textContent = new Date().toISOString().slice(11, 19); }, 1000);
$('clock').textContent = new Date().toISOString().slice(11, 19);

/* ---------- navigation ---------- */
const VIEW_META = {
  dashboard: ["What's moving on Solana?", 'Market overview, trending pools and fresh launches — live.'],
  diligence: ['Due diligence', 'One token, fully sourced from CoinGecko: price, liquidity, security flags, verdict.'],
  scout: ['New pool scout', 'Fresh Solana pools screened against retained authorities.'],
  trending: ['Trending', 'What is moving on Solana right now, and why it matters.'],
  watchlist: ['Watchlist', 'Your tokens, repriced live every 15 seconds.'],
  market: ['Market explorer', 'Top Solana-ecosystem coins by market cap — click one for its full profile.'],
  coin: ['Coin detail', 'Complete live profile for this coin — all data below from CoinGecko.'],
};
let currentView = 'dashboard';
let currentResult = null, currentCgId = null, watchBase = null, watchTimer = null;
document.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => showView(b.dataset.view)));
function showView(v){
  const sb = document.querySelector('aside.sidebar');
  if (sb && sb.classList.contains('nav-open')) {
    sb.classList.remove('nav-open');
    const mb = $('menu-btn');
    if (mb) { mb.setAttribute('aria-expanded', 'false'); mb.textContent = '☰ Menu'; }
  }
  currentView = v;
  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.view === v));
  document.querySelectorAll('.view').forEach(s => s.classList.toggle('active', s.id === 'view-' + v));
  const m = VIEW_META[v] || ['', ''];
  $('view-title').textContent = m[0];
  $('view-sub').textContent = m[1];
  if (v === 'market' && !marketLoaded) loadMarket(1);
  if (v === 'diligence' && !currentResult) runAddress($('addr').value.trim() || '__DEFAULT_MINT__');
  if (v === 'scout' && !scoutLoaded) loadScout(false);
  if (v === 'trending' && !trendLoaded) loadTrending(false);
  if (v === 'dashboard') renderDashWatch();
  if (v === 'watchlist') { renderWatchlist(); pollWatchlist(true); }
  if (v !== 'watchlist') pollWatchlist(false);
  if (v !== 'diligence' && v !== 'coin' && tradesTimer) { clearInterval(tradesTimer); tradesTimer = null; }
  window.scrollTo({top: 0});
}

/* ---------- shared result helpers ---------- */
function verdictSummary(r){
  const top = r.top_pool || {};
  if (r.verdict === 'HIGH RISK')
    return 'Mint and/or freeze authority is still retained, so supply or balances can change after purchase. Treat issuer control as a live risk.';
  if (r.verdict === 'MEDIUM RISK')
    return 'Authorities look contained, but market conditions around this token need a closer look before acting.';
  return 'Mint and freeze authorities are revoked' + (top.reserve_usd ? ' and the top pool holds ' + fmt(top.reserve_usd) + ' in liquidity.' : '.') + ' Still do your own research before buying.';
}
function candleSvg(rows){
  if (!rows || rows.length < 2) return '<p class="empty">No candle data returned for this timeframe.</p>';
  const W=900,H=240,pad=14;
  const min=Math.min(...rows.map(r=>r[3])), max=Math.max(...rows.map(r=>r[2])), range=(max-min)||1;
  const step=(W-2*pad)/rows.length, bw=Math.max(3,step*0.62);
  const Y=v=>H-10-((v-min)/range)*(H-36);
  const candles=rows.map((row,i)=>{
    const x=pad+i*step+step/2, up=row[4]>=row[1], col=up?'#0f766e':'#b42318';
    const yO=Y(row[1]), yC=Y(row[4]), top=Math.min(yO,yC), h=Math.max(2,Math.abs(yC-yO));
    return '<g class="cand" data-i="'+i+'"><title>'+new Date(row[0]*1000).toISOString().slice(0,16).replace('T',' ')+' UTC</title>'+
      '<line x1="'+x.toFixed(1)+'" y1="'+Y(row[2]).toFixed(1)+'" x2="'+x.toFixed(1)+'" y2="'+Y(row[3]).toFixed(1)+'" stroke="'+col+'" stroke-width="1.6"/>'+
      '<rect x="'+(x-bw/2).toFixed(1)+'" y="'+top.toFixed(1)+'" width="'+bw.toFixed(1)+'" height="'+h.toFixed(1)+'" fill="'+col+'"/></g>';
  }).join('');
  return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Candlestick chart" style="width:100%;height:auto;display:block">'+candles+'</svg>';
}
function chartPanelHtml(r){
  const rows = r.ohlcv_hourly || [];
  const tfs = ['6m','1h','6h','12h','24h'].map(tf=>'<button type="button" class="hchip tfbtn'+(tf==='1h'?' tfon':'')+'" data-tf="'+tf+'">'+tf+'</button>').join('');
  const wins = r.windows ? '<div class="win-strip">' + ['1h','6h','12h','24h'].map(k=>{const w=r.windows[k]; return w?'<span>'+k+' <b class="'+chgCls(w.pct)+'">'+pct(w.pct)+'</b> · vol '+fmt(w.volume_usd)+'</span>':''}).join('') + '</div>' : '';
  return '<section class="panel chart"><div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><h2 style="margin:0">Candlestick chart</h2><div style="display:flex;gap:6px;flex-wrap:wrap">'+tfs+'</div></div>' +
    '<div id="candle-box" style="margin-top:12px">' + candleSvg(rows) + '</div>' +
    '<div id="candle-detail" style="color:var(--muted);font-size:13px;margin-top:8px">Click a candle for OHLCV detail.</div>' + wins +
    '<p style="color:var(--muted);font-size:13px;margin:8px 0 0">' + ((r.chart_pool && r.chart_pool.indexOf('CoinGecko') === 0) ? 'Source: ' + esc(r.chart_pool) + ' (hourly candles; token is quote-side in its pools)' : 'Source: GeckoTerminal pool OHLCV' + (r.chart_pool ? ' · ' + esc(r.chart_pool) : ' · pool unavailable this run (rate limit) — re-run Analyze')) + '</p></section>';
}
function tradesHtml(trades){
  if (!trades || !trades.length) return '<p class="empty">No trades available right now (pool rate limit) — retrying automatically.</p>';
  return trades.slice(0,12).map(t=>{
    const ts = isNaN(Number(t.timestamp)) ? Date.parse(t.timestamp) : Number(t.timestamp) * 1000;
    const time = isNaN(ts) ? '' : new Date(ts).toISOString().slice(11, 19);
    const buy = (t.kind || '').toLowerCase() === 'buy';
    return '<div class="trade-row"><span style="color:var(--muted)">' + time + '</span>' +
      '<span class="pill ' + (buy ? 'ok' : 'bad') + '">' + (buy ? 'Buy' : t.kind ? 'Sell' : '?') + '</span>' +
      '<span>' + fmt(t.price_usd) + '</span><span style="font-weight:700">' + fmt(t.amount_usd) + '</span></div>';
  }).join('');
}
let tradesTimer = null;
function wireCandles(r, root){
  const scope = root || document;
  const box = scope.querySelector('#candle-box');
  if (!box) return;
  let rows = r.ohlcv_hourly || [];
  const detail = (row) => { const d = scope.querySelector('#candle-detail'); if (!d || !row) return;
    d.textContent = new Date(row[0]*1000).toISOString().slice(0,16).replace('T',' ') + ' UTC · Open ' + fmt(row[1]) + ' · High ' + fmt(row[2]) + ' · Low ' + fmt(row[3]) + ' · Close ' + fmt(row[4]) + ' · Volume ' + fmt(row[5]); };
  const bind = () => box.querySelectorAll('.cand').forEach(g => g.addEventListener('click', () => detail(rows[Number(g.dataset.i)])));
  bind();
  scope.querySelectorAll('.tfbtn').forEach(b => b.addEventListener('click', async () => {
    scope.querySelectorAll('.tfbtn').forEach(x => x.classList.remove('tfon'));
    b.classList.add('tfon');
    box.innerHTML = '<p class="empty">Loading ' + b.dataset.tf + ' candles…</p>';
    try{
      const d = await (await fetch('/api/ohlcv?pool=' + encodeURIComponent(r.chart_pool_address || '') + '&tf=' + b.dataset.tf)).json();
      if (d.error) throw new Error(d.error);
      rows = d.rows || [];
      box.innerHTML = candleSvg(rows);
      bind();
    }catch(e){ box.innerHTML = '<p class="empty">Chart unavailable (' + esc(e.message) + ') — try 1h.</p>'; }
  }));
  if (tradesTimer) clearInterval(tradesTimer);
  const renderTrades = async () => {
    const el = scope.querySelector('#live-trades');
    if (!el || !r.chart_pool_address) return;
    try{
      const d = await (await fetch('/api/trades?pool=' + encodeURIComponent(r.chart_pool_address) + '&mint=' + encodeURIComponent(r.address || '') + '&t=' + Date.now())).json();
      if (Array.isArray(d)) el.innerHTML = tradesHtml(d);
    }catch(e){}
  };
  tradesTimer = setInterval(renderTrades, 20000);
}

function scoresHtml(r){
  const sc = r.scores || {};
  const rows = [['Liquidity', sc.liquidity], ['Authority safety', sc.authority], ['Volatility calm', sc.volatility]];
  if (!rows.some(([, v]) => v != null)) return '';
  const vals = rows.map(([, v]) => v).filter(v => v != null);
  const avg = Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  const avgColor = avg >= 70 ? 'var(--ok)' : avg >= 40 ? 'var(--warn)' : 'var(--bad)';
  const color = v => v == null ? '#3a4a5c' : v >= 70 ? 'var(--ok)' : v >= 40 ? 'var(--warn)' : 'var(--bad)';
  const gauge =
    '<svg viewBox="0 0 200 118" width="190" aria-label="Overall score ' + avg + '">' +
    '<path d="M20 104 A80 80 0 0 1 180 104" fill="none" stroke="#dbe4ee" stroke-width="15" stroke-linecap="round"/>' +
    '<path d="M20 104 A80 80 0 0 1 180 104" fill="none" stroke="' + avgColor + '" stroke-width="15" stroke-linecap="round" pathLength="100" stroke-dasharray="' + avg + ' 100"/></svg>' +
    '<div class="gauge-num">' + avg + '</div><div class="gauge-cap">overall score / 100</div>';
  return '<section class="panel"><h2>Risk scorecard</h2><div class="gauge-wrap"><div>' + gauge + '</div><div>' +
    rows.map(([name, v]) =>
    '<div class="score-row"><span class="score-name">' + name + '</span>' +
    '<span class="bar"><i style="width:' + (v == null ? 0 : v) + '%;background:' + color(v) + '"></i></span>' +
    '<span class="score-num">' + (v == null ? 'n/a' : v) + '</span></div>').join('') + '</div></div></section>';
}
function secRow(label, retained, badTxt, okTxt){
  const pill = retained === true ? '<span class="pill bad">' + (badTxt || 'Retained') + '</span>'
    : retained === false ? '<span class="pill ok">' + (okTxt || 'Revoked') + '</span>'
    : '<span class="pill mut">Unknown</span>';
  return '<div class="auth-row"><span class="auth-name">' + label + '</span>' + pill + '</div>';
}
function download(name, content, type){
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], {type: type}));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function loadHistory(){ try{ return JSON.parse(localStorage.getItem('lt-history') || '[]'); }catch(e){ return []; } }
function saveHistory(r){
  const h = loadHistory().filter(x => x.address !== r.address);
  h.unshift({address: r.address, symbol: r.symbol, name: r.name, verdict: r.verdict, cg_id: r.coingecko_coin_id});
  localStorage.setItem('lt-history', JSON.stringify(h.slice(0, 8)));
  renderHistory();
}
function renderHistory(){
  const el = $('history');
  if (!el) return;
  const h = loadHistory();
  el.innerHTML = h.length ? '<div style="margin-top:12px;color:var(--muted);font-size:13px">Recent: ' +
    h.map(x => '<button type="button" class="hchip hist-chip" data-addr="' + esc(x.address || '') + '">' + esc(x.symbol || x.name || 'Token') + '</button>').join(' ') + '</div>' : '';
  el.querySelectorAll('.hist-chip').forEach(b => b.addEventListener('click', () => {
    $('addr').value = b.dataset.addr;
    runAddress(b.dataset.addr);
  }));
}
function authPill(p){
  const authBad = p.mint_authority === true || p.freeze_authority === true;
  const authUnk = p.mint_authority == null && p.freeze_authority == null;
  if (authBad) return '<span class="pill bad">Authority retained</span>';
  if (authUnk) return '<span class="pill mut">Authority unknown</span>';
  return '<span class="pill ok">Authorities revoked</span>';
}
function poolCard(p){
  const pill = p.screen === 'pass' ? '<span class="pill ok">Pass</span>' : p.screen === 'caution' ? '<span class="pill warn">Caution</span>' : '<span class="pill mut">Unscreened</span>';
  return '<button type="button" class="poolcard" data-addr="' + esc(p.base_address || '') + '">' +
    '<div class="nm">' + esc(p.name || (p.base_symbol || 'Pool')) + '</div>' +
    '<div class="big">' + fmt(p.reserve_usd) + '</div><div class="sub">pool liquidity · vol ' + fmt(p.volume_24h_usd) + '/24h</div>' +
    '<div class="foot">' + pill + authPill(p) + '</div>' +
    '<div class="sub" style="margin-top:8px">Base mint ' + esc(shortAddr(p.base_address || '')) + (p.created_at ? ' · created ' + esc(String(p.created_at).slice(0, 10)) : '') + '</div></button>';
}
function poolRow(p){
  const pill = p.screen === 'pass' ? '<span class="pill ok">Pass</span>' : p.screen === 'caution' ? '<span class="pill warn">Caution</span>' : '<span class="pill mut">Unscreened</span>';
  return '<button type="button" class="rowlink" data-addr="' + esc(p.base_address || '') + '">' +
    '<span><span class="nm">' + esc(p.name || (p.base_symbol || 'Pool')) + '</span>' +
    '<div class="sub">' + esc(p.base_symbol || '') + ' · reserve ' + fmt(p.reserve_usd) + ' · vol ' + fmt(p.volume_24h_usd) + '/24h</div></span>' +
    '<span class="end">' + pill + '</span></button>';
}
function memoMarkdown(r){
  const top = r.top_pool || {};
  const lines = [
    '# Due-diligence memo — ' + (r.name || '') + ' (' + (r.symbol || '') + ')',
    '',
    '- Generated: ' + (r.generated_at || ''),
    '- Mint: `' + (r.address || '') + '`',
    '- Verdict: ' + (r.verdict || 'n/a'),
    '- Price (USD): ' + fmt(r.price_usd),
    '- 24h change: ' + pct(r.change_24h_pct),
    '- Market cap: ' + fmt(r.market_cap_usd),
    '- FDV: ' + fmt(r.fdv_usd),
    '- Volume 24h: ' + fmt(r.volume_24h_usd),
    '- Mint authority retained: ' + (r.mint_authority === true ? 'yes' : r.mint_authority === false ? 'no' : 'unknown') + ' (CoinGecko/GeckoTerminal token info)',
    '- Freeze authority retained: ' + (r.freeze_authority === true ? 'yes' : r.freeze_authority === false ? 'no' : 'unknown'),
    '- Honeypot flagged: ' + (r.is_honeypot === true ? 'yes' : r.is_honeypot === false ? 'no' : 'unknown'),
    '- Top pool: ' + (top.name || 'n/a') + (top.reserve_usd ? ' · reserve ' + fmt(top.reserve_usd) : ''),
    '',
    '## Risk flags',
    ...((r.flags || []).map(f => '- [' + f[0] + '] ' + f[1])),
    '',
    '## Data warnings',
    ...(((r.errors || []).length ? r.errors : ['None reported.']).map(e => '- ' + e)),
    '',
    'Sources: CoinGecko API + GeckoTerminal live API. Research only — not financial advice.'
  ];
  return lines.join('\n');
}
function wirePoolRows(root){
  if (!root) return;
  root.querySelectorAll('[data-addr]').forEach(el => el.addEventListener('click', () => {
    const a = el.dataset.addr;
    if (!a) return;
    $('addr').value = a;
    showView('diligence');
    runAddress(a);
  }));
}

function poolsPanelHtml(r){
  const pools = r.pools || [];
  if (!pools.length) return '';
  return '<section class="panel"><h2>Liquidity pools (top ' + pools.length + ')</h2><div style="overflow-x:auto"><table><thead><tr><th>Pool</th><th>Reserve</th><th>Volume 24h</th><th>24h change</th></tr></thead><tbody>' +
    pools.map(p => '<tr><td><b>' + esc(p.name || '?') + '</b>' + (p.dex ? ' <span style="color:var(--muted)">· ' + esc(p.dex) + '</span>' : '') + '</td>' +
      '<td>' + fmt(p.reserve_usd) + '</td><td>' + fmt(p.volume_24h_usd) + '</td>' +
      '<td><span class="' + chgCls(p.price_change_24h_pct) + '">' + pct(p.price_change_24h_pct) + '</span></td></tr>').join('') +
    '</tbody></table></div><p style="color:var(--muted);font-size:13px;margin:8px 0 0">Source: GeckoTerminal pools for this mint, deepest first</p></section>';
}
function marketContextHtml(r){
  const rows = (typeof marketData !== 'undefined' ? marketData : []).filter(c => c.id !== r.coingecko_coin_id).slice(0, 5);
  if (!rows.length) return '';
  return '<section class="panel"><h2>Market context</h2><p style="color:var(--muted);font-size:13px;margin:0 0 8px">Largest Solana-ecosystem coins right now (CoinGecko) — click any to open its profile.</p>' +
    rows.map(c => '<button type="button" class="rowlink" data-coin="' + esc(c.id || '') + '"><span><span class="nm">' + esc(c.name || '') + '</span> <span class="sub">' + esc(c.symbol || '') + '</span><div class="sub">mcap ' + fmt(c.market_cap_usd) + '</div></span><span class="end"><span class="' + chgCls(c.change_24h_pct) + '">' + pct(c.change_24h_pct) + '</span><div class="sub">24h ›</div></span></button>').join('') + '</section>';
}
async function runPayload(payload, opts){
  opts = opts || {};
  const isCoin = opts.target === 'coin';
  const outEl = isCoin ? $('coin-out') : $('out');
  const statusEl = isCoin ? $('coin-status') : $('status');
  $('go').disabled = true;
  $('go').textContent = 'Analyzing…';
  statusEl.textContent = 'Loading live CoinGecko data for this coin…';
  outEl.innerHTML = '';
  try{
    const res = await fetch('/api/analyze', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    const r = await res.json();
    if(!res.ok) throw new Error(r.error || ('HTTP ' + res.status));
    currentCgId = r.coingecko_coin_id || null; watchBase = null; currentResult = r;
    saveHistory(r);
    statusEl.textContent = '';
    if (isCoin) { $('view-title').textContent = r.name + ' (' + r.symbol + ')'; $('view-sub').textContent = 'Full live profile · mint ' + r.address; }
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
      ['Supply (raw)', r.supply == null ? 'n/a' : r.supply],
    ];
    if (r.market_cap_rank) stats.push(['Market cap rank', '#' + r.market_cap_rank]);
    if (r.ath_usd != null) stats.push(['All-time high', fmt(r.ath_usd) + (r.ath_change_pct != null ? ' (' + pct(r.ath_change_pct) + ')' : '')]);
    if (r.circulating_supply != null) stats.push(['Circulating supply', fmtNum(r.circulating_supply)]);
    if (r.holders && r.holders.top10_pct != null) stats.push(['Top 10 holders', r.holders.top10_pct.toFixed(1) + '% of supply']);
    if (r.gt_score != null) stats.push(['GeckoTerminal score', r.gt_score]);
    const links = [];
    if (r.coingecko_coin_id) links.push('<a href="https://www.coingecko.com/en/coins/' + r.coingecko_coin_id + '" target="_blank" rel="noopener">CoinGecko coin page</a>');
    links.push('<a href="https://www.geckoterminal.com/solana/tokens/' + r.address + '" target="_blank" rel="noopener">GeckoTerminal token</a>');
    links.push('<a href="https://solscan.io/token/' + r.address + '" target="_blank" rel="noopener">Solscan mint</a>');
    outEl.innerHTML =
      '<div class="result show">' +
      '<div class="token-head">' + (r.image ? '<img class="coin" src="' + esc(r.image) + '" alt="" style="object-fit:cover">' : '<span class="coin">' + esc((r.symbol || '?').slice(0, 2)) + '</span>') +
        '<div><div><span class="token-name">' + esc(r.name) + '</span><span class="token-sym">' + esc(r.symbol) + '</span></div>' +
        '<div class="mint-line">Mint ' + esc(r.address) + (r.categories && r.categories.length ? '<br>Categories: ' + esc(r.categories.join(' · ')) : '') + (r.changes ? '<br>1h ' + pct(r.changes.h1) + ' · 7d ' + pct(r.changes.d7) + ' · 30d ' + pct(r.changes.d30) : '') + '</div></div>' +
        '<div class="pricebox"><div class="price">' + fmt(r.price_usd) + '</div>' + chgHtml + '</div></div>' +
      '<div class="verdict ' + vCls + '"><div class="v-word">Verdict: ' + vWord + '</div><div class="v-sum">' + verdictSummary(r) + '</div></div>' +
      '<div class="cols"><div class="col">' +
        chartPanelHtml(r) +
        '<section class="panel"><h2>Market snapshot</h2><div class="stats">' +
          stats.map(([k,v]) => '<div class="stat"><div class="k">' + k + '</div><div class="v">' + v + '</div></div>').join('') +
        '</div>' +
        (top.name ? '<p style="color:var(--muted);margin:14px 0 0">Top pool: ' + esc(top.name) + (top.dex ? ' · ' + esc(top.dex) : '') + '</p>' : '') +
        '</section>' +
        '<section class="panel"><h2>Risk flags</h2><ul class="flags">' +
          r.flags.map(f => '<li><span class="tag ' + f[0] + '">[' + f[0] + ']</span> ' + esc(f[1]) + '</li>').join('') +
        '</ul></section>' +
      '</div><div class="col">' +
        scoresHtml(r) +
        '<section class="panel"><h2>Security flags (CoinGecko)</h2>' +
          secRow('Mint authority', r.mint_authority) +
          secRow('Freeze authority', r.freeze_authority) +
          secRow('Honeypot risk', r.is_honeypot === true ? true : r.is_honeypot === false ? false : null, 'Flagged', 'Not flagged') +
        '</section>' +
        '<section class="panel"><h2>Live trades</h2><div id="live-trades">' + tradesHtml(r.trades || []) + '</div>' +
        '<p style="color:var(--muted);font-size:13px;margin:8px 0 0">Source: GeckoTerminal pool trades · refreshes every 20s while this view is open</p></section>' +
      '</div></div>' +
      (isCoin ? poolsPanelHtml(r) + marketContextHtml(r) : '') +
      '<div class="actions">' +
        '<button type="button" class="ghost js-addwl">Add to watchlist</button>' +
        '<button type="button" class="ghost js-expmd">Download memo (.md)</button>' +
        '<button type="button" class="ghost js-expjson">Download JSON</button>' +
      '</div>' +
      (r.errors.length ? '<div class="warnings"><b>Data warnings</b><ul>' + r.errors.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul></div>' : '') +
      '<footer>Generated ' + esc(r.generated_at) + ' · Sources: ' + links.join(' · ') +
      ' · Market data: CoinGecko API · Research only, not financial advice.</footer>' +
      '</div>';
    outEl.querySelector('.js-addwl').addEventListener('click', () => { addToWatchlist(r); if (isCoin) statusEl.textContent = (r.symbol || 'Token') + ' added to your watchlist.'; });
    outEl.querySelector('.js-expmd').addEventListener('click', () => download('memo-' + r.symbol + '.md', memoMarkdown(r), 'text/markdown'));
    outEl.querySelector('.js-expjson').addEventListener('click', () => download('memo-' + r.symbol + '.json', JSON.stringify(r, null, 2), 'application/json'));
    wireCandles(r, outEl);
    outEl.querySelectorAll('[data-coin]').forEach(b => b.addEventListener('click', () => { showView('coin'); runPayload({coin_id: b.dataset.coin}, {target: 'coin'}); }));
  }catch(e){
    statusEl.textContent = 'Error: ' + e.message;
  }finally{
    $('go').disabled = false;
    $('go').textContent = 'Analyze token';
  }
}
function runAddress(a){ return runPayload({address: a}); }
function runQuery(q){ return runPayload({query: q}); }
$('f').addEventListener('submit', ev => { ev.preventDefault(); runQuery($('addr').value.trim()); });
document.querySelectorAll('.presets button').forEach(b => b.addEventListener('click', () => {
  if (b.dataset.a) { $('addr').value = b.dataset.a; runAddress(b.dataset.a); }
  else if (b.dataset.t) { $('addr').value = b.dataset.t; runQuery(b.dataset.t); }
}));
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

/* ---------- watchlist ---------- */
function loadWL(){ try{ return JSON.parse(localStorage.getItem('lt-watchlist') || '[]'); }catch(e){ return []; } }
function saveWL(w){ localStorage.setItem('lt-watchlist', JSON.stringify(w)); $('card-watch').textContent = w.length; }
function addToWatchlist(r){
  const w = loadWL().filter(x => x.address !== r.address);
  w.unshift({address: r.address, symbol: r.symbol, name: r.name, cg_id: r.coingecko_coin_id, base_price: r.price_usd});
  saveWL(w.slice(0, 12));
  $('watch-status').textContent = (r.symbol || 'Token') + ' added to your watchlist.';
}
let wlTimer = null;
function pollWatchlist(on){
  if (wlTimer) { clearInterval(wlTimer); wlTimer = null; }
  if (!on) return;
  renderWatchlist();
  wlTimer = setInterval(renderWatchlist, 15000);
}
async function renderWatchlist(){
  const w = loadWL();
  $('card-watch').textContent = w.length;
  if (!w.length) { $('wl-body').innerHTML = '<p class="empty">Nothing watched yet — run an analysis and choose “Add to watchlist”.</p>'; $('wl-updated').textContent=''; return; }
  let prices = {};
  const ids = [...new Set(w.map(x => x.cg_id).filter(Boolean))];
  if (ids.length) {
    try { prices = await (await fetch('/api/price?ids=' + encodeURIComponent(ids.join(',')))).json(); } catch(e){}
  }
  $('wl-body').innerHTML = '<table><thead><tr><th>Token</th><th>Live price</th><th>Since added</th><th></th></tr></thead><tbody>' +
    w.map(x => {
      const p = x.cg_id && prices[x.cg_id] ? prices[x.cg_id].usd : null;
      const d = (p != null && x.base_price) ? (p / x.base_price - 1) * 100 : null;
      const dHtml = d == null ? '<span class="chg na">n/a</span>' : '<span class="' + chgCls(d) + '">' + pct(d) + '</span>';
      return '<tr><td><b>' + esc(x.symbol || '?') + '</b> <span style="color:var(--muted)">' + esc(x.name || '') + '</span></td>' +
        '<td>' + fmt(p) + '</td><td>' + dHtml + '</td>' +
        '<td><button type="button" class="rm" data-rm="' + esc(x.address) + '">Remove</button></td></tr>';
    }).join('') + '</tbody></table>';
  $('wl-body').querySelectorAll('[data-rm]').forEach(b => b.addEventListener('click', () => {
    saveWL(loadWL().filter(x => x.address !== b.dataset.rm)); renderWatchlist();
  }));
  $('wl-updated').textContent = 'Updated ' + new Date().toLocaleTimeString() + ' · prices refresh every 15s while this view is open.';
}

/* ---------- scout & trending ---------- */
let scoutLoaded = false, trendLoaded = false;
async function loadScout(refresh){
  const el = $('scout-list');
  el.innerHTML = '<p class="empty">Loading live pools and checking mint authorities…</p>';
  try{
    const d = await (await fetch('/api/new-pools' + (refresh ? '?refresh=1' : ''))).json();
    if (d.error) throw new Error(d.error);
    scoutLoaded = true; scoutData = d; renderScout();
  }catch(e){ el.innerHTML = '<p class="empty">Could not load new pools (' + esc(e.message) + '). Live endpoints are rate-limited — press Refresh to retry.</p>'; }
}
async function loadTrending(refresh){
  const el = $('trend-list');
  el.innerHTML = '<p class="empty">Loading live pools…</p>';
  try{
    const d = await (await fetch('/api/trending' + (refresh ? '?refresh=1' : ''))).json();
    if (d.error) throw new Error(d.error);
    trendLoaded = true; trendData = d; renderTrend();
  }catch(e){ el.innerHTML = '<p class="empty">Could not load trending pools (' + esc(e.message) + '). Live endpoints are rate-limited — press Refresh to retry.</p>'; }
}
$('scout-refresh').addEventListener('click', () => loadScout(true));
$('trend-refresh').addEventListener('click', () => loadTrending(true));
$('trend-sort').addEventListener('change', () => renderTrend());
document.querySelectorAll('.scout-f').forEach(b => b.addEventListener('click', () => {
  scoutFilter = b.dataset.f;
  document.querySelectorAll('.scout-f').forEach(x => { x.style.borderColor = ''; x.style.color = ''; });
  b.style.borderColor = 'var(--accent)'; b.style.color = 'var(--accent)';
  renderScout();
}));

/* ---------- market explorer ---------- */
let marketData = [], marketPage = 1, marketLoaded = false;
function sparkMini(series){
  if (!series || series.length < 2) return '';
  const min = Math.min(...series), max = Math.max(...series), range = (max - min) || 1;
  const pts = series.map((v, i) => (i * (118 / (series.length - 1))).toFixed(1) + ',' + (34 - (v - min) / range * 30).toFixed(1)).join(' ');
  const col = series[series.length - 1] >= series[0] ? '#0f766e' : '#b42318';
  return '<svg width="120" height="38" viewBox="0 0 120 38" preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke="' + col + '" stroke-width="2" points="' + pts + '"/></svg>';
}
function renderMarket(){
  const q = ($('market-q').value || '').toLowerCase();
  const rows = marketData.filter(c => !q || (c.name || '').toLowerCase().includes(q) || (c.symbol || '').toLowerCase().includes(q) || (c.id || '').includes(q));
  $('market-page-label').textContent = 'Page ' + marketPage;
  $('market-body').innerHTML = rows.length ? '<table><thead><tr><th>#</th><th>Coin</th><th>Price</th><th>1h</th><th>24h</th><th>7d</th><th>Market cap</th><th>7d sparkline</th></tr></thead><tbody>' +
    rows.map(c => '<tr class="mrow" data-coin="' + esc(c.id || '') + '" style="cursor:pointer"><td>' + (c.rank || '') + '</td>' +
      '<td><span style="display:inline-flex;align-items:center;gap:9px">' + (c.image ? '<img src="' + esc(c.image) + '" alt="" width="24" height="24" style="border-radius:50%;background:#eef1f4">' : '') + '<b>' + esc(c.name || '') + '</b> <span style="color:var(--muted)">' + esc(c.symbol || '') + '</span></span></td>' +
      '<td>' + fmt(c.price_usd) + '</td>' +
      '<td><span class="' + chgCls(c.change_1h_pct) + '">' + pct(c.change_1h_pct) + '</span></td>' +
      '<td><span class="' + chgCls(c.change_24h_pct) + '">' + pct(c.change_24h_pct) + '</span></td>' +
      '<td><span class="' + chgCls(c.change_7d_pct) + '">' + pct(c.change_7d_pct) + '</span></td>' +
      '<td>' + fmt(c.market_cap_usd) + '</td><td>' + sparkMini(c.sparkline) + '</td></tr>').join('') + '</tbody></table>'
    : '<p class="empty">No coins match your filter on this page.</p>';
  $('market-body').querySelectorAll('.mrow').forEach(tr => tr.addEventListener('click', () => {
    showView('coin');
    runPayload({coin_id: tr.dataset.coin}, {target: 'coin'});
  }));
}
async function loadMarket(page){
  marketPage = page;
  $('market-body').innerHTML = '<p class="empty">Loading live market data…</p>';
  try{
    const d = await (await fetch('/api/market?page=' + page)).json();
    if (d.error) throw new Error(d.error);
    marketData = Array.isArray(d) ? d : [];
    marketLoaded = true;
    renderMarket();
  }catch(e){ $('market-body').innerHTML = '<p class="empty">Could not load market data (' + esc(e.message) + '). Live endpoints are rate-limited — switch views or press Next to retry.</p>'; }
}
$('market-q').addEventListener('input', () => renderMarket());
$('market-prev').addEventListener('click', () => { if (marketPage > 1) loadMarket(marketPage - 1); });
$('market-next').addEventListener('click', () => loadMarket(marketPage + 1));

/* ---------- dashboard init ---------- */
function sparkline(svgEl, series){
  if (!series || series.length < 2) return;
  const min = Math.min(...series), max = Math.max(...series), range = (max - min) || 1;
  const pts = series.map((v, i) => (i * (298 / (series.length - 1))).toFixed(1) + ',' + (52 - (v - min) / range * 48).toFixed(1)).join(' ');
  svgEl.innerHTML = '<polyline fill="none" stroke="#0f766e" stroke-width="2" points="' + pts + '"/>';
}
function dashChartHtml(series){
  if (!series || series.length < 2) return '<p class="empty">Chart unavailable right now.</p>';
  const min = Math.min(...series), max = Math.max(...series), range = (max - min) || 1;
  const pts = series.map((v, i) => (8 + i * (884 / (series.length - 1))).toFixed(1) + ',' + (196 - (v - min) / range * 184).toFixed(1)).join(' ');
  const chg = (series[series.length - 1] / series[0] - 1) * 100;
  return '<svg viewBox="0 0 900 220" role="img" aria-label="SOL 7 day price chart">' +
    '<defs><linearGradient id="dashg" x1="0" y1="0" x2="0" y2="1">' +
    '<stop offset="0" stop-color="#0f766e" stop-opacity="0.28"/><stop offset="1" stop-color="#0f766e" stop-opacity="0"/></linearGradient></defs>' +
    '<polygon fill="url(#dashg)" points="' + pts + ' 892,220 8,220"/>' +
    '<polyline fill="none" stroke="#0f766e" stroke-width="3" points="' + pts + '"/></svg>' +
    '<div class="chart-cap"><span>' + fmt(series[0]) + '</span><span class="' + chgCls(chg) + '">' + pct(chg) + ' · 7d</span><span>' + fmt(series[series.length - 1]) + '</span></div>' +
    '<p style="color:var(--muted);font-size:13px;margin:8px 0 0">Source: CoinGecko market_chart (solana, USD)</p>';
}
function renderDashWatch(){
  const wl = loadWL();
  let h = [];
  try{ h = JSON.parse(localStorage.getItem('lt-history') || '[]'); }catch(e){}
  let html = '';
  if (wl.length) {
    html += wl.slice(0, 4).map(x =>
      '<button type="button" class="rowlink" data-addr="' + esc(x.address) + '"><span><span class="nm">' + esc(x.symbol || '?') + '</span>' +
      '<div class="sub">' + esc(x.name || '') + ' · added at ' + fmt(x.base_price) + '</div></span>' +
      '<span class="end"><span class="pill mut">watching</span></span></button>').join('');
  }
  if (h.length) {
    html += h.slice(0, 4).map(x =>
      '<button type="button" class="rowlink" data-addr="' + esc(x.address) + '"><span><span class="nm">' + esc(x.symbol || x.name || '?') + '</span>' +
      '<div class="sub">last checked · ' + esc(x.verdict || '') + '</div></span><span class="end">›</span></button>').join('');
  }
  $('dash-watch').innerHTML = html || '<p class="empty">Nothing here yet — run your first analysis from Due diligence, then add tokens to your watchlist.</p>';
  wirePoolRows($('dash-watch'));
}
let scoutData = [], trendData = [], scoutFilter = 'all';
function renderScout(){
  const el = $('scout-list');
  const rows = scoutData.filter(p => scoutFilter === 'all' || p.screen === scoutFilter);
  el.innerHTML = rows.length ? '<div class="poolcards">' + rows.map(p => poolCard(p)).join('') + '</div>'
    : '<p class="empty">No pools match this filter right now.</p>';
  wirePoolRows(el);
}
function renderTrend(){
  const el = $('trend-list');
  const mode = ($('trend-sort') && $('trend-sort').value) || 'change';
  const rows = [...trendData].sort((a, b) => {
    const av = mode === 'reserve' ? (a.reserve_usd || 0) : mode === 'volume' ? (a.volume_24h_usd || 0) : (a.price_change_24h_pct ?? -1e18);
    const bv = mode === 'reserve' ? (b.reserve_usd || 0) : mode === 'volume' ? (b.volume_24h_usd || 0) : (b.price_change_24h_pct ?? -1e18);
    return bv - av;
  });
  el.innerHTML = rows.length ? '<table><thead><tr><th>#</th><th>Pool</th><th>Reserve</th><th>Volume 24h</th><th>24h change</th><th></th></tr></thead><tbody>' +
    rows.map((p, i) => '<tr class="rowlink" data-addr="' + esc(p.base_address || '') + '" style="display:table-row;cursor:pointer"><td>' + (i + 1) + '</td>' +
      '<td><b>' + esc(p.name || (p.base_symbol || 'Pool')) + '</b></td>' +
      '<td>' + fmt(p.reserve_usd) + '</td><td>' + fmt(p.volume_24h_usd) + '</td>' +
      '<td><span class="' + chgCls(p.price_change_24h_pct) + '">' + pct(p.price_change_24h_pct) + '</span></td>' +
      '<td style="color:var(--muted)">›</td></tr>').join('') + '</tbody></table>'
    : '<p class="empty">No trending pools returned right now. Try Refresh in a moment.</p>';
  wirePoolRows(el);
}
async function initDashboard(){
  saveWL(loadWL());
  renderDashWatch();
  fetch('/api/global').then(r => r.json()).then(g => {
    if (g.error) return;
    $('g-mcap').textContent = fmt(g.total_market_cap_usd);
    $('g-vol').textContent = fmt(g.volume_24h_usd);
    $('g-btc').textContent = g.btc_dominance != null ? g.btc_dominance.toFixed(1) + '%' : 'n/a';
    $('g-active').textContent = (g.active_coins ? Number(g.active_coins).toLocaleString() : 'n/a') + ' / ' + (g.markets || 'n/a');
  }).catch(() => {});
  renderHistory();
  try{
    const o = await (await fetch('/api/overview')).json();
    if (o.error) throw new Error(o.error);
    $('card-sol').textContent = fmt(o.price_usd);
    $('side-sol').textContent = fmt(o.price_usd);
    const sub = pct(o.change_24h_pct) + ' (24h)';
    $('card-sol-sub').textContent = (o.change_24h_pct != null && o.change_24h_pct < 0 ? '↘ ' : '↗ ') + sub;
    $('side-sol-sub').textContent = (o.change_24h_pct != null && o.change_24h_pct < 0 ? '↘ ' : '↗ ') + sub + ' · CoinGecko API connected';
    $('card-mc').textContent = fmt(o.market_cap_usd);
    $('card-vol').textContent = fmt(o.volume_24h_usd);
    if (o.ath_usd != null) $('card-ath').textContent = 'ATH ' + fmt(o.ath_usd) + (o.ath_change_pct != null ? ' · ' + pct(o.ath_change_pct) : '');
  }catch(e){
    $('card-sol').textContent = 'n/a';
    $('side-sol-sub').textContent = 'Overview unavailable (rate limit)';
  }
  try{
    const c = await (await fetch('/api/chart?id=solana&days=7')).json();
    if (Array.isArray(c.prices)) {
      const series = c.prices.map(p => p[1]);
      sparkline($('spark'), series);
      $('dash-chart').innerHTML = dashChartHtml(series);
    } else $('dash-chart').innerHTML = '<p class="empty">Chart unavailable right now.</p>';
  }catch(e){ $('dash-chart').innerHTML = '<p class="empty">Chart unavailable right now.</p>'; }
  loadTrending(false).then(async () => {
    try{
      const d = trendData;
      const el = $('dash-trending');
      if (Array.isArray(d) && d[0]) {
        el.innerHTML = d.slice(0, 5).map((p, i) =>
          '<button type="button" class="rowlink" data-addr="' + esc(p.base_address || '') + '"><span class="rank">' + (i + 1) + '</span>' +
          '<span><span class="nm">' + esc(p.name || (p.base_symbol || 'Pool')) + '</span><div class="sub">' + esc(p.base_symbol || '') + ' · vol ' + fmt(p.volume_24h_usd) + '</div></span>' +
          '<span class="end"><span class="' + chgCls(p.price_change_24h_pct) + '">' + pct(p.price_change_24h_pct) + '</span><div class="sub">24h</div></span></button>').join('');
        wirePoolRows(el);
        $('card-trend').textContent = d[0].name || '—';
        $('card-trend-sub').textContent = pct(d[0].price_change_24h_pct) + ' · 24h';
      } else el.innerHTML = '<p class="empty">Unavailable right now (rate limit). Open Trending to retry.</p>';
    }catch(e){ $('dash-trending').innerHTML = '<p class="empty">Unavailable right now. Open Trending to retry.</p>'; }
  });
  loadScout(false).then(async () => {
    try{
      const d = scoutData;
      const el = $('dash-fresh');
      if (Array.isArray(d) && d[0]) {
        el.innerHTML = d.slice(0, 5).map(p => poolRow(p, {screen: true})).join('');
        wirePoolRows(el);
        const pass = d.filter(p => p.screen === 'pass').length;
        $('card-fresh').textContent = d[0].name || '—';
        $('card-fresh-sub').textContent = pass + ' of ' + d.length + ' screened pools pass';
      } else el.innerHTML = '<p class="empty">Unavailable right now (rate limit). Open New pool scout to retry.</p>';
    }catch(e){ $('dash-fresh').innerHTML = '<p class="empty">Unavailable right now. Open New pool scout to retry.</p>'; }
  });
}
$('dash-f').addEventListener('submit', ev => { ev.preventDefault(); const q = $('dash-q').value.trim(); if (!q) return; $('addr').value = q; showView('diligence'); runQuery(q); });
$('dash-refresh').addEventListener('click', () => initDashboard());
$('dash-view-trending').addEventListener('click', () => showView('trending'));
$('dash-view-scout').addEventListener('click', () => showView('scout'));
document.getElementById('side-q').addEventListener('keydown', ev => { if (ev.key === 'Enter') { const q = ev.target.value.trim(); if (!q) return; $('addr').value = q; showView('diligence'); runQuery(q); } });
document.addEventListener('keydown', ev => { if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') { ev.preventDefault(); const el = document.getElementById('side-q'); if (el) { el.focus(); el.select(); } } });
$('coin-back').addEventListener('click', () => showView('market'));
$('menu-btn').addEventListener('click', () => {
  const sb = document.querySelector('aside.sidebar');
  const open = sb.classList.toggle('nav-open');
  $('menu-btn').setAttribute('aria-expanded', open ? 'true' : 'false');
  $('menu-btn').textContent = open ? '✕ Close' : '☰ Menu';
});
initDashboard();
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
        elif self.path.startswith("/api/new-pools"):
            self._cached_list("newpools", fetch_new_pools)
        elif self.path.startswith("/api/trending"):
            self._cached_list("trending", fetch_trending)
        elif self.path.startswith("/api/overview"):
            self._cached_list("overview", fetch_sol_overview)
        elif self.path.startswith("/api/market"):
            self._market()
        elif self.path.startswith("/api/global"):
            self._cached_list("global", fetch_global)
        elif self.path.startswith("/api/ohlcv"):
            self._ohlcv()
        elif self.path.startswith("/api/trades"):
            self._trades()
        elif self.path.startswith("/api/chart"):
            self._chart()
        else:
            self._json(404, {"error": "not found"})

    def _cached_list(self, key, producer):
        try:
            self._json(200, cached(key, producer))
        except Exception as e:
            self._json(502, {"error": str(e)})

    def _market(self):
        q = parse_qs(urlparse(self.path).query)
        try:
            page = int((q.get("page") or ["1"])[0])
        except ValueError:
            page = 1
        if page < 1 or page > 20:
            page = 1
        try:
            self._json(200, cached(f"market:{page}", lambda: fetch_market(page=page)))
        except Exception as e:
            self._json(502, {"error": str(e)})

    def _ohlcv(self):
        q = parse_qs(urlparse(self.path).query)
        pool = (q.get("pool") or [""])[0]
        tf = (q.get("tf") or ["1h"])[0]
        if tf not in ("6m", "1h", "6h", "12h", "24h") or not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", pool or ""):
            self._json(400, {"error": "invalid pool/tf"})
            return
        try:
            self._json(200, {"pool": pool, "tf": tf, "rows": cached(f"ohlcv:{pool}:{tf}", lambda: fetch_candles(pool, tf))})
        except Exception as e:
            self._json(502, {"error": str(e)})

    def _trades(self):
        q = parse_qs(urlparse(self.path).query)
        pool = (q.get("pool") or [""])[0]
        mint = (q.get("mint") or [""])[0] or None
        if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", pool or ""):
            self._json(400, {"error": "invalid pool"})
            return
        try:
            self._json(200, cached(f"trades:{pool}:{mint}", lambda: fetch_pool_trades(pool, mint), ttl=20))
        except Exception as e:
            self._json(502, {"error": str(e)})

    def _chart(self):
        q = parse_qs(urlparse(self.path).query)
        coin_id = (q.get("id") or ["solana"])[0]
        try:
            days = int((q.get("days") or ["7"])[0])
        except ValueError:
            days = 7
        if days not in (7, 30, 90):
            days = 7
        if not re.fullmatch(r"[a-z0-9-]{1,64}", coin_id or ""):
            self._json(400, {"error": "invalid id"})
            return
        try:
            prices = cached(f"chart:{coin_id}:{days}", lambda: fetch_market_chart(coin_id, days))
            self._json(200, {"id": coin_id, "days": days, "prices": prices})
        except Exception as e:
            self._json(502, {"error": str(e)})

    def _price(self):
        ids_raw = (parse_qs(urlparse(self.path).query).get("ids") or [""])[0]
        ids = [i.strip() for i in ids_raw.split(",") if i.strip()][:10]
        if not ids or any(not re.fullmatch(r"[a-z0-9-]{1,64}", i) for i in ids):
            self._json(400, {"error": "invalid ids"})
            return
        out = {}
        for i in ids:
            try:
                out.update(fetch_price(i))
            except Exception:
                continue
        if out:
            self._json(200, out)
        else:
            self._json(502, {"error": "price fetch failed"})

    def do_POST(self):
        if self.path != "/api/analyze":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode() or "{}")
            address = (payload.get("address") or "").strip()
            resolved = None
            if not address and (payload.get("coin_id") or "").strip():
                cid = payload["coin_id"].strip()
                det = fetch_coin_details(cid)
                address = ((det.get("platforms") or {}).get("solana") or "")
                if not address and cid == "solana":
                    address = DEFAULT_MINT  # native SOL has no platform contract; analyze Wrapped SOL mint
                if not address:
                    self._json(400, {"error": f"Coin '{cid}' has no Solana platform contract."})
                    return
                resolved = {"coingecko_coin_id": cid, "address": address}
            if not address and (payload.get("query") or "").strip():
                resolved = resolve_ticker(payload["query"])
                address = resolved["address"]
            address = address or DEFAULT_MINT
            now = time.time()
            hit = _cache.get(address)
            if hit and now - hit[0] < 60:
                result = dict(hit[1])
            else:
                result = analyze(address)
                if not result.get("errors"):
                    _cache[address] = (now, result)
            if resolved:
                result = dict(result)
                result["resolved"] = resolved
            self._json(200, result)
        except ValueError as e:
            self._json(400, {"error": str(e)})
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
