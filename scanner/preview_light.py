"""Second visual preview: a light, white-canvas look. Written to docs/preview-light.html.

It is preview.py's page with a different skin: same data, calculations, tabs, plan and security.
Only styling, the Today header, the watchlist rows and the company page layout differ.
Price charts use docs/history.json (daily closes the scan already downloads). Nothing is made up:
if there isn't enough genuine history, the page says so instead of drawing a line.
"""
import json
from pathlib import Path

import pandas as pd

from . import preview

DOMAINS = {
    "NVDA": "nvidia.com", "AMD": "amd.com", "AVGO": "broadcom.com", "MRVL": "marvell.com", "CBRS": "cerebras.ai",
    "ARM": "arm.com", "MU": "micron.com", "SKHY": "skhynix.com", "SNDK": "sandisk.com", "STX": "seagate.com",
    "WDC": "westerndigital.com", "TSM": "tsmc.com", "ASML": "asml.com", "AMAT": "appliedmaterials.com",
    "LRCX": "lamresearch.com", "KLAC": "kla.com", "ANET": "arista.com", "ALAB": "asteralabs.com", "CRDO": "credosemi.com",
    "COHR": "coherent.com", "LITE": "lumentum.com", "VRT": "vertiv.com", "ETN": "eaton.com", "GEV": "gevernova.com",
    "CEG": "constellationenergy.com", "VST": "vistracorp.com", "CRWV": "coreweave.com", "NBIS": "nebius.com",
    "ORCL": "oracle.com", "DELL": "dell.com", "SMCI": "supermicro.com", "MSFT": "microsoft.com", "GOOGL": "abc.xyz",
    "AMZN": "amazon.com", "META": "meta.com", "SPCX": "spacex.com", "PLTR": "palantir.com", "SNOW": "snowflake.com",
    "NOW": "servicenow.com", "CRM": "salesforce.com", "MDB": "mongodb.com", "DDOG": "datadoghq.com",
    "CRWD": "crowdstrike.com", "PANW": "paloaltonetworks.com", "ZS": "zscaler.com", "NET": "cloudflare.com",
    "TSLA": "tesla.com", "ISRG": "intuitive.com", "SYM": "symbotic.com", "TER": "teradyne.com",
    "RPI.L": "raspberrypi.com", "IQE.L": "iqep.com", "OXIG.L": "oxinst.com", "VLX.L": "volex.com",
    "RR.L": "rolls-royce.com", "NG.L": "nationalgrid.com", "DPLM.L": "diplomaplc.com", "CCC.L": "computacenter.com",
    "SCT.L": "softcat.com", "REL.L": "relx.com", "LSEG.L": "lseg.com", "EXPN.L": "experianplc.com", "SGE.L": "sage.com",
    "KNOS.L": "kainos.com", "OCDO.L": "ocadogroup.com", "SMGB.L": "vaneck.com",
}


def write_history(hists: dict, markets: dict, etf: tuple | None, path: Path, days: int = 252) -> None:
    """One year of daily closes for the public list and the core ETF. Never private holdings."""
    series = {t: h["Close"].dropna().tail(days) for t, h in hists.items() if t in markets}
    cal = {}
    for m in set(markets.values()):
        dates = [tuple(s.index.strftime("%Y-%m-%d")) for t, s in series.items() if markets[t] == m]
        if dates:
            cal[m] = max(set(dates), key=dates.count)
    out = {"cal": {m: list(d) for m, d in cal.items()}, "s": {}}
    for t, s in series.items():
        d = tuple(s.index.strftime("%Y-%m-%d"))
        x = {"c": [float(f"{v:.6g}") for v in s]}
        if d != cal[markets[t]][-len(d):]:
            x["d"] = list(d)                    # its dates differ from its market's: keep its own
        out["s"][t] = x
    if etf and etf[1] is not None and len(etf[1]):
        s = etf[1]["Close"].dropna().tail(days)
        out["s"][etf[0]] = {"c": [float(f"{v:.6g}") for v in s], "d": list(s.index.strftime("%Y-%m-%d"))}
    path.write_text(json.dumps(out, separators=(",", ":")))


CSS = r'''
/* ================= light skin ================= */
body.pv.tl{--bg:#fff;--card:#f5f7f9;--ink:#15202b;--muted:#64717f;--line:#e9edf1;--soft:#edf1f4;--acc:#00a9e6;--acct:#0077a3;--accbg:#e4f5fc;
  --green:#0b8457;--green-bg:#e3f5ec;--amber:#946000;--amber-bg:#fdf3dd;--red:#cf3340;--red-bg:#fdebec;--orange:#b85c00;--orange-bg:#fdeedd;
  --grey-bg:#edf1f4;--blue:#0077a3;--nav:#0077a3;color-scheme:light;background:#fff;font-family:Inter,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
.tl h1.vh,.tl h2,.tl .dhead h3,.tl details.fold>summary,.tl .rail .brand{font-family:inherit}
.tl h1.vh{font-size:28px;font-weight:700;letter-spacing:-.025em}
.tl h2{font-size:19px;font-weight:650;letter-spacing:-.015em;margin:32px 0 12px}
.tl details.fold>summary{font-size:16px;font-weight:600;color:var(--ink)}
.tl .ecard,.tl .tcard,.tl .pfh-item,.tl .bcard,.tl .nopick,.tl .pvnote{border:0;border-radius:18px;background:var(--card)}
.tl .ecard .ecard,.tl .ecard .plan{background:transparent}
.tl .pvnote{padding:10px 16px;margin-bottom:14px}.tl .pvnote a{color:var(--acct)}
.tl .plan,.tl .qread,.tl .verdict,.tl .stat,.tl .note{border-radius:16px}
.tl .plan,.tl .qread{border:0;background:var(--card)}
.tl .meter,.tl .gbar,.tl .wbar{background:#e2e8ed}.tl .meter i{background:var(--acc)}.tl .meter i,.tl .gbar i{border-radius:99px;transition:width .5s ease}
.tl .meter.over i{background:var(--red)}
.tl .btn,.tl .btn.primary{border:0;border-radius:99px;background:var(--accbg);color:#005f85;font-weight:600;padding:10px 18px;transition:background .15s}
.tl .btn:hover{background:#d3eefa}.tl .btn.primary{background:var(--acct);color:#fff}.tl .btn.primary:hover{background:#00658b}
.tl input,.tl select,.tl .seg{border:0;background:var(--soft);border-radius:14px}
.tl .seg{padding:3px;overflow:visible}.tl .seg button{border:0;border-radius:11px;background:transparent}.tl .seg button.on{background:#fff;color:var(--ink);font-weight:600;box-shadow:0 1px 2px rgba(20,40,60,.10)}
.tl :focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.tl .chip{border:0;background:var(--soft);transition:background .15s}.tl .chip.on{background:var(--accbg);color:#005f85;font-weight:600}
.tl .tabs button{border:0;border-radius:0;background:transparent;color:var(--muted);padding:10px 2px;margin-right:16px;border-bottom:2px solid transparent;transition:color .15s,border-color .15s}
.tl .tabs button.on{background:transparent;color:var(--ink);font-weight:600;border-bottom-color:var(--acc)}
.tl .tabs{gap:0;border-bottom:1px solid var(--line);margin-bottom:16px}
.tl .grid td.hit{background:var(--accbg);color:var(--ink)}
.tl .tag.ok{background:var(--green-bg)}
/* navigation */
.tl .rail{background:#fff;box-shadow:0 -1px 0 var(--line)}
.tl .rail a{color:var(--muted);transition:color .15s;min-height:50px;justify-content:center}
.tl .rail a.on{background:transparent;color:var(--acct);font-weight:600}.tl .rail a.on svg{stroke:var(--acc);stroke-width:2}
/* logos */
.tl .logo{position:relative;width:40px;height:40px;border-radius:50%;background:var(--soft);display:flex;align-items:center;justify-content:center;font-size:12.5px;font-weight:650;color:var(--muted);overflow:hidden;flex:none}
.tl .logo.lg{width:52px;height:52px;font-size:15px}
.tl .logo img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;opacity:0;transition:opacity .25s;box-shadow:inset 0 0 0 1px var(--line);border-radius:50%;padding:18%}
.tl .logo img.ok{opacity:1}
/* Today */
.tl .hero .lab{font-size:14px;color:var(--muted)}
.tl .hero .val{font-size:46px;font-weight:700;letter-spacing:-.04em;line-height:1.1;margin:2px 0}
.tl .hero .pl{font-size:15px;font-weight:600}.tl .hero .pl span{font-weight:400;color:var(--muted)}
.tl .trio{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0 10px}
.tl .trio div{background:var(--card);border-radius:16px;padding:13px 14px;min-width:0}
.tl .trio span{display:block;font-size:12.5px;color:var(--muted)}.tl .trio b{font-size:20px;font-weight:650;letter-spacing:-.02em}
.tl .opps{padding:4px 18px 14px}
.tl .opp{align-items:center;padding:14px 0}.tl .opp>div:nth-child(2){flex:1;min-width:0}
.tl .opp .otk{font-size:15.5px;font-weight:600}
/* chart */
.tl .ch{margin:8px 0 4px}.tl .ch g[hidden]{display:none}
.tl .verdict{border-left:0;padding:12px 16px}.tl .v-buy{background:var(--green-bg)}.tl .v-sell{background:var(--red-bg)}
.tl .opp:first-child{padding-top:14px}.tl .hero{margin-top:18px}.tl .dhead h3{margin:0 0 2px}
.tl .ch svg{display:block;width:100%;height:auto;touch-action:pan-y;overflow:visible;cursor:crosshair}
.tl .ch .ci{display:flex;justify-content:space-between;font-size:13px;color:var(--muted);min-height:20px}
.tl .ch .ci b{color:var(--ink);font-weight:600}
.tl .ranges{display:flex;gap:4px;margin:6px 0 2px}
.tl .ranges button{border:0;background:transparent;color:var(--muted);font:600 13px Inter,sans-serif;padding:9px 14px;border-radius:99px;cursor:pointer;transition:background .15s;min-height:38px}
.tl .ranges button.on{background:var(--accbg);color:#005f85}
.tl .nohist{background:var(--card);border-radius:16px;padding:18px;color:var(--muted);font-size:13.5px;margin:10px 0}
/* watchlist */
.tl .cap{font-size:13px;color:var(--muted);margin:0 0 6px}
.tl .list{background:transparent;border-radius:0}
.tl .item{border-bottom:1px solid var(--line)}
.tl .item .main{grid-template-columns:40px minmax(0,1fr) 54px auto;gap:0 12px;padding:12px 8px;border-radius:14px;transition:background .15s}
.tl .item .main:hover{background:var(--card)}
.tl .rowt{font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tl .rows{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tl .mini{width:54px;height:24px}
.tl .rowr{text-align:right;font-size:13px;min-width:78px}.tl .rowr b{display:block;font-size:15px;font-weight:600}
.tl .rowr.old b{color:#475563}
.tl .item .detail{display:none !important}
/* company page */
.tl .pane{border:0;border-radius:0;background:#fff;padding:0 4px 30px}
.tl .pane .detail{display:block !important;border:0;padding:0}
.tl .dhead{display:block;margin:0 0 8px}
.tl .who{display:flex;gap:14px;align-items:center}.tl .dhead h3{font-size:21px;font-weight:650;letter-spacing:-.02em}
.tl .bigp{font-size:40px;font-weight:700;letter-spacing:-.035em;line-height:1.1;margin:16px 0 2px}
.tl .bigp.old{color:#3b4855}
.tl .four{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:14px 0}
.tl .four div{background:var(--card);border-radius:14px;padding:11px 12px}.tl .four span{display:block;font-size:12px;color:var(--muted)}.tl .four b{font-size:18px;font-weight:650;letter-spacing:-.02em}
.tl .stat{margin:14px 0 4px;padding:14px 16px;background:var(--card)}
.tl .stat.g{background:var(--green-bg)}.tl .stat.a{background:var(--amber-bg)}.tl .stat.r{background:var(--red-bg)}
.tl .back{display:none}
@media (max-width:999px){
  .tl .wrap{padding-bottom:110px}
  .tl .hero .val{font-size:42px}
  .tl .item .main{padding:12px 0;gap:0 10px;grid-template-columns:40px minmax(0,1fr) 44px auto}.tl .mini{width:44px}.tl .rowr{min-width:66px}.tl .rowr.old .ft,.tl .rowc .mkt{display:none}
  .tl .trio{gap:8px}.tl .trio div{padding:12px 11px}.tl .trio b{font-size:18px}
  .tl .pane{display:none}
  .tl .pane.open{display:block;position:fixed;inset:0 0 calc(63px + env(safe-area-inset-bottom)) 0;z-index:15;overflow:auto;padding:0 16px 30px;max-height:none;animation:tlup .22s ease}
  .tl .back{display:flex;align-items:center;gap:6px;position:sticky;top:0;z-index:3;width:calc(100% + 32px);margin:0 -16px 8px;padding:12px 16px;border:0;background:#fff;color:var(--acct);font:600 15px Inter,sans-serif;min-height:48px}
  body.tl.lockscroll{overflow:hidden}
}
@keyframes tlup{from{transform:translateY(14px);opacity:.4}to{transform:none;opacity:1}}
@media (min-width:1000px){
  .tl .rail{box-shadow:1px 0 0 var(--line)}
  .tl .rail .brand{color:var(--ink);font-size:18px;font-weight:700;letter-spacing:-.02em}.tl .rail .brand span{color:var(--muted);font-family:inherit}
  .tl .rail a{min-height:0;justify-content:flex-start}.tl .rail a.on{background:var(--accbg)}
  .tl .hero .val{font-size:56px}
  .tl .egrid{gap:36px}.tl .ecol{border-radius:0}
  .tl .item.sel{background:transparent;box-shadow:none}.tl .item.sel .main{background:var(--accbg)}
  .tl .pane{padding:4px 6px 40px}
}
@media (prefers-reduced-motion:reduce){.tl *{animation:none !important;transition:none !important}}
'''

JS = r'''
// ================= light skin: layout only, inside the preview's own code =================
{
const _mm = window.matchMedia.bind(window);           // this page is always light, embedded charts too
window.matchMedia = q => /prefers-color-scheme:\s*dark/.test(q) ? {matches: false, addEventListener(){}, removeEventListener(){}} : _mm(q);
const DOM = __DOMAINS__;
const NAMES = Object.fromEntries(rows.map(r => [r.ticker, r]));
// Logos come from Google's free site-icon service, for the public list only (never for private holdings).
// Anything missing, blocked or blurry falls back to initials.
const logo = (t, big) => `<span class="logo ${big ? "lg" : ""}" aria-hidden="true">${esc(t.replace(/\.L$/, "").slice(0, 2))}${DOM[t] && (NAMES[t] || t === (meta.core_etf || {}).ticker)
  ? `<img alt="" loading="lazy" referrerpolicy="no-referrer" src="https://www.google.com/s2/favicons?domain=${DOM[t]}&sz=128" onload="this.naturalWidth>=32?this.classList.add('ok'):this.remove()" onerror="this.remove()">` : ""}</span>`;

// ---- genuine daily closes ----
let HIST = null;
const hdays = r => {
  const h = HIST && HIST.s[r.ticker];
  if (!h) return (r.spark || []).map((v, i, a) => ({v, d: i === a.length - 1 ? r.last_bar : null}));   // 60 closes, dates not stored
  const cal = h.d || HIST.cal[r.market].slice(-h.c.length);
  return h.c.map((v, i) => ({v, d: cal[i]}));
};
const dlong = d => new Date(d + "T12:00:00").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"});
function chart(el, pts, fmt, label, H = 210, minSpan = 0){
  if (pts.length < 2) return;
  const W = 640, P = 8, vs = pts.map(p => p.v), lo = Math.min(...vs), hi = Math.max(...vs);
  const k = Math.max(hi - lo, minSpan) || 1, mn = (lo + hi - k) / 2;       // small moves stay small, a flat line sits mid-chart
  const X = i => P + i / (pts.length - 1) * (W - 2 * P), Y = v => H - 14 - (v - mn) / k * (H - 30);
  const ch = pts[pts.length - 1].v / pts[0].v - 1;
  const rest = `<span>${label}</span><span class="${ch >= 0 ? "up" : "dn"}">${sgn((ch * 100).toFixed(1))}%</span>`;
  el.innerHTML = `<div class="ci">${rest}</div><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}: from ${esc(fmt(pts[0].v))} to ${esc(fmt(pts[pts.length - 1].v))}">
    <polyline fill="none" stroke="var(--acc)" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" points="${pts.map((p, i) => X(i).toFixed(1) + "," + Y(p.v).toFixed(1)).join(" ")}"/>
    <g hidden><line y1="0" y2="${H}" stroke="var(--muted)" stroke-dasharray="3 4" vector-effect="non-scaling-stroke"/><circle r="5" fill="var(--acc)" stroke="#fff" stroke-width="2"/></g></svg>`;
  const svg = el.querySelector("svg"), g = svg.querySelector("g"), ci = el.querySelector(".ci");
  const move = e => {
    const b = svg.getBoundingClientRect(), i = Math.max(0, Math.min(pts.length - 1, Math.round(((e.clientX - b.left) / b.width * W - P) / (W - 2 * P) * (pts.length - 1)))), p = pts[i];
    g.removeAttribute("hidden"); g.children[0].setAttribute("x1", X(i)); g.children[0].setAttribute("x2", X(i));
    g.children[1].setAttribute("cx", X(i)); g.children[1].setAttribute("cy", Y(p.v));
    ci.innerHTML = `<span>${p.d ? dlong(p.d) : `${pts.length - 1 - i} trading days before the last close`}</span><b>${esc(fmt(p.v))}</b>`;
  };
  const off = () => { g.setAttribute("hidden", ""); ci.innerHTML = rest; };
  svg.onpointermove = move; svg.onpointerdown = move; svg.onpointerleave = off; svg.onpointercancel = off;
}
let RNG = 63;
function companyChart(r, el){
  const all = hdays(r), R = [[21, "1M"], [63, "3M"], [126, "6M"], [252, "1Y"]].filter(([n], i) => all.length > (i ? [21, 63, 126][i - 1] : 5));
  if (all.length < 2 || !R.length) { el.innerHTML = `<div class="nohist">Not enough price history to draw a chart yet.</div>`; return; }
  const n = R.some(x => x[0] === RNG) ? RNG : R[R.length - 1][0], pts = all.slice(-n);
  el.innerHTML = `<div class="ch"></div><div class="ranges" role="group" aria-label="Chart period">${R.map(([v, l]) => `<button data-n="${v}" class="${v === n ? "on" : ""}">${l}</button>`).join("")}</div>`;
  chart(el.querySelector(".ch"), pts, v => px(r, v), `Daily closes to ${fmtDate(r.last_bar)}`);
  el.querySelectorAll(".ranges button").forEach(b => b.onclick = () => { RNG = +b.dataset.n; companyChart(r, el); });
}
const chg = v => `<span class="${v >= 0 ? "up" : "dn"}">${sgn(v)}%</span>`;

// ---- watchlist row and company header ----
item = function(r){
  const h = _item(r), i = h.indexOf('<div class="main">'), j = h.indexOf('<div class="detail">') + 20, l = liveOf(r), s = status(r);
  return h.slice(0, i) + `<div class="main" role="button" tabindex="0" aria-label="${esc(r.company)}">
      ${logo(r.ticker)}
      <div style="min-width:0"><div class="rowt">${esc(r.company)}</div>
        <div class="rowc">${esc(r.ticker.replace(/\.L$/, ""))}<span class="mkt"> · ${r.market}</span> · score <b style="color:var(--ink)">${sgn(r.composite)}</b></div>
        <div class="rows">${esc(callOf(r))}${buyable(r) ? ' <span class="up">· top pick</span>' : ""}</div></div>
      ${mini(r.spark) || "<span></span>"}
      <div class="rowr ${l ? "" : "old"}"><b>${px(r, l ? l.p : r.close)}</b>${chg(l ? l.chg : r.chg_1d)}<div class="ft">${l ? `live ${LIVE_T}` : `close ${fmtDate(r.last_bar)}`}</div></div>
    </div>
    <div class="detail"><div class="dhead"><button class="back" type="button"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5-7 7 7 7"/></svg>Watchlist</button>
      <div class="who">${logo(r.ticker, 1)}<div><h3>${esc(r.company)}</h3><div class="ft">${esc(r.ticker)} · ${esc(r.category)}</div></div></div>
      <div class="bigp ${l ? "" : "old"}">${px(r, l ? l.p : r.close)}</div>
      <div>${chg(l ? l.chg : r.chg_1d)} <span class="ft">${l ? `today · live price at ${LIVE_T}` : `on ${fmtDate(r.last_bar)} · closing price, not live`}</span></div>
      <div class="cchart"></div>
      <div class="stat ${s.c}"><b class="st">${s.t}</b>${s.w}<div class="ft">${s.hyp && r.atr && ["🟢 Buy setup", "🟡 Tight-stop trade", "🟡 Watch"].includes(r.signal) ? `Indicative entry ceiling ${px(r, ceilingOf(r))}. ` : ""}${s.at}</div></div>
      <div class="four"><div><span>Score</span><b>${sgn(r.composite)}</b></div><div><span>Fundamentals</span><b>${sgn(r.fund_score)}</b></div><div><span>Chart</span><b>${sgn(r.tech_score)}</b></div><div><span>Rank</span><b>${r.rank_overall}<small class="ft">/${rows.length}</small></b></div></div>
    </div>` + h.slice(j);
};
const _tp2 = tradePlan;                                // the status box now sits above the tabs: don't show it twice
tradePlan = r => _tp2(r).replace(/^<div class="stat [\s\S]*?<div class="ft">[\s\S]*?<\/div><\/div>/, "");

// ---- opening a company: beside the list on desktop, a full screen on phones; each has its own address ----
const _toPane = toPane;
toPane = function(it){
  _toPane(it);
  const pane = $("pane"), r = NAMES[pane.dataset.t], box = pane.querySelector(".cchart");
  if (r && box) companyChart(r, box);
  const st = pane.querySelector(".stat .st"), sk = pane.querySelector(".v-skip");
  if (st && sk && st.textContent.includes("not funded")) sk.remove();        // same sentence twice
  const b = pane.querySelector(".back"); if (b) b.onclick = () => { location.hash = "explore"; };
};
function openCo(t){
  if (!NAMES[t]) return;
  let it = $("list").querySelector(`.item[data-t="${CSS.escape(t)}"]`);
  if (!it) { state.q = ""; $("q").value = ""; state.cat = ""; $("cat").value = ""; state.sig = ""; state.mkt = ""; $("mkt").querySelectorAll("button").forEach(x => x.classList.toggle("on", x.dataset.v === "")); chips(); list(); it = $("list").querySelector(`.item[data-t="${CSS.escape(t)}"]`); }
  if (!(($("pane").dataset.t === t) && $("pane").querySelector(".detail"))) toPane(it);
  if (!desk()) { $("pane").classList.add("open"); document.body.classList.add("lockscroll"); }
}
const closeCo = () => { $("pane").classList.remove("open"); document.body.classList.remove("lockscroll"); };
const go = t => { const h = "explore/" + t; if (location.hash.slice(1) === h) openCo(t); else location.hash = h; };
const _show = show;
let lastTop = 0;
show = function(v){
  const [a, t] = decodeURIComponent(v || "").split("/");
  _show(a); closeCo();
  if (a === "explore" && t) openCo(t);
};
document.addEventListener("click", e => {
  const m = e.target.closest && e.target.closest("#list .item .main"); if (!m) return;
  e.stopPropagation(); lastTop = scrollY; go(m.parentElement.dataset.t);
}, true);
document.addEventListener("keydown", e => {
  if (e.key === "Enter" && e.target.matches && e.target.matches("#list .item .main")) go(e.target.parentElement.dataset.t);
  if (e.key === "Escape" && $("pane").classList.contains("open")) location.hash = "explore";
});
addEventListener("hashchange", e => { if (/#explore\/./.test(e.oldURL) && location.hash === "#explore") scrollTo(0, lastTop); });
list = function(openFirst){
  _list(false);
  const cap = $("cap"), l = rows.find(liveOf);
  if (cap) cap.textContent = l ? `Live prices from ${LIVE_T}, where marked. Scores from the close on ${fmtDate(meta.latest_bar)}.` : `Closing prices, ${fmtDate(meta.latest_bar)}. No live prices right now.`;
  const items = $("list").querySelectorAll(".item"), sheet = $("pane").classList.contains("open");
  const cur = selT && $("list").querySelector(`.item[data-t="${CSS.escape(selT)}"]`);
  if (openFirst && items.length === 1 && document.activeElement !== $("q")) { selT = items[0].dataset.t; $("pane").innerHTML = ""; go(selT); return; }
  if (desk() ? (cur || items[0]) : (sheet && cur)) { $("pane").innerHTML = ""; toPane(cur || items[0]); }
};
// jumps from other sections ("what changed", category leaders, holdings) already open the company above
Element.prototype.scrollIntoView = function(o){ if ((this.id === "list" || this.id === "allh") && location.hash.startsWith("#explore/")) return; if (this.id === "list" || this.id === "allh") { if (!location.hash.startsWith("#explore")) location.hash = "explore"; return; } return _scroll.call(this, o); };

$("list").insertAdjacentHTML("beforebegin", '<p class="cap" id="cap"></p>');
fetch("history.json").then(x => x.ok ? x.json() : null).then(j => { if (j && j.s) { HIST = j; const p = $("pane"), r = NAMES[p.dataset.t], b = p.querySelector(".cchart"); if (r && b) companyChart(r, b); } }).catch(() => {});

// ---- Today: your money first ----
potLocked = function(msg){
  $("pot").innerHTML = `<div class="hero"><div class="lab">Portfolio value</div><div class="val" style="color:#b9c3cc">£ • • • •</div>
    <p class="etext">${msg}</p><button class="btn primary" onclick="showView('portfolio')">Open Portfolio</button></div>`;
};
potToday = function(pf){
  const G = {...defGoal(pf), ...(loadGoal() || {})}, P = actionPlan(pf, G), E = pf.total, ai = P.core0 + P.swing0, share = ai / E, cost = pf.invested - pf.pnl;
  picks();
  const hs = (pf.history || []).filter(d => d.total > 0).map(d => ({d: d.date, v: d.total}));
  if (pf.updated && hs.length) { const d = pf.updated.slice(0, 10); if (d > hs[hs.length - 1].d) hs.push({d, v: E}); else hs[hs.length - 1].v = d === hs[hs.length - 1].d ? E : hs[hs.length - 1].v; }
  const when = pf.updated ? `Trading 212 at ${new Date(pf.updated).toLocaleString("en-GB", {weekday: "short", hour: "2-digit", minute: "2-digit"})}` : `evening scan, ${fmtDate(pf.date)}`;
  $("pot").innerHTML = `<div class="hero"><div class="lab">Portfolio value · ${when}</div><div class="val">${gbp(E)}</div>
    <div class="pl ${pf.pnl >= 0 ? "up" : "dn"}">${pf.pnl >= 0 ? "+" : "−"}${gbp(Math.abs(pf.pnl))}${cost > 0 ? ` (${sgn((pf.pnl / cost * 100).toFixed(1))}%)` : ""} <span>on open positions</span></div>
    <div class="ch" id="pfch"></div>
    <div class="trio"><div><span>Invested</span><b>${gbp(pf.invested)}</b></div><div><span>Cash</span><b>${gbp(pf.cash)}</b></div><div><span>Room left</span><b>${gbp(P.roomAfterSells)}</b></div></div>
    <div class="meter ${share > P.cap ? "over" : ""}"><i style="width:${Math.min(100, share / P.cap * 100)}%"></i></div>
    <div class="ft"><b>${Math.round(share * 100)}% in AI</b>, cap ${Math.round(P.cap * 100)}%${share > P.cap ? ": over your limit" : ""}. Core ETF ${gbp(P.core0)}, swing ${gbp(P.swing0)}. "Room left" is after today's sells. If AI stocks fell 40%, the pot would lose about ${gbp(ai * 0.4)}.</div></div>
    <h2>Your plan today</h2><div class="ecard"><ul class="aplan">${P.A.map(a => `<li><span>${a.icon}</span><span><b>${esc(a.title)}</b><div class="ft">${a.why}</div></span></li>`).join("")}</ul>
    ${P.skipped.length ? `<div class="ft">${P.skipped.length} idea${P.skipped.length === 1 ? "" : "s"} not funded today (${P.skipped.map(s => esc(s.t)).join(", ")}).</div>` : ""}
    <div class="wbtns"><button class="btn" onclick="showView('portfolio')">Holdings, goal and settings</button></div></div>`;
  if (hs.length >= 2) { chart($("pfch"), hs, gbp, `Total since ${fmtDate(hs[0].d)}, deposits included`, 150, E * 0.05); $("pfch").querySelector(".ci span:last-child").textContent = ""; }
  else $("pfch").innerHTML = `<div class="nohist">Your value chart starts once two days are on record. ${hs.length ? `First record: ${fmtDate(hs[0].d)}.` : ""} It only uses real daily values, so there's nothing to draw before that.</div>`;
};
const _picks = picks;
picks = function(){ _picks(); $("picks").querySelectorAll(".opp").forEach(o => { o.insertAdjacentHTML("afterbegin", logo(o.dataset.t)); const n = NAMES[o.dataset.t], k = o.querySelector(".otk"); k.textContent = n.company; o.querySelector(".ft").textContent = `${n.ticker} · ${n.category}`; o.onclick = () => go(o.dataset.t); }); };
if (window.PF) potToday(window.PF); else if ($("pfh").hidden || !$("optimiser")) potLocked("Unlock your portfolio to see your value, cash, room to invest and plan. With “Remember” ticked, it opens here automatically.");
picks(); list(); show(location.hash.slice(1));
}
'''


def build(template: str) -> str:
    html = preview.build(template)
    end = "weekly();\n})();"
    assert html.count(end) == 1
    html = html.replace(end, "weekly();\n" + JS.replace("__DOMAINS__", json.dumps(DOMAINS)) + "})();")
    html = html.replace('<body class="pv">', '<body class="pv tl">')
    i = html.index("</style>")
    html = html[:i] + CSS + html[i:]
    html = html.replace("Design preview: your current dashboard is unchanged. Same data, new layout.",
                        'Light design preview. Compare with the <a href="preview.html">teal preview</a> or your <a href="index.html">current dashboard</a>.')
    return html.replace("<title>AI Scanner · preview</title>", "<title>AI Scanner · light preview</title>")
