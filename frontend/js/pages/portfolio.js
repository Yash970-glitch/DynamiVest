// Construction & Rebalancing workspace: pre-loaded with stored portfolio runs from Postgres
// and interactive forms for SLSQP Construction, Historical Evaluation, and Risk-Driven Rebalancing.
import { api, esc, num, pct, cls, fmtDate, ago, h, icon } from "../util.js";

export const title = "Construction & Rebalancing";

const inr = (v, d = 0) => (v == null || !isFinite(v) ? "—" : `₹${num(v, d)}`);
const wPct = (w) => (w == null || !isFinite(w) ? "—" : `${num(w * 100, 1)}%`);

function sevBadge(s) {
  const x = String(s || "").toUpperCase();
  const c = x === "BENIGN" || x === "IMPROVED" || x === "OPTIMAL" ? "up"
    : x === "CRITICAL" || x === "EXIT" || x === "WORSENED" || x === "SELL" ? "down"
    : x === "ELEVATED" || x === "MODERATE" || x === "REDUCE" || x === "POLICY_PRESERVE_CASH" ? "warn"
    : "accent";
  return `<span class="badge ${c}">${esc(x.replace(/_/g, " "))}</span>`;
}

function stockAdder(onAdd) {
  const el = h(`<div class="fsearch" style="max-width:260px">${icon("search")}<input type="search" placeholder="Add stock symbol…" autocomplete="off"><div class="search-results hidden"></div></div>`);
  const input = el.querySelector("input"), out = el.querySelector(".search-results");
  let items = [], idx = -1, seq = 0;
  const paint = () => {
    out.innerHTML = items.length ? items.map((c, i) => `<button data-i="${i}" class="${i === idx ? "sel" : ""}"><b>${esc(c.symbol)}</b><span class="muted" style="font-size:12px">${esc(c.name)}</span></button>`).join("")
      : `<div class="note" style="padding:10px 12px">No match</div>`;
    out.classList.remove("hidden");
  };
  input.addEventListener("input", async () => {
    const q = input.value.trim(), my = ++seq;
    if (!q) { out.classList.add("hidden"); return; }
    const res = await api(`/companies?q=${encodeURIComponent(q)}&limit=7`).catch(() => []);
    if (my !== seq) return;
    items = res; idx = items.length ? 0 : -1; paint();
  });
  input.addEventListener("keydown", (e) => {
    if (out.classList.contains("hidden")) return;
    if (e.key === "ArrowDown") { idx = Math.min(items.length - 1, idx + 1); paint(); e.preventDefault(); }
    if (e.key === "ArrowUp") { idx = Math.max(0, idx - 1); paint(); e.preventDefault(); }
    if (e.key === "Enter" && items[idx]) { e.preventDefault(); out.classList.add("hidden"); onAdd(items[idx].symbol); input.value = ""; }
    if (e.key === "Escape") out.classList.add("hidden");
  });
  out.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) { out.classList.add("hidden"); onAdd(items[+b.dataset.i].symbol); input.value = ""; } });
  input.addEventListener("blur", () => setTimeout(() => out.classList.add("hidden"), 150));
  return el;
}

function sectorBars(map) {
  const entries = Object.entries(map || {}).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return '<div class="note">No sector breakdown.</div>';
  return `<div class="vbars">${entries.map(([k, v]) => `<div class="bar-row" style="grid-template-columns:180px 1fr 50px">
    <span class="muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(k)}">${esc(k)}</span>
    <div class="track"><div class="fill" style="width:${Math.min(100, v * 100).toFixed(1)}%;background:${k === "Cash" ? "var(--up)" : "var(--accent)"}"></div></div>
    <span class="n mono">${num(v * 100, 1)}%</span></div>`).join("")}</div>`;
}

// ------------------------------------------------------------------ Construction render
function renderConstructionReport(rep, meta = {}) {
  if (!rep) return '<div class="panel-b muted">No stored construction report yet. Submit the form to construct a portfolio.</div>';
  const allocs = rep.allocations || [], alts = rep.alternatives_comparison || [];
  const cap = meta.total_capital || 1000000;
  const cashW = Math.max(0, 1 - allocs.reduce((s, a) => s + (a.target_weight || 0), 0));
  return `<div class="grid">
    <section class="panel">
      <div class="panel-h"><h3>${esc(rep.portfolio_id || "Constructed Portfolio")}</h3>
        <span class="badge accent">${esc(rep.objective)}</span>
        <span class="asof">As of ${fmtDate(rep.as_of_date)} · Rf ${num(rep.risk_free_rate, 2)}% · ${esc(rep.benchmark_symbol || "NIFTY 50")}</span>
      </div>
      <div class="stats">
        <div><div class="k">Expected 12M return</div><div class="v ${cls(rep.expected_annual_return)}">${pct(rep.expected_annual_return, 2)}</div></div>
        <div><div class="k">Expected volatility</div><div class="v">${num(rep.expected_annual_volatility, 2)}%</div></div>
        <div><div class="k">Expected Sharpe</div><div class="v ${rep.expected_sharpe_ratio >= 0.5 ? "up" : ""}">${num(rep.expected_sharpe_ratio, 2)}</div></div>
        <div><div class="k">Effective assets (ENC)</div><div class="v">${num(rep.effective_number_of_assets, 2)}</div></div>
        <div><div class="k">HHI concentration</div><div class="v">${num(rep.herfindahl_index, 3)}</div></div>
        <div><div class="k">Cash reserve</div><div class="v up">${num(cashW * 100, 1)}%</div></div>
      </div>
    </section>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Optimal target allocations</h3><span class="asof">Capital basis: ${inr(cap)}</span></div>
        <div class="fscroll"><table class="t dense"><thead><tr><th>Stock</th><th>Sector</th><th class="r">Weight</th><th class="r">Notional</th><th class="r">Exp 12M</th><th class="r">Vol</th><th class="r">Beta</th><th class="r">Risk PCR</th></tr></thead><tbody>
          ${allocs.map((a) => `<tr data-rr="${esc(a.symbol)}"><td><b>${esc(a.symbol)}</b><div class="muted sub1">${esc(a.company_name || "")}</div></td>
            <td class="muted">${esc(a.sector_name || "")}</td>
            <td class="r mono"><b>${wPct(a.target_weight)}</b></td>
            <td class="r mono">${inr(a.target_weight * cap)}</td>
            <td class="r mono ${cls(a.expected_return_12m)}">${pct(a.expected_return_12m, 1)}</td>
            <td class="r mono">${num(a.annualized_volatility, 1)}%</td>
            <td class="r mono">${num(a.beta_nifty50, 2)}</td>
            <td class="r mono">${num(a.percentage_risk_contribution, 1)}%</td></tr>`).join("")}
          ${cashW > 0.001 ? `<tr class="med"><td><b>CASH</b></td><td class="muted">RBI G-Sec Reserve</td><td class="r mono up">${wPct(cashW)}</td><td class="r mono">${inr(cashW * cap)}</td><td class="r mono">${num(rep.risk_free_rate, 1)}%</td><td class="r mono">0.0%</td><td class="r mono">0.00</td><td class="r mono">0.0%</td></tr>` : ""}
        </tbody></table></div></section>

      <section class="panel"><div class="panel-h"><h3>Sector allocations &amp; constraints</h3></div>
        <div class="panel-b">
          ${sectorBars(rep.sector_allocations)}
          <div class="kv" style="margin-top:14px">
            <span class="k">Min / Max asset weight</span><span class="v mono">${wPct((rep.constraints_applied || {}).min_weight)} / ${wPct((rep.constraints_applied || {}).max_weight)}</span>
            <span class="k">Max sector cap</span><span class="v mono">${wPct((rep.constraints_applied || {}).max_sector_weight)}</span>
            <span class="k">Target cash buffer</span><span class="v mono">${wPct((rep.constraints_applied || {}).target_cash_weight)}</span>
          </div>
          ${(rep.warnings || []).length ? `<div class="note" style="margin-top:10px">${rep.warnings.map(esc).join("<br>")}</div>` : ""}
        </div></section>
    </div>

    ${alts.length ? `<section class="panel"><div class="panel-h"><h3>Optimizer strategy comparison</h3><span class="asof">Same universe &amp; constraints across objectives</span></div>
      <div class="fscroll"><table class="t dense"><thead><tr><th>Objective</th><th class="r">Exp Return</th><th class="r">Exp Vol</th><th class="r">Sharpe</th><th class="r">Diversification</th><th>Weights</th></tr></thead><tbody>
        ${alts.map((alt) => `<tr class="${alt.objective === rep.objective ? "self" : ""}">
          <td><b>${esc(alt.objective)}</b>${alt.objective === rep.objective ? ' <span class="badge accent">selected</span>' : ""}</td>
          <td class="r mono ${cls(alt.expected_return)}">${pct(alt.expected_return, 2)}</td>
          <td class="r mono">${num(alt.expected_volatility, 2)}%</td>
          <td class="r mono">${num(alt.sharpe_ratio, 2)}</td>
          <td class="r mono">${num(alt.diversification_ratio, 2)}</td>
          <td class="muted">${Object.entries(alt.weights || {}).map(([s, w]) => `<span class="tag">${esc(s)} ${num(w * 100, 1)}%</span>`).join("")}</td>
        </tr>`).join("")}
      </tbody></table></div></section>` : ""}
  </div>`;
}

// ------------------------------------------------------------------ Evaluation render
function renderEvaluationReport(rep) {
  if (!rep) return '<div class="panel-b muted">No stored evaluation report yet.</div>';
  const holdings = rep.holdings || [];
  return `<div class="grid">
    <section class="panel">
      <div class="panel-h"><h3>${esc(rep.portfolio_id || "Portfolio Evaluation")}</h3>
        <span class="badge">${rep.observation_sessions} sessions</span>
        <span class="asof">As of ${fmtDate(rep.as_of_date)} · vs ${esc(rep.benchmark_symbol)}</span>
      </div>
      <div class="stats">
        <div><div class="k">Portfolio CAGR</div><div class="v ${cls(rep.cagr_annual_return)}">${pct(rep.cagr_annual_return, 2)}</div></div>
        <div><div class="k">Benchmark CAGR</div><div class="v ${cls(rep.benchmark_cagr_annual_return)}">${pct(rep.benchmark_cagr_annual_return, 2)}</div></div>
        <div><div class="k">Excess return</div><div class="v ${cls(rep.excess_annual_return)}">${pct(rep.excess_annual_return, 2)}</div></div>
        <div><div class="k">Realized volatility</div><div class="v">${num(rep.annualized_volatility, 2)}%</div></div>
        <div><div class="k">Sharpe / Sortino</div><div class="v">${num(rep.sharpe_ratio, 2)} / ${num(rep.sortino_ratio, 2)}</div></div>
        <div><div class="k">Max / Current DD</div><div class="v down">${num(rep.max_drawdown, 1)}% / ${num(rep.current_drawdown, 1)}%</div></div>
      </div>
    </section>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Tail risk &amp; benchmark sensitivity</h3></div>
        <div class="panel-b">
          <div class="mgrid" style="margin-top:0">
            <div><span>Beta vs ${esc(rep.benchmark_symbol)}</span><b class="mono">${num(rep.beta_nifty50, 2)}</b></div>
            <div><span>Tracking error</span><b class="mono">${num(rep.tracking_error, 2)}%</b></div>
            <div><span>Information ratio</span><b class="mono">${num(rep.information_ratio, 2)}</b></div>
            <div><span>Calmar ratio</span><b class="mono">${num(rep.calmar_ratio, 2)}</b></div>
            <div><span>1D VaR (95% / 99%)</span><b class="mono">${num(rep.var_95_1d, 2)}% / ${num(rep.var_99_1d, 2)}%</b></div>
            <div><span>1D CVaR (95% / 99%)</span><b class="mono">${num(rep.cvar_95_1d, 2)}% / ${num(rep.cvar_99_1d, 2)}%</b></div>
            <div><span>Effective N (ENC)</span><b class="mono">${num(rep.effective_number_of_assets, 2)}</b></div>
            <div><span>HHI concentration</span><b class="mono">${num(rep.herfindahl_index, 3)}</b></div>
          </div>
          <h4 class="sub">Sector exposure</h4>
          ${sectorBars(rep.sector_exposures)}
        </div></section>

      <section class="panel"><div class="panel-h"><h3>Holdings risk &amp; return attribution</h3><span class="asof">PCR = % Contribution to Risk</span></div>
        <div class="fscroll"><table class="t dense"><thead><tr><th>Symbol</th><th class="r">Weight</th><th class="r">MCR</th><th class="r">PCR %</th><th class="r">1Y Return</th></tr></thead><tbody>
          ${holdings.map((x) => `<tr data-rr="${esc(x.symbol)}"><td><b>${esc(x.symbol)}</b></td><td class="r mono">${wPct(x.weight)}</td>
            <td class="r mono">${num(x.marginal_contribution_to_risk, 3)}</td><td class="r mono"><b>${num(x.percentage_contribution_to_risk, 1)}%</b></td>
            <td class="r mono ${cls(x.trailing_1y_return)}">${pct(x.trailing_1y_return, 1)}</td></tr>`).join("")}
        </tbody></table></div>
        <div class="panel-b">
          <h4 class="sub" style="margin-top:0">Top contributors to risk</h4>
          <div class="chips">${(rep.top_contributors_to_risk || []).map((c) => `<span class="badge warn">${esc(c.symbol)}: ${num(c.risk_contribution_pct, 1)}% risk</span>`).join("")}</div>
          <h4 class="sub">Top contributors to return</h4>
          <div class="chips">${(rep.top_contributors_to_return || []).map((c) => `<span class="badge ${cls(c.return_contribution_pct)}">${esc(c.symbol)}: ${pct(c.return_contribution_pct, 2)}</span>`).join("")}</div>
        </div></section>
    </div>
  </div>`;
}

// ------------------------------------------------------------------ Rebalance render
function renderRebalanceReport(rep) {
  if (!rep) return '<div class="panel-b muted">No stored rebalance report yet.</div>';
  const shifts = rep.risk_shifts || [], actions = rep.action_candidates || [], trades = rep.trade_allocations || [], comps = rep.metrics_comparison || [];
  const discOk = Math.abs(rep.accounting_discrepancy ?? 0) < 0.01;
  return `<div class="grid">
    <section class="panel">
      <div class="panel-h"><h3>${esc(rep.portfolio_id || "Rebalance Audit")}</h3>
        ${sevBadge(rep.solver_status)}
        <span class="badge ${discOk ? "up" : "down"}">Reconciliation: ${inr(rep.accounting_discrepancy, 2)}</span>
        <span class="asof">As of ${fmtDate(rep.as_of_date)}</span>
      </div>
      <div class="panel-b"><p style="margin:0 0 10px;color:var(--text-2)">${esc(rep.rebalance_trade_offs_summary || "")}</p></div>
      <div class="stats">
        <div><div class="k">Portfolio value</div><div class="v">${inr(rep.total_portfolio_value)}</div></div>
        <div><div class="k">Cash before → after</div><div class="v up">${wPct(rep.cash_weight_current)} → ${wPct(rep.cash_weight_proposed)}</div></div>
        <div><div class="k">Sell / Buy notional</div><div class="v">${inr(rep.total_sell_notional)} / ${inr(rep.total_buy_notional)}</div></div>
        <div><div class="k">Estimated costs</div><div class="v">${inr(rep.total_estimated_costs, 2)}</div></div>
        <div><div class="k">Turnover (one-way)</div><div class="v">${num(rep.estimated_turnover_pct, 2)}%</div></div>
        <div><div class="k">Post-trade cash + equity</div><div class="v">${inr(rep.post_trade_cash_value)} + ${inr(rep.post_trade_invested_value)}</div></div>
      </div>
    </section>

    <section class="panel"><div class="panel-h"><h3>Holding risk shift monitor</h3><span class="asof">Temporal volatility, downside beta &amp; PCR drift</span></div>
      <div class="fscroll"><table class="t dense"><thead><tr><th>Holding</th><th>Severity</th><th class="r">Weight</th><th class="r">Vol (Base→Now)</th><th class="r">Dn Beta (Base→Now)</th><th class="r">PCR (Base→Now)</th><th class="r">Alpha 12M</th><th>Trends</th></tr></thead><tbody>
        ${shifts.map((s) => `<tr data-rr="${esc(s.symbol)}" title="${esc(s.shift_narrative || "")}">
          <td><b>${esc(s.symbol)}</b><div class="muted sub1">${esc(s.company_name || "")}</div></td>
          <td>${sevBadge(s.shift_severity)}</td>
          <td class="r mono">${wPct(s.current_weight)}</td>
          <td class="r mono">${num(s.baseline_volatility, 1)}% → <b class="${cls(-s.volatility_delta)}">${num(s.latest_volatility, 1)}%</b></td>
          <td class="r mono">${num(s.baseline_downside_beta, 2)} → <b>${num(s.latest_downside_beta, 2)}</b></td>
          <td class="r mono">${num(s.baseline_pcr, 1)}% → <b>${num(s.latest_pcr, 1)}%</b></td>
          <td class="r mono ${cls(s.expected_alpha_12m)}">${pct(s.expected_alpha_12m, 1)}</td>
          <td class="muted">${esc(s.fundamental_health_trend)} · ${esc(s.technical_momentum_trend)}</td>
        </tr>`).join("")}
      </tbody></table></div></section>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Reconciled INR trade execution ticket</h3><span class="asof">Post-trade total ${inr(rep.post_trade_portfolio_value)}</span></div>
        <div class="fscroll"><table class="t dense"><thead><tr><th>Symbol</th><th>Direction</th><th class="r">Wt Δ</th><th class="r">Current ₹</th><th class="r">Target ₹</th><th class="r">Trade ₹</th><th class="r">Cost ₹</th></tr></thead><tbody>
          ${trades.map((t) => `<tr><td><b>${esc(t.symbol)}</b></td><td>${sevBadge(t.trade_direction)}</td>
            <td class="r mono ${cls(t.weight_delta)}">${t.weight_delta > 0 ? "+" : ""}${num(t.weight_delta * 100, 1)}%</td>
            <td class="r mono">${inr(t.current_position_value)}</td><td class="r mono">${inr(t.target_position_value)}</td>
            <td class="r mono">${inr(t.trade_value)}</td><td class="r mono muted">${inr(t.estimated_cost, 2)}</td></tr>`).join("")}
        </tbody></table></div></section>

      <section class="panel"><div class="panel-h"><h3>Fiduciary action rationales</h3></div>
        <div class="panel-b" style="display:grid;gap:8px">
          ${actions.map((a) => `<div style="border:1px solid var(--border);border-radius:var(--radius);padding:9px 11px;background:var(--bg-2)">
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><b>${esc(a.symbol)}</b> ${sevBadge(a.action)} ${sevBadge(a.urgency_tier)}
              <span class="mono muted" style="margin-left:auto">${wPct(a.current_weight)} → ${wPct(a.recommended_target_weight)}</span></div>
            <div class="muted" style="font-size:12px;margin-top:4px">${esc(a.rationale || "")}</div>
          </div>`).join("")}
        </div></section>
    </div>

    <div class="grid two">
      <section class="panel"><div class="panel-h"><h3>Before vs after portfolio metrics</h3></div>
        <div class="fscroll"><table class="t dense"><thead><tr><th>Metric</th><th>Status</th><th class="r">Current</th><th class="r">Proposed</th><th class="r">Delta</th></tr></thead><tbody>
          ${comps.map((m) => `<tr><td><b>${esc(m.metric_name)}</b><div class="muted sub1">${esc((m.metric_type || "").replace(/_/g, " ").toLowerCase())}</div></td>
            <td>${sevBadge(m.status)}</td><td class="r mono">${num(m.current_value, 2)}</td><td class="r mono"><b>${num(m.proposed_value, 2)}</b></td>
            <td class="r mono ${m.improvement_flag ? "up" : ""}">${m.delta_value > 0 ? "+" : ""}${num(m.delta_value, 2)}</td></tr>`).join("")}
        </tbody></table></div></section>

      <section class="panel"><div class="panel-h"><h3>Sector exposure shift</h3></div>
        <div class="panel-b"><h4 class="sub" style="margin-top:0">Before</h4>${sectorBars(rep.sector_exposures_before)}
          <h4 class="sub">After rebalance</h4>${sectorBars(rep.sector_exposures_after)}</div></section>
    </div>
  </div>`;
}

// ------------------------------------------------------------------ main page
export async function render(view) {
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("portfolio", 'width="16" height="16"')}<b>Construction &amp; Rebalancing</b><span class="muted" data-rfr></span></div>
      <div class="seg" data-tabs style="margin-left:auto">
        <button data-tab="construct" class="on">Construction</button>
        <button data-tab="evaluate">Evaluation</button>
        <button data-tab="rebalance">Risk-Driven Rebalance</button>
        <button data-tab="archive">Stored Runs</button>
      </div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading stored portfolio runs from Postgres…</div></div></div></div>
  </div>`);
  view.append(wrap);

  let stored;
  try { stored = await api("/portfolio/stored"); }
  catch (e) { wrap.querySelector("[data-body]").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

  if (stored.risk_free_rate) {
    wrap.querySelector("[data-rfr]").textContent = `· RBI 10Y G-Sec ${num(stored.risk_free_rate.rate_pct, 2)}% (${fmtDate(stored.risk_free_rate.date)})`;
  }

  let activeTab = "construct";
  const state = {
    construct: stored.latest.construction ? { output: stored.latest.construction.output, meta: {} } : null,
    evaluate: stored.latest.evaluation ? { output: stored.latest.evaluation.output } : null,
    rebalance: stored.latest.rebalance ? { output: stored.latest.rebalance.output } : null,
  };

  function defaultCandidates() {
    const allocs = ((state.construct || {}).output || {}).allocations || [];
    return allocs.length ? allocs.map((a) => a.symbol).join(", ") : "TCS, RELIANCE, HDFCBANK, ITC, INFY";
  }
  function defaultHoldings(rep) {
    const hs = (rep || {}).holdings || (rep || {}).trade_allocations || [];
    return hs.length ? hs.map((x) => `${x.symbol}:${num(x.weight ?? x.current_weight, 2)}`).join(", ") : "TCS:0.45, RELIANCE:0.50";
  }

  function paintTab() {
    const body = wrap.querySelector("[data-body]");
    if (activeTab === "construct") {
      const rep = (state.construct || {}).output;
      body.innerHTML = `<div class="grid">
        <section class="panel"><div class="panel-h"><h3>Construct optimal portfolio (SLSQP optimizer)</h3><span class="asof">Uses Risk &amp; Reward expected returns &amp; covariance</span></div>
          <form class="panel-b" id="f-con" style="display:grid;gap:10px">
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
              <div style="flex:1;min-width:260px"><label class="note">Candidate tickers (comma-separated)</label>
                <input id="c-syms" type="text" value="${esc(defaultCandidates())}" style="width:100%;margin-top:3px;background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:4px"></div>
              <div><label class="note">Quick add</label><div data-adder style="margin-top:3px"></div></div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px">
              <div><label class="note">Capital (₹)</label><input id="c-cap" type="number" value="1000000" min="10000" step="10000" style="width:100%"></div>
              <div><label class="note">Objective</label><select id="c-obj" style="width:100%">
                <option value="MAX_SHARPE">MAX_SHARPE</option><option value="MIN_VOLATILITY">MIN_VOLATILITY</option>
                <option value="RISK_PARITY">RISK_PARITY</option><option value="EQUAL_WEIGHT">EQUAL_WEIGHT</option></select></div>
              <div><label class="note">Min wt (%)</label><input id="c-min" type="number" value="5" min="0" max="50" style="width:100%"></div>
              <div><label class="note">Max wt (%)</label><input id="c-max" type="number" value="40" min="5" max="100" style="width:100%"></div>
              <div><label class="note">Sector cap (%)</label><input id="c-sec" type="number" value="50" min="10" max="100" style="width:100%"></div>
              <div><label class="note">Cash buffer (%)</label><input id="c-cash" type="number" value="5" min="0" max="50" style="width:100%"></div>
            </div>
            <div style="display:flex;gap:10px;align-items:center"><button type="submit" class="btn primary">Construct portfolio</button><span class="note" id="c-msg"></span></div>
          </form></section>
        <div id="c-out">${renderConstructionReport(rep, (state.construct || {}).meta)}</div>
      </div>`;
      body.querySelector("[data-adder]").append(stockAdder((sym) => {
        const inp = body.querySelector("#c-syms");
        const cur = inp.value.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
        if (!cur.includes(sym)) cur.push(sym);
        inp.value = cur.join(", ");
      }));
      body.querySelector("#f-con").addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = body.querySelector("#c-msg"), btn = e.target.querySelector("button[type=submit]");
        btn.disabled = true; msg.textContent = "Running optimizer and missing agent analyses…";
        try {
          const syms = body.querySelector("#c-syms").value.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
          const cap = +body.querySelector("#c-cap").value;
          const res = await api("/portfolio/construct", {
            method: "POST",
            body: JSON.stringify({
              candidate_symbols: syms, total_capital: cap, objective: body.querySelector("#c-obj").value,
              min_weight: +body.querySelector("#c-min").value / 100, max_weight: +body.querySelector("#c-max").value / 100,
              max_sector_weight: +body.querySelector("#c-sec").value / 100, cash_buffer_weight: +body.querySelector("#c-cash").value / 100,
            }),
          });
          state.construct = { output: res.data, meta: { total_capital: cap } };
          body.querySelector("#c-out").innerHTML = renderConstructionReport(res.data, state.construct.meta);
          msg.textContent = `Completed in ${num(res.duration_seconds, 1)}s`;
        } catch (err) { msg.innerHTML = `<span class="down">${esc(err.message)}</span>`; }
        btn.disabled = false;
      });
    } else if (activeTab === "evaluate") {
      const rep = (state.evaluate || {}).output;
      body.innerHTML = `<div class="grid">
        <section class="panel"><div class="panel-h"><h3>Evaluate custom portfolio</h3><span class="asof">Historical CAGR, Sharpe, Sortino, VaR/CVaR &amp; PCR attribution</span></div>
          <form class="panel-b" id="f-ev" style="display:grid;gap:10px">
            <div style="display:grid;grid-template-columns:1fr 160px 160px;gap:10px">
              <div><label class="note">Holdings (SYMBOL:WEIGHT)</label><input id="e-hold" type="text" value="${esc(defaultHoldings(rep))}" style="width:100%;margin-top:3px;background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:4px"></div>
              <div><label class="note">Total capital (₹)</label><input id="e-cap" type="number" value="1000000" style="width:100%;margin-top:3px"></div>
              <div><label class="note">Benchmark</label><input id="e-bm" type="text" value="NIFTY 50" style="width:100%;margin-top:3px;background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:4px"></div>
            </div>
            <div style="display:flex;gap:10px;align-items:center"><button type="submit" class="btn primary">Evaluate portfolio</button><span class="note" id="e-msg"></span></div>
          </form></section>
        <div id="e-out">${renderEvaluationReport(rep)}</div>
      </div>`;
      body.querySelector("#f-ev").addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = body.querySelector("#e-msg"), btn = e.target.querySelector("button[type=submit]");
        btn.disabled = true; msg.textContent = "Evaluating historical returns and tail risk…";
        try {
          const holdings = {};
          body.querySelector("#e-hold").value.split(",").forEach((p) => {
            const [s, w] = p.split(":").map((x) => x.trim());
            if (s && w) holdings[s.toUpperCase()] = +w;
          });
          const res = await api("/portfolio/evaluate", {
            method: "POST",
            body: JSON.stringify({ holdings, total_capital: +body.querySelector("#e-cap").value, benchmark_symbol: body.querySelector("#e-bm").value.trim() || "NIFTY 50" }),
          });
          state.evaluate = { output: res.data };
          body.querySelector("#e-out").innerHTML = renderEvaluationReport(res.data);
          msg.textContent = `Completed in ${num(res.duration_seconds, 1)}s`;
        } catch (err) { msg.innerHTML = `<span class="down">${esc(err.message)}</span>`; }
        btn.disabled = false;
      });
    } else if (activeTab === "rebalance") {
      const rep = (state.rebalance || {}).output;
      body.innerHTML = `<div class="grid">
        <section class="panel"><div class="panel-h"><h3>Risk-driven fiduciary rebalancing</h3><span class="asof">Preserves healthy holdings · de-risks into cash · ₹0.00 discrepancy</span></div>
          <form class="panel-b" id="f-reb" style="display:grid;gap:10px">
            <div style="display:grid;grid-template-columns:1fr 1fr 160px;gap:10px">
              <div><label class="note">Current holdings (SYMBOL:WEIGHT)</label><input id="r-hold" type="text" value="${esc(defaultHoldings(rep))}" style="width:100%;margin-top:3px;background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:4px"></div>
              <div><label class="note">Replacement candidates (optional)</label><input id="r-cand" type="text" value="INFY, HDFCBANK, ITC" style="width:100%;margin-top:3px;background:var(--panel-2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:4px"></div>
              <div><label class="note">Portfolio value (₹)</label><input id="r-val" type="number" value="${rep ? rep.total_portfolio_value : 1000000}" style="width:100%;margin-top:3px"></div>
            </div>
            <div style="display:flex;gap:10px;align-items:center"><button type="submit" class="btn primary">Run rebalance audit</button><span class="note" id="r-msg"></span></div>
          </form></section>
        <div id="r-out">${renderRebalanceReport(rep)}</div>
      </div>`;
      body.querySelector("#f-reb").addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = body.querySelector("#r-msg"), btn = e.target.querySelector("button[type=submit]");
        btn.disabled = true; msg.textContent = "Checking temporal risk shifts and reconciling trades…";
        try {
          const holdings = {};
          body.querySelector("#r-hold").value.split(",").forEach((p) => {
            const [s, w] = p.split(":").map((x) => x.trim());
            if (s && w) holdings[s.toUpperCase()] = +w;
          });
          const cand = body.querySelector("#r-cand").value.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
          const res = await api("/portfolio/rebalance", {
            method: "POST",
            body: JSON.stringify({ holdings, total_portfolio_value: +body.querySelector("#r-val").value, candidate_universe: cand.length ? cand : null }),
          });
          state.rebalance = { output: res.data };
          body.querySelector("#r-out").innerHTML = renderRebalanceReport(res.data);
          msg.textContent = `Completed in ${num(res.duration_seconds, 1)}s`;
        } catch (err) { msg.innerHTML = `<span class="down">${esc(err.message)}</span>`; }
        btn.disabled = false;
      });
    } else {
      body.innerHTML = `<section class="panel"><div class="panel-h"><h3>Stored portfolio runs in Postgres</h3><span class="asof">${stored.history.length} most recent · click any row to inspect</span></div>
        <div class="fscroll"><table class="t dense"><thead><tr><th>ID</th><th>Agent</th><th>Portfolio</th><th>Details</th><th class="r">As of</th><th class="r">Run</th></tr></thead><tbody>
          ${stored.history.map((r) => `<tr data-load="${r.analysis_id}" data-kind="${esc(r.agent_type)}">
            <td class="mono muted">#${r.analysis_id}</td>
            <td><span class="badge accent">${esc(r.agent_type.replace("PORTFOLIO_", ""))}</span></td>
            <td><b>${esc(r.entity_id)}</b></td>
            <td class="muted">${r.agent_type === "PORTFOLIO_CONSTRUCTION" ? `${esc(r.objective || "")} · Exp ${pct(r.expected_annual_return, 1)} · Sharpe ${num(r.expected_sharpe_ratio, 2)}`
              : r.agent_type === "PORTFOLIO_EVALUATION" ? `CAGR ${pct(r.cagr_annual_return, 1)} · Sharpe ${num(r.sharpe_ratio, 2)}`
              : `${esc(r.solver_status || "")} · Turnover ${num(r.estimated_turnover_pct, 1)}% · ${inr(r.total_portfolio_value)}`}</td>
            <td class="r muted">${fmtDate(r.data_as_of, { day: "numeric", month: "short" })}</td>
            <td class="r muted">${ago(r.analysis_timestamp)}</td>
          </tr>`).join("")}
        </tbody></table></div></section>`;
      body.querySelectorAll("[data-load]").forEach((tr) => tr.addEventListener("click", async () => {
        const res = await api(`/portfolio/stored/${tr.dataset.load}`);
        const k = tr.dataset.kind;
        if (k === "PORTFOLIO_CONSTRUCTION") { state.construct = { output: res.output, meta: {} }; activeTab = "construct"; }
        else if (k === "PORTFOLIO_EVALUATION") { state.evaluate = { output: res.output }; activeTab = "evaluate"; }
        else { state.rebalance = { output: res.output }; activeTab = "rebalance"; }
        wrap.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === activeTab));
        paintTab();
      }));
    }

    body.querySelectorAll("[data-rr]").forEach((tr) => tr.addEventListener("click", () => {
      location.hash = `#/m/risk-reward/${encodeURIComponent(tr.dataset.rr)}`;
    }));
  }

  wrap.querySelector("[data-tabs]").addEventListener("click", (e) => {
    const b = e.target.closest("[data-tab]"); if (!b) return;
    activeTab = b.dataset.tab;
    wrap.querySelectorAll("[data-tab]").forEach((x) => x.classList.toggle("on", x === b));
    paintTab();
  });

  paintTab();
}
