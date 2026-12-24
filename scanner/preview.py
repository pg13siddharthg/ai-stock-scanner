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
        <h2>How much to trust today</h2>
        <div id="reliab"></div>
      </div>
      <div class="tcol">
        <h2>Market</h2>
        <div id="today"></div>
        <h2>New opportunities</h2>
        <div id="picks"></div>
        <details class="fold"><summary>What changed since the last scan</summary><div id="changes"></div></details>
      </div>
    </div>
  </section>

  <section class="view" data-view="explore" hidden>
    <h1 class="vh">Explore</h1>
    <h2>Core ETF</h2>
    <div id="coresec"></div>
    <h2>Signals</h2>
    <div class="chips" id="chips"></div>
    <details class="fold"><summary>Category leaders</summary><div class="best" id="best"></div></details>
    <h2 id="allh">All stocks</h2>
    <div class="egrid">
      <div class="ecol">
        <div class="controls">
          <input id="q" type="search" placeholder="Search ticker or company">
          <div class="seg" id="mkt"><button data-v="" class="on">All</button><button data-v="US">US</button><button data-v="UK">UK</button></div>
          <select id="cat"><option value="">All categories</option></select>
          <select id="sort">
            <option value="rank_overall">Sort: overall rank</option>
            <option value="tech_score">Sort: tech score</option>
            <option value="fund_score">Sort: fund score</option>
            <option value="chg_1d">Sort: today's move</option>
            <option value="chg_20d">Sort: 20-day move</option>
          </select>
        </div>
        <div class="list" id="list"></div>
      </div>
      <aside class="pane" id="pane"><div class="pempty">Select a stock to see its analysis here.</div></aside>
    </div>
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
body.pv{--bg:#f6f5f1;--card:#fffefb;--ink:#17282b;--muted:#5d6a6b;--line:#e3e0d7;--soft:#efede6;
  --green:#1d7556;--green-bg:#e4f1ea;--amber:#94600a;--amber-bg:#f8eed8;--red:#a5372c;--red-bg:#f7e4e0;
  --orange:#a65a12;--orange-bg:#f8e7d6;--grey-bg:#ecebe5;--blue:#1e5e6e;--nav:#103b40;
  font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  font-variant-numeric:tabular-nums;background:var(--bg);color:var(--ink)}
@media (prefers-color-scheme:dark){body.pv{--bg:#0e1415;--card:#151d1f;--ink:#e6ebe9;--muted:#93a19f;--line:#253033;--soft:#1b2427;
  --green:#5cc49a;--green-bg:#12302a;--amber:#e2b35a;--amber-bg:#33290f;--red:#f08b7e;--red-bg:#3a1c18;--orange:#f0a35c;--orange-bg:#35230f;
  --grey-bg:#222b2d;--blue:#7cbccb;--nav:#0a2629}}
.pv .wrap{max-width:1180px;padding:14px 16px 96px}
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
.pv .kpi{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:6px 0 10px}
.pv .kpi div{background:var(--soft);border-radius:10px;padding:10px 12px}
.pv .kpi span{display:block;font-size:11.5px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.pv .kpi b{font-size:20px;font-weight:600}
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
.pv .ost{font-size:13.5px;margin:4px 0 2px}.pv .ost::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:var(--muted)}
.pv .ost.up::before{background:var(--green)}.pv .ost.am::before{background:var(--amber)}.pv .ost.dn::before{background:var(--red)}
@media (min-width:1000px){
  .pv .wrap{margin-left:210px;padding:22px 32px 60px}
  .pv .rail{top:0;bottom:0;right:auto;width:210px;flex-direction:column;justify-content:flex-start;gap:4px;padding:22px 12px}
  .pv .rail .brand{display:block;color:#fff;font:600 18px Georgia,serif;margin:0 8px 18px}.pv .rail .brand span{font:500 11px Inter,sans-serif;color:#9fc0bf;margin-left:4px}
  .pv .rail a{flex:none;flex-direction:row;gap:10px;font-size:14px;padding:10px 12px}
  .pv .tgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px;align-items:start}
  .pv .tcol>h2:first-child{margin-top:8px}
  .pv .egrid{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:22px;align-items:start}
  .pv .pane{display:block;position:sticky;top:16px;max-height:calc(100vh - 32px);overflow:auto;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
  .pv .pane .detail{display:block !important;border:0;padding:0}
  .pv .pempty{color:var(--muted);padding:40px 10px;text-align:center}
  .pv .item.sel{outline:2px solid var(--blue);outline-offset:-2px}
  .pv .egrid .item.open .detail{display:none}
  /* the list column is narrow on desktop: use the compact phone row */
  .pv .egrid .main{grid-template-columns:28px minmax(0,1fr) auto;grid-template-areas:"r n s" "r c c";row-gap:8px}
  .pv .egrid .rank{grid-area:r;align-self:start;padding-top:2px}.pv .egrid .name{grid-area:n}.pv .egrid .sig{grid-area:s;align-items:flex-end}
  .pv .egrid .comp{grid-area:c}.pv .egrid .price{display:none}.pv .egrid .sig .ft{display:none}.pv .egrid .ftm{display:inline}
}
'''

JS = r'''
// ---------- preview: navigation, Today summaries, desktop detail panel ----------
(function(){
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
  if (open) toPane(open);
};

// Today: date and data freshness, with stale data called out
const runD = new Date(meta.run_date + "T12:00:00"), now = new Date();
let bdays = 0; for (let d = new Date(runD); d < now; d.setDate(d.getDate() + 1)) { const w = d.getDay(); if (d > runD && w && w < 6) bdays++; }
$("tdate").textContent = now.toLocaleDateString("en-GB", {weekday: "long", day: "numeric", month: "long"});
function freshness(){
  const live = LIVE ? `live prices ${LIVE_T}` : "no live prices yet today";
  const stale = bdays > 1 ? ` <span class="stale">· last scan ${bdays} working days ago: data may be stale</span>` : "";
  const miss = meta.skipped && meta.skipped.length ? ` · no data: ${esc(meta.skipped.join(", "))}` : "";
  $("fresh").innerHTML = `${meta.scanned} stocks · scores from the close on ${fmtDate(meta.latest_bar)} · ${live}${miss}${stale}${meta.demo ? ' <span class="stale">· demo data</span>' : ""}`;
}
freshness();
const _loadLive = loadLive;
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
function potToday(pf){
  const G = {...defGoal(pf), ...(loadGoal() || {})}, P = actionPlan(pf, G), E = pf.total;
  const ai = P.core0 + P.swing0, share = ai / E, room = Math.max(0, Math.min(P.cap * E - ai, pf.cash));
  $("pot").innerHTML = `<h2>Your pot</h2><div class="ecard">
    <div class="kpi"><div><span>Total</span><b>${gbp(E)}</b></div><div><span>In AI</span><b class="${share > P.cap + 0.005 ? "dn" : ""}">${Math.round(share * 100)}%</b></div><div><span>Room after sells</span><b>${gbp(P.roomAfterSells)}</b></div></div>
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
  const bdays = B.days || 0, R = B.rules || {};
  $("reliab").innerHTML = `<div class="ecard">${tag}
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
  const ps = rows.filter(r => r.top_pick).sort((a, b) => b.composite - a.composite);
  if (!ps.length) { $("picks").innerHTML = `<div class="nopick">No stock passed every check today. That's normal: no trade is better than a weak one.</div>`; return; }
  const ch = Object.fromEntries(((meta.changes || {}).items || []).map(i => [i.ticker, i.kind]));
  const entry = r => {
    const ceil = Math.min(r.close + (meta.ceiling_atr || 0.25) * r.atr, r.buy_below || Infinity);
    const p = LIVE && LIVE.prices[r.ticker] ? LIVE.prices[r.ticker].p : r.close;
    return p <= r.stop ? ["dn", "below its stop"] : p > ceil ? ["am", `above buy-up-to ${px(r, ceil)}: wait`] : ["up", `in the entry zone, up to ${px(r, ceil)}`];
  };
  $("picks").innerHTML = `<div class="ecard opps">${ps.map(r => { const [c, t] = entry(r), E = r.evidence || {};
    return `<div class="opp" data-t="${esc(r.ticker)}">
      <div><b class="otk">${esc(r.ticker)}</b> <span class="mk">${r.market}</span> ${ch[r.ticker] === "top_in" ? '<span class="tag">new</span>' : ""}
        <div class="ft">${esc(r.company)} · ${esc(r.category)}</div>
        <div class="ost ${c}">${t}</div>
        <div class="ft">${E.trades ? `This plan on its past setups: ${sgn(E.avg_r.toFixed(2))}R over ${E.trades} trades` : "Too few past setups to judge"}</div></div>
      <div class="osc"><b>${sgn(r.composite)}</b><span class="ft">score</span></div></div>`; }).join("")}
    <div class="ft">Tap a stock for its full trade plan, workings and evidence. Whether you can afford it is in your plan above.</div></div>`;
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
  $("bench").innerHTML = B.days ? `<div class="ecard"><p class="etext">Started ${fmtDate(B.start)} · ${B.days} trading day${B.days === 1 ? "" : "s"} · £100 start, after costs, in pounds. Frozen: these rules can't be changed now, so this is the clean test. The first day's small loss is just the cost of buying in.</p>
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
