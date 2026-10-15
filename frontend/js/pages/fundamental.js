// Fundamental Analyst page: company search, Screener-style statements with growth per line item,
// and a Detailed analysis view with the agent's research report and an industry peer comparison.
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon } from "../util.js";

export const title = (params) => (params[0] ? params[0].toUpperCase() : "Fundamental Analyst");

// ------------------------------------------------------------------ helpers
const cr = (v) => (v == null ? "—" : num(v, Math.abs(v) >= 100 ? 0 : 2));
const fmtLine = (v, kind) => (v == null ? "—" : kind === "pct" ? `${num(v, 1)}%` : kind === "money" ? cr(v) : num(v, 2));
const gtxt = (g) => (g == null ? "" : `${g > 0 ? "▲" : g < 0 ? "▼" : ""}${num(Math.abs(g), 1)}%`);
const growthCls = (g) => (g == null ? "flat" : g > 0 ? "up" : g < 0 ? "down" : "flat");

function metricVal(m) {
  const v = m.value;
  if (v == null || (typeof v === "number" && !isFinite(v))) return "—";
  switch (m.unit) {
    case "%": return `${num(v * 100, 1)}%`;
    case "x": return `${num(v, 2)}x`;
    case "INR cr": return `₹${num(v, 0)} cr`;
    case "INR": return `₹${num(v, 2)}`;
    case "days": return `${num(v, 0)} days`;
    case "count": return num(v, 0);
    default: return typeof v === "number" ? num(v, 2) : esc(v);
  }
}

function companySearch(onPick, placeholder = "Search any NIFTY 500 company by name or symbol") {
  const el = h(`<div class="fsearch">${icon("search")}<input type="search" placeholder="${placeholder}" autocomplete="off" aria-label="Search companies"><div class="search-results hidden"></div></div>`);
  const input = el.querySelector("input"), out = el.querySelector(".search-results");
  let items = [], idx = -1, seq = 0;
  const paint = () => {
    out.innerHTML = items.length ? items.map((c, i) => `<button data-i="${i}" class="${i === idx ? "sel" : ""}"><b>${esc(c.symbol)}</b><span class="muted" style="font-size:12.5px">${esc(c.name)}</span><span class="kind">${esc(c.sector || "")}</span></button>`).join("")
      : `<div class="note" style="padding:10px 12px">No matching company</div>`;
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
    if (e.key === "Enter" && items[idx]) { out.classList.add("hidden"); onPick(items[idx].symbol); }
    if (e.key === "Escape") out.classList.add("hidden");
  });
  out.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) { out.classList.add("hidden"); onPick(items[+b.dataset.i].symbol); } });
  input.addEventListener("blur", () => setTimeout(() => out.classList.add("hidden"), 150));
  return el;
}

const go = (sym, view) => (location.hash = `#/m/fundamental/${encodeURIComponent(sym)}${view ? "/" + view : ""}`);

// ------------------------------------------------------------------ landing
async function landing(view) {
  const wrap = h(`<div class="grid">
    <div class="hero fhero">
      <div class="badge accent" style="margin-bottom:10px">${icon("fundamental", 'width="13" height="13"')} Fundamental Analyst</div>
      <h2>Financial statements, growth and the agent's research report</h2>
      <p>Search a company to see its profit &amp; loss, balance sheet and cash flow with year-on-year growth for every line, then open the detailed analysis for peers, quality scores and the full report.</p>
      <div data-search style="margin-top:16px;max-width:640px"></div>
    </div>
    <section class="panel"><div class="panel-h"><h3>Recently analysed by the agent</h3><span class="asof">From the agent evidence store</span></div>
      <div class="panel-b"><div class="chips" data-recent><div class="skeleton" style="height:28px;width:100%"></div></div></div></section>
    <section class="panel"><div class="panel-h"><h3>Largest companies</h3><span class="asof">By market cap at the last stored close</span></div><div data-big></div></section>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(companySearch((s) => go(s)));
  setTimeout(() => wrap.querySelector(".fsearch input").focus(), 50);
  cached("/fundamentals/covered", 300_000).then((r) => {
    wrap.querySelector("[data-recent]").innerHTML = r.recent.map((c) => `<a class="badge" href="#/m/fundamental/${encodeURIComponent(c.symbol)}" title="${esc(c.name)} · analysed ${ago(c.at)}" style="padding:4px 10px;font-size:12px">${esc(c.symbol)}</a>`).join("") || '<span class="muted">None yet</span>';
    wrap.querySelector("[data-big]").innerHTML = `<div style="overflow-x:auto"><table class="t"><thead><tr><th>Company</th><th>Sector</th><th class="r">Price</th><th class="r">Mkt cap (₹ cr)</th><th class="r">P/E</th><th class="r">ROE</th><th class="r">Sales growth TTM</th></tr></thead><tbody>
      ${r.largest.map((c) => `<tr data-go="${esc(c.symbol)}"><td><b>${esc(c.symbol)}</b> <span class="muted">${esc(c.name)}</span></td><td class="muted">${esc(c.sector || "")}</td><td class="r">${num(c.price)}</td><td class="r">${num(c.market_cap_cr, 0)}</td><td class="r">${num(c.pe, 1)}</td><td class="r">${c.roe == null ? "—" : num(c.roe, 1) + "%"}</td><td class="r ${cls(c.sales_growth_ttm)}">${pct(c.sales_growth_ttm, 1)}</td></tr>`).join("")}</tbody></table></div>`;
    wrap.querySelector("[data-big]").addEventListener("click", (e) => { const t = e.target.closest("[data-go]"); if (t) go(t.dataset.go); });
  }).catch((e) => { wrap.querySelector("[data-recent]").innerHTML = `<span class="err">${esc(e.message)}</span>`; });
}

// ------------------------------------------------------------------ company header
function headerHtml(st, active) {
  const c = st.company, s = st.snapshot || {};
  const tiles = [
    ["Market cap", s.market_cap_cr == null ? "—" : `₹${num(s.market_cap_cr, 0)} cr`],
    ["Price", s.price == null ? "—" : `₹${num(s.price)}`],
    ["P/E (TTM)", s.pe == null ? "—" : num(s.pe, 1)],
    ["P/B", s.pb == null ? "—" : num(s.pb, 2)],
    ["ROE", s.roe == null ? "—" : `${num(s.roe, 1)}%`],
    ["ROCE", s.roce == null ? "—" : `${num(s.roce, 1)}%`],
    ["Sales TTM", s.sales_ttm_cr == null ? "—" : `₹${num(s.sales_ttm_cr, 0)} cr`],
    ["Profit TTM", s.profit_ttm_cr == null ? "—" : `₹${num(s.profit_ttm_cr, 0)} cr`],
    ["Sales growth TTM", `<span class="${cls(s.sales_growth_ttm)}">${pct(s.sales_growth_ttm, 1)}</span>`],
    ["Profit growth TTM", `<span class="${cls(s.profit_growth_ttm)}">${pct(s.profit_growth_ttm, 1)}</span>`],
    ["Debt / equity", s.debt_to_equity == null ? "—" : num(s.debt_to_equity, 2)],
    ["Dividend yield", s.dividend_yield == null ? "—" : `${num(s.dividend_yield, 2)}%`],
  ];
  return `<section class="panel fhead">
    <div class="fhead-top">
      <div>
        <div class="muted" style="font-size:12px;font-weight:600">${esc(c.sector || "")}${c.industry ? ` › ${esc(c.industry)}` : ""}</div>
        <h2>${esc(c.name)} <span class="badge">${esc(c.symbol)}</span></h2>
        <div class="note">Price as of ${fmtDate(s.price_date)} · TTM to ${fmtDate(s.ttm_end)} · ratios for FY ending ${fmtDate(s.fy_end)}${c.website ? ` · <a href="${esc(c.website)}" target="_blank" rel="noopener noreferrer">website</a>` : ""}</div>
      </div>
      <div class="fhead-actions" data-searchslot></div>
    </div>
    <div class="ftiles">${tiles.map(([k, v]) => `<div><span>${k}</span><b>${v}</b></div>`).join("")}</div>
    <div class="ftabs">
      <a href="#/m/fundamental/${encodeURIComponent(c.symbol)}" class="${active === "statements" ? "on" : ""}">Financial statements</a>
      <a href="#/m/fundamental/${encodeURIComponent(c.symbol)}/detailed" class="${active === "detailed" ? "on" : ""}">Detailed analysis <span class="badge accent" style="margin-left:4px">Agent</span></a>
    </div>
  </section>`;
}

// ------------------------------------------------------------------ statements view
function barChart(line, periods) {
  const vals = line.values, n = vals.length;
  const W = 760, H = 170, pad = 36, bw = Math.min(46, (W - 40) / n - 10);
  const finite = vals.filter((v) => v != null);
  if (!finite.length) return "";
  const max = Math.max(0, ...finite), min = Math.min(0, ...finite), span = max - min || 1;
  const Y = (v) => pad + (1 - (v - min) / span) * (H - pad * 2);
  const bars = vals.map((v, i) => {
    if (v == null) return "";
    const x = 20 + i * ((W - 40) / n) + ((W - 40) / n - bw) / 2;
    const y0 = Y(0), y1 = Y(v);
    const g = line.growth[i];
    return `<g><rect x="${x}" y="${Math.min(y0, y1)}" width="${bw}" height="${Math.max(1, Math.abs(y1 - y0))}" rx="3" fill="${v < 0 ? "var(--down)" : "var(--accent)"}" opacity=".85"><title>${esc(periods[i].label)}: ${fmtLine(v, line.kind)}${g != null ? ` (${gtxt(g)} YoY)` : ""}</title></rect>
      <text x="${x + bw / 2}" y="${Math.min(y0, y1) - (g != null ? 18 : 6)}" text-anchor="middle" class="bl">${fmtLine(v, line.kind)}</text>
      <text x="${x + bw / 2}" y="${H - 6}" text-anchor="middle" class="bx">${esc(periods[i].label)}</text>
      ${g != null ? `<text x="${x + bw / 2}" y="${Math.min(y0, y1) - 6}" text-anchor="middle" class="bg ${growthCls(g)}">${gtxt(g)}</text>` : ""}</g>`;
  }).join("");
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet"><line x1="10" x2="${W - 10}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--border-strong)"/>${bars}</svg>`;
}

function statementTable(sec, title, mode, opts = {}) {
  if (!sec || !sec.lines.length) return `<section class="panel"><div class="panel-h"><h3>${title}</h3></div><div class="panel-b muted">Not available in the database for this company.</div></section>`;
  const p = sec.periods;
  const hasTtm = opts.ttm && sec.lines.some((l) => l.ttm != null);
  const th = p.map((x) => `<th class="r">${esc(x.label)}</th>`).join("") + (hasTtm ? `<th class="r ttm" title="Sum of the last four quarters to ${fmtDate(sec.ttm_end)}">TTM</th>` : "");
  const body = sec.lines.map((l) => {
    const cells = l.values.map((v, i) => {
      const g = l.growth ? l.growth[i] : null;
      const showV = mode !== "growth", showG = mode !== "values" && l.kind !== "pct";
      return `<td class="r">${showV ? `<div class="v">${fmtLine(v, l.kind)}</div>` : ""}${showG ? `<div class="g ${growthCls(g)}">${g == null ? (showV ? "" : "—") : gtxt(g)}</div>` : ""}</td>`;
    }).join("");
    const ttm = hasTtm ? `<td class="r ttm">${mode === "growth" ? "" : fmtLine(l.ttm, l.kind)}</td>` : "";
    return `<tr class="${l.style || ""}${l.indent ? " ind" : ""}" data-line="${esc(l.key)}"><td class="lab"><span class="tog" title="Show chart">▸</span>${esc(l.label)}</td>${cells}${ttm}</tr>`;
  }).join("");
  return `<section class="panel fstmt" data-sec="${opts.key}">
    <div class="panel-h"><h3>${title}</h3><span class="asof">₹ crore · ${opts.note || "click a row for its chart"}</span></div>
    <div class="fscroll"><table class="t ft"><thead><tr><th class="lab"></th>${th}</tr></thead><tbody>${body}</tbody></table></div>
  </section>`;
}

function compoundedHtml(c) {
  if (!c) return "";
  const box = (title, o) => `<div class="cbox"><h4>${title}</h4>${[["10 years", o["10y"]], ["5 years", o["5y"]], ["3 years", o["3y"]], ["TTM", o.ttm]].filter(([k, v]) => v !== undefined && !(k === "10 years" && v == null))
    .map(([k, v]) => `<div><span>${k}</span><b class="${cls(v)}">${v == null ? "—" : `${num(v, 1)}%`}</b></div>`).join("")}</div>`;
  return `<div class="cboxes">${box("Compounded sales growth", c.sales)}${box("Compounded profit growth", c.profit)}${box("Compounded EPS growth", c.eps)}</div>`;
}

async function statementsView(root, sym) {
  let period = "annual", mode = "both";
  const body = h(`<div class="grid"></div>`);
  const bar = h(`<div class="fbar">
    <div class="seg" data-k="period"><button data-v="annual" class="on">Annual</button><button data-v="quarterly">Quarterly</button></div>
    <div class="seg" data-k="mode"><button data-v="both" class="on">Values + growth</button><button data-v="values">Values</button><button data-v="growth">Growth only</button></div>
    <span class="note">Growth is year on year: vs the previous year, or vs the same quarter last year.</span>
  </div>`);
  root.append(bar, body);
  let data = {};
  async function paint() {
    body.innerHTML = '<div class="skeleton" style="height:420px"></div>';
    try { data[period] = data[period] || (await api(`/fundamentals/${encodeURIComponent(sym)}/statements?period=${period}`)); }
    catch (e) { body.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
    const st = data[period];
    const pnlTitle = st.is_financial ? "Profit & loss (lender format)" : "Profit & loss";
    body.innerHTML = (period === "annual" ? compoundedHtml(st.compounded) : "")
      + statementTable(st.pnl, period === "annual" ? pnlTitle : `Quarterly results`, mode, { key: "pnl", ttm: period === "annual" })
      + (period === "annual"
        ? statementTable(st.balance_sheet, "Balance sheet", mode, { key: "balance_sheet" })
          + statementTable(st.cash_flow, "Cash flows", mode, { key: "cash_flow" })
          + statementTable(st.ratios, "Ratios", "values", { key: "ratios", note: "from the feature store" })
        : `<p class="note">Balance sheet and cash flow are filed half-yearly and cumulatively, so they are shown in the annual view.</p>`);
  }
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("[data-v]"); if (!b) return;
    const k = b.parentElement.dataset.k;
    b.parentElement.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
    if (k === "period") period = b.dataset.v; else mode = b.dataset.v;
    paint();
  });
  body.addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-line]"); if (!tr) return;
    const sec = tr.closest("[data-sec]").dataset.sec;
    const st = data[period], s = st[sec];
    const line = s.lines.find((l) => l.key === tr.dataset.line);
    const next = tr.nextElementSibling;
    if (next && next.classList.contains("chartrow")) { next.remove(); tr.classList.remove("open"); return; }
    tr.classList.add("open");
    const row = h(`<tr class="chartrow"><td colspan="${tr.children.length}"><div class="chartcell">${barChart(line, s.periods)}</div></td></tr>`);
    tr.after(row);
  });
  await paint();
}

// ------------------------------------------------------------------ detailed view
function scoreGauge(v, label) {
  const p = Math.max(0, Math.min(100, v ?? 0));
  const col = p >= 70 ? "var(--up)" : p >= 45 ? "var(--warn)" : "var(--down)";
  const C = 2 * Math.PI * 40;
  return `<div class="sg"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="none" stroke="var(--bg-2)" stroke-width="9"/>
    <circle cx="50" cy="50" r="40" fill="none" stroke="${col}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C * (1 - p / 100)}" transform="rotate(-90 50 50)" class="sgarc"/></svg>
    <div><b>${v == null ? "—" : num(v, 0)}</b><span>${esc(label)}</span></div></div>`;
}

function peWithHistory(tbl) {
  const rows = (tbl || []).filter((r) => r.pe != null && isFinite(r.pe));
  if (rows.length < 6) return "";
  const W = 760, H = 170, p = 28;
  const ys = rows.map((r) => r.pe), lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1;
  const X = (i) => p + (i / (rows.length - 1)) * (W - p * 2), Y = (v) => 12 + (1 - (v - lo) / span) * (H - 40);
  const d = rows.map((r, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(r.pe).toFixed(1)}`).join("");
  const sorted = [...ys].sort((a, b) => a - b), med = sorted[Math.floor(sorted.length / 2)];
  const lbl = (i) => `<text x="${X(i)}" y="${H - 6}" text-anchor="middle" class="bx">${esc(rows[i].month.slice(0, 7))}</text>`;
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}"><line x1="${p}" x2="${W - p}" y1="${Y(med)}" y2="${Y(med)}" stroke="var(--muted)" stroke-dasharray="4 4"/>
    <text x="${W - p}" y="${Y(med) - 5}" text-anchor="end" class="bx">median ${num(med, 1)}x</text>
    <path d="${d}" fill="none" stroke="var(--accent)" stroke-width="2"/>
    <circle cx="${X(rows.length - 1)}" cy="${Y(ys[ys.length - 1])}" r="4" fill="var(--accent)"/>
    <text x="${X(rows.length - 1) - 6}" y="${Y(ys[ys.length - 1]) - 8}" text-anchor="end" class="bl">${num(ys[ys.length - 1], 1)}x now</text>
    ${lbl(0)}${lbl(Math.floor(rows.length / 2))}${lbl(rows.length - 1)}</svg>`;
}

function signalList(sigs) {
  if (!sigs || !sigs.length) return "";
  return `<ul class="sigs">${sigs.map((s) => `<li class="${s.polarity === "positive" ? "pos" : s.polarity === "negative" ? "neg" : "neu"}">${esc(s.text)}</li>`).join("")}</ul>`;
}

function peerTable(pr) {
  const cols = [
    ["market_cap_cr", "Mkt cap ₹cr", (v) => num(v, 0)], ["pe", "P/E", (v) => num(v, 1)], ["pb", "P/B", (v) => num(v, 2)],
    ["roe", "ROE %", (v) => num(v, 1)], ["roce", "ROCE %", (v) => num(v, 1)], ["opm", "EBITDA mgn %", (v) => num(v, 1)],
    ["npm", "Net mgn %", (v) => num(v, 1)], ["sales_growth_ttm", "Sales gr. TTM", (v) => pct(v, 1)], ["profit_growth_ttm", "Profit gr. TTM", (v) => pct(v, 1)],
    ["debt_to_equity", "D/E", (v) => num(v, 2)], ["dividend_yield", "Div yld %", (v) => num(v, 2)],
  ];
  const cell = (k, f, v) => `<td class="r ${k.includes("growth") ? cls(v) : ""}">${v == null ? "—" : f(v)}</td>`;
  return `<div class="fscroll"><table class="t peer"><thead><tr><th>Company</th><th class="r">Price</th>${cols.map(([, l]) => `<th class="r">${l}</th>`).join("")}</tr></thead><tbody>
    ${pr.peers.map((p) => `<tr data-go="${esc(p.symbol)}" class="${p.is_self ? "self" : ""}"><td><b>${esc(p.symbol)}</b><div class="muted" style="font-size:11px;max-width:220px;overflow:hidden;text-overflow:ellipsis">${esc(p.name)}</div></td><td class="r">${num(p.price)}</td>${cols.map(([k, , f]) => cell(k, f, p[k])).join("")}</tr>`).join("")}
    <tr class="med"><td><b>Median</b> <span class="muted">of ${pr.count}</span></td><td></td>${cols.map(([k, , f]) => cell(k, f, pr.median[k])).join("")}</tr>
  </tbody></table></div>`;
}

function percentileBars(pb) {
  if (!pb || !pb.metric_comparisons) return "";
  const fmt = (k, v) => (v == null ? "—" : ["pe_ratio", "ev_to_ebitda", "debt_to_equity"].includes(k) ? `${num(v, 2)}x` : `${num(v * 100, 1)}%`);
  return `<div class="pbars">${pb.metric_comparisons.map((m) => `<div class="pb">
    <div class="pb-h"><span>${esc(m.metric_label)}</span><b>${fmt(m.metric_key, m.company_value)}</b></div>
    <div class="pb-t"><i style="left:${m.percentile_rank ?? 0}%"></i><em style="left:50%"></em></div>
    <div class="pb-f"><span>${esc(m.relative_position || "")}</span><span>median ${fmt(m.metric_key, m.peer_median)} · ${num(m.percentile_rank, 0)}th pct</span></div></div>`).join("")}</div>`;
}

async function detailedView(root, sym) {
  const body = h(`<div class="grid"><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading the Fundamental agent's latest analysis (it runs the agent if none is stored)…</div></div></div></div>`);
  root.append(body);
  let ev, pr;
  try {
    [ev, pr] = await Promise.all([api(`/fundamental/${encodeURIComponent(sym)}`), api(`/fundamentals/${encodeURIComponent(sym)}/peers`)]);
  } catch (e) { body.innerHTML = `<div class="err">Analysis unavailable: ${esc(e.message)}</div>`; return; }
  const o = ev.output, rr = o.research_report || {}, sc = o.scorecard || {}, syn = o.synthesis || {}, fx = o.forensics || {}, pio = fx.piotroski || {};
  const secs = rr.sections || {};
  const order = ["growth", "margins", "business_quality", "balance_sheet", "cash_flow", "valuation", "red_flags"];
  const secCard = (k) => {
    const s = secs[k]; if (!s) return "";
    return `<section class="panel rsec"><div class="panel-h"><h3>${esc(s.title)}</h3><span class="badge ${/red|weak|declin|expensive|premium|investigate|stretched|high debt/i.test(s.assessment) ? "warn" : "accent"}">${esc(s.assessment)}</span></div>
      <div class="panel-b">${signalList(s.signals)}
        <div class="mgrid">${(s.metrics || []).map((m) => `<div title="${esc(m.source || "")}${m.note ? " · " + esc(m.note) : ""}"><span>${esc(m.label)}</span><b>${metricVal(m)}</b>${m.period ? `<em>${esc(m.period)}</em>` : ""}</div>`).join("")}</div>
        ${k === "valuation" ? `<h4 class="sub">P/E history (month end)</h4>${peWithHistory(s.table)}` : ""}
      </div></section>`;
  };
  const cb = o.cash_conversion_bridge || {}, du = o.dupont_analysis || {}, cs = o.cost_structure || {}, dq = o.data_quality || {}, mb = o.market_sector_benchmark || {};
  body.innerHTML = `
    <section class="panel verdict">
      <div class="vleft">
        <div class="badge accent">${esc(syn.overall_fundamental_bias || "")}${sc.health_grade ? ` · Grade ${esc(sc.health_grade)}` : ""}</div>
        <h3>${esc(syn.headline_verdict || rr.summary || "")}</h3>
        <p class="muted">${esc(rr.summary || "")}</p>
        <div class="note">Analysis data as of ${fmtDate(ev.data_as_of)} · run ${ago(ev.analysis_timestamp)} · <a href="#" data-refresh>re-run the agent</a></div>
      </div>
      <div class="vscores">
        ${scoreGauge(sc.overall_fundamental_score, "Overall")}
        <div class="vbars">${[["Profitability", sc.profitability_score], ["Growth", sc.growth_score], ["Solvency", sc.solvency_score], ["Cash-flow quality", sc.cash_flow_quality_score], ["Valuation appeal", sc.valuation_attractiveness_score]]
          .map(([k, v]) => `<div class="bar-row"><span class="muted">${k}</span><div class="track"><div class="fill" style="width:${v ?? 0}%;background:${(v ?? 0) >= 70 ? "var(--up)" : (v ?? 0) >= 45 ? "var(--warn)" : "var(--down)"}"></div></div><span class="n">${v == null ? "—" : num(v, 0)}</span></div>`).join("")}</div>
      </div>
    </section>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Investment thesis</h3></div><div class="panel-b">${signalList(rr.thesis)}
        ${(rr.risks || []).length ? `<h4 class="sub">Risks</h4>${signalList(rr.risks.map((t) => (typeof t === "string" ? { text: t, polarity: "negative" } : t)))}` : ""}
        ${(syn.critical_risks || []).length ? `<h4 class="sub">Critical risks flagged</h4>${signalList(syn.critical_risks.map((t) => ({ text: t, polarity: "negative" })))}` : ""}</div></section>
      <section class="panel"><div class="panel-h"><h3>What to monitor</h3></div><div class="panel-b">
        <ul class="sigs">${(rr.monitorables || syn.catalysts_to_watch || []).map((t) => `<li class="neu">${esc(t)}</li>`).join("")}</ul>
        <h4 class="sub">Earnings sustainability</h4><p class="muted" style="margin:0;font-size:13px">${esc(syn.earnings_sustainability_assessment || "")}</p>
        ${(rr.data_gaps || []).length ? `<h4 class="sub">Data gaps</h4><ul class="sigs">${rr.data_gaps.map((t) => `<li class="neu">${esc(t)}</li>`).join("")}</ul>` : ""}</div></section>
    </div>

    <section class="panel"><div class="panel-h"><h3>Peer comparison</h3><span class="badge">${esc(pr.group || "")} · ${pr.basis}</span><span class="asof">Prices ${fmtDate((pr.peers[0] || {}).price_date)} · click a peer to open it</span></div>
      ${peerTable(pr)}</section>
    ${o.peer_benchmark ? `<section class="panel"><div class="panel-h"><h3>Where it ranks in its industry</h3><span class="asof">${esc(o.peer_benchmark.peer_group_name || "")} · ${o.peer_benchmark.peer_count} peers · Fundamental agent</span></div>
      <div class="panel-b"><p class="muted" style="margin:0 0 12px;font-size:13px">${esc(o.peer_benchmark.competitive_advantage_summary || "")}</p>${percentileBars(o.peer_benchmark)}</div></section>` : ""}

    <div class="grid two">${order.map(secCard).join("")}</div>

    <div class="grid three">
      <section class="panel"><div class="panel-h"><h3>Forensic checks</h3></div><div class="panel-b">
        <div style="display:flex;align-items:baseline;gap:8px"><span class="bignum">${pio.total_score ?? "—"}</span><span class="muted">/ 9 Piotroski F-score</span></div>
        <div class="muted" style="font-size:12.5px">${esc(pio.health_classification || "")}</div>
        <ul class="checks">${[["positive_roa", "Positive ROA"], ["positive_cfo", "Positive operating cash flow"], ["roa_increasing", "ROA improving"], ["cfo_greater_than_pat", "Cash flow above profit"], ["lower_leverage", "Lower leverage"], ["higher_current_ratio", "Higher current ratio"], ["no_share_dilution", "No dilution"], ["higher_gross_margin", "Higher gross margin"], ["higher_asset_turnover", "Higher asset turnover"]]
          .map(([k, l]) => `<li class="${pio[k] ? "ok" : "no"}">${l}</li>`).join("")}</ul>
        <div class="kv"><span class="k">Accrual quality</span><span class="v">${esc(fx.accrual_quality || "—")}</span><span class="k">Sloan accrual ratio</span><span class="v">${fx.sloan_accrual_ratio == null ? "—" : num(fx.sloan_accrual_ratio * 100, 1) + "%"}</span></div>
      </div></section>
      <section class="panel"><div class="panel-h"><h3>Cash conversion</h3><span class="badge">${esc(cb.conversion_quality_tier || "")}</span></div><div class="panel-b">
        <div class="kv" style="margin-top:0">${[["Net profit", cb.net_profit_pat], ["Operating cash flow", cb.operating_cash_flow_cfo], ["Capex", cb.capital_expenditures_capex], ["Free cash flow", cb.free_cash_flow_fcf], ["Working-capital change", cb.working_capital_change]]
          .map(([k, v]) => `<span class="k">${k}</span><span class="v">${v == null ? "—" : "₹" + num(v / 1e7, 0) + " cr"}</span>`).join("")}
          <span class="k">CFO / profit</span><span class="v">${cb.cfo_to_pat_ratio == null ? "—" : num(cb.cfo_to_pat_ratio, 2) + "x"}</span></div>
        <p class="note" style="margin:10px 0 0">${esc(cb.conversion_drivers_narrative || "")}</p></div></section>
      <section class="panel"><div class="panel-h"><h3>DuPont ROE</h3><span class="badge">${esc(du.primary_roe_driver || "")}</span></div><div class="panel-b">
        <div class="dupont">${[["Net margin", du.net_profit_margin, true], ["×", null], ["Asset turnover", du.asset_turnover, false], ["×", null], ["Leverage", du.financial_leverage, false], ["=", null], ["ROE", du.calculated_roe, true]]
          .map(([k, v, p]) => (v === null && ["×", "="].includes(k) ? `<span class="op">${k}</span>` : `<div><b>${v == null ? "—" : p ? num(v * 100, 1) + "%" : num(v, 2) + "x"}</b><span>${k}</span></div>`)).join("")}</div>
        <div class="kv"><span class="k">Employee cost / revenue</span><span class="v">${cs.employee_cost_to_revenue_pct == null ? "—" : num(cs.employee_cost_to_revenue_pct * 100, 1) + "%"}</span>
          <span class="k">Effective tax rate</span><span class="v">${cs.effective_tax_rate_pct == null ? "—" : num(cs.effective_tax_rate_pct * 100, 1) + "%"}</span></div>
        <p class="note" style="margin:10px 0 0">${esc(cs.margin_sustainability_summary || "")}</p></div></section>
    </div>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Against the sector and the market</h3></div><div class="panel-b">
        <table class="t"><thead><tr><th></th><th class="r">Sector median</th><th class="r">NIFTY 500 median</th></tr></thead><tbody>
          <tr><td>P/E</td><td class="r">${num(mb.sector_median_pe, 1)}</td><td class="r">${num(mb.market_median_pe, 1)}</td></tr>
          <tr><td>ROE</td><td class="r">${mb.sector_median_roe == null ? "—" : num(mb.sector_median_roe * 100, 1) + "%"}</td><td class="r">${mb.market_median_roe == null ? "—" : num(mb.market_median_roe * 100, 1) + "%"}</td></tr>
          <tr><td>Net margin</td><td class="r">${mb.sector_median_pat_margin == null ? "—" : num(mb.sector_median_pat_margin * 100, 1) + "%"}</td><td class="r">${mb.market_median_pat_margin == null ? "—" : num(mb.market_median_pat_margin * 100, 1) + "%"}</td></tr>
          <tr><td>Revenue growth</td><td class="r">${mb.sector_median_revenue_growth == null ? "—" : num(mb.sector_median_revenue_growth * 100, 1) + "%"}</td><td class="r">${mb.market_median_revenue_growth == null ? "—" : num(mb.market_median_revenue_growth * 100, 1) + "%"}</td></tr>
        </tbody></table>
        <p class="note" style="margin:10px 0 0">${esc(mb.sector_relative_performance || "")} ${esc(mb.market_relative_performance || "")}</p></div></section>
      <section class="panel"><div class="panel-h"><h3>Data quality and method</h3></div><div class="panel-b">
        <div class="chips">${[["Balance sheet", dq.balance_sheet_integrity], ["ROE reconciliation", dq.roe_reconciliation_status], ["Cash flow", dq.cash_flow_reconciliation_status], ["Units", dq.unit_consistency_validation]]
          .filter(([, v]) => v).map(([k, v]) => `<span class="badge ${v === "PASS" ? "up" : "warn"}">${k}: ${esc(v)}</span>`).join("")}</div>
        <ul class="sigs" style="margin-top:10px">${[...(rr.methodology_notes || []), ...(dq.audit_notes || [])].map((t) => `<li class="neu">${esc(t)}</li>`).join("")}</ul></div></section>
    </div>`;
  body.querySelector("[data-refresh]").addEventListener("click", async (e) => {
    e.preventDefault(); e.target.textContent = "running…";
    try { await api(`/fundamental/${encodeURIComponent(sym)}?refresh=true`); } catch (_) {}
    body.remove(); detailedView(root, sym);
  });
  body.addEventListener("click", (e) => { const t = e.target.closest("tr[data-go]"); if (t && !t.classList.contains("self")) go(t.dataset.go, "detailed"); });
}

// ------------------------------------------------------------------ entry
export async function render(view, params) {
  const sym = params[0] ? params[0].toUpperCase() : null;
  if (!sym) return landing(view);
  const mode = params[1] === "detailed" ? "detailed" : "statements";
  const wrap = h(`<div class="grid"><div class="skeleton" style="height:190px"></div></div>`);
  view.append(wrap);
  let st;
  try { st = await cached(`/fundamentals/${encodeURIComponent(sym)}/statements?period=annual`, 300_000); }
  catch (e) {
    wrap.innerHTML = `<div class="err">${esc(e.message)}</div>`;
    wrap.prepend(companySearch((s) => go(s)));
    return;
  }
  document.querySelector(".topbar h1").textContent = `${st.company.symbol} · Fundamentals`;
  wrap.innerHTML = headerHtml(st, mode);
  wrap.querySelector("[data-searchslot]").append(companySearch((s) => go(s, mode === "detailed" ? "detailed" : ""), "Search another company"));
  const area = h(`<div class="grid"></div>`);
  wrap.append(area);
  if (mode === "detailed") await detailedView(area, st.company.symbol);
  else await statementsView(area, st.company.symbol);
}
