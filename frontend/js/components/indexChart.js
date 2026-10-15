// Index chart panel: header quote, toolbar, canvas chart, TradingView-style performance tiles, key stats.
import { cached, esc, num, pct, signed, cls, fmtDate, h, icon } from "../util.js";
import { PriceChart, EMA_COLORS } from "../chart.js";

const RANGES = ["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y", "ALL"];
const PERF = ["1D", "1W", "1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"];

export function indexChartPanel({ fullPage = false } = {}) {
  const root = h(`<section class="panel chart-panel">
    <div class="panel-h">
      <div class="chart-title"><div class="skeleton" style="width:260px;height:30px"></div></div>
      <div class="chart-toolbar">
        <div class="seg" data-k="range">${RANGES.map((r) => `<button data-v="${r}" class="${r === "1Y" ? "on" : ""}">${r}</button>`).join("")}</div>
        <div class="seg" data-k="type">
          <button data-v="candle" class="on" title="Candles">Candles</button><button data-v="line" title="Line">Line</button><button data-v="area" title="Area">Area</button>
        </div>
        <div class="seg" data-k="ema">${[20, 50, 200].map((s) => `<button data-v="${s}" class="${s === 50 ? "on" : ""}" title="Exponential moving average"><span style="color:${EMA_COLORS[s]}">●</span> EMA ${s}</button>`).join("")}</div>
        ${fullPage ? "" : `<a class="btn" data-open href="#/indices">${icon("external", 'width="14" height="14" style="vertical-align:-2px"')} Full view</a>`}
      </div>
    </div>
    <div class="chart-box"></div>
    <div class="note" style="padding:0 16px 8px;text-align:right">Drag to pan · Ctrl/⌘ + scroll or pinch to zoom · hover for OHLC</div>
    <div class="perf"></div>
    <div class="stats"></div>
  </section>`);
  const chart = new PriceChart(root.querySelector(".chart-box"), {
    onRange: (r) => root.querySelectorAll('[data-k="range"] button').forEach((b) => b.classList.toggle("on", b.dataset.v === r)),
  });
  root.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => {
    const k = b.parentElement.dataset.k, v = b.dataset.v;
    if (k === "range") chart.setRange(v);
    if (k === "type") { chart.setType(v); b.parentElement.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); }
    if (k === "ema") { chart.toggleEma(+v); b.classList.toggle("on"); }
  }));

  let current = null;
  async function load(symbol) {
    current = symbol;
    const open = root.querySelector("[data-open]");
    if (open) open.href = `#/indices/${symbol}`;
    root.querySelector(".chart-box").style.opacity = ".45";
    let res;
    try { res = await cached(`/dashboard/indices/${symbol}/candles`, 5 * 60_000); }
    catch (e) { root.querySelector(".chart-title").innerHTML = `<span class="err">Could not load ${esc(symbol)}: ${esc(e.message)}</span>`; return; }
    if (current !== symbol) return;
    root.querySelector(".chart-box").style.opacity = "1";
    const q = res.quote;
    const usd = ["commodity"].includes(q.group);
    root.querySelector(".chart-title").innerHTML = `
      <div><div class="muted" style="font-size:12px;font-weight:600;letter-spacing:.04em">${esc(q.symbol)} · ${esc(q.sub_type || q.group)}${usd ? " · USD" : ""}</div>
      <div style="font-size:17px;font-weight:700">${esc(q.name)}</div></div>
      <span class="big">${num(q.last)}</span>
      ${q.gap ? `<span class="badge warn" title="The database has no candles between ${fmtDate(q.gap.from)} and ${fmtDate(q.gap.to)}, so the daily change would span ${q.gap.days} days and is not shown.">Data gap ${fmtDate(q.gap.from, { day: "numeric", month: "short" })} – ${fmtDate(q.gap.to, { day: "numeric", month: "short" })}</span>`
               : `<span class="chg ${cls(q.change)}">${signed(q.change)} (${pct(q.change_pct)})</span>`}
      <span class="badge" title="End-of-day close from the database, not live">Close ${fmtDate(q.as_of)}</span>`;
    chart.setData(res.candles);
    const r = q.returns || {};
    root.querySelector(".perf").innerHTML = PERF.map((k) =>
      `<div class="tile ${cls(r[k])}"><div class="k">${k}</div><div class="v ${cls(r[k])}">${pct(r[k])}</div></div>`).join("");
    const stats = [
      ["Previous close", q.gap ? `${num(q.prev_close)} <span class="muted">(${fmtDate(q.prev_date, { day: "numeric", month: "short" })})</span>` : num(q.prev_close)],
      ["52-week high", num(q.high_52w)],
      ["52-week low", num(q.low_52w)],
      ["From 52-week high", `<span class="${cls(q.from_52w_high_pct)}">${pct(q.from_52w_high_pct)}</span>`],
      ["20-day volatility (ann.)", q.volatility_20d_pct == null ? "—" : `${num(q.volatility_20d_pct, 1)}%`],
      ["vs EMA 50 / 200", `${q.above_ema50 == null ? "—" : q.above_ema50 ? '<span class="up">Above</span>' : '<span class="down">Below</span>'} / ${q.above_ema200 == null ? "—" : q.above_ema200 ? '<span class="up">Above</span>' : '<span class="down">Below</span>'}`],
      ["Constituents tracked", q.constituents || "—"],
      ["Daily candles stored", num(q.candles, 0)],
    ];
    root.querySelector(".stats").innerHTML = stats.map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  }
  return { el: root, load, destroy: () => chart.destroy(), get symbol() { return current; } };
}
