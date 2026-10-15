// Dependency-free canvas price chart: candles / line / area, volume, EMA overlays,
// crosshair with OHLC legend, wheel zoom, drag pan, and markers for holes in the data.
import { num, pct, cls, fmtDate } from "./util.js";

const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

function ema(values, span) {
  const out = new Array(values.length).fill(null);
  if (values.length < span) return out;
  const k = 2 / (span + 1);
  let e = values.slice(0, span).reduce((a, b) => a + b, 0) / span;
  out[span - 1] = e;
  for (let i = span; i < values.length; i++) { e = values[i] * k + e * (1 - k); out[i] = e; }
  return out;
}

function niceStep(span, count) {
  const raw = span / count, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p;
}

export const EMA_COLORS = { 20: "#f5b041", 50: "#5b8cff", 200: "#c084fc" };

export class PriceChart {
  constructor(box, opts = {}) {
    this.box = box;
    this.opts = { type: "candle", emas: [50], showVolume: true, ...opts };
    this.canvas = document.createElement("canvas");
    this.legend = document.createElement("div");
    this.legend.className = "chart-legend";
    box.append(this.canvas, this.legend);
    this.ctx = this.canvas.getContext("2d");
    this.data = [];
    this.view = [0, 0];
    this.hover = null;
    this._bind();
    this.ro = new ResizeObserver(() => this.draw());
    this.ro.observe(box);
    this._onTheme = () => this.draw();
    window.addEventListener("dv:settings", this._onTheme);
  }

  destroy() { this.ro.disconnect(); window.removeEventListener("dv:settings", this._onTheme); this.box.innerHTML = ""; }

  setData(candles, meta = {}) {
    this.data = candles;
    this.meta = meta;
    const closes = candles.map((c) => c.c);
    this.emaCache = {};
    for (const s of [20, 50, 200]) this.emaCache[s] = ema(closes, s);
    this.gaps = [];
    for (let i = 1; i < candles.length; i++) {
      const days = (new Date(candles[i].d) - new Date(candles[i - 1].d)) / 864e5;
      if (days > 6) this.gaps.push({ i, from: candles[i - 1].d, to: candles[i].d, days });
    }
    this.hasVolume = candles.slice(-120).some((c) => c.v > 0);
    this.setRange(this.range || "1Y", true);
  }

  setRange(range, silent) {
    this.range = range;
    const n = this.data.length;
    if (!n) return;
    const last = new Date(this.data[n - 1].d);
    let from;
    const back = { "1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095, "5Y": 1826 }[range];
    if (range === "YTD") from = new Date(last.getFullYear(), 0, 1);
    else if (range === "ALL") from = new Date(0);
    else from = new Date(last.getTime() - back * 864e5);
    let i0 = this.data.findIndex((c) => new Date(c.d) >= from);
    if (i0 < 0) i0 = 0;
    this.view = [Math.max(0, Math.min(i0, n - 5)), n - 1];
    this.draw();
    if (!silent && this.opts.onRange) this.opts.onRange(range);
  }

  setType(t) { this.opts.type = t; this.draw(); }
  toggleEma(span) {
    const s = new Set(this.opts.emas);
    s.has(span) ? s.delete(span) : s.add(span);
    this.opts.emas = [...s];
    this.draw();
  }

  _bind() {
    const c = this.canvas;
    let drag = null;
    c.addEventListener("mousemove", (e) => {
      const r = c.getBoundingClientRect();
      if (drag) {
        const per = this._lay.iw / (this.view[1] - this.view[0] + 1);
        const shift = Math.round((drag.x - e.clientX) / per);
        if (shift) {
          const len = drag.v[1] - drag.v[0];
          let a = drag.v[0] + shift;
          a = Math.max(0, Math.min(this.data.length - 1 - len, a));
          this.view = [a, a + len];
        }
      }
      this.hover = { x: e.clientX - r.left, y: e.clientY - r.top };
      this.draw();
    });
    c.addEventListener("mouseleave", () => { this.hover = null; drag = null; this.draw(); });
    c.addEventListener("mousedown", (e) => { drag = { x: e.clientX, v: [...this.view] }; c.style.cursor = "grabbing"; });
    window.addEventListener("mouseup", () => { drag = null; c.style.cursor = "crosshair"; });
    c.addEventListener("wheel", (e) => {
      // Plain scrolling keeps scrolling the page; Ctrl/Cmd + scroll (or a trackpad pinch) zooms.
      if (!this.data.length || !(e.ctrlKey || e.metaKey || e.altKey)) return;
      e.preventDefault();
      const [a, b] = this.view, len = b - a + 1;
      const r = c.getBoundingClientRect();
      const frac = Math.max(0, Math.min(1, (e.clientX - r.left - this._lay.l) / this._lay.iw));
      const newLen = Math.max(15, Math.min(this.data.length, Math.round(len * (e.deltaY > 0 ? 1.15 : 0.87))));
      const anchor = a + frac * len;
      let na = Math.round(anchor - frac * newLen);
      na = Math.max(0, Math.min(this.data.length - newLen, na));
      this.view = [na, na + newLen - 1];
      this.range = null;
      if (this.opts.onRange) this.opts.onRange(null);
      this.draw();
    }, { passive: false });
    // touch: single-finger crosshair
    c.addEventListener("touchmove", (e) => {
      const t = e.touches[0], r = c.getBoundingClientRect();
      this.hover = { x: t.clientX - r.left, y: t.clientY - r.top };
      this.draw();
    }, { passive: true });
    c.addEventListener("touchend", () => { this.hover = null; this.draw(); });
  }

  draw() {
    const box = this.box, dpr = window.devicePixelRatio || 1;
    const W = box.clientWidth, H = box.clientHeight;
    if (!W || !H) return;
    if (this.canvas.width !== Math.round(W * dpr) || this.canvas.height !== Math.round(H * dpr)) {
      this.canvas.width = Math.round(W * dpr); this.canvas.height = Math.round(H * dpr);
    }
    const ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const UP = css("--up"), DOWN = css("--down"), GRID = css("--grid"), MUTED = css("--muted"), TEXT = css("--text"), PANEL = css("--panel"), ACC = css("--accent"), WARN = css("--warn");
    const l = 8, r = 70, t = 30, b = 24;
    const iw = W - l - r;
    const volH = this.opts.showVolume && this.hasVolume ? Math.min(70, (H - t - b) * 0.18) : 0;
    const ih = H - t - b - volH - (volH ? 6 : 0);
    this._lay = { l, iw };
    const [a, z] = this.view;
    const vis = this.data.slice(a, z + 1);
    if (!vis.length) { this.legend.innerHTML = ""; return; }
    const n = vis.length, per = iw / n, bw = Math.max(1, Math.min(14, per * 0.7));
    const X = (i) => l + per * (i + 0.5);

    let lo = Infinity, hi = -Infinity;
    const candle = this.opts.type === "candle";
    vis.forEach((c) => { lo = Math.min(lo, candle ? c.l : c.c); hi = Math.max(hi, candle ? c.h : c.c); });
    for (const s of this.opts.emas) for (let i = a; i <= z; i++) { const v = this.emaCache[s][i]; if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }
    const pad = (hi - lo) * 0.08 || hi * 0.01 || 1;
    lo -= pad; hi += pad;
    const Y = (v) => t + (1 - (v - lo) / (hi - lo)) * ih;

    // grid + price axis
    ctx.font = `11px ${css("--mono") || "monospace"}`;
    ctx.textBaseline = "middle";
    const step = niceStep(hi - lo, Math.max(3, Math.floor(ih / 55)));
    ctx.strokeStyle = GRID; ctx.lineWidth = 1;
    ctx.fillStyle = MUTED; ctx.textAlign = "left";
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      const y = Math.round(Y(v)) + 0.5;
      ctx.beginPath(); ctx.moveTo(l, y); ctx.lineTo(l + iw, y); ctx.stroke();
      ctx.fillText(num(v, step < 1 ? 2 : 0), l + iw + 8, y);
    }
    // time axis
    ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
    const spanDays = (new Date(vis[n - 1].d) - new Date(vis[0].d)) / 864e5;
    const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / 90))));
    for (let i = 0; i < n; i += every) {
      const x = Math.round(X(i)) + 0.5;
      ctx.strokeStyle = GRID; ctx.beginPath(); ctx.moveTo(x, t); ctx.lineTo(x, t + ih + (volH ? volH + 6 : 0)); ctx.stroke();
      ctx.fillStyle = MUTED;
      const d = new Date(vis[i].d + "T00:00:00");
      ctx.fillText(spanDays > 400 ? d.toLocaleDateString("en-IN", { month: "short", year: "2-digit" }) : d.toLocaleDateString("en-IN", { day: "numeric", month: "short" }), x, H - 7);
    }

    // data gaps
    for (const g of this.gaps) {
      if (g.i <= a || g.i > z) continue;
      const x = l + per * (g.i - a);
      ctx.save();
      ctx.strokeStyle = WARN; ctx.setLineDash([4, 4]); ctx.globalAlpha = 0.8;
      ctx.beginPath(); ctx.moveTo(x, t); ctx.lineTo(x, t + ih); ctx.stroke();
      ctx.setLineDash([]); ctx.fillStyle = WARN; ctx.textAlign = x > l + iw - 150 ? "right" : "left"; ctx.font = `11px ${css("--font")}`;
      ctx.fillText(`No data ${fmtDate(g.from, { day: "numeric", month: "short" })} – ${fmtDate(g.to, { day: "numeric", month: "short" })}`, x + (ctx.textAlign === "right" ? -6 : 6), t + 14);
      ctx.restore();
    }

    // volume
    if (volH) {
      const vmax = Math.max(...vis.map((c) => c.v || 0)) || 1;
      const vb = t + ih + 6 + volH;
      vis.forEach((c, i) => {
        if (!c.v) return;
        const hgt = (c.v / vmax) * volH;
        ctx.fillStyle = (c.c >= c.o ? UP : DOWN) + "55";
        ctx.fillRect(X(i) - bw / 2, vb - hgt, bw, hgt);
      });
    }

    // price
    ctx.save();
    ctx.beginPath(); ctx.rect(l, t - 2, iw, ih + 4); ctx.clip();
    if (candle) {
      vis.forEach((c, i) => {
        const up = c.c >= c.o, col = up ? UP : DOWN, x = X(i);
        ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(Math.round(x) + 0.5, Y(c.h)); ctx.lineTo(Math.round(x) + 0.5, Y(c.l)); ctx.stroke();
        const y1 = Y(Math.max(c.o, c.c)), y2 = Y(Math.min(c.o, c.c));
        ctx.fillRect(x - bw / 2, y1, bw, Math.max(1, y2 - y1));
      });
    } else {
      const first = vis[0].c, lastc = vis[n - 1].c;
      const col = lastc >= first ? UP : DOWN;
      ctx.beginPath();
      vis.forEach((c, i) => (i ? ctx.lineTo(X(i), Y(c.c)) : ctx.moveTo(X(i), Y(c.c))));
      if (this.opts.type === "area") {
        ctx.lineTo(X(n - 1), t + ih); ctx.lineTo(X(0), t + ih); ctx.closePath();
        const g = ctx.createLinearGradient(0, t, 0, t + ih);
        g.addColorStop(0, col + "55"); g.addColorStop(1, col + "00");
        ctx.fillStyle = g; ctx.fill();
        ctx.beginPath();
        vis.forEach((c, i) => (i ? ctx.lineTo(X(i), Y(c.c)) : ctx.moveTo(X(i), Y(c.c))));
      }
      ctx.strokeStyle = col; ctx.lineWidth = 1.8; ctx.lineJoin = "round"; ctx.stroke();
    }
    for (const s of this.opts.emas) {
      ctx.beginPath(); let started = false;
      for (let i = a; i <= z; i++) {
        const v = this.emaCache[s][i]; if (v == null) continue;
        const x = X(i - a), y = Y(v);
        started ? ctx.lineTo(x, y) : (ctx.moveTo(x, y), (started = true));
      }
      ctx.strokeStyle = EMA_COLORS[s]; ctx.lineWidth = 1.3; ctx.globalAlpha = 0.9; ctx.stroke(); ctx.globalAlpha = 1;
    }
    ctx.restore();

    // last price tag
    const lastBar = this.data[this.data.length - 1];
    const prevBar = this.data[this.data.length - 2];
    const lastY = Y(lastBar.c);
    if (lastY > t && lastY < t + ih) {
      const col = prevBar && lastBar.c < prevBar.c ? DOWN : UP;
      ctx.setLineDash([2, 3]); ctx.strokeStyle = col; ctx.beginPath(); ctx.moveTo(l, lastY); ctx.lineTo(l + iw, lastY); ctx.stroke(); ctx.setLineDash([]);
      this._tag(l + iw + 2, lastY, num(lastBar.c, 2), col, "#fff");
    }

    // crosshair
    let idx = n - 1;
    if (this.hover && this.hover.x >= l && this.hover.x <= l + iw) {
      idx = Math.max(0, Math.min(n - 1, Math.floor((this.hover.x - l) / per)));
      const x = Math.round(X(idx)) + 0.5;
      ctx.strokeStyle = MUTED; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, t); ctx.lineTo(x, t + ih + (volH ? volH + 6 : 0)); ctx.stroke();
      if (this.hover.y > t && this.hover.y < t + ih) {
        ctx.beginPath(); ctx.moveTo(l, this.hover.y + 0.5); ctx.lineTo(l + iw, this.hover.y + 0.5); ctx.stroke();
        ctx.setLineDash([]);
        const v = lo + (1 - (this.hover.y - t) / ih) * (hi - lo);
        this._tag(l + iw + 2, this.hover.y, num(v, 2), css("--panel-2") || PANEL, TEXT);
      }
      ctx.setLineDash([]);
      const lab = fmtDate(vis[idx].d, { weekday: "short", day: "numeric", month: "short", year: "2-digit" });
      ctx.font = `11px ${css("--font")}`;
      const w = ctx.measureText(lab).width + 12;
      ctx.fillStyle = css("--panel-2"); ctx.fillRect(x - w / 2, H - b + 4, w, 18);
      ctx.fillStyle = TEXT; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(lab, x, H - b + 13);
    }
    this._legend(a + idx);
  }

  _tag(x, y, text, bg, fg) {
    const ctx = this.ctx;
    ctx.font = `11px ${css("--mono") || "monospace"}`;
    const w = ctx.measureText(text).width + 10;
    ctx.fillStyle = bg; ctx.beginPath(); ctx.roundRect ? ctx.roundRect(x, y - 9, w, 18, 3) : ctx.rect(x, y - 9, w, 18); ctx.fill();
    ctx.fillStyle = fg; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(text, x + 5, y);
  }

  _legend(i) {
    const c = this.data[i], p = this.data[i - 1];
    if (!c) return;
    const ch = p ? (c.c / p.c - 1) * 100 : null;
    const gap = p && (new Date(c.d) - new Date(p.d)) / 864e5 > 6;
    const ohlc = this.opts.type === "candle"
      ? `<span><i>O</i> ${num(c.o)}</span><span><i>H</i> ${num(c.h)}</span><span><i>L</i> ${num(c.l)}</span><span><i>C</i> ${num(c.c)}</span>`
      : `<span><i>Close</i> ${num(c.c)}</span>`;
    const emas = this.opts.emas.sort((x, y) => x - y)
      .map((s) => `<span style="color:${EMA_COLORS[s]}">EMA ${s} ${num(this.emaCache[s][i])}</span>`).join("");
    this.legend.innerHTML = `<span>${fmtDate(c.d)}</span>${ohlc}<span class="${gap ? "flat" : cls(ch)}">${gap ? "after data gap" : pct(ch)}</span>${emas}`;
  }
}
