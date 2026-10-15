// Price chart built on TradingView Lightweight Charts (vendored, Apache-2.0): kinetic drag-pan,
// wheel / pinch zoom, axis drag scaling, crosshair legend, EMA overlays, volume, D / W / M candles,
// and a marker where the stored history has a hole.
import { createChart, CrosshairMode, PriceScaleMode } from "../vendor/lightweight-charts.standalone.production.mjs";
import { num, pct, cls, fmtDate } from "./util.js";

const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
export const EMA_COLORS = { 20: "#f5b041", 50: "#5b8cff", 200: "#c084fc" };

// TradingView-style pairing of range buttons with candle intervals, so candles stay readable.
const RANGE_DAYS = { "1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095, "5Y": 1826 };
const AUTO_INTERVAL = { "1M": "D", "3M": "D", "6M": "D", YTD: "D", "1Y": "D", "3Y": "W", "5Y": "W", ALL: "M" };
const MAX_SPACING = 12; // px per candle at most when a range button is used
const MIN_SPACING = 3;

function ema(values, span) {
  const out = new Array(values.length).fill(null);
  if (values.length < span) return out;
  const k = 2 / (span + 1);
  let e = values.slice(0, span).reduce((a, b) => a + b, 0) / span;
  out[span - 1] = e;
  for (let i = span; i < values.length; i++) { e = values[i] * k + e * (1 - k); out[i] = e; }
  return out;
}

function aggregate(candles, interval) {
  if (interval === "D") return candles;
  const key = (d) => {
    const x = new Date(d + "T00:00:00Z");
    if (interval === "M") return d.slice(0, 7);
    const day = (x.getUTCDay() + 6) % 7; // Monday-based week
    x.setUTCDate(x.getUTCDate() - day);
    return x.toISOString().slice(0, 10);
  };
  const out = [];
  let cur = null, k = null;
  for (const c of candles) {
    const kk = key(c.d);
    if (kk !== k) {
      if (cur) out.push(cur);
      k = kk;
      cur = { d: c.d, o: c.o, h: c.h, l: c.l, c: c.c, v: c.v || 0 };
    } else {
      cur.h = Math.max(cur.h, c.h); cur.l = Math.min(cur.l, c.l); cur.c = c.c; cur.v += c.v || 0;
    }
  }
  if (cur) out.push(cur);
  return out;
}

export class PriceChart {
  constructor(box, opts = {}) {
    this.box = box;
    this.opts = { type: "candle", emas: [50], interval: "D", logScale: false, ...opts };
    this.legend = document.createElement("div");
    this.legend.className = "chart-legend";
    box.append(this.legend);
    this.chart = createChart(box, {
      autoSize: true,
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.1, bottom: 0.2 } },
      timeScale: { borderVisible: false, rightOffset: 6, barSpacing: 8, minBarSpacing: MIN_SPACING, fixLeftEdge: false },
      handleScale: { axisPressedMouseMove: { time: true, price: true }, mouseWheel: true, pinch: true },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      localization: { priceFormatter: (p) => num(p, 2), dateFormat: "dd MMM 'yy" },
    });
    this.series = {};
    this.emaSeries = {};
    this.vol = this.chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    this.chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.84, bottom: 0 }, visible: false });
    this.chart.subscribeCrosshairMove((p) => this._legend(p));
    this._onTheme = () => this._theme();
    window.addEventListener("dv:settings", this._onTheme);
    this._themeObs = new MutationObserver(() => this._theme());
    this._themeObs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    this._theme();
  }

  destroy() {
    window.removeEventListener("dv:settings", this._onTheme);
    this._themeObs.disconnect();
    this.chart.remove();
    this.box.innerHTML = "";
  }

  _theme() {
    const text = css("--muted"), grid = css("--grid");
    this.chart.applyOptions({
      layout: { background: { type: "solid", color: "transparent" }, textColor: text, fontFamily: css("--font"), fontSize: 11 },
      grid: { vertLines: { color: grid }, horzLines: { color: grid } },
      crosshair: { vertLine: { color: css("--muted"), labelBackgroundColor: css("--panel-2") }, horzLine: { color: css("--muted"), labelBackgroundColor: css("--panel-2") } },
    });
    this.up = css("--up"); this.down = css("--down");
    if (this.raw) this._render(false);
  }

  setData(candles) {
    this.raw = candles;
    this.gaps = [];
    for (let i = 1; i < candles.length; i++) {
      const days = (new Date(candles[i].d) - new Date(candles[i - 1].d)) / 864e5;
      if (days > 6) this.gaps.push({ from: candles[i - 1].d, to: candles[i].d });
    }
    this.setRange(this.range || "1Y");
  }

  setInterval(iv, keepRange = false) {
    this.opts.interval = iv;
    this._render(!keepRange);
    if (this.opts.onInterval) this.opts.onInterval(iv);
  }

  setRange(range) {
    this.range = range;
    const iv = AUTO_INTERVAL[range] || "D";
    if (iv !== this.opts.interval || !this.data) { this.opts.interval = iv; this._render(false); if (this.opts.onInterval) this.opts.onInterval(iv); }
    this._applyRange();
    if (this.opts.onRange) this.opts.onRange(range);
  }

  _applyRange() {
    const n = this.data.length;
    if (!n) return;
    const last = new Date(this.data[n - 1].d);
    let from;
    if (this.range === "ALL") from = new Date(0);
    else if (this.range === "YTD") from = new Date(last.getFullYear(), 0, 1);
    else from = new Date(last.getTime() - (RANGE_DAYS[this.range] || 365) * 864e5);
    let i0 = this.data.findIndex((c) => new Date(c.d) >= from);
    if (i0 < 0) i0 = 0;
    // Keep candle width readable: never stretch fewer candles than the width allows.
    const width = this.box.clientWidth - 70;
    const minBars = Math.ceil(width / MAX_SPACING);
    const bars = Math.max(n - i0, Math.min(n, minBars));
    this.chart.timeScale().setVisibleLogicalRange({ from: n - bars - 0.5, to: n + 5 });
  }

  setType(t) { this.opts.type = t; this._render(false); }
  setLog(on) { this.opts.logScale = on; this.chart.priceScale("right").applyOptions({ mode: on ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal }); }
  toggleEma(span) {
    const s = new Set(this.opts.emas);
    s.has(span) ? s.delete(span) : s.add(span);
    this.opts.emas = [...s];
    this._render(false);
  }
  fit() { this.chart.timeScale().fitContent(); this.range = null; if (this.opts.onRange) this.opts.onRange(null); }

  _render(resetView) {
    if (!this.raw) return;
    const keep = !resetView && this.data ? this.chart.timeScale().getVisibleLogicalRange() : null;
    const sameLen = this.data && aggregate(this.raw, this.opts.interval).length === this.data.length;
    this.data = aggregate(this.raw, this.opts.interval);
    const d = this.data;
    // main series: rebuild only when the type changes
    if (this.mainType !== this.opts.type) {
      if (this.main) this.chart.removeSeries(this.main);
      const common = { priceLineVisible: true, lastValueVisible: true };
      if (this.opts.type === "candle") this.main = this.chart.addCandlestickSeries({ ...common });
      else if (this.opts.type === "area") this.main = this.chart.addAreaSeries({ ...common, lineWidth: 2 });
      else this.main = this.chart.addLineSeries({ ...common, lineWidth: 2 });
      this.mainType = this.opts.type;
    }
    const upTrend = d.length > 1 && d[d.length - 1].c >= d[0].c;
    if (this.opts.type === "candle") {
      this.main.applyOptions({ upColor: this.up, downColor: this.down, borderUpColor: this.up, borderDownColor: this.down, wickUpColor: this.up, wickDownColor: this.down });
      this.main.setData(d.map((c) => ({ time: c.d, open: c.o, high: c.h, low: c.l, close: c.c })));
    } else {
      const col = upTrend ? this.up : this.down;
      if (this.opts.type === "area") this.main.applyOptions({ lineColor: col, topColor: col + "55", bottomColor: col + "00" });
      else this.main.applyOptions({ color: col });
      this.main.setData(d.map((c) => ({ time: c.d, value: c.c })));
    }
    const hasVol = d.slice(-60).some((c) => c.v > 0);
    this.vol.setData(hasVol ? d.map((c) => ({ time: c.d, value: c.v || 0, color: (c.c >= c.o ? this.up : this.down) + "55" })) : []);
    // EMAs computed on the candles being shown
    const closes = d.map((c) => c.c);
    for (const span of [20, 50, 200]) {
      const on = this.opts.emas.includes(span);
      if (on && !this.emaSeries[span]) this.emaSeries[span] = this.chart.addLineSeries({ color: EMA_COLORS[span], lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      if (!on && this.emaSeries[span]) { this.chart.removeSeries(this.emaSeries[span]); delete this.emaSeries[span]; }
      if (on) {
        const e = ema(closes, span);
        this.emaSeries[span].setData(d.map((c, i) => (e[i] == null ? { time: c.d } : { time: c.d, value: e[i] })));
      }
    }
    this.emaVals = Object.fromEntries(this.opts.emas.map((s) => [s, ema(closes, s)]));
    // gap markers on the first candle after a hole
    const marks = [];
    for (const g of this.gaps) {
      const t = d.find((c) => c.d >= g.to);
      if (t) marks.push({ time: t.d, position: "aboveBar", color: css("--warn"), shape: "arrowDown", text: `No data ${fmtDate(g.from, { day: "numeric", month: "short" })} – ${fmtDate(g.to, { day: "numeric", month: "short" })}` });
    }
    this.main.setMarkers(marks);
    if (keep && sameLen) this.chart.timeScale().setVisibleLogicalRange(keep);
    else if (this.range) this._applyRange();
    this._legend(null);
  }

  _legend(p) {
    const d = this.data;
    if (!d || !d.length) return;
    let i = d.length - 1;
    if (p && p.logical != null && p.time) i = Math.max(0, Math.min(d.length - 1, Math.round(p.logical)));
    const c = d[i], prev = d[i - 1];
    const ch = prev ? (c.c / prev.c - 1) * 100 : null;
    const gap = prev && this.opts.interval === "D" && (new Date(c.d) - new Date(prev.d)) / 864e5 > 6;
    const ivl = { D: "1D", W: "1W", M: "1M" }[this.opts.interval];
    const ohlc = this.opts.type === "candle"
      ? `<span><i>O</i> ${num(c.o)}</span><span><i>H</i> ${num(c.h)}</span><span><i>L</i> ${num(c.l)}</span><span><i>C</i> ${num(c.c)}</span>`
      : `<span><i>C</i> ${num(c.c)}</span>`;
    const emas = [...this.opts.emas].sort((a, b) => a - b)
      .map((s) => `<span style="color:${EMA_COLORS[s]}">EMA ${s} ${num(this.emaVals[s] && this.emaVals[s][i])}</span>`).join("");
    this.legend.innerHTML = `<span class="iv">${ivl}</span><span>${fmtDate(c.d)}</span>${ohlc}<span class="${gap ? "flat" : cls(ch)}">${gap ? "after data gap" : pct(ch)}</span>${emas}`;
  }
}
