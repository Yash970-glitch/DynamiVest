// Technical Analyst workspace: a universe scanner ranked by technical strength, and a per-stock view
// with the agent's levels, analogs and forecast drawn on a TradingView Lightweight Chart.
import { createChart, CrosshairMode, LineStyle } from "../../vendor/lightweight-charts.standalone.production.mjs";
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon, settings } from "../util.js";

export const title = (params) => (params[0] ? `${params[0].toUpperCase()} · Technical` : "Technical Analyst");

const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const go = (sym) => (location.hash = `#/m/technical/${encodeURIComponent(sym)}`);
const p1 = (v, d = 1) => (v == null ? "—" : `${v > 0 ? "+" : ""}${num(v, d)}%`);
const SETUP_CLS = { strong_uptrend: "up", near_high: "up", momentum_leader: "accent", volume_breakout: "accent", pullback_in_uptrend: "warn", oversold: "warn", downtrend: "down" };

function stockSearch(placeholder = "Search a stock for technical analysis") {
  const el = h(`<div class="fsearch">${icon("search")}<input type="search" placeholder="${placeholder}" autocomplete="off" aria-label="Search stocks"><div class="search-results hidden"></div></div>`);
  const input = el.querySelector("input"), out = el.querySelector(".search-results");
  let items = [], idx = -1, seq = 0;
  const paint = () => {
    out.innerHTML = items.length ? items.map((c, i) => `<button data-i="${i}" class="${i === idx ? "sel" : ""}"><b>${esc(c.symbol)}</b><span class="muted" style="font-size:12px">${esc(c.name)}</span><span class="kind">${esc(c.sector || "")}</span></button>`).join("")
      : `<div class="note" style="padding:10px 12px">No matching stock</div>`;
    out.classList.remove("hidden");
  };
  input.addEventListener("input", async () => {
    const q = input.value.trim(), my = ++seq;
    if (!q) { out.classList.add("hidden"); return; }
    const res = await api(`/companies?q=${encodeURIComponent(q)}&limit=8`).catch(() => []);
    if (my !== seq) return;
    items = res; idx = items.length ? 0 : -1; paint();
  });
  input.addEventListener("keydown", (e) => {
    if (out.classList.contains("hidden")) return;
    if (e.key === "ArrowDown") { idx = Math.min(items.length - 1, idx + 1); paint(); e.preventDefault(); }
    if (e.key === "ArrowUp") { idx = Math.max(0, idx - 1); paint(); e.preventDefault(); }
    if (e.key === "Enter" && items[idx]) { out.classList.add("hidden"); go(items[idx].symbol); }
    if (e.key === "Escape") out.classList.add("hidden");
  });
  out.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) { out.classList.add("hidden"); go(items[+b.dataset.i].symbol); } });
  input.addEventListener("blur", () => setTimeout(() => out.classList.add("hidden"), 150));
  return el;
}

const trendDots = (n) => `<span class="tdots" title="${n} of 4 trend checks pass (price>EMA20, EMA20>EMA50, EMA50>EMA200, price>EMA200)">${[0, 1, 2, 3].map((i) => `<i class="${i < n ? "on" : ""}"></i>`).join("")}</span>`;
const scoreBar = (s) => `<span class="sbar"><i style="width:${Math.max(2, s || 0)}%;background:${s >= 70 ? "var(--up)" : s >= 45 ? "var(--warn)" : "var(--down)"}"></i></span><b class="mono">${num(s, 0)}</b>`;
const rsiCell = (r) => `<span class="rsi ${r >= 70 ? "hot" : r <= 30 ? "cold" : ""}">${num(r, 0)}</span>`;

// ------------------------------------------------------------------ scanner
function oddsChart(deciles, base) {
  if (!deciles || !deciles.length) return "";
  const W = 560, H = 170, pl = 34, pb = 26, lo = 45, hi = 62;
  const Y = (v) => 8 + (1 - (v - lo) / (hi - lo)) * (H - pb - 8);
  const bw = (W - pl - 10) / deciles.length;
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    ${[46, 50, 54, 58, 62].map((v) => `<line x1="${pl}" x2="${W - 6}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${pl - 6}" y="${Y(v) + 3}" text-anchor="end" class="bx">${v}%</text>`).join("")}
    ${deciles.map((d, i) => `<rect x="${pl + i * bw + 4}" y="${Y(d.p_up)}" width="${bw - 8}" height="${Y(lo) - Y(d.p_up)}" rx="2" fill="var(--accent)" opacity="${0.35 + i * 0.06}"><title>Score ${d.score_from}–${d.score_to}: ${d.p_up}% up after 20 days, median ${d.median}% (n=${d.n.toLocaleString()})</title></rect>
      <text x="${pl + i * bw + bw / 2}" y="${H - 8}" text-anchor="middle" class="bx">D${d.decile}</text>`).join("")}
    <line x1="${pl}" x2="${W - 6}" y1="${Y(base.p_up)}" y2="${Y(base.p_up)}" stroke="var(--warn)" stroke-dasharray="4 3"/>
    <text x="${W - 8}" y="${Y(base.p_up) - 5}" text-anchor="end" class="bx" style="fill:var(--warn)">all stocks, any day: ${base.p_up}%</text>
  </svg>`;
}

async function scanner(view) {
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("technical", 'width="16" height="16"')}<b>Technical scanner</b><span class="muted" data-asof></span></div>
      <div data-search style="flex:1;max-width:520px"></div>
    </div>
    <div class="chips setupchips" data-setups><div class="skeleton" style="height:26px;width:100%"></div></div>
    <div class="ws-grid">
      <section class="panel"><div class="panel-h"><h3>Ranked by technical strength</h3><span class="asof" data-count></span></div>
        <div class="fscroll scantable" data-table><div class="panel-b"><div class="loadrow"><span class="spin"></span> Scoring the NIFTY 500 universe from the feature store…</div></div></div></section>
      <aside class="ws-side">
        <section class="panel"><div class="panel-h"><h3>Does strength predict the next 20 days?</h3></div><div class="panel-b" data-odds><div class="skeleton" style="height:170px"></div></div></section>
        <section class="panel"><div class="panel-h"><h3>Setup track record</h3><span class="asof">20 trading days later</span></div><div data-setuptbl></div></section>
        <section class="panel"><div class="panel-h"><h3>How the score is built</h3></div><div class="panel-b note" data-method></div></section>
      </aside>
    </div>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(stockSearch());
  let setup = null, sortKey = "score", dir = -1, data;
  const cols = [
    ["#", null], ["Stock", "symbol"], ["Close", "close"], ["5D", "return_5d"], ["20D", "return_20d"], ["60D", "return_60d"],
    ["RSI", "rsi"], ["Trend", "trend_points"], ["From 52W high", "from_high"], ["Vol ×", "volume_ratio"], ["Strength", "score"], ["Setups", null],
  ];
  const paintTable = () => {
    let rows = data.rows.filter((r) => !setup || r.setups.includes(setup));
    if (sortKey) rows = [...rows].sort((a, b) => dir * (((a[sortKey] ?? -1e9) > (b[sortKey] ?? -1e9)) ? 1 : ((a[sortKey] ?? -1e9) < (b[sortKey] ?? -1e9)) ? -1 : 0));
    wrap.querySelector("[data-count]").textContent = `${rows.length} of ${data.universe} stocks · close ${fmtDate(data.as_of)}`;
    wrap.querySelector("[data-table]").innerHTML = `<table class="t dense"><thead><tr>${cols.map(([l, k]) => `<th class="${k && k !== "symbol" ? "r " : ""}${k ? "sortable" : ""}" ${k ? `data-sort="${k}"` : ""}>${l}${sortKey === k ? (dir < 0 ? " ▾" : " ▴") : ""}</th>`).join("")}</tr></thead><tbody>
      ${rows.map((r, i) => `<tr data-go="${esc(r.symbol)}"><td class="muted mono">${i + 1}</td><td><b>${esc(r.symbol)}</b><div class="muted sub1">${esc(r.sector || "")}</div></td>
        <td class="r mono">${num(r.close)}</td><td class="r mono ${cls(r.return_5d)}">${p1(r.return_5d)}</td><td class="r mono ${cls(r.return_20d)}">${p1(r.return_20d)}</td><td class="r mono ${cls(r.return_60d)}">${p1(r.return_60d)}</td>
        <td class="r">${rsiCell(r.rsi)}</td><td class="r">${trendDots(r.trend_points)}</td><td class="r mono ${r.from_high > -5 ? "up" : r.from_high < -25 ? "down" : ""}">${num(r.from_high, 1)}%</td>
        <td class="r mono">${num(r.volume_ratio, 1)}</td><td class="r score">${scoreBar(r.score)}</td>
        <td title="${esc(r.setups.map((s) => (data.setups.find((x) => x.key === s) || {}).label || s).join(", "))}">${r.setups.slice(0, 2).map((s) => `<span class="tag ${SETUP_CLS[s] || ""}">${esc((data.setups.find((x) => x.key === s) || {}).label || s)}</span>`).join("")}${r.setups.length > 2 ? `<span class="tag">+${r.setups.length - 2}</span>` : ""}</td></tr>`).join("")}
    </tbody></table>`;
  };
  try { data = await cached("/technicals/scan", 300_000); }
  catch (e) { wrap.querySelector("[data-table]").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  wrap.querySelector("[data-asof]").textContent = `· ${data.universe} stocks · features as of ${fmtDate(data.as_of)}`;
  wrap.querySelector("[data-setups]").innerHTML = `<button class="chip on" data-setup="">All <b>${data.universe}</b></button>` +
    data.setups.map((s) => `<button class="chip" data-setup="${s.key}" title="${esc(s.rule)}">${esc(s.label)} <b>${s.count_today}</b></button>`).join("");
  const b = data.base_rate, top = data.score_deciles[data.score_deciles.length - 1], bot = data.score_deciles[0];
  wrap.querySelector("[data-odds]").innerHTML = oddsChart(data.score_deciles, b) +
    `<p class="note" style="margin:8px 0 0">Share of stock-days that were higher ${data.history_window.horizon_days} trading days later, by strength-score decile (${fmtDate(data.history_window.from)} – ${fmtDate(data.history_window.to)}, ${b.n.toLocaleString()} stock-days).
     Top decile ${top.p_up}% vs bottom ${bot.p_up}% and ${b.p_up}% for any stock on any day: <b style="color:var(--text)">the score describes current strength; on this history it has not been a reliable predictor.</b></p>`;
  wrap.querySelector("[data-setuptbl]").innerHTML = `<table class="t dense"><thead><tr><th>Setup</th><th class="r">Today</th><th class="r">P(up)</th><th class="r">Median</th><th class="r">10–90%</th></tr></thead><tbody>
    ${data.setups.map((s) => `<tr data-setup-row="${s.key}"><td>${esc(s.label)}</td><td class="r mono">${s.count_today}</td><td class="r mono ${s.history.p_up > b.p_up ? "up" : "down"}">${num(s.history.p_up, 1)}%</td><td class="r mono">${p1(s.history.median, 2)}</td><td class="r mono muted">${num(s.history.p10, 0)} / ${num(s.history.p90, 0)}</td></tr>`).join("")}
    <tr class="med"><td>Any stock, any day</td><td></td><td class="r mono">${num(b.p_up, 1)}%</td><td class="r mono">${p1(b.median, 2)}</td><td class="r mono muted">${num(b.p10, 0)} / ${num(b.p90, 0)}</td></tr></tbody></table>`;
  wrap.querySelector("[data-method]").textContent = data.score_method + " Ranks are taken across all stocks on the same day.";
  paintTable();
  wrap.addEventListener("click", (e) => {
    const c = e.target.closest("[data-setup]");
    if (c) { setup = c.dataset.setup || null; wrap.querySelectorAll("[data-setup]").forEach((x) => x.classList.toggle("on", x === c)); paintTable(); return; }
    const sr = e.target.closest("[data-setup-row]");
    if (sr) { const k = sr.dataset.setupRow; setup = k; wrap.querySelectorAll("[data-setup]").forEach((x) => x.classList.toggle("on", x.dataset.setup === k)); paintTable(); return; }
    const s = e.target.closest("[data-sort]");
    if (s) { dir = sortKey === s.dataset.sort ? -dir : -1; sortKey = s.dataset.sort; paintTable(); return; }
    const r = e.target.closest("[data-go]");
    if (r) go(r.dataset.go);
  });
}

// ------------------------------------------------------------------ stock workspace chart
function aggregate(candles, iv) {
  if (iv === "D") return candles;
  const key = (d) => {
    if (iv === "M") return d.slice(0, 7);
    const x = new Date(d + "T00:00:00Z");
    x.setUTCDate(x.getUTCDate() - ((x.getUTCDay() + 6) % 7));
    return x.toISOString().slice(0, 10);
  };
  const out = [];
  let cur = null, k = null;
  for (const c of candles) {
    const kk = key(c.d);
    if (kk !== k) { if (cur) out.push(cur); k = kk; cur = { ...c, v: c.v || 0 }; }
    else { cur.h = Math.max(cur.h, c.h); cur.l = Math.min(cur.l, c.l); cur.c = c.c; cur.v += c.v || 0; }
  }
  if (cur) out.push(cur);
  return out;
}

const alpha = (hex, a) => {
  const x = hex.replace("#", "");
  if (x.length !== 6) return hex;
  return `rgba(${parseInt(x.slice(0, 2), 16)}, ${parseInt(x.slice(2, 4), 16)}, ${parseInt(x.slice(4, 6), 16)}, ${a})`;
};

class TechChart {
  constructor(box, d) {
    this.box = box; this.d = d;
    this.iv = "D";
    this.layers = { levels: true, projection: true, paths: false, analogs: true, ema: true, band: false };
    this.legend = h(`<div class="chart-legend"></div>`);
    box.append(this.legend);
    this.chart = createChart(box, {
      autoSize: true, crosshair: { mode: CrosshairMode.Normal },
      layout: { background: { type: "solid", color: "transparent" }, textColor: css("--muted"), fontFamily: css("--font"), fontSize: 11 },
      grid: { vertLines: { color: css("--grid") }, horzLines: { color: css("--grid") } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.18 } },
      timeScale: { borderVisible: false, rightOffset: 6, barSpacing: 7, minBarSpacing: 2 },
      localization: { priceFormatter: (p) => num(p, 2) },
    });
    this.up = css("--up"); this.dn = css("--down"); this.acc = css("--accent"); this.muted = css("--muted");
    this.candles = this.chart.addCandlestickSeries({ upColor: this.up, downColor: this.dn, borderUpColor: this.up, borderDownColor: this.dn, wickUpColor: this.up, wickDownColor: this.dn, priceLineVisible: false });
    this.vol = this.chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    this.chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.86, bottom: 0 }, visible: false });
    this.ema = {};
    for (const [span, col] of [[20, "#e3b341"], [50, "#4c8dff"], [200, "#b07cff"]])
      this.ema[span] = this.chart.addLineSeries({ color: alpha(col, 0.85), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const line = (color, width, opts = {}) => this.chart.addLineSeries({ color, lineWidth: width, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...opts });
    this.proj = line(this.acc, 2, { lastValueVisible: true, title: "Projection", crosshairMarkerVisible: true });
    this.projHi = line(alpha(this.acc, 0.35), 1);
    this.projLo = line(alpha(this.acc, 0.35), 1);
    this.ghosts = Array.from({ length: 15 }, () => line(alpha(this.acc, 0.16), 1));
    this.bandHi = line(alpha(this.muted, 0.5), 1, { lineStyle: LineStyle.Dashed });
    this.bandLo = line(alpha(this.muted, 0.5), 1, { lineStyle: LineStyle.Dashed });
    this.levelLines = [];
    this.chart.subscribeCrosshairMove((p) => this._legend(p));
    this.render();
    this.range("1Y");
  }

  render() {
    const d = this.d, data = aggregate(d.candles, this.iv);
    this.data = data;
    this.candles.setData(data.map((c) => ({ time: c.d, open: c.o, high: c.h, low: c.l, close: c.c })));
    this.vol.setData(data.map((c) => ({ time: c.d, value: c.v || 0, color: alpha(c.c >= c.o ? this.up : this.dn, 0.28) })));
    const closes = data.map((c) => c.c);
    for (const span of [20, 50, 200]) {
      const k = 2 / (span + 1); let e = null;
      this.ema[span].setData(data.map((c, i) => {
        if (i < span - 1) return { time: c.d };
        e = e == null ? closes.slice(0, span).reduce((a, b) => a + b, 0) / span : c.c * k + e * (1 - k);
        return { time: c.d, value: e };
      }));
      this.ema[span].applyOptions({ visible: this.layers.ema });
    }
    this._projection();
    this._levels();
    this._markers();
    this._legend(null);
  }

  _future() {
    // next business days: the agent's own forecast calendar
    return ((this.d.agent.output.chart_data || {}).forecast_dates || []).filter((x) => x > this.d.candles[this.d.candles.length - 1].d);
  }

  _projection() {
    const p = this.d.projection, last = this.d.candles[this.d.candles.length - 1], fut = this._future();
    const daily = this.iv === "D";
    const series = (arr) => (!daily || !arr ? [] : [{ time: last.d, value: last.c }, ...arr.slice(1).map((v, i) => (fut[i] ? { time: fut[i], value: last.c * (1 + v / 100) } : null)).filter(Boolean)]);
    const on = this.layers.projection && p;
    this.proj.setData(on ? series(p.median) : []);
    this.projHi.setData(on ? series(p.p75) : []);
    this.projLo.setData(on ? series(p.p25) : []);
    this.ghosts.forEach((g, i) => g.setData(on && this.layers.paths && p.episodes[i] ? series(p.episodes[i].path) : []));
    const f = (this.d.agent.output.price_forecast || {}).forecast_path || [];
    const band = (key) => (!daily || !this.layers.band ? [] : [{ time: last.d, value: last.c }, ...f.filter((x) => x.forecast_date > last.d).map((x) => ({ time: x.forecast_date, value: x[key] }))]);
    this.bandHi.setData(band("upper_bound_90th"));
    this.bandLo.setData(band("lower_bound_10th"));
  }

  _levels() {
    this.levelLines.forEach((l) => this.candles.removePriceLine(l));
    this.levelLines = [];
    if (!this.layers.levels) return;
    const ms = this.d.agent.output.market_structure || {};
    const add = (price, color, title) => this.levelLines.push(this.candles.createPriceLine({ price, color, lineWidth: 1, lineStyle: LineStyle.Solid, axisLabelVisible: true, title }));
    (ms.resistance_zones || []).forEach((z, i) => add((z.price_low + z.price_high) / 2, alpha(this.dn, z.significance_score >= 0.7 ? 0.55 : 0.3), `R${i + 1}`));
    (ms.support_zones || []).forEach((z, i) => add((z.price_low + z.price_high) / 2, alpha(this.up, z.significance_score >= 0.7 ? 0.55 : 0.3), `S${i + 1}`));
  }

  _markers() {
    const pr = this.d.agent.output.pattern_relationship || {};
    if (!this.layers.analogs || this.iv !== "D") { this.candles.setMarkers([]); return; }
    const dates = new Set(this.data.map((c) => c.d));
    this.candles.setMarkers((pr.top_historical_matches || []).filter((x) => dates.has(x.historical_date)).map((x, i) => ({
      time: x.historical_date, position: "belowBar", shape: "circle", size: 0.6, color: alpha(x.subsequent_20d_return >= 0 ? this.up : this.dn, 0.9),
      text: `A${i + 1}`,
    })).sort((a, b) => (a.time < b.time ? -1 : 1)));
  }

  toggle(layer) {
    this.layers[layer] = !this.layers[layer];
    if (layer === "ema") Object.values(this.ema).forEach((s) => s.applyOptions({ visible: this.layers.ema }));
    else if (layer === "levels") this._levels();
    else if (layer === "analogs") this._markers();
    else this._projection();
    return this.layers[layer];
  }

  setInterval(iv) { this.iv = iv; this.render(); this.range(this._range || "1Y"); }

  range(r) {
    this._range = r;
    const days = { "1M": 31, "3M": 92, "6M": 183, "1Y": 366, "2Y": 731, "5Y": 1830 }[r];
    const n = this.data.length, last = new Date(this.data[n - 1].d);
    let i0 = 0;
    if (days) { const from = new Date(last.getTime() - days * 864e5); i0 = Math.max(0, this.data.findIndex((c) => new Date(c.d) >= from)); }
    const pad = this.iv === "D" ? 24 : 4;
    const minBars = Math.ceil((this.box.clientWidth - 80) / 14); // keep candles readable on short ranges
    const bars = Math.max(n - i0, Math.min(n, minBars - pad));
    this.chart.timeScale().setVisibleLogicalRange({ from: n - bars, to: n + pad });
  }

  focus(date) {
    if (this.iv !== "D") this.setInterval("D");
    const i = this.data.findIndex((c) => c.d >= date);
    if (i >= 0) this.chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, i - 50), to: i + 60 });
  }

  _legend(p) {
    const c = this.data;
    let i = c.length - 1;
    if (p && p.logical != null && p.time) i = Math.max(0, Math.min(c.length - 1, Math.round(p.logical)));
    const x = c[i], pv = c[i - 1], ch = pv ? (x.c / pv.c - 1) * 100 : null;
    this.legend.innerHTML = `<span class="iv">${esc(this.d.symbol)} · ${{ D: "1D", W: "1W", M: "1M" }[this.iv]}</span><span>${fmtDate(x.d)}</span><span><i>O</i> ${num(x.o)}</span><span><i>H</i> ${num(x.h)}</span><span><i>L</i> ${num(x.l)}</span><span><i>C</i> ${num(x.c)}</span><span class="${cls(ch)}">${pct(ch)}</span>`;
  }

  destroy() { this.chart.remove(); }
}

// ------------------------------------------------------------------ stock workspace panels
const biasCls = (b) => (/bull/i.test(b) ? "up" : /bear/i.test(b) ? "down" : "flat");

function levelsAround(o) {
  const ms = o.market_structure || {}, px = (o.security_info || {}).last_close_price;
  const mid = (z) => (z.price_low + z.price_high) / 2;
  const res = (ms.resistance_zones || []).map((z, i) => ({ ...z, k: `R${i + 1}`, mid: mid(z) })).filter((z) => z.mid > px);
  const sup = (ms.support_zones || []).map((z, i) => ({ ...z, k: `S${i + 1}`, mid: mid(z) })).filter((z) => z.mid < px);
  const major = (arr) => arr.find((z) => z.significance_score >= 0.7) || arr[0];
  return { px, res, sup, nr: res[0], ns: sup[0], mr: major(res), mjs: major(sup) };
}

function sparkPath(p, W = 300, H = 70) {
  if (!p) return "";
  const all = [...p.p25, ...p.p75, ...p.median, 0];
  const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const X = (i) => (i / (p.median.length - 1)) * W, Y = (v) => 4 + (1 - (v - lo) / span) * (H - 8);
  const d = (arr) => arr.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("");
  const area = `${d(p.p75)}L${p.p25.map((v, i) => `${X(p.p25.length - 1 - i).toFixed(1)},${Y(p.p25[p.p25.length - 1 - i]).toFixed(1)}`).join("L")}Z`;
  const ghosts = p.episodes.map((e) => `<path d="${d(e.path)}" fill="none" stroke="var(--accent)" stroke-opacity=".13" stroke-width="1"/>`).join("");
  return `<svg class="pspark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    <line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--border-strong)" stroke-dasharray="3 3"/>${ghosts}
    <path d="${area}" fill="var(--accent)" fill-opacity=".12"/>
    <path d="${d(p.median)}" fill="none" stroke="var(--accent)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
}

function signalPanel(d) {
  const o = d.agent.output, s = o.synthesis || {}, pr = o.pattern_relationship || {}, p = d.projection;
  const L = levelsAround(o), bias = s.overall_technical_bias || "Neutral";
  const upPct = L.mr ? (L.mr.mid / L.px - 1) * 100 : null, dnPct = L.mjs ? (L.mjs.mid / L.px - 1) * 100 : null;
  const rr = upPct != null && dnPct != null && dnPct < 0 ? upPct / Math.abs(dnPct) : null;
  const target = p ? L.px * (1 + p.median_final / 100) : null;
  const q = (arr) => (arr ? arr[arr.length - 1] : null);
  const up = pr.probability_upward_20d;
  return `<aside class="sigpanel">
    <div class="sp-sec verdict2"><span class="sp-k">Agent verdict</span><b class="${biasCls(bias)}">${esc(bias)}</b>
      <p>${esc(s.headline_condition || "")}</p></div>
    <div class="sp-sec"><span class="sp-k">20-day projection</span>
      ${p ? `<div class="sp-big"><b class="mono ${cls(p.median_final)}">${p1(p.median_final, 2)}</b><span class="mono">→ ₹${num(target, 0)}</span></div>
        ${sparkPath(p)}
        <div class="sp-row"><span>Middle half of outcomes</span><b class="mono">${p1(q(p.p25), 1)} to ${p1(q(p.p75), 1)}</b></div>
        <div class="sp-row"><span>Similar setups that ended higher</span><b class="mono">${p.up_count} of ${p.count}</b></div>` : '<p class="muted">Not enough history to build a projection.</p>'}
    </div>
    ${up != null ? `<div class="sp-sec"><span class="sp-k">Probability of a higher close in 20 days</span>
      <div class="odds sm"><div class="o-up" style="width:${up * 100}%"><b>${num(up * 100, 0)}%</b></div><div class="o-dn" style="width:${(1 - up) * 100}%"><b>${num((1 - up) * 100, 0)}%</b></div></div>
      <div class="sp-row"><span>Any NIFTY 500 stock, any day</span><b class="mono">${num(d.base_rate.p_up, 0)}%</b></div></div>` : ""}
    <div class="sp-sec"><span class="sp-k">Risk / reward to major levels</span>
      <div class="rrbar"><div class="rr-dn" style="flex:${Math.abs(dnPct || 0)}"><span>${L.mjs ? `${L.mjs.k} ₹${num(L.mjs.mid, 0)}` : "—"}</span><b class="mono">${p1(dnPct, 1)}</b></div><div class="rr-up" style="flex:${upPct || 0}"><span>${L.mr ? `${L.mr.k} ₹${num(L.mr.mid, 0)}` : "—"}</span><b class="mono">${p1(upPct, 1)}</b></div></div>
      <div class="sp-row"><span>Reward : risk</span><b class="mono ${rr >= 1.5 ? "up" : rr != null && rr < 1 ? "down" : ""}">${rr == null ? "—" : `${num(rr, 2)} : 1`}</b></div></div>
    <div class="sp-sec"><span class="sp-k">Nearest levels</span>
      ${L.nr ? `<div class="sp-lvl res"><span>${L.nr.k}</span><b class="mono">₹${num(L.nr.mid, 1)}</b><em class="mono">${p1((L.nr.mid / L.px - 1) * 100, 2)}</em><i>${esc(L.nr.level_type)}</i></div>` : ""}
      <div class="sp-lvl now"><span>Last</span><b class="mono">₹${num(L.px, 1)}</b><em class="mono">${fmtDate(d.candles[d.candles.length - 1].d, { day: "numeric", month: "short" })}</em><i></i></div>
      ${L.ns ? `<div class="sp-lvl sup"><span>${L.ns.k}</span><b class="mono">₹${num(L.ns.mid, 1)}</b><em class="mono">${p1((L.ns.mid / L.px - 1) * 100, 2)}</em><i>${esc(L.ns.level_type)}</i></div>` : ""}
    </div>
  </aside>`;
}

function headerChips(d) {
  const o = d.agent.output, ie = o.indicator_evidence || {}, st = o.technical_state || {}, sh = d.setup_history || {};
  const chip = (k, v, c = "") => `<div class="hc"><span>${k}</span><b class="${c}">${v}</b></div>`;
  return chip("Trend", esc(st.trend_state || "—"), /up/i.test(st.trend_state) ? "up" : /down/i.test(st.trend_state) ? "down" : "")
    + chip("Momentum", esc((st.momentum_regime || "—").replace(" Momentum", "")))
    + chip("RSI 14", num(ie.rsi_14, 1), ie.rsi_14 >= 70 ? "down" : ie.rsi_14 <= 30 ? "up" : "")
    + chip("Volatility (ann.)", `${num((ie.volatility_20d || 0) * 100, 1)}%`)
    + chip("From 52W high", p1((ie.drawdown_252d || 0) * 100), "down")
    + (sh.row ? chip("Strength", `${num(sh.row.score, 0)} <small>#${sh.rank}/${sh.universe}</small>`, sh.row.score >= 70 ? "up" : sh.row.score < 40 ? "down" : "") : "");
}

function tabSetups(d) {
  const p = d.projection, pr = d.agent.output.pattern_relationship || {}, dist = (d.setup_history || {}).distribution;
  if (!p) return '<p class="muted">Not enough history for similar setups.</p>';
  const mini = (path) => {
    const lo = Math.min(0, ...path), hi = Math.max(0, ...path), sp = hi - lo || 1, W = 120, H = 26;
    const dd = path.map((v, i) => `${i ? "L" : "M"}${((i / (path.length - 1)) * W).toFixed(1)},${(2 + (1 - (v - lo) / sp) * (H - 4)).toFixed(1)}`).join("");
    return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><line x1="0" x2="${W}" y1="${2 + (1 - (0 - lo) / sp) * (H - 4)}" y2="${2 + (1 - (0 - lo) / sp) * (H - 4)}" stroke="var(--border-strong)" stroke-dasharray="2 2"/><path d="${dd}" fill="none" stroke="${path[path.length - 1] >= 0 ? "var(--up)" : "var(--down)"}" stroke-width="1.5"/></svg>`;
  };
  let hist = "";
  if (dist) {
    const W = 460, H = 110, max = Math.max(...dist.counts), bw = (W - 20) / dist.counts.length;
    const xOf = (v) => 10 + ((v - dist.edges[0]) / (dist.edges[dist.edges.length - 1] - dist.edges[0])) * (W - 20);
    hist = `<svg class="fbars" viewBox="0 0 ${W} ${H + 16}">
      ${dist.counts.map((c, i) => `<rect x="${10 + i * bw + 1}" y="${H - (c / max) * (H - 6)}" width="${bw - 2}" height="${(c / max) * (H - 6)}" fill="${(dist.edges[i] + dist.edges[i + 1]) / 2 >= 0 ? "var(--up)" : "var(--down)"}" opacity=".5"><title>${num(dist.edges[i], 1)}% to ${num(dist.edges[i + 1], 1)}%: ${c} days</title></rect>`).join("")}
      <line x1="${xOf(0)}" x2="${xOf(0)}" y1="0" y2="${H}" stroke="var(--muted)"/>
      <line x1="${xOf(p.median_final)}" x2="${xOf(p.median_final)}" y1="0" y2="${H}" stroke="var(--accent)" stroke-width="2"/>
      <text x="${xOf(p.median_final) + 4}" y="12" class="bl" style="fill:var(--accent)">projection ${p1(p.median_final, 1)}</text>
      <text x="10" y="${H + 13}" class="bx">${num(dist.edges[0], 0)}%</text><text x="${W - 10}" y="${H + 13}" text-anchor="end" class="bx">${num(dist.edges[dist.edges.length - 1], 0)}%</text></svg>`;
  }
  return `<div class="tabgrid">
    <div><p class="note" style="margin:0 0 8px">${esc(p.method)} Click a row to see that date on the chart.</p>
      <table class="t dense"><thead><tr><th>#</th><th>Setup date</th><th class="r">Similarity</th><th>Next 20 days</th><th class="r">+20D</th></tr></thead><tbody>
      ${p.episodes.map((e, i) => `<tr data-focus="${e.date}"><td class="mono muted">${i + 1}</td><td>${fmtDate(e.date)}</td><td class="r mono">${num(e.similarity * 100, 0)}%</td><td>${mini(e.path)}</td><td class="r mono ${cls(e.return_20d)}">${p1(e.return_20d, 1)}</td></tr>`).join("")}
      </tbody></table></div>
    <div><h4 class="sub" style="margin-top:0">Summary</h4>
      <div class="kv" style="margin-top:0"><span class="k">Pattern</span><span class="v">${esc(pr.detected_configuration || "—")}</span>
        <span class="k">Ended higher</span><span class="v">${p.up_count} of ${p.count}</span>
        <span class="k">Median 20-day move</span><span class="v ${cls(p.median_final)}">${p1(p.median_final, 2)}</span>
        <span class="k">Agent's P(up), shrunk to base rate</span><span class="v">${num((pr.probability_upward_20d || 0) * 100, 0)}%</span>
        <span class="k">Spread of outcomes (1σ)</span><span class="v">±${num((pr.return_standard_deviation_20d || 0) * 100, 1)}%</span></div>
      <h4 class="sub">This stock's 20-day outcomes, all history</h4>${hist}</div></div>`;
}

function tabLevels(d) {
  const o = d.agent.output, ms = o.market_structure || {}, px = (o.security_info || {}).last_close_price;
  const row = (z, k, side) => {
    const mid = (z.price_low + z.price_high) / 2, touches = (z.description.match(/\((\d+) historical/) || [])[1];
    return `<tr class="${side}"><td class="mono lk">${k}</td><td class="mono">${z.price_low === z.price_high ? num(mid) : `${num(z.price_low)} – ${num(z.price_high)}`}</td><td>${esc(z.level_type)}</td><td class="r mono">${touches || "—"}</td>
      <td><span class="sbar sm"><i style="width:${z.significance_score * 100}%;background:${side === "res" ? "var(--down)" : "var(--up)"}"></i></span></td><td class="r mono ${cls(mid / px - 1)}">${p1((mid / px - 1) * 100, 2)}</td></tr>`;
  };
  return `<table class="t dense levels"><thead><tr><th></th><th>Price zone</th><th>Type</th><th class="r">Touches</th><th>Strength</th><th class="r">From last</th></tr></thead><tbody>
    ${(ms.resistance_zones || []).map((z, i) => row(z, `R${i + 1}`, "res")).reverse().join("")}
    <tr class="nowrow"><td class="mono">LAST</td><td class="mono">${num(px)}</td><td colspan="4" class="muted">Swing range ${num(ms.key_swing_low)} – ${num(ms.key_swing_high)} (last 126 sessions)</td></tr>
    ${(ms.support_zones || []).map((z, i) => row(z, `S${i + 1}`, "sup")).join("")}</tbody></table>
    <p class="note" style="margin:8px 0 0">Zones come from clustered swing highs and lows over the last 126 sessions; strength grows with the number of touches.</p>`;
}

function tabIndicators(o) {
  const s = o.technical_state || {}, ie = o.indicator_evidence || {}, rsi = ie.rsi_14;
  const tiles = [["Trend", s.trend_state], ["Momentum", s.momentum_regime], ["Structure", s.market_structure], ["Volatility", s.volatility_regime], ["Volume", s.volume_state], ["Drawdown", s.drawdown_state]];
  return `<div class="tabgrid"><div><div class="stgrid boxed">${tiles.map(([k, v]) => `<div><span>${k}</span><b>${esc(v || "—")}</b></div>`).join("")}</div>
      <div class="rsig" style="margin-top:12px"><div class="rsit"><span>RSI 14</span><b class="mono">${num(rsi, 1)}</b></div><div class="rsibar"><i style="left:${rsi}%"></i><em style="left:30%"></em><em style="left:70%"></em></div><div class="meter-l"><span>Oversold 30</span><span>${esc(ie.rsi_state || "")}</span><span>70 Overbought</span></div></div></div>
    <div class="kv" style="margin-top:0">
      <span class="k">MACD</span><span class="v">${esc(ie.macd_regime || "—")}</span>
      <span class="k">MACD histogram</span><span class="v mono">${num(ie.macd_histogram, 2)}</span>
      <span class="k">EMA stack</span><span class="v">${esc(ie.ema_stack_order || "—")}</span>
      <span class="k">Price vs EMA 20</span><span class="v mono ${cls(ie.price_vs_ema20)}">${p1(ie.price_vs_ema20 * 100)}</span>
      <span class="k">Price vs EMA 50</span><span class="v mono ${cls(ie.price_vs_ema50)}">${p1(ie.price_vs_ema50 * 100)}</span>
      <span class="k">Price vs EMA 200</span><span class="v mono ${cls(ie.price_vs_ema200)}">${p1(ie.price_vs_ema200 * 100)}</span>
      <span class="k">EMA 50 vs EMA 200</span><span class="v mono ${cls(ie.ema50_vs_ema200)}">${p1(ie.ema50_vs_ema200 * 100)}</span>
      <span class="k">Return 5D / 20D / 60D</span><span class="v mono"><span class="${cls(ie.return_5d)}">${p1(ie.return_5d * 100)}</span> · <span class="${cls(ie.return_20d)}">${p1(ie.return_20d * 100)}</span> · <span class="${cls(ie.return_60d)}">${p1(ie.return_60d * 100)}</span></span>
      <span class="k">ATR (14)</span><span class="v mono">${num(ie.atr_pct * 100, 2)}% of price</span>
      <span class="k">Volume vs 20-day average</span><span class="v mono">${num(ie.volume_ratio_20d, 2)}×</span>
    </div></div>`;
}

function tabAgent(d) {
  const o = d.agent.output, s = o.synthesis || {}, f = o.price_forecast || {}, m = ((f.validation || {}).holdout || {}).model || {}, gb = ((f.validation || {}).holdout || {}).gbm_baseline || {};
  const li = (arr, c) => (arr || []).map((t) => `<li class="${c}">${esc(t)}</li>`).join("");
  return `<div class="tabgrid"><div>
      <ul class="sigs">${li(s.supporting_evidence, "pos")}${li(s.conflicting_evidence, "neu")}${li(s.key_technical_risks, "neg")}</ul>
      <h4 class="sub">Uncertainty</h4><p class="muted" style="margin:0;font-size:12.5px">${esc(s.uncertainty_assessment || "")} Evidence consistency ${num((s.evidence_consistency_score || 0) * 100, 0)}%.</p>
      <p class="note" style="margin-top:10px">Run ${ago(d.agent.analysis_timestamp)} on data to ${fmtDate(d.agent.data_as_of)}.</p></div>
    <div><h4 class="sub" style="margin-top:0">Statistical forecast model (${esc(f.model_version || "")})</h4>
      <div class="fband"><div><span>10th pct</span><b class="mono">${num(f.lower_bound_terminal_10th, 0)}</b></div><div class="mid"><span>Median 21D</span><b class="mono">${num(f.projected_price_terminal, 0)}</b><em class="${cls(f.expected_forward_return_pct)}">${p1(f.expected_forward_return_pct, 2)}</em></div><div><span>90th pct</span><b class="mono">${num(f.upper_bound_terminal_90th, 0)}</b></div></div>
      <div class="kv"><span class="k">Direction hit rate (out of sample)</span><span class="v">${num((m.hit_rate || 0) * 100, 1)}% <span class="muted">vs ${num((gb.hit_rate || 0) * 100, 1)}% baseline</span></span>
        <span class="k">Band covered outcomes</span><span class="v">${num((m.coverage_80 || 0) * 100, 1)}% <span class="muted">target 80%</span></span></div>
      <p class="note" style="margin:8px 0 0">${esc(f.skill_assessment || "")} Shown on the chart as "Model band".</p></div></div>`;
}

function tabRecord(d) {
  const rec = d.forecast_record, sh = d.setup_history || {}, pts = sh.score_history || [];
  const W = 460, H = 80;
  const path = pts.map((p, i) => `${i ? "L" : "M"}${(i / Math.max(1, pts.length - 1)) * W},${H - (p.score / 100) * H}`).join("");
  return `<div class="tabgrid"><div>${rec && rec.items.length ? `<p class="note" style="margin:0 0 8px">${rec.hits} of ${rec.evaluated} recent calls got the 21-day direction right; ${rec.covered} of ${rec.evaluated} ended inside the band.</p>
      <table class="t dense"><thead><tr><th>Date</th><th>Bias</th><th class="r">Predicted</th><th class="r">Realised</th><th class="r">Dir.</th><th class="r">Band</th></tr></thead><tbody>
      ${rec.items.map((e) => `<tr><td>${fmtDate(e.date)}</td><td class="muted">${esc(e.bias || "")}</td><td class="r mono ${cls(e.pred_pct)}">${p1(e.pred_pct, 2)}</td><td class="r mono ${cls(e.realized_pct)}">${p1(e.realized_pct, 2)}</td>
        <td class="r">${e.hit == null ? '<span class="muted">…</span>' : e.hit ? '<span class="up">✓</span>' : '<span class="down">✕</span>'}</td><td class="r">${e.covered == null ? "—" : e.covered ? '<span class="up">✓</span>' : '<span class="down">✕</span>'}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">No evaluated forecasts for this stock yet.</p>'}</div>
    <div><h4 class="sub" style="margin-top:0">Strength score, last year</h4>${sh.row ? `<div style="display:flex;gap:10px;align-items:baseline"><span class="bignum">${num(sh.row.score, 0)}</span><span class="muted">rank ${sh.rank} of ${sh.universe} · ${trendDots(sh.row.trend_points)}</span></div>
      <svg class="fbars" viewBox="0 0 ${W} ${H + 2}"><line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" stroke="var(--grid)"/><path d="${path}" fill="none" stroke="var(--accent)" stroke-width="1.5"/></svg>
      <div class="chips">${sh.row.setups.map((s) => `<span class="tag ${SETUP_CLS[s] || ""}">${esc(s.replace(/_/g, " "))}</span>`).join("")}</div>` : ""}</div></div>`;
}

async function workspace(view, sym) {
  const wrap = h(`<div class="ws"><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading ${esc(sym)}: prices, similar setups and the Technical agent's analysis…</div></div></div></div>`);
  view.append(wrap);
  let d;
  try { d = await api(`/technicals/${encodeURIComponent(sym)}`); }
  catch (e) { wrap.innerHTML = `<div class="err">${esc(e.message)}</div>`; wrap.prepend(stockSearch()); return; }
  const last = d.candles[d.candles.length - 1], prev = d.candles[d.candles.length - 2];
  const ch = prev ? (last.c / prev.c - 1) * 100 : null;
  const TABS = [["setups", "Similar setups"], ["levels", "Support & resistance"], ["ind", "Indicators"], ["agent", "Agent read & model"], ["record", "Track record"]];
  wrap.innerHTML = `
    <div class="tw-head">
      <div class="tw-id"><b class="qsym">${esc(d.symbol)}</b><span class="muted">${esc(d.name)}</span><span class="tw-sec">${esc(d.sector || "")}</span></div>
      <div class="tw-px"><b class="mono">${num(last.c)}</b><span class="mono ${cls(ch)}">${prev ? `${last.c - prev.c > 0 ? "+" : ""}${num(last.c - prev.c)} (${pct(ch)})` : ""}</span><em>Close ${fmtDate(last.d)}</em></div>
      <div class="tw-chips">${headerChips(d)}</div>
      <div class="tw-act"><div data-search></div><button class="btn" data-rerun title="Run the Technical agent again">${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')}</button><a class="btn" href="#/m/technical">Scanner</a></div>
    </div>
    <div class="tw-main">
      <section class="panel chartpanel">
        <div class="tv-toolbar">
          <div class="seg" data-iv title="Candle timeframe">${[["D", "1D"], ["W", "1W"], ["M", "1M"]].map(([v, l]) => `<button data-v="${v}" class="${v === "D" ? "on" : ""}">${l}</button>`).join("")}</div>
          <span class="sep"></span>
          <div class="seg" data-range>${["1M", "3M", "6M", "1Y", "2Y", "5Y"].map((r) => `<button data-v="${r}" class="${r === "1Y" ? "on" : ""}">${r}</button>`).join("")}</div>
          <span class="sep"></span>
          <div class="seg" data-layers>
            <button data-l="projection" class="on" title="Median path after similar past setups">Projection</button>
            <button data-l="paths" title="Each similar past setup's actual path">Past paths</button>
            <button data-l="levels" class="on">S/R</button>
            <button data-l="analogs" class="on" title="Dates of the most similar past setups">Analogs</button>
            <button data-l="ema" class="on">EMA</button>
            <button data-l="band" title="Statistical model's 10th to 90th percentile band">Model band</button>
          </div>
          <span class="legend-key"><i style="background:#e3b341"></i>20 <i style="background:#4c8dff"></i>50 <i style="background:#b07cff"></i>200</span>
        </div>
        <div class="chart-box tall"></div>
      </section>
      ${signalPanel(d)}
    </div>
    <section class="panel tw-tabs">
      <div class="tabbar">${TABS.map(([k, l], i) => `<button data-tab="${k}" class="${i === 0 ? "on" : ""}">${l}</button>`).join("")}</div>
      <div class="panel-b" data-tabbody></div>
    </section>`;
  wrap.querySelector("[data-search]").append(stockSearch("Search stock"));
  const tc = new TechChart(wrap.querySelector(".chart-box"), d);
  const body = wrap.querySelector("[data-tabbody]");
  const showTab = (k) => {
    wrap.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === k));
    body.innerHTML = { setups: () => tabSetups(d), levels: () => tabLevels(d), ind: () => tabIndicators(d.agent.output), agent: () => tabAgent(d), record: () => tabRecord(d) }[k]();
  };
  showTab("setups");
  const seg = (sel, v) => wrap.querySelectorAll(`${sel} button`).forEach((x) => x.classList.toggle("on", x.dataset.v === v));
  wrap.querySelector("[data-iv]").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; tc.setInterval(b.dataset.v); seg("[data-iv]", b.dataset.v); });
  wrap.querySelector("[data-range]").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; tc.range(b.dataset.v); seg("[data-range]", b.dataset.v); });
  wrap.querySelector("[data-layers]").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; b.classList.toggle("on", tc.toggle(b.dataset.l)); });
  wrap.addEventListener("click", (e) => {
    const t = e.target.closest("[data-tab]");
    if (t) { showTab(t.dataset.tab); return; }
    const f = e.target.closest("[data-focus]");
    if (f) { tc.focus(f.dataset.focus); seg("[data-iv]", "D"); wrap.querySelector(".chartpanel").scrollIntoView({ behavior: "smooth", block: "center" }); }
  });
  wrap.querySelector("[data-rerun]").addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    try { await api(`/technicals/${encodeURIComponent(sym)}?refresh=true`); } catch (_) {}
    tc.destroy(); wrap.remove(); workspace(view, sym);
  });
  return { destroy: () => tc.destroy() };
}

export async function render(view, params) {
  if (params[0]) return workspace(view, params[0].toUpperCase());
  return scanner(view);
}
