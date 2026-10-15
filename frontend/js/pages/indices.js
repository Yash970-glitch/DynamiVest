// Indices: sortable table of every stored index, and a full-page chart for one index.
import { cached, esc, num, pct, cls, fmtDate, h, sparkline } from "../util.js";
import { indexChartPanel } from "../components/indexChart.js";

const GROUPS = [["broad", "Broad market"], ["sector", "Sectoral"], ["thematic", "Thematic"], ["volatility", "Volatility"], ["commodity", "Commodities (USD)"], ["fx", "Currency"]];
const COLS = ["1D", "1W", "1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"];

export function title(params) { return params[0] ? "Index" : "Indices"; }

export async function render(view, params) {
  if (params[0]) return detail(view, params[0].toUpperCase());
  const wrap = h(`<div class="grid"><div class="panel"><div class="panel-b"><div class="skeleton" style="height:300px"></div></div></div></div>`);
  view.append(wrap);
  let quotes;
  try { quotes = await cached("/dashboard/indices", 120_000); }
  catch (e) { wrap.innerHTML = `<div class="err">Index data unavailable: ${esc(e.message)}</div>`; return; }
  let sortKey = null, dir = -1;
  const paint = () => {
    wrap.innerHTML = GROUPS.map(([g, label]) => {
      let rows = quotes.filter((q) => q.group === g);
      if (!rows.length) return "";
      if (sortKey) rows = [...rows].sort((a, b) => dir * (((a.returns || {})[sortKey] ?? -1e9) - ((b.returns || {})[sortKey] ?? -1e9)));
      return `<section class="panel"><div class="panel-h"><h3>${label}</h3><span class="asof">Click a row for its chart · click a period to sort</span></div>
        <div style="overflow-x:auto"><table class="t"><thead><tr><th>Index</th><th class="r">Last</th><th class="r">Close date</th>
        ${COLS.map((c) => `<th class="r sortable" data-sort="${c}">${c}${sortKey === c ? (dir < 0 ? " ▼" : " ▲") : ""}</th>`).join("")}<th>90 days</th></tr></thead>
        <tbody>${rows.map((q) => q.available ? `<tr data-go="${esc(q.symbol)}"><td><b>${esc(q.name)}</b>${q.gap ? ' <span class="badge warn" title="Hole in stored history">gap</span>' : ""}<div class="muted" style="font-size:11px">${esc(q.symbol)}</div></td>
            <td class="r">${num(q.last)}</td><td class="r muted">${fmtDate(q.as_of, { day: "numeric", month: "short" })}</td>
            ${COLS.map((c) => `<td class="r ${cls(q.returns[c])}">${pct(q.returns[c])}</td>`).join("")}
            <td style="width:120px">${sparkline((q.spark || []).slice(-90), 120, 28)}</td></tr>`
          : `<tr><td><b>${esc(q.name)}</b><div class="muted" style="font-size:11px">${esc(q.symbol)}</div></td><td colspan="${COLS.length + 3}" class="muted">Not enough history stored (${q.candles} candles)</td></tr>`).join("")}</tbody></table></div></section>`;
    }).join("");
  };
  paint();
  wrap.addEventListener("click", (e) => {
    const s = e.target.closest("[data-sort]");
    if (s) { dir = sortKey === s.dataset.sort ? -dir : -1; sortKey = s.dataset.sort; paint(); return; }
    const r = e.target.closest("[data-go]");
    if (r) location.hash = `#/indices/${r.dataset.go}`;
  });
}

async function detail(view, sym) {
  const wrap = h(`<div class="home"><div class="home-main" data-main></div><aside class="home-side"><section class="panel"><div class="panel-h"><h3>All indices</h3></div><div data-list style="max-height:calc(100vh - 150px);overflow-y:auto"></div></section></aside></div>`);
  view.append(wrap);
  const panel = indexChartPanel({ fullPage: true });
  panel.el.querySelector(".chart-box").style.height = "min(62vh, 620px)";
  wrap.querySelector("[data-main]").append(h(`<a href="#/indices" class="note">← All indices</a>`), panel.el);
  panel.load(sym);
  try {
    const quotes = await cached("/dashboard/indices", 120_000);
    const q0 = quotes.find((q) => q.symbol === sym);
    if (q0) document.querySelector(".topbar h1").textContent = q0.name;
    wrap.querySelector("[data-list]").innerHTML = `<table class="t"><tbody>${quotes.filter((q) => q.available).map((q) => `
      <tr data-go="${esc(q.symbol)}" style="${q.symbol === sym ? "background:var(--accent-soft)" : ""}"><td>${esc(q.name)}</td><td class="r">${num(q.last)}</td>
      <td class="r ${cls(q.change_pct)}">${q.gap ? '<span class="muted">gap</span>' : pct(q.change_pct)}</td></tr>`).join("")}</tbody></table>`;
    wrap.querySelector("[data-list]").addEventListener("click", (e) => {
      const r = e.target.closest("[data-go]");
      if (r) location.hash = `#/indices/${r.dataset.go}`;
    });
  } catch (_) {}
  return { destroy: () => panel.destroy() };
}
