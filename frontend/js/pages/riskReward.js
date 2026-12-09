// Risk & Reward workspace: universe risk-return scatter & matrix, RBI G-Sec risk-free curve,
// and per-company 9-factor risk breakdown, CAPM hurdle, 12M return attribution, scenarios & peer alternatives.
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon, sparkline } from "../util.js";

export const title = (params) => (params[0] ? `${params[0].toUpperCase()} · Risk & Reward` : "Risk & Reward");

const go = (sym) => (location.hash = `#/m/risk-reward${sym ? "/" + encodeURIComponent(sym) : ""}`);

function attrBadge(a) {
  const s = String(a || "NEUTRAL").toUpperCase();
  const c = s === "ATTRACTIVE" ? "up" : s === "UNATTRACTIVE" ? "down" : "warn";
  return `<span class="badge ${c}">${esc(s)}</span>`;
}

function tierBadge(t) {
  const s = String(t || "");
  const c = /low/i.test(s) ? "up" : /moderate/i.test(s) ? "accent" : /elevated/i.test(s) ? "warn" : "down";
  return `<span class="badge ${c}">${esc(s || "—")}</span>`;
}

function stockSearch(placeholder = "Search any NIFTY 500 stock for Risk & Reward") {
  const el = h(`<div class="fsearch">${icon("search")}<input type="search" placeholder="${placeholder}" autocomplete="off" aria-label="Search companies"><div class="search-results hidden"></div></div>`);
  const input = el.querySelector("input"), out = el.querySelector(".search-results");
  let items = [], idx = -1, seq = 0;
  const paint = () => {
    out.innerHTML = items.length ? items.map((c, i) => `<button data-i="${i}" class="${i === idx ? "sel" : ""}"><b>${esc(c.symbol)}</b><span class="muted" style="font-size:12px">${esc(c.name)}</span><span class="kind">${esc(c.sector || "")}</span></button>`).join("")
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
    if (e.key === "Enter" && items[idx]) { out.classList.add("hidden"); go(items[idx].symbol); }
    if (e.key === "Escape") out.classList.add("hidden");
  });
  out.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) { out.classList.add("hidden"); go(items[+b.dataset.i].symbol); } });
  input.addEventListener("blur", () => setTimeout(() => out.classList.add("hidden"), 150));
  return el;
}

function scatterChart(rows) {
  const pts = (rows || []).filter((r) => r.volatility_252d != null && r.expected_return_12m != null);
  if (!pts.length) return '<div class="note">No stored Risk &amp; Reward points yet.</div>';
  const W = 580, H = 260, pl = 44, pr = 20, pt = 16, pb = 34;
  const xs = pts.map((r) => r.volatility_252d), ys = pts.map((r) => r.expected_return_12m);
  const x0 = Math.max(0, Math.floor(Math.min(...xs) - 3)), x1 = Math.ceil(Math.max(...xs) + 4);
  const y0 = Math.floor(Math.min(0, ...ys) - 3), y1 = Math.ceil(Math.max(...ys) + 4);
  const X = (v) => pl + ((v - x0) / (x1 - x0 || 1)) * (W - pl - pr);
  const Y = (v) => pt + (1 - (v - y0) / (y1 - y0 || 1)) * (H - pt - pb);
  const col = (a) => (a === "ATTRACTIVE" ? "var(--up)" : a === "UNATTRACTIVE" ? "var(--down)" : "var(--warn)");
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    ${[y0, Math.round((y0 + y1) / 2), y1].map((v) => `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${pl - 6}" y="${Y(v) + 3}" text-anchor="end" class="bx">${v}%</text>`).join("")}
    ${y0 < 0 && y1 > 0 ? `<line x1="${pl}" x2="${W - pr}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--border-strong)" stroke-dasharray="3 3"/>` : ""}
    <text x="${W / 2}" y="${H - 6}" text-anchor="middle" class="bx">1Y Annualized Volatility (%)</text>
    ${pts.map((r) => `<g data-go="${esc(r.symbol)}" style="cursor:pointer">
      <circle cx="${X(r.volatility_252d).toFixed(1)}" cy="${Y(r.expected_return_12m).toFixed(1)}" r="5.5" fill="${col(r.standalone_attractiveness)}" opacity=".85" stroke="var(--panel)" stroke-width="1.5">
        <title>${esc(r.symbol)}: Vol ${num(r.volatility_252d, 1)}%, Exp 12M ${pct(r.expected_return_12m, 1)}, Sharpe ${num(r.sharpe_ratio, 2)} (${esc(r.standalone_attractiveness)})</title>
      </circle>
      <text x="${(X(r.volatility_252d) + 7).toFixed(1)}" y="${(Y(r.expected_return_12m) + 3).toFixed(1)}" class="bl" style="font-size:9.5px">${esc(r.symbol)}</text>
    </g>`).join("")}
  </svg>`;
}

// ------------------------------------------------------------------ universe overview
async function overview(view) {
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("risk", 'width="16" height="16"')}<b>Risk &amp; Reward</b><span class="muted" data-asof></span></div>
      <div data-search style="flex:1;max-width:480px;margin-left:auto"></div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading stored Risk &amp; Reward assessments and RBI G-Sec rates…</div></div></div></div>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(stockSearch());

  let d;
  try { d = await cached("/risk-reward/overview", 120_000); }
  catch (e) { wrap.querySelector("[data-body]").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

  const rows = d.companies || [], rfr = d.latest_rfr, rfrSeries = d.risk_free_rates || [];
  wrap.querySelector("[data-asof]").textContent = `· ${rows.length} stored companies${rfr ? ` · RBI 10Y G-Sec ${num(rfr.yield_percent, 2)}%` : ""}`;

  let sortKey = "risk_reward_ratio", dir = -1, filter = "ALL";
  const cols = [
    ["Company", "symbol"], ["Verdict", "standalone_attractiveness"], ["Risk /100", "overall_risk_score"],
    ["Vol 1Y", "volatility_252d"], ["Beta", "beta_nifty50"], ["Max DD", "max_drawdown"], ["VaR 95%", "var_95_1d"],
    ["CAPM Hurdle", "capm_hurdle_rate"], ["Exp 12M", "expected_return_12m"], ["Alpha 12M", "expected_alpha_capm_12m"],
    ["Sharpe", "sharpe_ratio"], ["R:R", "risk_reward_ratio"], ["Alignment", "alignment_level"],
  ];

  const paintTable = () => {
    let list = rows.filter((r) => filter === "ALL" || r.standalone_attractiveness === filter);
    list = [...list].sort((a, b) => dir * (((a[sortKey] ?? -1e9) > (b[sortKey] ?? -1e9)) ? 1 : ((a[sortKey] ?? -1e9) < (b[sortKey] ?? -1e9)) ? -1 : 0));
    wrap.querySelector("[data-tbl]").innerHTML = `<table class="t dense"><thead><tr>${cols.map(([l, k]) => `<th class="${k !== "symbol" && k !== "standalone_attractiveness" && k !== "alignment_level" ? "r " : ""}sortable" data-sort="${k}">${l}${sortKey === k ? (dir < 0 ? " ▾" : " ▴") : ""}</th>`).join("")}</tr></thead><tbody>
      ${list.map((r) => `<tr data-go="${esc(r.symbol)}">
        <td><b>${esc(r.symbol)}</b><div class="muted sub1">${esc(r.sector || r.company_name || "")}</div></td>
        <td>${attrBadge(r.standalone_attractiveness)}</td>
        <td class="r mono">${num(r.overall_risk_score, 0)} <span class="muted" style="font-size:10px">${esc((r.risk_tier || "").replace(" Risk", ""))}</span></td>
        <td class="r mono">${num(r.volatility_252d, 1)}%</td>
        <td class="r mono">${num(r.beta_nifty50, 2)}</td>
        <td class="r mono down">${num(r.max_drawdown, 1)}%</td>
        <td class="r mono">${num(r.var_95_1d, 2)}%</td>
        <td class="r mono">${num(r.capm_hurdle_rate, 1)}%</td>
        <td class="r mono ${cls(r.expected_return_12m)}">${pct(r.expected_return_12m, 1)}</td>
        <td class="r mono ${cls(r.expected_alpha_capm_12m)}">${pct(r.expected_alpha_capm_12m, 1)}</td>
        <td class="r mono">${num(r.sharpe_ratio, 2)}</td>
        <td class="r mono ${r.risk_reward_ratio >= 1 ? "up" : "down"}">${num(r.risk_reward_ratio, 2)}</td>
        <td><span class="badge">${esc((r.alignment_level || "—").replace(/_/g, " ").toLowerCase())}</span></td>
      </tr>`).join("")}
    </tbody></table>`;
  };

  const counts = {
    ALL: rows.length,
    ATTRACTIVE: rows.filter((r) => r.standalone_attractiveness === "ATTRACTIVE").length,
    NEUTRAL: rows.filter((r) => r.standalone_attractiveness === "NEUTRAL").length,
    UNATTRACTIVE: rows.filter((r) => r.standalone_attractiveness === "UNATTRACTIVE").length,
  };

  wrap.querySelector("[data-body]").innerHTML = `<div class="grid">
    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Risk vs 12M expected return</h3><span class="asof">Green = Attractive · Amber = Neutral · Red = Unattractive</span></div>
        <div class="panel-b" data-scatter>${scatterChart(rows)}</div></section>
      <section class="panel"><div class="panel-h"><h3>RBI 10Y G-Sec risk-free benchmark</h3><span class="asof">${rfr ? `${esc(rfr.source)} · ${fmtDate(rfr.date)}` : ""}</span></div>
        <div class="panel-b">
          <div style="display:flex;align-items:baseline;gap:12px;margin-bottom:8px">
            <span class="bignum">${rfr ? num(rfr.yield_percent, 2) + "%" : "—"}</span>
            <span class="muted">10Y G-Sec hurdle baseline (${rfrSeries.length} stored yields)</span>
          </div>
          ${sparkline(rfrSeries.map((x) => x.yield_percent), 480, 68)}
          <div class="stats" style="margin-top:12px">
            <div><div class="k">Attractive</div><div class="v up">${counts.ATTRACTIVE}</div></div>
            <div><div class="k">Neutral</div><div class="v">${counts.NEUTRAL}</div></div>
            <div><div class="k">Unattractive</div><div class="v down">${counts.UNATTRACTIVE}</div></div>
            <div><div class="k">Total covered</div><div class="v">${counts.ALL}</div></div>
          </div>
        </div></section>
    </div>

    <section class="panel">
      <div class="panel-h"><h3>Stored Risk &amp; Reward assessments</h3>
        <div class="chips" style="margin-left:auto" data-filter>
          ${Object.entries(counts).map(([k, v]) => `<button class="chip ${k === "ALL" ? "on" : ""}" data-f="${k}">${k} <b>${v}</b></button>`).join("")}
        </div>
      </div>
      <div class="fscroll" style="max-height:480px;overflow:auto" data-tbl></div>
    </section>
  </div>`;

  paintTable();
  wrap.addEventListener("click", (e) => {
    const f = e.target.closest("[data-f]");
    if (f) { filter = f.dataset.f; wrap.querySelectorAll("[data-f]").forEach((x) => x.classList.toggle("on", x === f)); paintTable(); return; }
    const s = e.target.closest("[data-sort]");
    if (s) { dir = sortKey === s.dataset.sort ? -dir : -1; sortKey = s.dataset.sort; paintTable(); return; }
    const g = e.target.closest("[data-go]");
    if (g) go(g.dataset.go);
  });
}

// ------------------------------------------------------------------ company view
function historySvg(hist, activeDate) {
  if (!hist || hist.length < 2) return '<div class="note">Only one snapshot stored for this stock.</div>';
  const W = 560, H = 135, pl = 38, pr = 12, pt = 14, pb = 22;
  const er = hist.map((r) => r.expected_return_12m ?? 0), rk = hist.map((r) => r.overall_risk_score ?? 50);
  const X = (i) => pl + (i / (hist.length - 1)) * (W - pl - pr);
  const Yrk = (v) => pt + (1 - Math.max(0, Math.min(100, v)) / 100) * (H - pt - pb);
  const erLo = Math.min(0, ...er) - 2, erHi = Math.max(20, ...er) + 2;
  const Yer = (v) => pt + (1 - (v - erLo) / (erHi - erLo || 1)) * (H - pt - pb);
  const pRisk = rk.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Yrk(v).toFixed(1)}`).join("");
  const pEr = er.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Yer(v).toFixed(1)}`).join("");
  const idx = hist.findIndex((r) => r.data_as_of === activeDate);
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    <path d="${pRisk}" fill="none" stroke="var(--down)" stroke-width="1.6" opacity=".8"/>
    <path d="${pEr}" fill="none" stroke="var(--up)" stroke-width="1.8"/>
    ${idx >= 0 ? `<line x1="${X(idx)}" x2="${X(idx)}" y1="${pt}" y2="${H - pb}" stroke="var(--accent)" stroke-dasharray="3 2"/>` : ""}
    <text x="${pl}" y="${H - 5}" class="bx">${fmtDate(hist[0].data_as_of, { day: "numeric", month: "short", year: "2-digit" })}</text>
    <text x="${W - pr}" y="${H - 5}" text-anchor="end" class="bx">${fmtDate(hist[hist.length - 1].data_as_of, { day: "numeric", month: "short", year: "2-digit" })}</text>
  </svg>`;
}

async function companyView(view, sym) {
  let activeDate = "";
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("risk", 'width="16" height="16"')}<b>${esc(sym)}</b><span class="muted">Risk &amp; Reward</span></div>
      <div style="display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap">
        <select id="rr-date" aria-label="Snapshot date"></select>
        <div data-search style="width:230px"></div>
        <button class="btn" data-rerun title="Re-run all specialist agents and Risk & Reward">${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Re-run</button>
        <a class="btn" href="#/m/risk-reward">Universe</a>
      </div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading Risk &amp; Reward synthesis for ${esc(sym)} (runs agents if not cached)…</div></div></div></div>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(stockSearch("Switch stock"));

  async function paint() {
    const body = wrap.querySelector("[data-body]");
    let d;
    try { d = await api(`/risk-reward/company/${encodeURIComponent(sym)}${activeDate ? `?as_of_date=${encodeURIComponent(activeDate)}` : ""}`); }
    catch (e) { body.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

    const o = d.output || {}, rp = o.risk_profile || {}, hr = o.historical_risk || {}, rr = o.required_return || {};
    const er = o.expected_return || {}, al = o.alpha_assessment || {}, rm = o.risk_adjusted_metrics || {};
    const sc = o.scenarios || {}, sa = o.signal_alignment || {}, rfr = o.risk_free_rate_ref || {};
    const lt = er.long_term_12m || {}, mt = er.medium_term_60d || {}, st = er.short_term_20d || {};
    const contrib = lt.contributions || {};
    const hist = d.history || [];
    activeDate = d.data_as_of;

    const sel = wrap.querySelector("#rr-date");
    sel.innerHTML = (hist.length ? [...hist].reverse() : [{ data_as_of: d.data_as_of, attractiveness: o.standalone_attractiveness, expected_return_12m: lt.expected_return_pct }])
      .map((r) => `<option value="${esc(r.data_as_of)}" ${r.data_as_of === d.data_as_of ? "selected" : ""}>${fmtDate(r.data_as_of)} · ${esc(r.attractiveness || "")} (${pct(r.expected_return_12m, 1)})</option>`).join("");

    const riskDims = [
      ["Market risk", rp.market_risk_score], ["Systematic (Beta)", rp.systematic_risk_score], ["Volatility", rp.volatility_risk_score],
      ["Downside tail", rp.downside_risk_score], ["Drawdown", rp.drawdown_risk_score], ["Liquidity", rp.liquidity_risk_score],
      ["Fundamental", rp.fundamental_risk_score], ["Technical", rp.technical_risk_score], ["Event / News", rp.event_risk_score],
    ];
    const decompRows = [
      ["Risk-free (RBI 10Y G-Sec)", contrib.baseline_rf_rate],
      ["Fundamental anchor", contrib.fundamental_anchor_contribution],
      ["Technical momentum", contrib.technical_momentum_contribution],
      ["Market regime", contrib.market_regime_contribution],
      ["News catalysts", contrib.news_catalyst_contribution],
      ["Risk penalty discount", contrib.risk_penalty_discount],
    ];
    const maxDecomp = Math.max(1, ...decompRows.map((x) => Math.abs(x[1] ?? 0)));

    body.innerHTML = `<div class="grid">
      <section class="panel verdict" style="grid-template-columns:minmax(0,1.4fr) minmax(0,1fr)">
        <div class="vleft">
          <div class="muted" style="font-size:11.5px;font-weight:600">${esc(d.company.sector || "")} · <a href="#/m/fundamental/${encodeURIComponent(sym)}">Fundamentals</a> · <a href="#/m/technical/${encodeURIComponent(sym)}">Technical</a> · <a href="#/m/news-sentiment/${encodeURIComponent(sym)}">News</a> · <a href="#/m/market-sentiment">Market</a></div>
          <h3 style="margin:6px 0">${esc(d.company.name)} <span class="badge">${esc(sym)}</span> ${attrBadge(o.standalone_attractiveness)} ${tierBadge(rp.risk_tier)}</h3>
          <p class="muted">${esc(sa.synthesis_narrative || "")}</p>
          <div class="chips">
            <span class="badge accent">Alignment: ${esc((sa.alignment_level || "").replace(/_/g, " "))}</span>
            <span class="badge">Confidence ${num((o.confidence_score ?? 0) * 100, 0)}%</span>
            <span class="badge">RBI 10Y G-Sec ${num(rfr.rate_percent, 2)}%</span>
          </div>
          <div class="note" style="margin-top:8px">Analysis #${d.analysis_id} · data as of ${fmtDate(d.data_as_of)} · run ${ago(d.analysis_timestamp)}</div>
        </div>
        <div class="mgrid" style="margin-top:0">
          <div><span>20D Expected</span><b class="mono ${cls(st.expected_return_pct)}">${pct(st.expected_return_pct, 2)}</b><em>${pct(st.uncertainty_range_lower, 1)} to ${pct(st.uncertainty_range_upper, 1)}</em></div>
          <div><span>60D Expected</span><b class="mono ${cls(mt.expected_return_pct)}">${pct(mt.expected_return_pct, 2)}</b><em>${esc(mt.primary_anchor || "")}</em></div>
          <div><span>12M Expected</span><b class="mono ${cls(lt.expected_return_pct)}">${pct(lt.expected_return_pct, 2)}</b><em>CAPM hurdle ${pct(rr.capm_hurdle_rate, 2)}</em></div>
          <div><span>Ex-Ante Alpha (12M)</span><b class="mono ${cls(al.expected_alpha_capm_12m)}">${pct(al.expected_alpha_capm_12m, 2)}</b><em>Realized 1Y ${pct(al.realized_alpha_1y, 2)}</em></div>
          <div><span>Risk Score</span><b class="mono">${num(rp.overall_risk_score, 1)} / 100</b><em>${esc(rp.risk_tier || "")}</em></div>
          <div><span>Sharpe / R:R</span><b class="mono">${num(rm.sharpe_ratio, 2)} / ${num(rm.risk_reward_ratio, 2)}</b><em>Sortino ${num(rm.sortino_ratio, 2)}</em></div>
        </div>
      </section>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>4-Agent signal alignment</h3><span class="asof">${esc((sa.alignment_level || "").replace(/_/g, " "))}</span></div>
          <div class="panel-b">
            <div class="mgrid" style="margin-top:0">
              <div><span>Fundamental</span><b>${esc(sa.fundamental_signal || "—")}</b></div>
              <div><span>Technical</span><b>${esc(sa.technical_signal || "—")}</b></div>
              <div><span>News</span><b>${esc(sa.news_signal || "—")}</b></div>
              <div><span>Market regime</span><b>${esc(sa.market_regime_signal || "—")}</b></div>
            </div>
            ${(sa.conflict_notes || []).length ? `<h4 class="sub">Divergences &amp; conflicts</h4><ul class="sigs">${sa.conflict_notes.map((n) => `<li class="neg">${esc(n)}</li>`).join("")}</ul>` : '<p class="note" style="margin-top:10px">No major inter-agent conflicts detected.</p>'}
            ${(o.warnings || []).length ? `<h4 class="sub">Agent caveats</h4><ul class="sigs">${o.warnings.map((w) => `<li class="neu">${esc(w)}</li>`).join("")}</ul>` : ""}
          </div></section>

        <section class="panel"><div class="panel-h"><h3>12M Expected Return attribution</h3><span class="badge warn">heuristic</span></div>
          <div class="panel-b">
            <div class="vbars">${decompRows.map(([k, v]) => `<div class="bar-row" style="grid-template-columns:175px 1fr 56px"><span class="muted">${k}</span>
              <div class="track"><div class="fill" style="width:${(Math.abs(v || 0) / maxDecomp * 100).toFixed(1)}%;background:${(v || 0) >= 0 ? "var(--up)" : "var(--down)"}"></div></div>
              <span class="n mono ${cls(v)}">${pct(v, 2)}</span></div>`).join("")}
            </div>
            <div class="kv"><span class="k">Total 12M expected return</span><span class="v mono ${cls(contrib.total_expected_return)}">${pct(contrib.total_expected_return, 2)}</span>
              <span class="k">CAPM hurdle (Rf + β × ERP)</span><span class="v mono">${pct(rr.capm_hurdle_rate, 2)}</span>
              <span class="k">Adjusted hurdle rate</span><span class="v mono">${pct(rr.adjusted_hurdle_rate, 2)}</span></div>
            <p class="note" style="margin:8px 0 0">${esc(lt.methodology || "")}</p>
          </div></section>
      </div>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>9-Factor risk decomposition</h3><span class="asof">0 = lowest risk · 100 = extreme</span></div>
          <div class="panel-b">
            <div class="vbars">${riskDims.map(([k, v]) => `<div class="bar-row" style="grid-template-columns:130px 1fr 44px"><span class="muted">${k}</span>
              <div class="track"><div class="fill" style="width:${v ?? 0}%;background:${(v ?? 0) >= 65 ? "var(--down)" : (v ?? 0) >= 40 ? "var(--warn)" : "var(--up)"}"></div></div>
              <span class="n mono">${num(v, 0)}</span></div>`).join("")}</div>
          </div></section>

        <section class="panel"><div class="panel-h"><h3>Historical &amp; tail risk metrics</h3><span class="asof">Liquidity: ${esc(hr.liquidity_proxy_tier || "—")}</span></div>
          <div class="panel-b">
            <div class="mgrid" style="margin-top:0">
              <div><span>Vol (20D / 60D / 1Y)</span><b class="mono">${num(hr.volatility_20d, 1)}% / ${num(hr.volatility_60d, 1)}% / ${num(hr.volatility_252d, 1)}%</b></div>
              <div><span>Beta (NIFTY / Downside)</span><b class="mono">${num(hr.beta_nifty50, 2)} / ${num(hr.downside_beta, 2)}</b></div>
              <div><span>Max / Current DD</span><b class="mono down">${num(hr.max_drawdown, 1)}% / ${num(hr.current_drawdown, 1)}%</b></div>
              <div><span>1D VaR (95% / 99%)</span><b class="mono">${num(hr.var_95_1d, 2)}% / ${num(hr.var_99_1d, 2)}%</b></div>
              <div><span>1D CVaR (95% / 99%)</span><b class="mono">${num(hr.cvar_95_1d, 2)}% / ${num(hr.cvar_99_1d, 2)}%</b></div>
              <div><span>Treynor / Calmar / Omega</span><b class="mono">${num(rm.treynor_ratio, 2)} / ${num(rm.calmar_ratio, 2)} / ${num(rm.omega_ratio, 2)}</b></div>
            </div>
          </div></section>
      </div>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Return scenarios (${esc(sc.horizon_label || "12M")})</h3><span class="asof">Weighted ${pct(sc.weighted_expected_return, 2)} · ${esc(sc.probability_calibration_status || "")}</span></div>
          <div class="panel-b" style="display:grid;gap:8px">
            ${[["Bull", sc.bull_scenario, "up"], ["Base", sc.base_scenario, "accent"], ["Bear", sc.bear_scenario, "down"]].map(([lbl, s, c]) => s ? `<div style="border:1px solid var(--border);border-radius:var(--radius);padding:9px 12px;background:var(--bg-2)">
              <div style="display:flex;justify-content:space-between;align-items:center"><b>${lbl} scenario <span class="badge ${c}">${num((s.probability ?? 0) * 100, 0)}% prob</span></b><b class="mono ${cls(s.expected_return_pct)}">${pct(s.expected_return_pct, 2)}</b></div>
              <div class="muted" style="font-size:12px;margin-top:4px">${esc(s.scenario_narrative || "")}</div>
            </div>` : "").join("")}
          </div></section>

        <section class="panel"><div class="panel-h"><h3>Stored Risk &amp; Return evolution</h3><span class="asof">Green = 12M Exp % · Red = Risk /100</span></div>
          <div class="panel-b">${historySvg(hist, d.data_as_of)}
            ${(o.superior_alternatives || []).length ? `<h4 class="sub">Peer alternatives</h4>
              <table class="t dense"><thead><tr><th>Peer</th><th>Comparison</th><th class="r">Exp 12M</th><th class="r">Vol</th><th class="r">Sortino</th></tr></thead><tbody>
                ${o.superior_alternatives.map((a) => `<tr data-go="${esc(a.symbol)}"><td><b>${esc(a.symbol)}</b></td><td class="muted">${esc((a.comparison_type || "").replace(/_/g, " ").toLowerCase())}</td>
                  <td class="r mono">${pct(a.peer_expected_return_12m, 1)}</td><td class="r mono">${num(a.peer_volatility, 1)}%</td><td class="r mono">${num(a.peer_sortino, 2)}</td></tr>`).join("")}
              </tbody></table>` : ""}
          </div></section>
      </div>
    </div>`;

    body.querySelectorAll("[data-go]").forEach((tr) => tr.addEventListener("click", () => go(tr.dataset.go)));
  }

  wrap.querySelector("#rr-date").addEventListener("change", (e) => { activeDate = e.target.value; paint(); });
  wrap.querySelector("[data-rerun]").addEventListener("click", async (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "Analysing…";
    try { await api(`/analysis/company/${encodeURIComponent(sym)}?force_refresh=true`); } catch (_) {}
    b.disabled = false; b.innerHTML = `${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Re-run`;
    activeDate = "";
    paint();
  });

  await paint();
}

export async function render(view, params) {
  if (params[0]) return companyView(view, params[0].toUpperCase());
  return overview(view);
}
