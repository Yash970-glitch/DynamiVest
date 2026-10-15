// Home: stock ticker, index cards with a compact news box, volatility + commodities strip,
// featured chart with performance, and the market pulse.
import { cached, esc, num, pct, cls, fmtDate, h, sparkline, settings, countUp, heatColor, daysBetween } from "../util.js";
import { indexChartPanel } from "../components/indexChart.js";
import { newsFeed } from "../components/newsFeed.js";

export const title = "Home";

function tape(t) {
  const items = t.items.map((q) => `
    <a class="tape-item" href="#/m/fundamental/${encodeURIComponent(q.symbol)}" title="${esc(q.name)}"><b>${esc(q.symbol)}</b><span>${num(q.last)}</span>
    <span class="${cls(q.change_pct)}">${q.change_pct == null ? "—" : `${q.change_pct > 0 ? "▲" : q.change_pct < 0 ? "▼" : ""} ${pct(q.change_pct)}`}</span></a>`).join("");
  return `<div class="tape" aria-label="Stock ticker"><div class="tape-label">NIFTY 50<small>close ${fmtDate(t.as_of, { day: "numeric", month: "short" })}</small></div>
    <div class="tape-viewport"><div class="tape-track">${items}${items}</div></div></div>`;
}

function vixLevel(v) {
  if (v < 12) return ["Very calm", "up"];
  if (v < 16) return ["Normal", "up"];
  if (v < 20) return ["Elevated", "warn"];
  if (v < 25) return ["High fear", "down"];
  return ["Extreme fear", "down"];
}

function vixTile(v) {
  if (!v) return "";
  const [lvl, c] = vixLevel(v.last);
  return `<div class="mtile vix" data-sym="INDVIX" title="India VIX measures expected 30-day volatility of NIFTY 50. Higher means more fear.">
    <div class="mt-h"><span>India VIX</span><span class="badge ${c}">${lvl}</span></div>
    <div class="mt-p">${num(v.last)} <span class="${cls(-v.change_pct)}" style="font-size:12px;font-weight:600">${v.change_pct > 0 ? "▲" : "▼"} ${num(Math.abs(v.change_pct), 2)}%</span></div>
    <div class="meter sm"><div class="pin" style="left:${v.percentile_1y}%"></div></div>
    <div class="meter-l"><span>Calm</span><span>${num(v.percentile_1y, 0)}th pct · 1y</span><span>Fear</span></div>
  </div>`;
}

function assetTile(q) {
  const unit = q.symbol === "USDINR" ? "₹ per $" : "USD";
  return `<div class="mtile" data-sym="${esc(q.symbol)}">
    <div class="mt-h"><span>${esc(q.name.replace(/ \(.*\)/, ""))}</span><span class="muted" style="font-size:10.5px">${unit}</span></div>
    <div class="mt-p">${num(q.last)} <span class="${cls(q.change_pct)}" style="font-size:12px;font-weight:600">${pct(q.change_pct)}</span></div>
    ${sparkline((q.spark || []).slice(-40), 160, 26)}
    <div class="mt-r"><span>1M <b class="${cls(q.returns["1M"])}">${pct(q.returns["1M"], 1)}</b></span><span>1Y <b class="${cls(q.returns["1Y"])}">${pct(q.returns["1Y"], 1)}</b></span></div>
  </div>`;
}

function card(q, sel) {
  return `<button class="icard${sel ? " sel" : ""}" data-sym="${esc(q.symbol)}">
    <div class="nm">${esc(q.name)}</div>
    ${q.gap ? `<span class="badge warn gapflag" title="No candles between ${fmtDate(q.gap.from)} and ${fmtDate(q.gap.to)}">gap</span>` : ""}
    <div class="px">${num(q.last)}</div>
    <div class="ch ${cls(q.change_pct)}">${q.gap ? '<span class="muted">1D n/a (data gap)</span>' : `${q.change > 0 ? "+" : ""}${num(q.change)} (${pct(q.change_pct)})`}</div>
    ${sparkline(q.spark)}
  </button>`;
}

function gauge(value) {
  // Semicircle from red (0) to green (100).
  const v = Math.max(0, Math.min(100, value ?? 0));
  const ang = Math.PI * (1 - v / 100);
  const R = 80, cx = 95, cy = 92;
  const px = cx + R * Math.cos(ang), py = cy - R * Math.sin(ang);
  return `<svg viewBox="0 0 190 104">
    <defs><linearGradient id="gg" x1="0" x2="1"><stop offset="0" stop-color="var(--down)"/><stop offset=".5" stop-color="var(--warn)"/><stop offset="1" stop-color="var(--up)"/></linearGradient></defs>
    <path d="M15 92 A80 80 0 0 1 175 92" fill="none" stroke="var(--bg-2)" stroke-width="14" stroke-linecap="round"/>
    <path d="M15 92 A80 80 0 0 1 175 92" fill="none" stroke="url(#gg)" stroke-width="14" stroke-linecap="round" opacity=".9"/>
    <g class="needle" style="transform-origin:${cx}px ${cy}px;transform:rotate(-90deg);transition:transform 1.2s cubic-bezier(.2,.9,.3,1.2)">
      <line x1="${cx}" y1="${cy}" x2="${cx}" y2="${cy - 58}" stroke="var(--text)" stroke-width="3" stroke-linecap="round"/></g>
    <circle cx="${cx}" cy="${cy}" r="6" fill="var(--text)"/>
    <circle cx="${px}" cy="${py}" r="0"/>
  </svg>`;
}

function regimePanel(rg) {
  if (!rg) return `<section class="panel span-7"><div class="panel-h"><h3>Market regime</h3></div><div class="panel-b muted">No stored market analysis yet.</div></section>`;
  const bars = [
    ["Trend", rg.trend_score, "var(--accent)"],
    ["Breadth", rg.breadth_score, "var(--accent-2)"],
    ["Volatility health", rg.volatility_score, "var(--up)"],
    ["Macro stress", rg.macro_stress_score, "var(--down)"],
  ];
  const chips = (arr, c) => (arr || []).map((s) => `<span class="badge ${c}">${esc(s)}</span>`).join("");
  return `<section class="panel span-7" data-regime>
    <div class="panel-h"><h3>Market regime</h3><span class="badge accent" title="Market Sentiment agent, stored analysis">Market Sentiment agent</span>
      <span class="asof">Data as of ${fmtDate(rg.data_as_of)}</span></div>
    <div class="panel-b">
      <div class="regime">
        <div class="gauge" data-health="${rg.overall_market_health ?? ""}">${gauge(rg.overall_market_health)}
          <div class="val"><b data-count="${rg.overall_market_health ?? ""}">—</b><span>Overall market health / 100</span></div></div>
        <div>
          <p class="regime-name">${esc(rg.regime_name || "—")}</p>
          <div class="muted" style="font-size:13px">Posture: <b style="color:var(--text)">${esc(rg.posture || "—")}</b> · confidence ${rg.regime_confidence != null ? Math.round(rg.regime_confidence * 100) + "%" : "—"}</div>
          <div class="bars">${bars.map(([k, v, c]) => `<div class="bar-row"><span class="muted">${k}</span><div class="track"><div class="fill" data-w="${v ?? 0}" style="background:${c}"></div></div><span class="n">${v == null ? "—" : num(v, 0)}</span></div>`).join("")}</div>
        </div>
      </div>
      <p style="margin:14px 0 8px;color:var(--text-2);font-size:13px">${esc(rg.headline || rg.summary || "")}</p>
      <div class="chips">${chips(rg.leaders, "up")}${chips(rg.emerging, "accent")}${chips(rg.vulnerable, "down")}</div>
      <details class="more"><summary>What to watch and what would change this view</summary>
        <ul>${(rg.watchpoints || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
        <ul>${(rg.invalidation || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
      </details>
    </div></section>`;
}

function breadthPanel(sb, ib) {
  if (!sb || !sb.available) return `<section class="panel span-5"><div class="panel-h"><h3>Market breadth</h3></div><div class="panel-b muted">No stock prices stored.</div></section>`;
  const tot = sb.advances + sb.declines + sb.unchanged || 1;
  const adr = sb.declines ? sb.advances / sb.declines : null;
  return `<section class="panel span-5">
    <div class="panel-h"><h3>Market breadth</h3><span class="asof" title="Stock prices in the database end on this date">Stocks as of ${fmtDate(sb.as_of)}</span></div>
    <div class="panel-b">
      <div style="display:flex;justify-content:space-between;font-size:13px"><span class="up"><b>${sb.advances}</b> advancing</span><span class="muted">${sb.unchanged} unch.</span><span class="down"><b>${sb.declines}</b> declining</span></div>
      <div class="ad-bar"><div style="width:${(100 * sb.advances) / tot}%;background:var(--up)"></div><div style="width:${(100 * sb.unchanged) / tot}%;background:var(--flat)"></div><div style="width:${(100 * sb.declines) / tot}%;background:var(--down)"></div></div>
      <div class="kv">
        <span class="k">Advance / decline ratio</span><span class="v ${adr >= 1 ? "up" : "down"}">${adr == null ? "—" : num(adr, 2)}</span>
        <span class="k">Stocks above 50-day average</span><span class="v">${num(sb.pct_above_sma50, 1)}%</span>
        <span class="k">Stocks above 200-day average</span><span class="v">${num(sb.pct_above_sma200, 1)}%</span>
        <span class="k">At 52-week high / low</span><span class="v"><span class="up">${sb.new_52w_highs}</span> / <span class="down">${sb.new_52w_lows}</span></span>
        <span class="k">Sector indices up on ${fmtDate(ib.as_of, { day: "numeric", month: "short" })}</span><span class="v">${ib.pct_up_today == null ? "—" : num(ib.pct_up_today, 0) + "%"} <span class="muted" style="font-weight:400">of ${ib.count}</span></span>
        <span class="k">Sector indices above EMA 50 / 200</span><span class="v">${num(ib.pct_above_ema50, 0)}% / ${num(ib.pct_above_ema200, 0)}%</span>
      </div>
      <p class="note" style="margin:10px 0 0">Universe: ${sb.universe} NIFTY 500 stocks with clean prices.${ib.excluded_for_gaps && ib.excluded_for_gaps.length ? ` ${ib.excluded_for_gaps.length} sector indices are left out of index breadth because their history has a gap.` : ""}</p>
    </div></section>`;
}

function tonePanel(ns) {
  if (!ns || !ns.available) return "";
  const g = ns.headlines, t = g.total || 1;
  return `<section class="panel span-4">
    <div class="panel-h"><h3>News tone</h3><span class="asof">Last ${ns.window_days} days</span></div>
    <div class="panel-b">
      <div style="display:flex;align-items:baseline;gap:10px"><span class="bignum">${num(g.total, 0)}</span><span class="muted">headlines scored</span></div>
      <div class="tone-bar">
        <div style="width:${(100 * g.positive) / t}%;background:var(--up)">${g.positive}</div>
        <div style="width:${(100 * g.neutral) / t}%;background:var(--flat)">${g.neutral}</div>
        <div style="width:${(100 * g.negative) / t}%;background:var(--down)">${g.negative}</div></div>
      <div class="kv"><span class="k">Average tone (−1 to +1)</span><span class="v ${cls(g.mean)}">${num(g.mean, 3)}</span>
        <span class="k">Exchange filings in window</span><span class="v">${num(ns.filings.total, 0)}</span></div>
      <p class="note" style="margin:10px 0 0">Word-list tone of headlines. Our event study found it does not predict next-day returns, so read it as mood, not signal.</p>
    </div></section>`;
}

function heatPanel(rows, period) {
  return `<section class="panel span-8" data-heat>
    <div class="panel-h"><h3>Sector heatmap</h3>
      <div class="seg" style="margin-left:12px">${["1D", "1W", "1M", "3M"].map((p) => `<button data-p="${p}" class="${p === period ? "on" : ""}">${p}</button>`).join("")}</div>
      <span class="asof">Index closes as of ${fmtDate(rows[0] && rows[0].as_of)} · hatched = not available because of a data gap</span></div>
    <div class="panel-b"><div class="heat">${rows.map((r) => {
      const v = r[period];
      return `<button data-sym="${esc(r.symbol)}" class="${v == null ? "na" : ""}" style="background:${heatColor(v, period === "1D" ? 2 : period === "1W" ? 4 : 8)}"
        title="${esc(r.name)}${r.gap ? ` · no candles ${fmtDate(r.gap.from)} – ${fmtDate(r.gap.to)}` : ""}"><div class="hn">${esc(r.name.replace("NIFTY ", ""))}</div><div class="hv">${v == null ? "n/a" : pct(v, 2)}</div></button>`;
    }).join("")}</div></div></section>`;
}

function rotationPanel(rg) {
  if (!rg || !rg.sector_rotation || !rg.sector_rotation.length) return "";
  const qcls = { Leading: "up", "Emerging (Improving)": "accent", Weakening: "warn", Lagging: "down" };
  return `<section class="panel span-12">
    <div class="panel-h"><h3>Sector rotation</h3><span class="badge accent">Market Sentiment agent</span><span class="asof">${fmtDate(rg.data_as_of)}</span></div>
    <div style="overflow-x:auto"><table class="t"><thead><tr><th>#</th><th>Sector</th><th>Quadrant</th><th class="r">Leadership</th><th class="r">Rel. strength</th><th class="r">Rank change</th></tr></thead>
    <tbody>${rg.sector_rotation.map((s) => `<tr data-sym="${esc(s.sector_symbol)}"><td class="muted">${s.current_rank}</td><td>${esc(s.sector_name)}</td>
      <td><span class="badge ${qcls[s.quadrant] || ""}">${esc(s.quadrant)}</span></td><td class="r">${num(s.leadership_score, 1)}</td>
      <td class="r">${num(s.relative_strength_ratio, 2)}</td><td class="r ${cls(s.rank_change)}">${s.rank_change > 0 ? "▲ " + s.rank_change : s.rank_change < 0 ? "▼ " + -s.rank_change : "—"}</td></tr>`).join("")}</tbody></table></div></section>`;
}

export async function render(view) {
  const wrap = h(`<div class="home2">
    <div data-tape><div class="skeleton" style="height:42px"></div></div>
    <div class="top-row">
      <div class="cards" data-cards>${'<div class="skeleton" style="height:112px"></div>'.repeat(6)}</div>
      <div data-news></div>
    </div>
    <div class="macro" data-macro>${'<div class="skeleton" style="height:118px"></div>'.repeat(6)}</div>
    <div data-chart></div>
    <div style="display:flex;align-items:center;gap:10px;margin-top:4px"><h2 style="margin:0;font-size:16px">Market pulse</h2><span class="note">How the overall market is behaving, from the database</span></div>
    <div class="grid pulse" data-pulse>${'<div class="skeleton span-6" style="height:240px"></div>'.repeat(2)}</div>
  </div>`);
  view.append(wrap);

  const chartPanel = indexChartPanel();
  wrap.querySelector("[data-chart]").append(chartPanel.el);
  const feed = newsFeed({ compact: true, limit: 25 });
  wrap.querySelector("[data-news]").append(feed.el);

  let selected = sessionStorage.getItem("dv.homeIndex") || settings.get("defaultIndex");
  const select = (sym, scroll) => {
    selected = sym;
    try { sessionStorage.setItem("dv.homeIndex", sym); } catch (_) {}
    wrap.querySelectorAll(".icard").forEach((c) => c.classList.toggle("sel", c.dataset.sym === sym));
    chartPanel.load(sym);
    if (scroll) chartPanel.el.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  wrap.addEventListener("click", (e) => {
    const t = e.target.closest("[data-sym]");
    if (t && !t.closest("a")) select(t.dataset.sym, !t.classList.contains("icard") && !t.classList.contains("mtile"));
  });
  select(selected);

  cached("/dashboard/stock-tape", 300_000)
    .then((t) => (wrap.querySelector("[data-tape]").innerHTML = tape(t)))
    .catch(() => (wrap.querySelector("[data-tape]").innerHTML = ""));
  const [quotes, ov] = await Promise.all([
    cached("/dashboard/indices", 120_000).catch((e) => ({ error: e })),
    cached("/dashboard/market-overview", 120_000).catch((e) => ({ error: e })),
  ]);
  if (quotes.error) {
    wrap.querySelector("[data-cards]").innerHTML = `<div class="err">Index data unavailable: ${esc(quotes.error.message)}</div>`;
  } else {
    const major = quotes.filter((q) => q.major && q.available && q.group !== "volatility");
    wrap.querySelector("[data-cards]").innerHTML = major.map((q) => card(q, q.symbol === selected)).join("");
  }
  const pulse = wrap.querySelector("[data-pulse]");
  const handle = { destroy() { feed.destroy(); chartPanel.destroy(); } };
  if (ov.error) { pulse.innerHTML = `<div class="err span-12">Market overview unavailable: ${esc(ov.error.message)}</div>`; return handle; }

  let period = settings.get("heatPeriod");
  wrap.querySelector("[data-macro]").innerHTML = vixTile(ov.volatility)
    + (quotes.error ? "" : quotes.filter((q) => ["GOLD", "SILVER", "CRUDEOIL", "COPPER", "USDINR"].includes(q.symbol) && q.available).map(assetTile).join(""));
  pulse.innerHTML = regimePanel(ov.regime) + breadthPanel(ov.stock_breadth, ov.index_breadth)
    + tonePanel(ov.news_sentiment) + heatPanel(ov.sector_heatmap, period) + rotationPanel(ov.regime)
    + freshnessNote(ov);
  // animate gauge, bars and the headline number
  requestAnimationFrame(() => {
    const g = pulse.querySelector(".gauge");
    if (g) {
      const v = +g.dataset.health || 0;
      g.querySelector(".needle").style.transform = `rotate(${-90 + (180 * v) / 100}deg)`;
      countUp(g.querySelector("[data-count]"), v, (x) => num(x, 1));
    }
    pulse.querySelectorAll(".fill").forEach((f) => (f.style.width = `${Math.max(0, Math.min(100, +f.dataset.w))}%`));
  });
  pulse.addEventListener("click", (e) => {
    const b = e.target.closest("[data-p]");
    if (!b) return;
    period = b.dataset.p;
    settings.set("heatPeriod", period);
    pulse.querySelector("[data-heat]").outerHTML = heatPanel(ov.sector_heatmap, period);
  });
  return handle;
}

function freshnessNote(ov) {
  const sb = ov.stock_breadth, ib = ov.index_breadth;
  if (!sb || !ib || !sb.as_of || !ib.as_of) return "";
  const lag = daysBetween(sb.as_of, ib.as_of);
  return `<p class="note span-12" style="margin:0">Index prices run to ${fmtDate(ib.as_of)}; stock prices run to ${fmtDate(sb.as_of)}${lag > 0 ? ` (${lag} days earlier)` : ""}. Nothing on this page is live; refresh the price loaders to move these dates.</p>`;
}
