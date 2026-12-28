"""Redesign preview: the same data and the same calculation code as the dashboard, in a new layout.

It's built from dashboard_template.html at every scan, so the two can never drift apart: this file
only swaps the page layout, adds navigation and styling, and adds a few summary cards. The current
dashboard (index.html) is untouched. The preview is written to docs/preview.html.
"""
import re

BODY = r'''<body class="pv">
<nav class="rail" id="nav" aria-label="Sections">
  <div class="brand">AI Scanner <span>preview</span></div>
  <a href="#today" data-v="today"><svg viewBox="0 0 24 24"><path d="M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-5v-6h-4v6H5a1 1 0 0 1-1-1z"/></svg><span>Today</span></a>
  <a href="#explore" data-v="explore"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/></svg><span>Explore</span></a>
  <a href="#portfolio" data-v="portfolio"><svg viewBox="0 0 24 24"><rect x="3.5" y="7" width="17" height="12.5" rx="2"/><path d="M8.5 7V5.5a1.5 1.5 0 0 1 1.5-1.5h4a1.5 1.5 0 0 1 1.5 1.5V7"/></svg><span>Portfolio</span></a>
  <a href="#lab" data-v="lab"><svg viewBox="0 0 24 24"><path d="M9.5 3.5h5M10.5 3.5v6L5 19a1.3 1.3 0 0 0 1.1 2h11.8A1.3 1.3 0 0 0 19 19l-5.5-9.5v-6"/></svg><span>Lab</span></a>
  <a href="#settings" data-v="settings"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/></svg><span>Settings</span></a>
</nav>

<div class="wrap">
  <header class="top">
    <div class="pvnote">Design preview: your current dashboard is unchanged. Same data, new layout.</div>
    <div class="sub" id="sub"></div>
    <div id="demo"></div>
  </header>

  <section class="view" data-view="today">
    <h1 class="vh" id="tdate">Today</h1>
    <div class="fresh" id="fresh"></div>
    <div class="tgrid">
      <div class="tcol">
        <div id="pot"></div>
        <div id="weekly"></div>
        <h2>Scanner reliability</h2>
        <div id="reliab"></div>
      </div>
      <div class="tcol">
        <h2>Market</h2>
        <div id="today"></div>
        <h2>New opportunities</h2>
        <div id="picks"></div>
        <details class="fold"><summary id="chsum">What changed since the last scan</summary><div id="changes"></div></details>
      </div>
    </div>
  </section>

  <section class="view" data-view="explore" hidden>
    <h1 class="vh" id="allh">Explore</h1>
    <div class="controls">
      <input id="q" type="search" placeholder="Search ticker or company" aria-label="Search ticker or company">
      <div class="seg" id="mkt"><button data-v="" class="on">All</button><button data-v="US">US</button><button data-v="UK">UK</button></div>
      <select id="cat" aria-label="Category"><option value="">Category</option></select>
      <select id="sort" aria-label="Sort">
        <option value="rank_overall">By rank</option>
        <option value="tech_score">By chart</option>
        <option value="fund_score">By fundamentals</option>
        <option value="chg_1d">By today</option>
        <option value="chg_20d">By 20 days</option>
      </select>
    </div>
    <div class="chips" id="chips"></div>
    <div class="egrid">
      <div class="ecol"><div class="list" id="list"></div></div>
      <aside class="pane" id="pane"><div class="pempty">Select a stock to see its analysis here.</div></aside>
    </div>
    <details class="fold"><summary>Category leaders</summary><div class="best" id="best"></div></details>
    <details class="fold"><summary>Core ETF</summary><div id="coresec"></div></details>
  </section>

  <section class="view" data-view="portfolio" hidden>
    <h1 class="vh">Portfolio</h1>
    <h2 id="pfh" hidden>Your Trading 212 account</h2>
    <div id="portfolio"></div>
    <div id="nopf"></div>
  </section>

  <section class="view" data-view="lab" hidden>
    <h1 class="vh">Lab</h1>
    <p class="lede">How the scanner checks itself. Nothing here changes today's actions.</p>
    <h2>How far to trust it</h2>
    <div id="reliabfull"></div>
    <h2>Forward record</h2>
    <div id="bench"></div>
    <details class="fold"><summary>Your calls vs the scanner</summary><div id="mycalls"></div></details>
    <details class="fold"><summary>Learning engine, paper trades and tests</summary><div class="engine" id="engine"></div></details>
    <details class="fold"><summary>Strategy lab (older momentum research)</summary><div id="labsec"></div></details>
    <p class="ft">The full momentum and exposure research is in <a href="momentum-test.html">the test report</a>.</p>
  </section>

  <section class="view" data-view="settings" hidden>
    <h1 class="vh">Settings</h1>
    <h2 id="settingsh">Trade plan</h2>
    <div id="settings"></div>
    <p class="ft">Your goal, AI cap, core share and deposits are under Portfolio → Settings and deposits (saved on this device only).</p>
    <h2>Guide: indicators in plain English</h2>
    <div class="ecard gloss">__GLOSS__</div>
    <h2>About</h2>
    <footer>__FOOTER__</footer>
  </section>
</div>
'''

CSS = r'''
/* ---------- preview: restrained, editorial, mobile first ---------- */
@font-face{font-family:"Inter";src:url(fonts/inter.woff2) format("woff2");font-weight:100 900;font-display:swap}
body.pv{--bg:#f6f5f1;--card:#fffefb;--ink:#17282b;--muted:#5d6a6b;--line:#e3e0d7;--soft:#efede6;
  --green:#1d7556;--green-bg:#e4f1ea;--amber:#94600a;--amber-bg:#f8eed8;--red:#a5372c;--red-bg:#f7e4e0;
  --orange:#a65a12;--orange-bg:#f8e7d6;--grey-bg:#ecebe5;--blue:#1e5e6e;--nav:#103b40;
  font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  font-variant-numeric:tabular-nums;background:var(--bg);color:var(--ink)}
@media (prefers-color-scheme:dark){body.pv{--bg:#0e1415;--card:#151d1f;--ink:#e6ebe9;--muted:#93a19f;--line:#253033;--soft:#1b2427;
  --green:#5cc49a;--green-bg:#12302a;--amber:#e2b35a;--amber-bg:#33290f;--red:#f08b7e;--red-bg:#3a1c18;--orange:#f0a35c;--orange-bg:#35230f;
  --grey-bg:#222b2d;--blue:#7cbccb;--nav:#0a2629}}
.pv .wrap{max-width:1280px;padding:14px 16px 96px}
.pv h1.vh{font:600 30px/1.15 Georgia,"Iowan Old Style","Source Serif Pro",Cambria,serif;letter-spacing:-.01em;margin:10px 0 4px}
.pv h2{font:600 19px/1.3 Georgia,"Iowan Old Style","Source Serif Pro",Cambria,serif;text-transform:none;letter-spacing:0;color:var(--ink);margin:26px 0 10px}
.pv .lede{color:var(--muted);margin:0 0 6px}
.pv .pvnote{font-size:12px;color:var(--muted);border:1px dashed var(--line);border-radius:8px;padding:6px 10px;margin-bottom:6px}
.pv .top .sub{display:none}
.pv .ecard,.pv .tcard,.pv .pick,.pv .item,.pv .bcard,.pv .pfh-item{border-radius:14px;border-color:var(--line);box-shadow:none}
.pv .ecard,.pv .tcard{padding:16px 18px}
.pv .tcard{background:var(--card);border:1px solid var(--line)}
.pv .tcard .qh{display:none}
.pv details.fold{border-top:1px solid var(--line);margin:18px 0 0;padding-top:4px}
.pv details.fold>summary{cursor:pointer;font:600 17px/1.4 Georgia,"Iowan Old Style",Cambria,serif;padding:10px 0;list-style:none}
.pv details.fold>summary::after{content:"+";float:right;color:var(--muted);font-family:Inter,sans-serif}
.pv details.fold[open]>summary::after{content:"−"}
.pv .fresh{font-size:13px;color:var(--muted);margin:0 0 6px}
.pv .fresh .stale{color:var(--amber);font-weight:600}
.pv .kpi{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:2px 0 12px}
.pv .kpi span{display:block;font-size:12.5px;color:var(--muted)}
.pv .kpi b{font-size:27px;font-weight:600;letter-spacing:-.02em;line-height:1.25}
.pv .kpi b.dn{color:var(--red)}
.pv .meter{height:8px;border-radius:99px;background:var(--soft);overflow:hidden;margin:4px 0 2px;position:relative}
.pv .meter i{display:block;height:100%;background:var(--blue)}
.pv .meter.over i{background:var(--red)}
.pv .tag{display:inline-block;font-size:11.5px;font-weight:600;padding:2px 8px;border-radius:99px;background:var(--soft);color:var(--muted);vertical-align:middle}
.pv .tag.warn{background:var(--amber-bg);color:var(--amber)}.pv .tag.ok{background:var(--green-bg);color:var(--green)}
.pv .rel li{margin:6px 0}
.pv .btn.primary{background:var(--nav);color:#fff;border-color:var(--nav)}
/* navigation: bottom bar on phones, side rail on desktop */
.pv .rail{position:fixed;left:0;right:0;bottom:0;z-index:20;display:flex;justify-content:space-around;background:var(--nav);
  padding:6px 4px calc(6px + env(safe-area-inset-bottom));box-shadow:0 -1px 0 rgba(0,0,0,.08)}
.pv .rail .brand{display:none}
.pv .rail a{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;color:#cfe0df;text-decoration:none;font-size:11px;padding:4px 0;border-radius:10px}
.pv .rail a.on{color:#fff;background:rgba(255,255,255,.10)}
.pv .rail svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.pv .pane{display:none}
.pv .opp{display:flex;justify-content:space-between;gap:12px;padding:12px 0;border-bottom:1px solid var(--line);cursor:pointer}
.pv .opp:first-child{padding-top:2px}.pv .opp:last-of-type{border-bottom:0}
.pv .otk{font-size:17px}.pv .osc{text-align:right;min-width:52px}.pv .osc b{display:block;font-size:20px}
.pv .ost{font-size:13.5px;margin:4px 0 2px;color:var(--ink)}
.pv .osc b{font-size:24px;letter-spacing:-.02em;font-weight:600}
/* one small status dot everywhere; the words beside it always carry the meaning */
.pv .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--muted);margin-right:6px;vertical-align:1px;flex:none}
.pv .dot.g{background:var(--green)}.pv .dot.a{background:#c98a1b}.pv .dot.o{background:var(--orange)}.pv .dot.r{background:var(--red)}.pv .dot.b{background:var(--blue)}
.pv .dot.n{background:transparent;box-shadow:inset 0 0 0 1.5px var(--muted)}
.pv .ck{font-weight:700}.pv .ck.g{color:var(--green)}.pv .ck.r{color:var(--red)}.pv .ck.n{color:var(--muted)}
.pv .aplan .dot{margin:6px 0 0 2px}
/* fewer boxes: cards lose their outline, the stock list is one surface */
.pv .ecard,.pv .tcard,.pv .pfh-item{border-color:transparent}
.pv .tcard,.pv .pv .thealth{border-left-width:1px}
.pv .controls{margin:12px 0 10px}
.pv .chips{gap:6px;margin:0 0 14px}
.pv .chip{font-size:12.5px;padding:5px 11px;background:transparent}
.pv .chip.on{background:var(--nav);color:#fff;border-color:var(--nav)}
.pv .list{background:var(--card);border-radius:14px;overflow:hidden;display:block}
.pv .item{border:0;border-bottom:1px solid var(--line);border-radius:0;background:transparent}
.pv .item:last-child{border-bottom:0}
.pv .item .main{display:grid;grid-template-columns:minmax(0,1fr) 66px 64px;grid-template-areas:none;gap:2px 12px;align-items:center;padding:13px 16px}
.pv .rowt{font-weight:600;font-size:16px}.pv .rowt .tag{margin-left:4px;font-size:11px}
.pv .rowc{font-size:12.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pv .rowp{font-size:13px;margin-top:3px}
.pv .rows{font-size:12.5px;margin-top:3px}
.pv .rowk{text-align:right}.pv .rowk b{font-size:20px;font-weight:600;letter-spacing:-.02em}
.pv .mini{width:66px;height:26px;display:block}
.pv .oldp{color:var(--muted)}.pv .oldp em{font-style:normal;border-bottom:1px dotted var(--muted)}
.pv .livep{color:var(--ink);font-weight:600}
.pv .stat{border-radius:12px;background:var(--soft);padding:12px 14px;margin:2px 0 12px}
.pv .stat b.st{display:block;font-size:16px;margin-bottom:2px}
.pv .stat.g{background:var(--green-bg)}.pv .stat.a{background:var(--amber-bg)}.pv .stat.r{background:var(--red-bg)}
.pv .stat .ft{margin-top:4px}
.pv details.hyp{margin:0 0 14px}.pv details.hyp>summary{cursor:pointer;color:var(--blue);font-size:14px;padding:4px 0}
.pv .plan .lstat{display:none}
.pv .detail{background:transparent}
.pv .dhead{display:none}
.pv .rtab{width:100%;border-collapse:collapse;font-size:14px;margin:8px 0 4px}
.pv .rtab td{padding:8px 0;border-top:1px solid var(--line)}.pv .rtab td:last-child{text-align:right;font-weight:600}
.pv a.more{display:inline-block;margin-top:6px;color:var(--blue);font-size:14px}
.pv .tabs{gap:6px}
.pv button,.pv input,.pv select{font-family:inherit}
.pv #pot>h2:first-child,.pv .tcol>h2:first-child{margin-top:14px}
.pv .wtable td{overflow-wrap:anywhere}
@media (max-width:999px){
  .pv .tabs{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;margin:0 -4px;padding:0 4px 6px}
  .pv .tabs button{flex:none}
  .pv .chips{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-16px;padding-right:16px}.pv .chip{flex:none}
  .pv .btn,.pv .tabs button{min-height:40px}
  .pv .controls{display:grid;grid-template-columns:auto minmax(0,1fr) minmax(0,1fr);gap:8px}
  .pv .controls input{grid-column:1/-1;width:100%}.pv .controls select{width:100%;min-width:0;padding-left:8px;padding-right:4px;font-size:14px}
  .pv .seg button{padding-left:10px;padding-right:10px}
}
@media (min-width:1000px){
  .pv .wrap{margin-left:210px;padding:22px 32px 60px}
  .pv .rail{top:0;bottom:0;right:auto;width:210px;flex-direction:column;justify-content:flex-start;gap:4px;padding:22px 12px}
  .pv .rail .brand{display:block;color:#fff;font:600 18px Georgia,serif;margin:0 8px 18px}.pv .rail .brand span{font:500 11px Inter,sans-serif;color:#9fc0bf;margin-left:4px}
  .pv .rail a{flex:none;flex-direction:row;gap:10px;font-size:14px;padding:10px 12px}
  .pv .tgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px;align-items:start}
  .pv .egrid{display:grid;grid-template-columns:minmax(300px,36fr) minmax(0,64fr);gap:20px;align-items:start}
  .pv .pane{display:block;position:sticky;top:16px;max-height:calc(100vh - 32px);overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
  .pv .pane .detail{display:block !important;border:0;padding:0}
  .pv .pempty{color:var(--muted);padding:40px 10px;text-align:center}
  .pv .item.sel{outline:2px solid var(--blue);outline-offset:-2px}
  .pv .egrid .item.open .detail{display:none}
  .pv .ecol{max-height:calc(100vh - 32px);overflow:auto;position:sticky;top:16px;border-radius:14px}
  .pv .pane{border-color:transparent;padding:20px 24px}
  .pv .item.sel{outline:0;background:var(--soft);box-shadow:inset 3px 0 0 var(--blue)}
  .pv .dhead{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:14px}
  .pv .dhead h3{font:600 26px/1.15 Georgia,Cambria,serif;margin:0}.pv .dhead .big{font-size:26px;font-weight:600;letter-spacing:-.02em;text-align:right;line-height:1.15}
}
'''

JS = r'''
// ---------- preview: navigation, Today summaries, desktop detail panel ----------
(function(){
// signal circles become one small dot; ticks and crosses become plain marks; decorative emoji go
const DOT = {"🟢":"g","🟡":"a","🟠":"o","🔴":"r","⚪":"n","⚠":"a"}, CK = {"✅":["g","✓"],"❌":["r","✕"],"➖":["n","–"]};
const SOLO = {"🌳":"b","⚡":"b","➕":"b","🆕":"b","⏸":"a","⛔":"a","✂":"a","💤":"n","⏭":"n"};
const EMO = /[\u{1F000}-\u{1FAFF}\u2600\u26A0-\u26FF\u23E9-\u23FA\u2702\u2795\u2796\u2705\u274C\u2B50]/u;
function tidy(root){
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), hits = [];
  while (w.nextNode()) if (EMO.test(w.currentNode.data) && !/^(SCRIPT|STYLE|TEXTAREA|OPTION|TITLE)$/.test(w.currentNode.parentNode.nodeName)) hits.push(w.currentNode);
  hits.forEach(n => {
    const f = document.createDocumentFragment(), txt = n.data.replace(/[\uFE0F\u200D]/g, "");
    const solo = txt.trim().length <= 2;
    let buf = "", ate = false;
    const flush = () => { if (buf) f.append(buf); buf = ""; };
    for (const ch of txt) {
      if (ate && ch === " ") { continue; }
      ate = false;
      const d = DOT[ch] || (solo && SOLO[ch]);
      if (d) { flush(); const i = document.createElement("i"); i.className = "dot " + d; f.append(i); ate = true; }
      else if (CK[ch]) { flush(); const i = document.createElement("span"); i.className = "ck " + CK[ch][0]; i.textContent = CK[ch][1]; f.append(i); }
      else if (EMO.test(ch)) { ate = true; }
      else buf += ch;
    }
    flush(); n.replaceWith(f);
  });
}
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => { if (n.isConnected) tidy(n.nodeType === 3 ? n.parentNode : n); })))
  .observe(document.body, {childList: true, subtree: true});

// ---- prices: a live price and an old close never look the same ----
const liveOf = r => LIVE && LIVE.prices[r.ticker] && Date.now() - new Date(LIVE.updated) < 3 * 36e5 ? LIVE.prices[r.ticker] : null;
const priceHTML = r => { const l = liveOf(r);
  return l ? `<span class="livep">${px(r, l.p)}</span> <span class="${l.chg >= 0 ? "up" : "dn"}">${sgn(l.chg)}%</span> <span class="ft">live ${LIVE_T}</span>`
    : `<span class="oldp"><em>${px(r, r.close)}</em> close ${fmtDate(r.last_bar)}</span>`; };

// ---- one status per stock. Green only when it's actionable AND the price is live ----
const sigName = s => s.replace(/^[^A-Za-z]+/, "");
const ceilingOf = r => { const m = r.close + (meta.ceiling_atr || 0.25) * r.atr; return r.buy_below ? Math.min(m, r.buy_below) : m; };
function missing(r){
  const e = evaluate(r), f = e.fund, t = Math.round(e.tech * 10) / 10;
  if (e.grid.includes("Earnings")) return "Results are due within a week, so the price could jump either way.";
  if (f <= -1) return `Fundamentals are negative (${sgn(f)}).`;
  if (f >= 1 && t >= 2) return `Close, but ${e.fails.map(c => ({fund: "fundamentals are below +1.5", strong_chart: "the chart score is below +3", not_overbought: "it's overbought", not_stretched: "it has run too far above its 20-day average", evidence: "this plan has lost money on its past setups", coverage: "too few analysts cover it", earnings: "results are due within a week"})[c.k]).join(" and ") || "today's limits are used up"}.`;
  if (f >= 1) return `Fundamentals are ${f >= 2 ? "strong" : "positive"} (${sgn(f)}), but the chart ${t <= -2 ? "is falling" : "hasn't confirmed"} (${sgn(t)}, needs +3).`;
  if (t >= 2) return `The chart is strong (${sgn(t)}), but fundamentals are only neutral (${sgn(f)}, needs +1.5).`;
  return `Neither the fundamentals (${sgn(f)}) nor the chart (${sgn(t)}) is strong enough.`;
}
function status(r){
  const mine = PLAN && PLAN[r.ticker], inPlan = mine && mine.s === "buy", c = ceilingOf(r), l = liveOf(r), p = l ? l.p : r.close;
  const at = `Based on the ${l ? `live price at ${LIVE_T}` : `close on ${fmtDate(r.last_bar)}`}.`;
  const o = ownOf(r.ticker);
  if (o) return {c: {sell: "r", trim: "a", add: "g"}[o] || "n", t: {sell: "You own it: sell", trim: "You own it: trim", add: "You own it: add on a dip", hold: "You own it: hold", sold: "Just sold: wait for a fresh evening scan"}[o], w: mine ? esc(mine.text) : "", at};
  if (!r.top_pick && !inPlan) {
    if (r.signal === "🟢 Buy setup") return {c: "n", hyp: 1, t: "Passes the checks, but not a top pick today", w: r.gate_note ? esc(r.gate_note) + "." : "Today's limit on top picks is already used.", at};
    return {c: "n", hyp: 1, t: `${sigName(r.signal)}: entry conditions not met`, w: missing(r), at};
  }
  if (p <= r.stop) return {c: "r", t: "Below its stop: don't buy", w: `The stop is ${px(r, r.stop)}. The idea has failed.`, at};
  if (p > c) return {c: "a", t: "Above the buy-up-to price: wait", w: `Buy only at ${px(r, c)} or lower.`, at};
  if (meta.swing_paused) return {c: "n", hyp: 1, t: "Swing buying is paused", w: "The paper trades haven't earned it.", at};
  if (mine && mine.s === "skip") return {c: "n", t: "Top pick, but not funded in your plan today", w: esc(mine.text), at};
  return l ? {c: "g", t: `In the entry zone now: up to ${px(r, c)}`, w: "", at}
    : {c: "n", t: `Top pick: buy only at ${px(r, c)} or lower`, w: "No live price right now, so check the current price before acting.", at};
}
liveStatus = () => "";
const _tp = tradePlan;
tradePlan = function(r){
  const s = status(r), base = _tp(r);
  const ind = s.hyp && base && r.atr ? `<div class="ft">Indicative entry ceiling ${px(r, ceilingOf(r))}. ${s.at}</div>` : `<div class="ft">${s.at}</div>`;
  const head = `<div class="stat ${s.c}"><b class="st">${s.t}</b>${s.w}${ind}</div>`;
  if (!s.hyp || !base) return head + base;
  return head + `<details class="hyp"><summary>Show the hypothetical trade plan</summary>${base.replace(/<div class="qh">Trade plan[^<]*<\/div>/, '<div class="qh">Hypothetical: only if it becomes a top pick</div>')}</details>`;
};
function mini(a){
  if (!a || a.length < 2) return "";
  const mn = Math.min(...a), k = (Math.max(...a) - mn) || 1;
  return `<svg class="mini" viewBox="0 0 66 26" role="img" aria-label="Last 60 days"><polyline fill="none" stroke="var(--muted)" stroke-width="1.4" stroke-linejoin="round" points="${a.map((v, i) => `${(i / (a.length - 1) * 64 + 1).toFixed(1)},${(24 - (v - mn) / k * 22).toFixed(1)}`).join(" ")}"/></svg>`;
}
const _item = item;
item = function(r){
  const h = _item(r), i = h.indexOf('<div class="main">'), j = h.indexOf('<div class="detail">') + 20;
  return h.slice(0, i) + `<div class="main">
      <div style="min-width:0"><div class="rowt">${esc(r.ticker)} <span class="mk">${r.market}</span>${buyable(r) ? '<span class="tag ok">top pick</span>' : ""}</div>
        <div class="rowc">${esc(r.company)}</div><div class="rows">${esc(callOf(r))}${r.change && r.change !== "top_in" && CHG[r.change] && !ownOf(r.ticker) ? ` <span class="ft">· ${esc(CHG[r.change][1])}</span>` : ""}</div>
        <div class="rowp">${priceHTML(r)}</div></div>
      ${mini(r.spark) || "<span></span>"}
      <div class="rowk"><b>${sgn(r.composite)}</b><div class="ft">Fund ${sgn(r.fund_score)}<br>Tech ${sgn(r.tech_score)}</div></div>
    </div>
    <div class="detail"><div class="dhead"><div><h3>${esc(r.company)}</h3><div class="ft">${esc(r.ticker)} · ${esc(r.category)} · ranked ${r.rank_overall} of ${rows.length}, #${r.rank_category} in its category</div><div class="rowp">${priceHTML(r)}</div></div><div class="big">${sgn(r.composite)}<div class="ft">score of ±10</div></div></div>` + h.slice(j);
};
// Market: one conclusion, the detail on demand (chart-signal health is under Scanner reliability)
todayCard = function(){
  const m = meta.mood || {}, earn = rows.filter(r => r.signal.includes("Earnings")).map(r => r.ticker);
  const checks = (m.checks || []).map(c => `<li>${mark(c.ok)}<span>${esc(c.label)}</span><span class="d">${esc(c.detail)}</span></li>`).join("");
  $("today").innerHTML = `<div class="ecard"><div class="tmood" style="margin:0 0 6px">${esc(m.line || "No market reading today.")}</div>
    ${meta.pause_reason ? `<p class="etext"><b>No new buys:</b> ${esc(meta.pause_reason)}. Check the stops on anything you hold.</p>` : ""}
    ${earn.length ? `<p class="etext">Reporting within a week: ${earn.map(esc).join(", ")}.</p>` : ""}
    ${checks ? `<details><summary>How this is worked out</summary><ul class="checks" style="margin-top:6px">${checks}</ul>${m.uk_note ? `<div class="ft">${esc(m.uk_note)}</div>` : ""}<div class="ft">Risk-on allows up to 5 top picks, neutral 3, risk-off none. Never more than 2 from one category.</div></details>` : ""}
    <div class="ft" id="livenote"></div></div>`;
};
safe("today", todayCard);
const nch = ((meta.changes || {}).items || []).length;
$("chsum").textContent = `What changed since the last scan (${nch})`;

const VIEWS = ["today", "explore", "portfolio", "lab", "settings"];
const desk = () => matchMedia("(min-width:1000px)").matches;
function show(v){
  if (!VIEWS.includes(v)) v = "today";
  document.querySelectorAll(".view").forEach(s => s.hidden = s.dataset.view !== v);
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", a.dataset.v === v));
}
window.showView = v => { if (location.hash !== "#" + v) location.hash = v; else show(v); };
addEventListener("hashchange", () => { show(location.hash.slice(1)); scrollTo(0, 0); });
show(location.hash.slice(1));

// anything that used to scroll to the stock list now opens Explore first
const _scroll = Element.prototype.scrollIntoView;
Element.prototype.scrollIntoView = function(o){
  if ((this.id === "list" || this.id === "allh") && location.hash !== "#explore") { location.hash = "explore"; setTimeout(() => _scroll.call(this, o), 30); return; }
  return _scroll.call(this, o);
};

// desktop: open a stock's analysis in the side panel instead of inline
let selT = null;
function toPane(it){
  const pane = $("pane"), d = it && it.querySelector(".detail");
  if (!d) return;
  document.querySelectorAll("#list .item.sel").forEach(x => x.classList.remove("sel"));
  // put the previous stock's analysis back in its row, so it can be opened again
  const old = pane.querySelector(".detail"), home = old && $("list").querySelector(`.item[data-t="${CSS.escape(pane.dataset.t || "")}"]`);
  if (home && !home.querySelector(".detail")) home.appendChild(old);
  pane.innerHTML = ""; pane.dataset.t = it.dataset.t; selT = it.dataset.t;
  pane.appendChild(d); it.classList.add("sel"); it.classList.remove("open");
  pane.scrollTop = 0;
}
$("list").addEventListener("click", e => {
  const m = e.target.closest(".item .main");
  if (!m || !desk()) return;
  e.stopPropagation(); toPane(m.parentElement);
}, true);
const _list = list;
list = function(openFirst){
  _list(openFirst);
  if (!desk()) return;
  const open = $("list").querySelector(".item.open") || (selT && $("list").querySelector(`.item[data-t="${CSS.escape(selT)}"]`));
  const first = open || $("list").querySelector(".item");      // never an empty workspace on desktop
  if (first) toPane(first);
};
list();

// Today: date and data freshness, with stale data called out
const now = new Date(), iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const exp = new Date(now); do exp.setDate(exp.getDate() - 1); while ([0, 6].includes(exp.getDay()) || ["12-25", "01-01"].includes(iso(exp).slice(5)));
const behind = meta.latest_bar < iso(exp);
$("tdate").textContent = now.toLocaleDateString("en-GB", {weekday: "long", day: "numeric", month: "long"});
function freshness(){
  const live = LIVE && Date.now() - new Date(LIVE.updated) < 3 * 36e5 ? `live prices at ${LIVE_T}` : "no live prices right now";
  const stale = behind ? ` <span class="stale">· a more recent session may be missing</span>` : "";
  const miss = meta.skipped && meta.skipped.length ? ` · no data: ${esc(meta.skipped.join(", "))}` : "";
  $("fresh").innerHTML = `${meta.scanned} stocks · scores from the close on ${fmtDate(meta.latest_bar)} · ${live}${miss}${stale}${meta.demo ? ' <span class="stale">· demo data</span>' : ""}`;
}
freshness();
setTimeout(freshness, 2500);

// Today: your pot, room and plan (needs the unlocked portfolio)
function potLocked(msg){
  $("pot").innerHTML = `<h2>Your plan today</h2><div class="ecard"><p class="etext">${msg}</p>
    <button class="btn primary" onclick="showView('portfolio')">Open Portfolio</button></div>`;
}
potLocked("Your personal plan needs your portfolio. Unlock it once in Portfolio; with “Remember” ticked, it opens here automatically.");
setTimeout(() => { if (!window.PF && $("pfh").hidden) { potLocked("No Trading 212 portfolio is connected, so there's no personal plan yet. See the README to connect it (read-only)."); $("nopf").innerHTML = `<div class="nopick">No portfolio connected.</div>`; } }, 3000);
const _rp = renderPortfolio;
renderPortfolio = function(pf){
  _rp(pf); window.PF = pf;
  try { potToday(pf); } catch (e) { console.error("pot", e); }
  try { weekly(); } catch (e) {}
};
// "Lock" clears your money from every section, not just Portfolio
const _lock = lockedView;
lockedView = function(){
  _lock.apply(this, arguments); window.PF = null; PLAN = null;
  potLocked("Locked. Unlock your portfolio again to see your plan."); picks(); list(); weekly();
};
function potToday(pf){
  const G = {...defGoal(pf), ...(loadGoal() || {})}, P = actionPlan(pf, G), E = pf.total;
  const ai = P.core0 + P.swing0, share = ai / E, room = Math.max(0, Math.min(P.cap * E - ai, pf.cash));
  picks(); $("pot").innerHTML = `<h2>Your pot</h2><div class="ecard">
    <div class="kpi"><div><span>Total</span><b>${gbp(E)}</b></div><div><span>In AI</span><b class="${share > P.cap + 0.005 ? "dn" : ""}">${Math.round(share * 100)}%</b></div><div><span>Room left</span><b>${gbp(P.roomAfterSells)}</b></div></div>
    <div class="meter ${share > P.cap ? "over" : ""}"><i style="width:${Math.min(100, share / P.cap * 100)}%"></i></div>
    <div class="ft">AI money ${gbp(ai)} of a ${Math.round(P.cap * 100)}% cap (${gbp(P.cap * E)}): core ETF ${gbp(P.core0)}, swing ${gbp(P.swing0)}. Cash ${gbp(pf.cash)}.
      If AI stocks fell 40%, the pot would lose about ${gbp(ai * 0.4)}.</div></div>
    <h2>Your plan today</h2><div class="ecard"><ul class="aplan">${P.A.map(a => `<li><span>${a.icon}</span><span><b>${esc(a.title)}</b><div class="ft">${a.why}</div></span></li>`).join("")}</ul>
    ${P.skipped.length ? `<div class="ft">${P.skipped.length} idea${P.skipped.length === 1 ? "" : "s"} not funded today (${P.skipped.map(s => esc(s.t)).join(", ")}).</div>` : ""}
    <div class="wbtns"><button class="btn" onclick="showView('portfolio')">Holdings, goal and settings</button></div></div>`;
}

// Today: how much to trust the scanner, from FORWARD evidence first
function reliability(){
  const P = meta.paper || {}, B = meta.core_bench || {}, H = meta.health || {};
  const n = P.closed || 0;
  const tag = n >= 30 ? (P.avg_r > 0 ? '<span class="tag ok">Earning its keep</span>' : '<span class="tag warn">Not earning its keep</span>')
            : '<span class="tag warn">Not enough forward evidence yet</span>';
  const bdays = B.days || 0, R = B.rules || {}, hs = {working: "Working", weak: "Weak", failing: "Failing"}[H.state] || "Not available";
  $("reliab").innerHTML = `<div class="ecard">${tag}<table class="rtab">
      <tr><td>Finished paper trades</td><td>${n} of 30</td></tr>
      ${n ? `<tr><td>Average result, after costs</td><td>${sgn(P.avg_r.toFixed(2))}R</td></tr>` : ""}
      <tr><td>Forward test of the core rules</td><td>${bdays} day${bdays === 1 ? "" : "s"}</td></tr>
      <tr><td>Chart signals, last 3 months (backtest)</td><td>${hs}</td></tr></table>
    <a class="more" href="#lab">View the evidence →</a></div>`;
  $("reliabfull").innerHTML = `<div class="ecard">
    <ul class="ulist rel">
      <li><b>Swing picks, live paper record:</b> ${n ? `${n} finished trade${n === 1 ? "" : "s"}, ${Math.round(P.win_rate * 100)}% won, average ${sgn(P.avg_r.toFixed(2))}R after costs` : "no finished trades yet"} <span class="ft">(${n} of 30 needed to judge)</span>.</li>
      <li><b>Core rules, frozen forward test:</b> ${bdays ? `${bdays} day${bdays === 1 ? "" : "s"} in. Equal-weight AI ${pct(R.equal_weight && R.equal_weight.ret)}, momentum baseline ${pct(R.baseline_v1 && R.baseline_v1.ret)}, candidate A ${pct(R.candidate_a && R.candidate_a.ret)}` : "starts with the next evening scan"}. <span class="ft">Months are needed before this means anything.</span></li>
      <li><b>Backtest, last 3 months:</b> ${esc(H.line || "not available")} <span class="ft">(history, already looked at: weaker evidence)</span></li>
    </ul>
    <div class="ft">Past research: picking AI stocks added little over owning the sector, once hindsight was removed. Treat picks as ideas to check, not predictions.</div></div>`;
}
reliability();

// Today: opportunities at a glance (the full plan, workings and evidence open in Explore)
picks = function(){
  const ps = rows.filter(buyable).sort((a, b) => b.composite - a.composite);
  if (!ps.length) { $("picks").innerHTML = `<div class="nopick">No stock passed every check today. That's normal: no trade is better than a weak one.</div>`; return; }
  const ch = Object.fromEntries(((meta.changes || {}).items || []).map(i => [i.ticker, i.kind]));
  $("picks").innerHTML = `<div class="ecard opps">${ps.map(r => { const s = status(r);
    return `<div class="opp" data-t="${esc(r.ticker)}">
      <div><b class="otk">${esc(r.ticker)}</b> <span class="mk">${r.market}</span> ${ch[r.ticker] === "top_in" ? '<span class="tag">new</span>' : ""}
        <div class="ft">${esc(r.company)} · ${esc(r.category)}</div>
        <div class="ost"><i class="dot ${s.c}"></i>${s.t}</div>
        <div class="rowp">${priceHTML(r)}</div></div>
      <div class="osc"><b>${sgn(r.composite)}</b><span class="ft">score</span></div></div>`; }).join("")}
    <div class="ft">Tap a stock for its trade plan, workings and evidence.</div></div>`;
  freshness();
  $("picks").querySelectorAll(".opp").forEach(o => o.onclick = () => {
    state.q = o.dataset.t; $("q").value = o.dataset.t; state.cat = ""; $("cat").value = ""; state.sig = ""; chips(); list(true);
    showView("explore");
  });
};
safe("picks", picks);

// Lab: the frozen forward record in full
function benchCard(){
  const B = meta.core_bench || {}, R = B.rules || {};
  const name = {equal_weight: "Equal-weight AI list", baseline_v1: "Momentum baseline (6 months, top 4)", candidate_a: "Candidate A (blended, 8, inverse-vol)"};
  $("bench").innerHTML = B.days ? `<div class="ecard"><p class="etext">Started ${fmtDate(B.start)} · ${B.days} trading day${B.days === 1 ? "" : "s"} · £100 start, after costs, in pounds. Frozen: these rules can't be changed now, so this is the clean test. Falls are measured from the £100 put in, so buying costs count.</p>
    <table class="etable"><tr><th>Rule</th><th class="n">Return</th><th class="n">Worst fall</th><th>Holding now</th></tr>
    ${Object.entries(R).map(([k, v]) => `<tr><td>${esc(name[k] || k)}</td><td class="n">${pct(v.ret)}</td><td class="n">${pct(v.max_dd)}</td><td class="ft">${k === "equal_weight" ? `all ${(v.holdings || "").split(" ").filter(Boolean).length} stocks on the list` : esc(v.holdings || "—")}</td></tr>`).join("")}</table></div>`
    : `<div class="nopick">The frozen forward test starts with the next evening scan.</div>`;
}
safe("bench", benchCard);

// Today: a short weekend review
function weekly(){
  const w = new Date().getDay();
  if (w !== 0 && w !== 6) { $("weekly").innerHTML = ""; return; }
  const G = window.PF ? {...defGoal(window.PF), ...(loadGoal() || {})} : null;
  const due = G && (!G.core_review || -daysTo(G.core_review) >= 28);
  $("weekly").innerHTML = `<h2>Weekend review</h2><div class="ecard"><ol class="ulist">
    <li>${due ? "<b>Core review is due.</b> Check the core line in your plan, then mark it done in Portfolio." : "Core review: not due yet."}</li>
    <li>Look at the forward record in <a href="#lab">Lab</a>: paper trades and the frozen core test.</li>
    <li>Score your own calls under <a href="#lab">Your calls vs the scanner</a>.</li>
    <li>Record any deposits in Portfolio → Settings and deposits.</li></ol></div>`;
}
weekly();
})();
'''


def build(template: str) -> str:
    body_start = template.index("<body>")
    script_start = template.index("<script>", body_start)
    old = template[body_start:script_start]
    gloss = re.search(r'<div class="ecard gloss">(.*?)</div>\s*\n\s*<footer>', old, re.S)
    foot = re.search(r"<footer>(.*?)</footer>", old, re.S)
    body = BODY.replace("__GLOSS__", gloss.group(1) if gloss else "").replace("__FOOTER__", foot.group(1) if foot else "")
    html = template[:body_start] + body + template[script_start:]
    html = html.replace("</style>", CSS + "\n</style>", 1)
    html = html.replace("<title>AI Stock Scanner</title>", "<title>AI Scanner · preview</title>")
    tail = html.rindex("</script>")
    return html[:tail] + JS + html[tail:]
