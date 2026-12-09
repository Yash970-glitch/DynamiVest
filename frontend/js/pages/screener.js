// User-friendly Screener.in-style stock screener:
// Every active filter has inline editable operator + number inputs (no locked thresholds),
// 1-click metric chips to add & immediately type your own number, collapsible Screener.in
// formula editor with autocomplete, saved screens, cohort medians, and CSV export.
import { api, cached, esc, num, cls, fmtDate, h, icon } from "../util.js";

export const title = "Stock Screener";

const DEFAULT_COLS = [
  "market_cap_cr", "price", "pe", "pb", "roce", "roe",
  "debt_to_equity", "opm", "sales_growth_ttm", "profit_growth_ttm", "dividend_yield", "rsi_14",
];

const QUICK_METRICS = [
  { label: "Market Capitalization", short: "Market Cap (₹Cr)", op: ">", def: 5000 },
  { label: "Price to Earning", short: "P/E", op: "<", def: 25 },
  { label: "Price to book value", short: "P/B", op: "<", def: 4 },
  { label: "Return on equity", short: "ROE (%)", op: ">", def: 15 },
  { label: "Return on capital employed", short: "ROCE (%)", op: ">", def: 18 },
  { label: "Debt to equity", short: "Debt/Equity", op: "<", def: 0.5 },
  { label: "Sales growth", short: "Sales Growth (%)", op: ">", def: 10 },
  { label: "Profit growth", short: "Profit Growth (%)", op: ">", def: 15 },
  { label: "OPM", short: "OPM (%)", op: ">", def: 15 },
  { label: "Dividend yield", short: "Div Yield (%)", op: ">", def: 1.5 },
  { label: "RSI", short: "RSI 14", op: "<", def: 40 },
  { label: "Price vs EMA200", short: "vs EMA200 (%)", op: ">", def: 0 },
];

const SAVED_KEY = "dv.screener.saved";
function loadSaved() {
  try { return JSON.parse(localStorage.getItem(SAVED_KEY) || "[]"); } catch (_) { return []; }
}
function storeSaved(list) {
  try { localStorage.setItem(SAVED_KEY, JSON.stringify(list)); } catch (_) {}
}

function fmtCell(val, unit) {
  if (val == null || !isFinite(val)) return '<span class="muted">—</span>';
  if (unit === "cr") return num(val, 0);
  if (unit === "rs") return num(val, 2);
  if (unit === "pct") return `${num(val, 1)}%`;
  if (unit === "x") return num(val, 2);
  if (unit === "days") return num(val, 0);
  return num(val, 1);
}

function cellCls(key, val) {
  if (val == null || !isFinite(val)) return "";
  if (key.includes("growth") || key.startsWith("return_") || key.startsWith("price_vs_")) return cls(val);
  if (key === "rsi_14") return val >= 70 ? "down" : val <= 35 ? "up" : "";
  return "";
}

function medianOf(rows, key) {
  const vals = rows.map((r) => r[key]).filter((v) => v != null && isFinite(v)).sort((a, b) => a - b);
  if (!vals.length) return null;
  const mid = Math.floor(vals.length / 2);
  return vals.length % 2 ? vals[mid] : (vals[mid - 1] + vals[mid]) / 2;
}

function parseSimpleClauses(q) {
  if (!q || !q.trim()) return [];
  if (/[()]|\bOR\b/i.test(q)) return null;
  const parts = q.split(/\bAND\b/i).map((s) => s.trim()).filter(Boolean);
  return parts.map((raw) => {
    const m = raw.match(/^(.+?)\s*(>=|<=|!=|==|=|>|<)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))$/);
    if (m) return { raw, metric: m[1].trim(), op: m[2] === "==" ? "=" : m[2], value: m[3], isNum: true };
    return { raw, isNum: false };
  });
}

function csvDownload(rows, cols, metricsByKey) {
  const header = ["Symbol", "Name", "Sector", ...cols.map((k) => (metricsByKey[k] || {}).label || k)];
  const lines = [header.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")];
  for (const r of rows) {
    const vals = [r.symbol, r.name || "", r.sector || "", ...cols.map((k) => (r[k] == null ? "" : r[k]))];
    lines.push(vals.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `dynamivest-screener-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

export async function render(view) {
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("screener", 'width="16" height="16"')}<b>Stock Screener</b><span class="muted" data-asof></span></div>
      <div style="display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap">
        <select id="sc-index" aria-label="Index universe"><option value="">All NSE/BSE companies</option></select>
        <select id="sc-sector" aria-label="Sector"><option value="">All sectors</option></select>
        <input id="sc-search" type="search" placeholder="Filter symbol / name…" style="background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:5px 10px;border-radius:4px;font-size:12.5px;width:180px">
      </div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading Screener.in universe, metrics catalog, and presets…</div></div></div></div>
  </div>`);
  view.append(wrap);

  let meta;
  try { meta = await cached("/screener/meta", 300_000); }
  catch (e) { wrap.querySelector("[data-body]").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

  const metricsByKey = Object.fromEntries(meta.metrics.map((m) => [m.key, m]));
  const groups = [...new Set(meta.metrics.map((m) => m.group))];

  wrap.querySelector("[data-asof]").textContent = `· ${num(meta.total_universe, 0)} companies · prices to ${fmtDate(meta.as_of)}`;
  const idxSel = wrap.querySelector("#sc-index");
  idxSel.innerHTML = `<option value="">All companies (${num(meta.total_universe, 0)})</option>` +
    meta.indexes.map((x) => `<option value="${esc(x.symbol)}">${esc(x.name)} (${x.count})</option>`).join("");
  const secSel = wrap.querySelector("#sc-sector");
  secSel.innerHTML = `<option value="">All sectors</option>` +
    meta.sectors.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");

  let activePreset = meta.presets[0].id;
  let queryText = meta.presets[0].query;
  let visibleCols = [...(meta.presets[0].columns || DEFAULT_COLS)];
  let sortBy = meta.presets[0].sort_by || "market_cap_cr";
  let sortDir = meta.presets[0].sort_dir || "desc";
  let pageOffset = 0;
  const pageSize = 75;
  let lastResult = null;
  let showFormula = false;
  let showCols = false;
  let showVars = false;

  const body = wrap.querySelector("[data-body]");
  body.innerHTML = `<div class="grid">
    <section class="panel">
      <div class="panel-h"><h3>Screen filters</h3><span class="asof" id="sc-preset-desc">${esc(meta.presets[0].description)}</span></div>
      <div class="panel-b" style="display:grid;gap:10px">
        <div class="chips" data-presets></div>

        <div style="border-top:1px solid var(--border);padding-top:10px;display:grid;gap:9px">
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <span class="note" style="font-weight:650;font-size:11px">Quick add metric:</span>
            ${QUICK_METRICS.map((qm) => `<button type="button" class="chip" data-qadd="${esc(qm.label)}" data-qop="${esc(qm.op)}" data-qdef="${qm.def}">+ ${esc(qm.short)}</button>`).join("")}
          </div>

          <div id="sc-active-filters" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"></div>

          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding-top:4px;border-top:1px dashed var(--border)">
            <span class="note" style="font-weight:650;font-size:11px">Custom condition:</span>
            <select id="b-metric" aria-label="Choose metric" style="min-width:190px">
              ${groups.map((g) => `<optgroup label="${esc(g)}">${meta.metrics.filter((m) => m.group === g).map((m) => `<option value="${esc(m.label)}">${esc(m.label)} (${esc(m.short)})</option>`).join("")}</optgroup>`).join("")}
            </select>
            <select id="b-op" aria-label="Operator" style="width:72px">
              <option value=">">&gt;</option><option value="<">&lt;</option>
              <option value=">=">&gt;=</option><option value="<=">&lt;=</option>
              <option value="=">=</option><option value="!=">!=</option>
            </select>
            <input id="b-val" type="number" step="any" placeholder="Enter value" style="width:120px">
            <button type="button" class="btn primary" id="b-add">+ Add filter</button>
            <button type="button" class="btn" id="sc-clear">Clear all</button>
            <button type="button" class="btn" id="sc-formula-btn" style="margin-left:auto">Formula editor ▾</button>
            <button type="button" class="btn" id="sc-cols-btn">Columns (${visibleCols.length}) ▾</button>
            <button type="button" class="btn" id="sc-save">Save screen</button>
            <button type="button" class="btn" id="sc-csv">Export CSV</button>
          </div>

          <div id="sc-err" class="err hidden" style="padding:6px 10px;background:var(--down-soft);border-radius:4px"></div>
        </div>

        <div id="sc-formula-wrap" class="hidden" style="border-top:1px solid var(--border);padding-top:10px;display:grid;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span class="note">Screener.in formula syntax (supports AND, OR, parentheses, metric-to-metric rules · Ctrl/Cmd+Enter to run)</span>
            <button type="button" class="btn" id="sc-vars-btn">Metric reference ▾</button>
          </div>
          <div style="position:relative">
            <textarea id="sc-query" rows="3" spellcheck="false" style="width:100%;background:var(--bg-2);border:1px solid var(--border-strong);color:var(--text);padding:9px 12px;border-radius:4px;font:12.5px/1.5 var(--mono);resize:vertical;outline:none">${esc(queryText)}</textarea>
            <div id="sc-ac" class="search-results hidden" style="max-height:220px;overflow:auto"></div>
          </div>
          <div><button type="button" class="btn primary" id="sc-run">Run formula</button></div>
          <div id="sc-vars" class="hidden" style="border-top:1px solid var(--border);padding-top:8px;display:grid;gap:8px">
            ${groups.map((g) => `<div><div class="note" style="margin-bottom:4px;font-weight:650;text-transform:uppercase;font-size:10.5px">${esc(g)}</div>
              <div class="chips">${meta.metrics.filter((m) => m.group === g).map((m) => `<button type="button" class="chip" data-ins="${esc(m.label)}" title="Aliases: ${esc(m.aliases.join(", "))}">${esc(m.label)}</button>`).join("")}</div></div>`).join("")}
          </div>
        </div>

        <div id="sc-cols" class="hidden" style="border-top:1px solid var(--border);padding-top:10px">
          <div class="note" style="margin-bottom:6px">Choose columns to show in the results table:</div>
          <div class="chips">${meta.metrics.map((m) => `<button type="button" class="chip ${visibleCols.includes(m.key) ? "on" : ""}" data-col="${esc(m.key)}">${esc(m.short)}</button>`).join("")}</div>
        </div>
      </div>
    </section>

    <section class="panel"><div class="stats" style="border-top:0" data-cohort></div></section>

    <section class="panel">
      <div class="panel-h"><h3>Screened companies</h3><span class="asof" data-summary>Running…</span></div>
      <div class="fscroll" style="max-height:calc(100vh - 300px);overflow:auto" data-table></div>
      <div class="panel-b" style="display:flex;align-items:center;justify-content:space-between;border-top:1px solid var(--border)" data-pager></div>
    </section>
  </div>`;

  const qBox = body.querySelector("#sc-query");
  const errBox = body.querySelector("#sc-err");
  const acBox = body.querySelector("#sc-ac");

  function paintPresets() {
    const saved = loadSaved();
    body.querySelector("[data-presets]").innerHTML =
      meta.presets.map((p) => `<button class="chip ${p.id === activePreset ? "on" : ""}" data-preset="${esc(p.id)}" title="${esc(p.description)}">${esc(p.name)}</button>`).join("") +
      saved.map((s) => `<button class="chip ${s.id === activePreset ? "on" : ""}" data-saved="${esc(s.id)}">${esc(s.name)} <span data-del-saved="${esc(s.id)}" title="Delete saved screen" style="margin-left:5px;opacity:.6">×</span></button>`).join("") +
      `<button class="chip ${activePreset === "" && !qBox.value.trim() ? "on" : ""}" data-preset="">All stocks</button>`;
  }

  function syncClauses(clauses) {
    qBox.value = clauses.map((c) => (c.isNum ? `${c.metric} ${c.op} ${c.value}` : c.raw)).join(" AND\n");
    activePreset = "";
    paintPresets();
    pageOffset = 0;
    runQuery();
  }

  function paintActiveFilters(focusIdx = -1) {
    const clauses = parseSimpleClauses(qBox.value);
    const box = body.querySelector("#sc-active-filters");
    if (clauses === null) {
      box.innerHTML = `<span class="badge accent">Custom OR / parenthesized formula active — edit in Formula editor</span>`;
      return;
    }
    if (!clauses.length) {
      box.innerHTML = `<span class="note">No filters applied — showing all stocks. Click any "+ Metric" above or pick a preset, then edit any number directly.</span>`;
      return;
    }
    const ops = [">", "<", ">=", "<=", "=", "!="];
    box.innerHTML = clauses.map((c, i) => {
      if (!c.isNum) {
        return `<span class="badge accent" style="gap:6px;padding:4px 8px">${esc(c.raw)} <button type="button" data-rm-clause="${i}" style="background:none;border:0;color:inherit;cursor:pointer;padding:0;font-weight:700" title="Remove">×</button></span>`;
      }
      return `<div data-clause-idx="${i}" style="display:inline-flex;align-items:center;gap:5px;background:var(--bg-2);border:1px solid var(--border-strong);border-radius:4px;padding:3px 6px">
        <span style="font-size:12px;font-weight:600;color:var(--text-2)">${esc(c.metric)}</span>
        <select data-edit-op="${i}" aria-label="Operator for ${esc(c.metric)}" style="padding:2px 4px;font-size:12px;border-radius:3px">
          ${ops.map((o) => `<option value="${o}" ${c.op === o ? "selected" : ""}>${o}</option>`).join("")}
        </select>
        <input data-edit-val="${i}" type="number" step="any" value="${esc(c.value)}" aria-label="Value for ${esc(c.metric)}"
          style="width:76px;padding:2px 6px;font-size:12px;font-family:var(--mono);border-radius:3px;text-align:right">
        <button type="button" data-rm-clause="${i}" title="Remove filter"
          style="background:none;border:0;color:var(--muted);cursor:pointer;padding:0 3px;font-size:14px;line-height:1">×</button>
      </div>`;
    }).join("");

    // Wire inline editing for each filter pill
    box.querySelectorAll("[data-edit-op]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const idx = +sel.dataset.editOp;
        const cur = parseSimpleClauses(qBox.value);
        if (!cur || !cur[idx]) return;
        cur[idx].op = sel.value;
        syncClauses(cur);
      });
    });
    box.querySelectorAll("[data-edit-val]").forEach((inp) => {
      const commit = () => {
        const idx = +inp.dataset.editVal;
        const v = inp.value.trim();
        if (!v || isNaN(+v)) return;
        const cur = parseSimpleClauses(qBox.value);
        if (!cur || !cur[idx] || cur[idx].value === v) return;
        cur[idx].value = v;
        syncClauses(cur);
      };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } });
      inp.addEventListener("change", commit);
    });

    if (focusIdx >= 0) {
      const target = box.querySelector(`[data-edit-val="${focusIdx}"]`);
      if (target) { target.focus(); target.select(); }
    }
  }

  function renderTable() {
    if (!lastResult) return;
    const rows = lastResult.rows || [];
    body.querySelector("[data-summary]").textContent = `${num(lastResult.matched, 0)} of ${num(lastResult.scoped_universe, 0)} stocks matched · showing ${rows.length ? pageOffset + 1 : 0}–${pageOffset + rows.length}`;

    const medMcap = medianOf(rows, "market_cap_cr");
    const medPe = medianOf(rows, "pe");
    const medRoe = medianOf(rows, "roe");
    const medRoce = medianOf(rows, "roce");
    const medDe = medianOf(rows, "debt_to_equity");
    body.querySelector("[data-cohort]").innerHTML = `
      <div><div class="k">Matched stocks</div><div class="v">${num(lastResult.matched, 0)}</div></div>
      <div><div class="k">Page median Mkt Cap</div><div class="v">${medMcap != null ? "₹" + num(medMcap, 0) + " Cr" : "—"}</div></div>
      <div><div class="k">Page median P/E</div><div class="v">${medPe != null ? num(medPe, 1) + "x" : "—"}</div></div>
      <div><div class="k">Page median ROE</div><div class="v">${medRoe != null ? num(medRoe, 1) + "%" : "—"}</div></div>
      <div><div class="k">Page median ROCE</div><div class="v">${medRoce != null ? num(medRoce, 1) + "%" : "—"}</div></div>
      <div><div class="k">Page median D/E</div><div class="v">${medDe != null ? num(medDe, 2) : "—"}</div></div>`;

    const colsHtml = visibleCols.map((k) => {
      const m = metricsByKey[k]; if (!m) return "";
      const arrow = sortBy === k ? (sortDir === "desc" ? " ▾" : " ▴") : "";
      return `<th class="r sortable" data-sort="${esc(k)}" title="${esc(m.label)}">${esc(m.short)}${arrow}</th>`;
    }).join("");

    body.querySelector("[data-table]").innerHTML = rows.length ? `<table class="t dense"><thead><tr>
      <th class="muted">#</th>
      <th class="sortable" data-sort="symbol">Company${sortBy === "symbol" ? (sortDir === "desc" ? " ▾" : " ▴") : ""}</th>
      <th class="sortable" data-sort="sector">Sector${sortBy === "sector" ? (sortDir === "desc" ? " ▾" : " ▴") : ""}</th>
      ${colsHtml}
      <th>Open in agent</th>
    </tr></thead><tbody>
      ${rows.map((r, i) => `<tr data-open="${esc(r.symbol)}">
        <td class="muted mono">${pageOffset + i + 1}</td>
        <td><b>${esc(r.symbol)}</b><div class="muted sub1" title="${esc(r.name || "")}">${esc(r.name || "")}</div></td>
        <td class="muted">${esc(r.sector || "—")}</td>
        ${visibleCols.map((k) => {
          const m = metricsByKey[k];
          return `<td class="r mono ${cellCls(k, r[k])}">${fmtCell(r[k], m ? m.unit : "num")}</td>`;
        }).join("")}
        <td onclick="event.stopPropagation()">
          <a class="tag" href="#/m/fundamental/${encodeURIComponent(r.symbol)}">Fund</a>
          <a class="tag" href="#/m/technical/${encodeURIComponent(r.symbol)}">Tech</a>
          <a class="tag" href="#/m/news-sentiment/${encodeURIComponent(r.symbol)}">News</a>
          <a class="tag" href="#/m/risk-reward/${encodeURIComponent(r.symbol)}">R:R</a>
        </td>
      </tr>`).join("")}
    </tbody></table>` : '<div class="empty-state">No companies match these filters. Edit any number above or remove a filter.</div>';

    const totalPages = Math.max(1, Math.ceil(lastResult.matched / pageSize));
    const curPage = Math.floor(pageOffset / pageSize) + 1;
    body.querySelector("[data-pager]").innerHTML = `<span class="note">Page ${curPage} of ${totalPages} (${num(lastResult.matched, 0)} matched)</span>
      <div style="display:flex;gap:6px">
        <button class="btn" data-pg="prev" ${pageOffset <= 0 ? "disabled" : ""}>← Prev</button>
        <button class="btn" data-pg="next" ${pageOffset + pageSize >= lastResult.matched ? "disabled" : ""}>Next →</button>
      </div>`;
  }

  async function runQuery(focusIdx = -1) {
    errBox.classList.add("hidden");
    queryText = qBox.value;
    paintActiveFilters(focusIdx);
    try {
      lastResult = await api("/screener/query", {
        method: "POST",
        body: JSON.stringify({
          query: queryText,
          index: idxSel.value || null,
          sector: secSel.value || null,
          search: wrap.querySelector("#sc-search").value.trim() || null,
          sort_by: sortBy,
          sort_dir: sortDir,
          limit: pageSize,
          offset: pageOffset,
        }),
      });
      renderTable();
    } catch (e) {
      errBox.textContent = e.message;
      errBox.classList.remove("hidden");
    }
  }

  // Metric autocomplete inside formula textarea
  let acItems = [], acIdx = 0;
  function currentToken() {
    const pos = qBox.selectionStart;
    const before = qBox.value.slice(0, pos);
    const m = before.match(/(?:^|\bAND\b|\bOR\b|\()\s*([A-Za-z][A-Za-z0-9 /%]{1,30})$/i);
    return m ? { text: m[1].trim(), start: pos - m[1].length, end: pos } : null;
  }
  function paintAc() {
    if (!acItems.length) { acBox.classList.add("hidden"); return; }
    acBox.innerHTML = acItems.map((m, i) => `<button type="button" data-ac="${i}" class="${i === acIdx ? "sel" : ""}"><b>${esc(m.label)}</b><span class="kind">${esc(m.group)}</span></button>`).join("");
    acBox.classList.remove("hidden");
  }
  function pickAc(m) {
    const tok = currentToken();
    if (!tok) return;
    const v = qBox.value;
    qBox.value = v.slice(0, tok.start) + m.label + " " + v.slice(tok.end);
    const np = tok.start + m.label.length + 1;
    qBox.setSelectionRange(np, np);
    acBox.classList.add("hidden");
    qBox.focus();
  }

  qBox.addEventListener("input", () => {
    const tok = currentToken();
    if (!tok || tok.text.length < 2) { acBox.classList.add("hidden"); return; }
    const ql = tok.text.toLowerCase();
    acItems = meta.metrics.filter((m) => m.label.toLowerCase().includes(ql) || m.aliases.some((a) => a.includes(ql))).slice(0, 8);
    acIdx = 0;
    paintAc();
  });
  qBox.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); acBox.classList.add("hidden"); pageOffset = 0; runQuery(); return; }
    if (acBox.classList.contains("hidden")) return;
    if (e.key === "ArrowDown") { acIdx = Math.min(acItems.length - 1, acIdx + 1); paintAc(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { acIdx = Math.max(0, acIdx - 1); paintAc(); e.preventDefault(); }
    else if (e.key === "Tab" || (e.key === "Enter" && acItems[acIdx])) { e.preventDefault(); pickAc(acItems[acIdx]); }
    else if (e.key === "Escape") acBox.classList.add("hidden");
  });
  acBox.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-ac]"); if (b) { e.preventDefault(); pickAc(acItems[+b.dataset.ac]); } });
  qBox.addEventListener("blur", () => setTimeout(() => acBox.classList.add("hidden"), 150));

  const addCondition = () => {
    const metric = body.querySelector("#b-metric").value;
    const op = body.querySelector("#b-op").value;
    const val = body.querySelector("#b-val").value.trim();
    if (!val || isNaN(+val)) { body.querySelector("#b-val").focus(); return; }
    const clause = `${metric} ${op} ${val}`;
    qBox.value = qBox.value.trim() ? `${qBox.value.trim()} AND\n${clause}` : clause;
    body.querySelector("#b-val").value = "";
    activePreset = "";
    paintPresets();
    pageOffset = 0;
    runQuery();
  };
  body.querySelector("#b-add").addEventListener("click", addCondition);
  body.querySelector("#b-val").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addCondition(); } });

  body.querySelector("#sc-run").addEventListener("click", () => { activePreset = ""; paintPresets(); pageOffset = 0; runQuery(); });
  body.querySelector("#sc-clear").addEventListener("click", () => {
    qBox.value = ""; activePreset = ""; pageOffset = 0;
    body.querySelector("#sc-preset-desc").textContent = "Showing all stocks — add any filter above";
    paintPresets();
    runQuery();
  });
  body.querySelector("#sc-formula-btn").addEventListener("click", () => {
    showFormula = !showFormula;
    body.querySelector("#sc-formula-wrap").classList.toggle("hidden", !showFormula);
  });
  body.querySelector("#sc-vars-btn").addEventListener("click", () => {
    showVars = !showVars;
    body.querySelector("#sc-vars").classList.toggle("hidden", !showVars);
  });
  body.querySelector("#sc-cols-btn").addEventListener("click", () => {
    showCols = !showCols;
    body.querySelector("#sc-cols").classList.toggle("hidden", !showCols);
  });
  body.querySelector("#sc-save").addEventListener("click", () => {
    const name = prompt("Name this screen:", "My Screen");
    if (!name || !name.trim()) return;
    const list = loadSaved();
    const id = "saved_" + Date.now();
    list.push({ id, name: name.trim(), query: qBox.value, columns: [...visibleCols], sort_by: sortBy, sort_dir: sortDir });
    storeSaved(list);
    activePreset = id;
    paintPresets();
  });
  body.querySelector("#sc-csv").addEventListener("click", async () => {
    const res = await api("/screener/query", {
      method: "POST",
      body: JSON.stringify({
        query: qBox.value, index: idxSel.value || null, sector: secSel.value || null,
        search: wrap.querySelector("#sc-search").value.trim() || null,
        sort_by: sortBy, sort_dir: sortDir, limit: 500, offset: 0,
      }),
    });
    csvDownload(res.rows || [], visibleCols, metricsByKey);
  });

  body.addEventListener("click", (e) => {
    const del = e.target.closest("[data-del-saved]");
    if (del) {
      e.stopPropagation();
      const list = loadSaved().filter((s) => s.id !== del.dataset.delSaved);
      storeSaved(list);
      if (activePreset === del.dataset.delSaved) activePreset = "";
      paintPresets();
      return;
    }
    const sv = e.target.closest("[data-saved]");
    if (sv) {
      const s = loadSaved().find((x) => x.id === sv.dataset.saved);
      if (!s) return;
      activePreset = s.id;
      qBox.value = s.query || "";
      visibleCols = [...(s.columns || DEFAULT_COLS)];
      sortBy = s.sort_by || "market_cap_cr"; sortDir = s.sort_dir || "desc";
      body.querySelector("#sc-preset-desc").textContent = "Saved screen";
      body.querySelectorAll("[data-col]").forEach((c) => c.classList.toggle("on", visibleCols.includes(c.dataset.col)));
      body.querySelector("#sc-cols-btn").textContent = `Columns (${visibleCols.length}) ▾`;
      paintPresets(); pageOffset = 0; runQuery();
      return;
    }
    const pr = e.target.closest("[data-preset]");
    if (pr) {
      activePreset = pr.dataset.preset;
      const p = meta.presets.find((x) => x.id === activePreset);
      qBox.value = p ? p.query : "";
      body.querySelector("#sc-preset-desc").textContent = p ? p.description : "Showing all stocks";
      if (p && p.columns) {
        visibleCols = [...p.columns];
        body.querySelectorAll("[data-col]").forEach((c) => c.classList.toggle("on", visibleCols.includes(c.dataset.col)));
        body.querySelector("#sc-cols-btn").textContent = `Columns (${visibleCols.length}) ▾`;
      }
      sortBy = (p && p.sort_by) || "market_cap_cr";
      sortDir = (p && p.sort_dir) || "desc";
      paintPresets(); pageOffset = 0; runQuery();
      return;
    }
    const qa = e.target.closest("[data-qadd]");
    if (qa) {
      const metric = qa.dataset.qadd, op = qa.dataset.qop, def = qa.dataset.qdef;
      let cur = parseSimpleClauses(qBox.value);
      if (cur === null) cur = qBox.value.trim() ? [{ raw: qBox.value.trim(), isNum: false }] : [];
      cur.push({ metric, op, value: def, isNum: true });
      qBox.value = cur.map((c) => (c.isNum ? `${c.metric} ${c.op} ${c.value}` : c.raw)).join(" AND\n");
      activePreset = "";
      body.querySelector("#sc-preset-desc").textContent = "Edit any number or operator below";
      paintPresets(); pageOffset = 0;
      runQuery(cur.length - 1);
      return;
    }
    const rm = e.target.closest("[data-rm-clause]");
    if (rm) {
      const cur = parseSimpleClauses(qBox.value) || [];
      cur.splice(+rm.dataset.rmClause, 1);
      syncClauses(cur);
      return;
    }
    const ins = e.target.closest("[data-ins]");
    if (ins) {
      const pos = qBox.selectionStart ?? qBox.value.length;
      const prefix = qBox.value.trim() && !/(AND|OR|\()\s*$/i.test(qBox.value.slice(0, pos)) ? " AND\n" : "";
      const insert = prefix + ins.dataset.ins + " > ";
      qBox.value = qBox.value.slice(0, pos) + insert + qBox.value.slice(qBox.selectionEnd ?? pos);
      const np = pos + insert.length;
      qBox.setSelectionRange(np, np);
      qBox.focus();
      return;
    }
    const colBtn = e.target.closest("[data-col]");
    if (colBtn) {
      const k = colBtn.dataset.col;
      if (visibleCols.includes(k)) {
        if (visibleCols.length > 1) visibleCols = visibleCols.filter((x) => x !== k);
      } else {
        visibleCols.push(k);
      }
      colBtn.classList.toggle("on", visibleCols.includes(k));
      body.querySelector("#sc-cols-btn").textContent = `Columns (${visibleCols.length}) ▾`;
      renderTable();
      return;
    }
    const srt = e.target.closest("[data-sort]");
    if (srt) {
      const k = srt.dataset.sort;
      sortDir = sortBy === k ? (sortDir === "desc" ? "asc" : "desc") : "desc";
      sortBy = k;
      pageOffset = 0;
      runQuery();
      return;
    }
    const pg = e.target.closest("[data-pg]");
    if (pg) {
      if (pg.dataset.pg === "prev" && pageOffset >= pageSize) pageOffset -= pageSize;
      if (pg.dataset.pg === "next" && lastResult && pageOffset + pageSize < lastResult.matched) pageOffset += pageSize;
      runQuery();
      return;
    }
    const tr = e.target.closest("tr[data-open]");
    if (tr) location.hash = `#/m/fundamental/${encodeURIComponent(tr.dataset.open)}`;
  });

  idxSel.addEventListener("change", () => { pageOffset = 0; runQuery(); });
  secSel.addEventListener("change", () => { pageOffset = 0; runQuery(); });
  let sTimer = null;
  wrap.querySelector("#sc-search").addEventListener("input", () => {
    clearTimeout(sTimer);
    sTimer = setTimeout(() => { pageOffset = 0; runQuery(); }, 180);
  });

  paintPresets();
  await runQuery();
}
