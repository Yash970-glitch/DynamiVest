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
class TechChart {
  constructor(box, d) {
    this.box = box; this.d = d;
    this.legend = h(`<div class="chart-legend"></div>`);
    box.append(this.legend);
    this.chart = createChart(box, {
      autoSize: true, crosshair: { mode: CrosshairMode.Normal },
      layout: { background: { type: "solid", color: "transparent" }, textColor: css("--muted"), fontFamily: css("--font"), fontSize: 11 },
      grid: { vertLines: { color: css("--grid") }, horzLines: { color: css("--grid") } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.08, bottom: 0.2 } },
      timeScale: { borderVisible: false, rightOffset: 4, barSpacing: 7, minBarSpacing: 2 },
      localization: { priceFormatter: (p) => num(p, 2) },
    });
    const up = css("--up"), dn = css("--down");
    this.up = up; this.dn = dn;
    this.candles = this.chart.addCandlestickSeries({ upColor: up, downColor: dn, borderUpColor: up, borderDownColor: dn, wickUpColor: up, wickDownColor: dn });
    this.candles.setData(d.candles.map((c) => ({ time: c.d, open: c.o, high: c.h, low: c.l, close: c.c })));
    this.vol = this.chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    this.chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.84, bottom: 0 }, visible: false });
    this.vol.setData(d.candles.map((c) => ({ time: c.d, value: c.v || 0, color: (c.c >= c.o ? up : dn) + "50" })));
    const closes = d.candles.map((c) => c.c);
    this.ema = {};
    for (const [span, col] of [[20, "#f5b041"], [50, "#5b8cff"], [200, "#c084fc"]]) {
      const s = this.chart.addLineSeries({ color: col, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      const k = 2 / (span + 1); let e = null;
      s.setData(d.candles.map((c, i) => {
        if (i < span - 1) return { time: c.d };
        e = e == null ? closes.slice(0, span).reduce((a, b) => a + b, 0) / span : c.c * k + e * (1 - k);
        return { time: c.d, value: e };
      }));
      this.ema[span] = s;
    }
    this.levelLines = [];
    this.layers = { levels: true, forecast: true, analogs: true, ema: true };
    this._forecast(); this._levels(); this._markers();
    this.chart.subscribeCrosshairMove((p) => this._legend(p));
    this._legend(null);
    this.range("1Y");
  }
  _forecast() {
    const f = (this.d.agent.output.price_forecast || {}).forecast_path || [];
    const last = this.d.candles[this.d.candles.length - 1];
    const mk = (color, style, w) => this.chart.addLineSeries({ color, lineWidth: w, lineStyle: style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    this.fc = [mk(css("--accent"), LineStyle.Solid, 2), mk(css("--accent"), LineStyle.Dashed, 1), mk(css("--accent"), LineStyle.Dashed, 1)];
    const pts = (key) => [{ time: last.d, value: last.c }, ...f.filter((p) => p.forecast_date > last.d).map((p) => ({ time: p.forecast_date, value: p[key] }))];
    this.fc[0].setData(pts("median_bound_50th")); this.fc[1].setData(pts("upper_bound_90th")); this.fc[2].setData(pts("lower_bound_10th"));
  }
  _levels() {
    const ms = this.d.agent.output.market_structure || {};
    const add = (price, color, title, w, style = LineStyle.Solid) => this.levelLines.push(this.candles.createPriceLine({ price, color, lineWidth: w, lineStyle: style, axisLabelVisible: true, title }));
    (ms.resistance_zones || []).forEach((z, i) => add((z.price_low + z.price_high) / 2, this.dn, `R${i + 1}`, z.significance_score >= 0.7 ? 2 : 1, z.level_type.startsWith("Major") ? LineStyle.Solid : LineStyle.Dashed));
    (ms.support_zones || []).forEach((z, i) => add((z.price_low + z.price_high) / 2, this.up, `S${i + 1}`, z.significance_score >= 0.7 ? 2 : 1, z.level_type.startsWith("Major") ? LineStyle.Solid : LineStyle.Dashed));
    if (ms.key_swing_high) add(ms.key_swing_high, css("--muted"), "Swing high", 1, LineStyle.Dotted);
    if (ms.key_swing_low) add(ms.key_swing_low, css("--muted"), "Swing low", 1, LineStyle.Dotted);
  }
  _markers() {
    const pr = this.d.agent.output.pattern_relationship || {};
    const dates = new Set(this.d.candles.map((c) => c.d));
    const m = (pr.top_historical_matches || []).filter((x) => dates.has(x.historical_date)).map((x, i) => ({
      time: x.historical_date, position: "belowBar", shape: "arrowUp", color: x.subsequent_20d_return >= 0 ? this.up : this.dn,
      text: `A${i + 1} ${x.subsequent_20d_return >= 0 ? "+" : ""}${num(x.subsequent_20d_return * 100, 1)}%`,
    })).sort((a, b) => (a.time < b.time ? -1 : 1));
    this.candles.setMarkers(this.layers.analogs ? m : []);
  }
  toggle(layer) {
    this.layers[layer] = !this.layers[layer];
    if (layer === "levels") { this.levelLines.forEach((l) => this.candles.removePriceLine(l)); this.levelLines = []; if (this.layers.levels) this._levels(); }
    if (layer === "forecast") this.fc.forEach((s) => s.applyOptions({ visible: this.layers.forecast }));
    if (layer === "analogs") this._markers();
    if (layer === "ema") Object.values(this.ema).forEach((s) => s.applyOptions({ visible: this.layers.ema }));
    return this.layers[layer];
  }
  range(r) {
    const n = this.d.candles.length, days = { "3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "5Y": 1260 }[r] || n;
    this.chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - days), to: n + 24 });
  }
  focus(date) {
    const i = this.d.candles.findIndex((c) => c.d >= date);
    if (i >= 0) this.chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, i - 60), to: i + 70 });
  }
  _legend(p) {
    const c = this.d.candles;
    let i = c.length - 1;
    if (p && p.logical != null && p.time) i = Math.max(0, Math.min(c.length - 1, Math.round(p.logical)));
    const x = c[i], pv = c[i - 1], ch = pv ? (x.c / pv.c - 1) * 100 : null;
    this.legend.innerHTML = `<span class="iv">${esc(this.d.symbol)} · 1D</span><span>${fmtDate(x.d)}</span><span><i>O</i> ${num(x.o)}</span><span><i>H</i> ${num(x.h)}</span><span><i>L</i> ${num(x.l)}</span><span><i>C</i> ${num(x.c)}</span><span class="${cls(ch)}">${pct(ch)}</span>`;
  }
  destroy() { this.chart.remove(); }
}

// ------------------------------------------------------------------ stock workspace panels
function oddsCard(o, sh, base) {
  const pr = o.pattern_relationship || {};
  const up = pr.probability_upward_20d, dn = pr.probability_downward_20d;
  const setups = (sh && sh.setups) || [];
  const own = sh && sh.own_base;
  return `<section class="panel"><div class="panel-h"><h3>Direction odds · next 20 trading days</h3></div><div class="panel-b">
    ${up == null ? '<p class="muted">Not enough history for analog matching.</p>' : `
    <div class="odds"><div class="o-up" style="width:${up * 100}%"><b>${num(up * 100, 0)}%</b> up</div><div class="o-dn" style="width:${dn * 100}%">down <b>${num(dn * 100, 0)}%</b></div></div>
    <p class="note" style="margin:6px 0 0">From the ${pr.historical_match_count} most similar past setups of this stock.</p>
    <div class="kv">
      <span class="k">Expected 20-day return</span><span class="v ${cls(pr.expected_return_20d)}">${p1(pr.expected_return_20d * 100, 2)}</span>
      <span class="k">Median · spread (1σ)</span><span class="v">${p1(pr.median_return_20d * 100, 2)} · ±${num(pr.return_standard_deviation_20d * 100, 1)}%</span>
      <span class="k">Analog confidence</span><span class="v">${num(pr.confidence * 100, 0)}%</span></div>`}
    <h4 class="sub">Same situation, measured</h4>
    <div class="kv" style="margin-top:0">
      ${own ? `<span class="k">This stock, any day</span><span class="v">${num(own.p_up, 0)}% up</span>` : ""}
      ${setups.map((s) => `<span class="k">${esc(s.label)}, all stocks</span><span class="v">${num(s.all_stocks.p_up, 0)}% up</span>
        ${s.this_stock.p_up != null ? `<span class="k">${esc(s.label)}, this stock</span><span class="v">${num(s.this_stock.p_up, 0)}% up</span>` : ""}`).join("")}
      ${sh && sh.score_band ? `<span class="k">This stock at similar strength</span><span class="v">${num(sh.score_band.this_stock.p_up, 0)}% up</span>` : ""}
      <span class="k">Any stock, any day</span><span class="v">${num(base.p_up, 0)}% up</span>
    </div></div></section>`;
}

function levelsLadder(o) {
  const ms = o.market_structure || {}, px = (o.security_info || {}).last_close_price;
  const rows = [
    ...(ms.resistance_zones || []).map((z, i) => ({ k: `R${i + 1}`, z, side: "res" })).reverse(),
    { now: true },
    ...(ms.support_zones || []).map((z, i) => ({ k: `S${i + 1}`, z, side: "sup" })),
  ];
  return `<section class="panel"><div class="panel-h"><h3>Key levels</h3><span class="asof">Swing ${num(ms.key_swing_low, 0)} – ${num(ms.key_swing_high, 0)}</span></div>
    <div class="ladder">${rows.map((r) => {
      if (r.now) return `<div class="lad now"><span>Last</span><b class="mono">${num(px)}</b><em>${fmtDate((o.security_info || {}).data_end_date, { day: "numeric", month: "short" })}</em></div>`;
      const mid = (r.z.price_low + r.z.price_high) / 2, dist = px ? (mid / px - 1) * 100 : null;
      const touches = (r.z.description.match(/\((\d+) historical/) || [])[1];
      return `<div class="lad ${r.side}"><span class="lk">${r.k}</span><b class="mono">${r.z.price_low === r.z.price_high ? num(mid) : `${num(r.z.price_low, 0)}–${num(r.z.price_high, 0)}`}</b>
        <span class="str">${[1, 2, 3].map((i) => `<i class="${r.z.significance_score >= i / 3 - 0.01 ? "on" : ""}"></i>`).join("")}</span>
        <em class="${cls(dist)}">${p1(dist, 1)}</em><span class="muted lt">${esc(r.z.level_type)}${touches ? ` · ${touches} touches` : ""}</span></div>`;
    }).join("")}</div></section>`;
}

function forecastCard(o) {
  const f = o.price_forecast || {}, v = ((f.validation || {}).holdout || {}), m = v.model || {}, gb = v.gbm_baseline || {};
  return `<section class="panel"><div class="panel-h"><h3>21-day forecast band</h3><span class="badge">${esc(f.model_version || "")}</span></div><div class="panel-b">
    <div class="fband"><div><span>10th pct</span><b class="mono">${num(f.lower_bound_terminal_10th, 0)}</b></div><div class="mid"><span>Median</span><b class="mono">${num(f.projected_price_terminal, 0)}</b><em class="${cls(f.expected_forward_return_pct)}">${p1(f.expected_forward_return_pct, 2)}</em></div><div><span>90th pct</span><b class="mono">${num(f.upper_bound_terminal_90th, 0)}</b></div></div>
    <div class="kv"><span class="k">Out-of-sample direction hit rate</span><span class="v">${num((m.hit_rate || 0) * 100, 1)}% <span class="muted">(baseline ${num((gb.hit_rate || 0) * 100, 1)}%)</span></span>
      <span class="k">Band covered outcomes</span><span class="v">${num((m.coverage_80 || 0) * 100, 1)}% <span class="muted">(target 80%)</span></span>
      <span class="k">Ranking skill (IC t-stat)</span><span class="v">${num(m.ic_t, 2)} <span class="muted">(${Math.abs(m.ic_t || 0) >= 2 ? "significant" : "not significant"})</span></span></div>
    <p class="note" style="margin:10px 0 0">${esc(f.skill_assessment || "")}</p></div></section>`;
}

function stateGrid(o) {
  const s = o.technical_state || {}, ie = o.indicator_evidence || {};
  const tiles = [["Trend", s.trend_state], ["Momentum", s.momentum_regime], ["Structure", s.market_structure], ["Volatility", s.volatility_regime], ["Volume", s.volume_state], ["Drawdown", s.drawdown_state]];
  const rsi = ie.rsi_14;
  return `<section class="panel"><div class="panel-h"><h3>Technical state</h3></div>
    <div class="stgrid">${tiles.map(([k, v]) => `<div><span>${k}</span><b>${esc(v || "—")}</b></div>`).join("")}</div>
    <div class="panel-b ind">
      <div class="rsig"><div class="rsit"><span>RSI 14</span><b class="mono">${num(rsi, 1)}</b></div><div class="rsibar"><i style="left:${rsi}%"></i><em style="left:30%"></em><em style="left:70%"></em></div><div class="meter-l"><span>Oversold 30</span><span>${esc(ie.rsi_state || "")}</span><span>70 Overbought</span></div></div>
      <div class="kv">
        <span class="k">MACD</span><span class="v">${esc(ie.macd_regime || "—")} <span class="muted mono">${num(ie.macd_histogram, 2)}</span></span>
        <span class="k">EMA stack</span><span class="v">${esc(ie.ema_stack_order || "—")}</span>
        <span class="k">Price vs EMA 20 / 50 / 200</span><span class="v mono"><span class="${cls(ie.price_vs_ema20)}">${p1(ie.price_vs_ema20 * 100)}</span> / <span class="${cls(ie.price_vs_ema50)}">${p1(ie.price_vs_ema50 * 100)}</span> / <span class="${cls(ie.price_vs_ema200)}">${p1(ie.price_vs_ema200 * 100)}</span></span>
        <span class="k">Return 5D / 20D / 60D</span><span class="v mono"><span class="${cls(ie.return_5d)}">${p1(ie.return_5d * 100)}</span> / <span class="${cls(ie.return_20d)}">${p1(ie.return_20d * 100)}</span> / <span class="${cls(ie.return_60d)}">${p1(ie.return_60d * 100)}</span></span>
        <span class="k">ATR · 20D volatility (ann.)</span><span class="v mono">${num(ie.atr_pct * 100, 2)}% · ${num(ie.volatility_20d * 100, 1)}%</span>
        <span class="k">Volume vs 20D avg</span><span class="v mono">${num(ie.volume_ratio_20d, 2)}×</span>
        <span class="k">From 52-week high</span><span class="v mono down">${p1(ie.drawdown_252d * 100)}</span>
      </div></div></section>`;
}

function analogsCard(o, sh) {
  const pr = o.pattern_relationship || {}, ms = pr.top_historical_matches || [];
  const dist = sh && sh.distribution;
  let hist = "";
  if (dist) {
    const W = 520, H = 120, max = Math.max(...dist.counts), bw = (W - 20) / dist.counts.length;
    const exp = pr.expected_return_20d != null ? pr.expected_return_20d * 100 : null;
    const xOf = (v) => 10 + ((v - dist.edges[0]) / (dist.edges[dist.edges.length - 1] - dist.edges[0])) * (W - 20);
    hist = `<h4 class="sub">This stock's 20-day outcomes, all history</h4><svg class="fbars" viewBox="0 0 ${W} ${H + 18}">
      ${dist.counts.map((c, i) => `<rect x="${10 + i * bw + 1}" y="${H - (c / max) * (H - 6)}" width="${bw - 2}" height="${(c / max) * (H - 6)}" fill="${(dist.edges[i] + dist.edges[i + 1]) / 2 >= 0 ? "var(--up)" : "var(--down)"}" opacity=".55"><title>${num(dist.edges[i], 1)}% to ${num(dist.edges[i + 1], 1)}%: ${c} days</title></rect>`).join("")}
      <line x1="${xOf(0)}" x2="${xOf(0)}" y1="0" y2="${H}" stroke="var(--muted)"/>
      ${exp != null ? `<line x1="${xOf(exp)}" x2="${xOf(exp)}" y1="0" y2="${H}" stroke="var(--accent)" stroke-width="2"/><text x="${xOf(exp) + 4}" y="12" class="bl" style="fill:var(--accent)">analog expectation ${p1(exp, 1)}</text>` : ""}
      <text x="10" y="${H + 14}" class="bx">${num(dist.edges[0], 0)}%</text><text x="${xOf(0)}" y="${H + 14}" text-anchor="middle" class="bx">0</text><text x="${W - 10}" y="${H + 14}" text-anchor="end" class="bx">${num(dist.edges[dist.edges.length - 1], 0)}%</text></svg>`;
  }
  return `<section class="panel"><div class="panel-h"><h3>How it reacted in similar setups</h3><span class="badge accent">${esc(pr.detected_configuration || "")}</span></div>
    <div class="panel-b"><p class="note" style="margin:0 0 8px">The agent compares the last 10 days of 11 indicators with every earlier window of this stock and keeps the closest matches. Click a row to see it on the chart (marked A1, A2…).</p>
    <table class="t dense"><thead><tr><th>#</th><th>Date</th><th class="r">Similarity</th><th class="r">+5D</th><th class="r">+20D</th><th class="r">+60D</th></tr></thead><tbody>
      ${ms.map((m, i) => `<tr data-focus="${m.historical_date}"><td class="mono">A${i + 1}</td><td>${fmtDate(m.historical_date)}</td><td class="r"><span class="sbar sm"><i style="width:${m.similarity_score * 100}%;background:var(--accent)"></i></span> <span class="mono">${num(m.similarity_score * 100, 0)}%</span></td>
        <td class="r mono ${cls(m.subsequent_5d_return)}">${p1(m.subsequent_5d_return * 100)}</td><td class="r mono ${cls(m.subsequent_20d_return)}">${p1(m.subsequent_20d_return * 100)}</td><td class="r mono ${cls(m.subsequent_60d_return)}">${p1(m.subsequent_60d_return * 100)}</td></tr>`).join("")}
    </tbody></table>${hist}</div></section>`;
}

function synthesisCard(o, ev) {
  const s = o.synthesis || {};
  const li = (arr, c) => (arr || []).map((t) => `<li class="${c}">${esc(t)}</li>`).join("");
  return `<section class="panel"><div class="panel-h"><h3>Agent read</h3><span class="asof">run ${ago(ev.analysis_timestamp)} · data to ${fmtDate(ev.data_as_of)}</span></div><div class="panel-b">
    <p style="margin:0 0 10px;font-weight:600">${esc(s.headline_condition || "")}</p>
    <ul class="sigs">${li(s.supporting_evidence, "pos")}${li(s.conflicting_evidence, "neu")}${li(s.key_technical_risks, "neg")}</ul>
    <h4 class="sub">Expected behaviour</h4><p class="muted" style="margin:0;font-size:12.5px">${esc(s.expected_future_behavior || "")}</p>
    <h4 class="sub">Uncertainty</h4><p class="muted" style="margin:0;font-size:12.5px">${esc(s.uncertainty_assessment || "")} Evidence consistency ${num((s.evidence_consistency_score || 0) * 100, 0)}%.</p></div></section>`;
}

function strengthCard(sh) {
  if (!sh || !sh.row) return "";
  const pts = sh.score_history || [];
  const W = 520, H = 90;
  const d = pts.map((p, i) => `${i ? "L" : "M"}${(i / Math.max(1, pts.length - 1)) * W},${H - (p.score / 100) * H}`).join("");
  return `<section class="panel"><div class="panel-h"><h3>Technical strength</h3><span class="asof">rank ${sh.rank} of ${sh.universe}</span></div><div class="panel-b">
    <div style="display:flex;align-items:center;gap:14px"><span class="bignum">${num(sh.row.score, 0)}</span><div style="flex:1">${trendDots(sh.row.trend_points)} <span class="muted" style="font-size:12px">trend checks</span>
      <div class="chips" style="margin-top:6px">${sh.row.setups.map((s) => `<span class="tag ${SETUP_CLS[s] || ""}">${esc(s.replace(/_/g, " "))}</span>`).join("") || '<span class="muted" style="font-size:12px">No scanner setup today</span>'}</div></div></div>
    <svg class="fbars" viewBox="0 0 ${W} ${H + 4}" style="margin-top:10px"><line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" stroke="var(--grid)" stroke-dasharray="3 3"/><path d="${d}" fill="none" stroke="var(--accent)" stroke-width="1.6"/></svg>
    <div class="meter-l"><span>${fmtDate(pts[0] && pts[0].d)}</span><span>score over the last year</span><span>${fmtDate(pts.length && pts[pts.length - 1].d)}</span></div></div></section>`;
}

function recordCard(rec) {
  if (!rec || !rec.items.length) return "";
  return `<section class="panel"><div class="panel-h"><h3>Agent's past calls on this stock</h3><span class="asof">${rec.hits}/${rec.evaluated} direction right · ${rec.covered}/${rec.evaluated} inside band</span></div>
    <div class="fscroll"><table class="t dense"><thead><tr><th>Forecast date</th><th>Bias</th><th class="r">Predicted</th><th class="r">Realised</th><th class="r">Direction</th><th class="r">In band</th></tr></thead><tbody>
    ${rec.items.map((e) => `<tr><td>${fmtDate(e.date)}</td><td class="muted">${esc(e.bias || "")}</td><td class="r mono ${cls(e.pred_pct)}">${p1(e.pred_pct, 2)}</td><td class="r mono ${cls(e.realized_pct)}">${p1(e.realized_pct, 2)}</td>
      <td class="r">${e.hit == null ? '<span class="muted">pending</span>' : e.hit ? '<span class="up">✓</span>' : '<span class="down">✕</span>'}</td><td class="r">${e.covered == null ? "—" : e.covered ? '<span class="up">✓</span>' : '<span class="down">✕</span>'}</td></tr>`).join("")}</tbody></table></div></section>`;
}

async function workspace(view, sym) {
  const wrap = h(`<div class="ws"><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading ${esc(sym)}: prices, setup history and the Technical agent's analysis (runs the agent if today's is missing)…</div></div></div></div>`);
  view.append(wrap);
  let d;
  try { d = await api(`/technicals/${encodeURIComponent(sym)}`); }
  catch (e) { wrap.innerHTML = `<div class="err">${esc(e.message)}</div>`; wrap.prepend(stockSearch()); return; }
  const o = d.agent.output, last = d.candles[d.candles.length - 1], prev = d.candles[d.candles.length - 2];
  const ch = prev ? (last.c / prev.c - 1) * 100 : null, bias = (o.synthesis || {}).overall_technical_bias || "";
  const sh = d.setup_history || {};
  wrap.innerHTML = `
    <div class="ws-bar">
      <div class="qhead"><b class="qsym">${esc(d.symbol)}</b><span class="muted">${esc(d.name)} · ${esc(d.sector || "")}</span>
        <span class="qpx mono">${num(last.c)}</span><span class="mono ${cls(ch)}">${pct(ch)}</span><span class="badge">close ${fmtDate(last.d)}</span>
        <span class="badge ${/bull/i.test(bias) ? "up" : /bear/i.test(bias) ? "down" : ""}">${esc(bias)}</span>
        ${sh.row ? `<span class="badge accent">Strength ${num(sh.row.score, 0)} · #${sh.rank}</span>` : ""}</div>
      <button class="btn" data-rerun title="Run the Technical agent again">${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Re-run</button>
      <a class="btn" href="#/m/technical">Scanner</a>
      <div data-search></div>
    </div>
    <div class="ws-grid">
      <div class="ws-main">
        <section class="panel chartpanel">
          <div class="tv-toolbar">
            <div class="seg" data-range>${["3M", "6M", "1Y", "2Y", "5Y"].map((r) => `<button data-v="${r}" class="${r === "1Y" ? "on" : ""}">${r}</button>`).join("")}</div>
            <span class="sep"></span>
            <div class="seg" data-layers><button data-l="levels" class="on">S/R levels</button><button data-l="forecast" class="on">Forecast band</button><button data-l="analogs" class="on">Analogs</button><button data-l="ema" class="on">EMA 20/50/200</button></div>
            <span class="note" style="margin-left:auto">Drag to pan · scroll to zoom</span>
          </div>
          <div class="chart-box tall"></div>
        </section>
        <div class="grid two">${analogsCard(o, sh)}${synthesisCard(o, d.agent)}</div>
        <div class="grid two">${stateGrid(o)}${strengthCard(sh)}</div>
        ${recordCard(d.forecast_record)}
      </div>
      <aside class="ws-side">${oddsCard(o, sh, d.base_rate)}${levelsLadder(o)}${forecastCard(o)}</aside>
    </div>`;
  wrap.querySelector("[data-search]").append(stockSearch("Another stock"));
  const tc = new TechChart(wrap.querySelector(".chart-box"), d);
  wrap.querySelector("[data-range]").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; tc.range(b.dataset.v); wrap.querySelectorAll("[data-range] button").forEach((x) => x.classList.toggle("on", x === b)); });
  wrap.querySelector("[data-layers]").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; b.classList.toggle("on", tc.toggle(b.dataset.l)); });
  wrap.addEventListener("click", (e) => {
    const f = e.target.closest("[data-focus]");
    if (f) { tc.focus(f.dataset.focus); wrap.querySelector(".chartpanel").scrollIntoView({ behavior: "smooth", block: "start" }); }
  });
  wrap.querySelector("[data-rerun]").addEventListener("click", async (e) => {
    e.currentTarget.disabled = true; e.currentTarget.textContent = "Running…";
    try { await api(`/technicals/${encodeURIComponent(sym)}?refresh=true`); } catch (_) {}
    tc.destroy(); wrap.remove(); workspace(view, sym);
  });
  return { destroy: () => tc.destroy() };
}

export async function render(view, params) {
  if (params[0]) return workspace(view, params[0].toUpperCase());
  return scanner(view);
}
