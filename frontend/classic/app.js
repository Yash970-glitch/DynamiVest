/* DynamiVest web UI. Talks only to the local FastAPI backend (/api/v1). */
(function () {
  const API = "/api/v1";
  const $ = (s) => document.querySelector(s);
  const state = { symbol: null, asof: null, rr: null, loaded: {} };

  // ---------- helpers ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safeUrl = (u) => (typeof u === "string" && /^https?:\/\//i.test(u) ? esc(u) : null);
  const num = (v, d = 2) => (v == null || !isFinite(v) ? "–" : Number(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }));
  const pctPts = (v, d = 2) => (v == null || !isFinite(v) ? "–" : `${v > 0 ? "+" : ""}${num(v, d)}%`);
  const pctFrac = (v, d = 1) => (v == null || !isFinite(v) ? "–" : `${num(v * 100, d)}%`);
  const sign = (v) => (v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "");
  const date = (s) => (s ? new Date(s) : null);

  function fmtMetric(m) {
    const v = m.value;
    if (v == null) return "–";
    switch (m.unit) {
      case "%": return pctFrac(v);
      case "x": return `${num(v, 2)}x`;
      case "INR cr": return `₹${num(v, 0)} cr`;
      case "INR": return `₹${num(v, 2)}`;
      case "days": return `${num(v, 0)} d`;
      case "count": return num(v, 0);
      default: return num(v, 3);
    }
  }

  async function api(path, opts) {
    const r = await fetch(API + path, Object.assign({ headers: { "Content-Type": "application/json" } }, opts || {}));
    if (!r.ok) {
      let msg = r.statusText;
      try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail || j); } catch (e) {}
      throw new Error(`${r.status}: ${msg}`);
    }
    return r.json();
  }

  function showError(msg) { const e = $("#error"); e.textContent = msg; e.hidden = !msg; }
  const qs = () => (state.asof ? `?as_of_date=${state.asof}` : "");

  // ---------- search ----------
  let sugIdx = -1, sugTimer = null;
  $("#symbol").addEventListener("input", (ev) => {
    clearTimeout(sugTimer);
    const q = ev.target.value.trim();
    if (!q) { $("#suggestions").hidden = true; return; }
    sugTimer = setTimeout(async () => {
      try {
        const rows = await api(`/companies?q=${encodeURIComponent(q)}&limit=8`);
        const ul = $("#suggestions");
        ul.innerHTML = rows.map((r, i) => `<li data-sym="${esc(r.symbol)}" class="${i === 0 ? "active" : ""}"><span><span class="sym">${esc(r.symbol)}</span> ${esc(r.name)}</span><span class="muted">${esc(r.sector || "")}</span></li>`).join("");
        ul.hidden = !rows.length; sugIdx = 0;
      } catch (e) {}
    }, 150);
  });
  $("#symbol").addEventListener("keydown", (ev) => {
    const items = [...document.querySelectorAll("#suggestions li")];
    if ($("#suggestions").hidden || !items.length) return;
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      sugIdx = (sugIdx + (ev.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach((li, i) => li.classList.toggle("active", i === sugIdx));
    } else if (ev.key === "Enter" && sugIdx >= 0) {
      $("#symbol").value = items[sugIdx].dataset.sym;
      $("#suggestions").hidden = true;
    }
  });
  $("#suggestions").addEventListener("mousedown", (ev) => {
    const li = ev.target.closest("li");
    if (li) { $("#symbol").value = li.dataset.sym; $("#suggestions").hidden = true; }
  });
  document.addEventListener("click", (ev) => { if (!ev.target.closest(".search-box")) $("#suggestions").hidden = true; });

  // ---------- tabs ----------
  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));
  function openTab(name) {
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
    const loaders = { explain: loadExplain, fundamental: loadFundamental, technical: loadTechnical, news: loadNews, market: loadMarket };
    if (loaders[name] && !state.loaded[name]) { state.loaded[name] = true; loaders[name](); }
    const u = new URL(location.href); u.hash = `${state.symbol || ""}${state.asof ? "@" + state.asof : ""}/${name}`; history.replaceState(null, "", u);
  }

  // ---------- run analysis ----------
  $("#search-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const sym = $("#symbol").value.trim();
    if (!sym) return;
    $("#suggestions").hidden = true;
    await runAnalysis(sym, $("#asof").value || null, $("#force").checked);
  });

  async function runAnalysis(sym, asof, force) {
    showError("");
    state.symbol = sym.toUpperCase(); state.asof = asof; state.loaded = {};
    $("#empty").hidden = true; $("#result").hidden = true; $("#progress").hidden = false;
    $("#analyze").disabled = true;
    $("#progress-title").textContent = `Analysing ${state.symbol}${asof ? " as of " + asof : ""}…`;
    $("#progress-steps").innerHTML = "";
    try {
      const job = await api("/jobs/analysis", { method: "POST", body: JSON.stringify({ symbol: sym, as_of_date: asof, force_refresh: force, explain: false }) });
      let j;
      for (;;) {
        await new Promise((r) => setTimeout(r, 1500));
        j = await api(`/jobs/${job.job_id}`);
        $("#progress-steps").innerHTML = j.steps.map((s) => `<li>${esc(s.msg)} <span class="muted">${esc(s.t.slice(11))}</span></li>`).join("");
        if (j.status !== "running") break;
      }
      if (j.status === "failed") throw new Error(j.error);
      const run = j.result.run;
      if (!run.data) throw new Error((run.errors || []).join("; ") || "Analysis produced no report");
      state.rr = run.data;
      state.symbol = run.data.symbol;
      state.explanation = j.result.explanation || null;
      renderHeader(run);
      renderOverview(run);
      $("#progress").hidden = true; $("#result").hidden = false;
      openTab("overview");
    } catch (e) {
      $("#progress").hidden = true; $("#empty").hidden = false;
      showError(`Analysis failed. ${e.message}`);
    } finally {
      $("#analyze").disabled = false;
    }
  }

  // ---------- header + overview ----------
  function renderHeader(run) {
    const d = run.data;
    $("#co-name").textContent = `${d.company_name} (${d.symbol})`;
    $("#co-meta").textContent = `${d.sector_name} · prices to ${d.data_as_of}${state.asof ? " · point-in-time view as of " + state.asof : ""} · run ${run.run_id.slice(0, 8)}`;
    const att = d.standalone_attractiveness;
    const cls = att === "ATTRACTIVE" ? "pos" : att === "UNATTRACTIVE" ? "neg" : "";
    const al = d.signal_alignment || {};
    $("#co-badges").innerHTML =
      `<span class="badge ${cls}" title="Heuristic classification from the Risk & Reward agent">${esc(att)} (heuristic)</span>` +
      `<span class="badge">${esc((al.alignment_level || "").replaceAll("_", " ").toLowerCase())}</span>` +
      `<span class="badge info">confidence ${num(d.confidence_score, 2)}</span>`;
  }

  function kpi(label, value, sub, cls, badge) {
    return `<div class="kpi"><div class="label"><span>${esc(label)}</span>${badge || ""}</div><div class="value ${cls || ""}">${value}</div><div class="sub">${sub || ""}</div></div>`;
  }

  async function renderOverview(run) {
    const d = run.data;
    const er = d.expected_return || {};
    const h = d.historical_risk || {};
    const heur = (x) => (x && x.is_heuristic !== false ? '<span class="badge warn" title="Not validated out-of-sample">heuristic</span>' : '<span class="badge info">validated band</span>');
    const st = er.short_term_20d || {}, mt = er.medium_term_60d || {}, lt = er.long_term_12m || {};
    const sa = d.signal_alignment || {};
    const html = `
      <div class="stack">
        <div class="kpis">
          ${kpi("20-day estimate", pctPts(st.expected_return_pct), `range ${pctPts(st.uncertainty_range_lower, 1)} to ${pctPts(st.uncertainty_range_upper, 1)}`, sign(st.expected_return_pct), heur(st))}
          ${kpi("60-day estimate", pctPts(mt.expected_return_pct), esc(mt.primary_anchor || ""), sign(mt.expected_return_pct), heur(mt))}
          ${kpi("12-month estimate", pctPts(lt.expected_return_pct), `CAPM hurdle ${pctPts((d.required_return || {}).capm_hurdle_rate)}`, sign(lt.expected_return_pct), heur(lt))}
          ${kpi("Volatility (1y)", `${num(h.volatility_252d, 1)}%`, `beta ${num(h.beta_nifty50)} · sector beta ${num(h.beta_sector)}`)}
          ${kpi("Drawdown", `${num(h.current_drawdown, 1)}%`, `max ${num(h.max_drawdown, 1)}% · VaR95 ${num(h.var_95_1d)}%/day`, "neg")}
          ${kpi("Realised alpha (1y)", pctPts((d.alpha_assessment || {}).realized_alpha_1y), "Jensen's alpha vs NIFTY 50", sign((d.alpha_assessment || {}).realized_alpha_1y))}
        </div>
        <div class="panel"><h2>Price vs NIFTY 50 (rebased to 100)</h2><div id="ov-chart"></div></div>
        <div class="grid two">
          <div class="panel"><h2>Signals</h2>
            <table><tbody>
              <tr><th>Fundamental</th><td>${esc(sa.fundamental_signal)}</td></tr>
              <tr><th>Technical</th><td>${esc(sa.technical_signal)}</td></tr>
              <tr><th>News</th><td>${esc(sa.news_signal)}</td></tr>
              <tr><th>Market regime</th><td>${esc(sa.market_regime_signal)}</td></tr>
            </tbody></table>
            ${(sa.conflict_notes || []).length ? `<ul class="signals">${sa.conflict_notes.map((c) => `<li class="neutral">${esc(c)}</li>`).join("")}</ul>` : ""}
          </div>
          <div class="panel"><h2>12-month estimate, decomposed</h2>${decomposition(lt.contributions)}
            <p class="muted" style="font-size:12px;margin:8px 0 0">${esc(lt.methodology || "")}</p></div>
        </div>
        ${(d.warnings || []).length ? `<div class="note">${d.warnings.map(esc).join("<br>")}</div>` : ""}
        ${superior(d.superior_alternatives)}
      </div>`;
    $("#tab-overview").innerHTML = html;
    try {
      const p = await api(`/prices/${encodeURIComponent(d.symbol)}?days=750${state.asof ? "&as_of_date=" + state.asof : ""}`);
      const base = p.candles.length ? p.candles[0].c : 1;
      const nb = p.nifty50.find((r) => r.d >= (p.candles[0] || {}).d);
      const nbase = nb ? nb.c : 1;
      Charts.lineChart($("#ov-chart"), {
        series: [
          { name: d.symbol, color: Charts.css("--series-1"), points: p.candles.map((r) => ({ x: date(r.d), y: (r.c / base) * 100 })) },
          { name: "NIFTY 50", color: Charts.css("--series-2"), points: p.nifty50.filter((r) => r.d >= (p.candles[0] || {}).d && r.d <= (p.candles.at(-1) || {}).d).map((r) => ({ x: date(r.d), y: (r.c / nbase) * 100 })) },
        ],
        yFormat: (v) => v.toFixed(0), refLine: { y: 100 },
      });
    } catch (e) { $("#ov-chart").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
  }

  function decomposition(c) {
    if (!c) return '<p class="muted">Not available.</p>';
    const rows = [
      ["Risk-free (RBI 10Y)", c.baseline_rf_rate], ["Fundamental anchor", c.fundamental_anchor_contribution],
      ["Technical momentum", c.technical_momentum_contribution], ["Market regime", c.market_regime_contribution],
      ["News catalysts", c.news_catalyst_contribution], ["Risk penalty", c.risk_penalty_discount],
    ];
    const mx = Math.max(...rows.map((r) => Math.abs(r[1] || 0)), 1);
    return `<table><tbody>${rows.map(([k, v]) => `<tr><td>${k}</td><td class="r num ${sign(v)}">${pctPts(v)}</td><td style="width:40%"><div class="bar"><span style="left:${v < 0 ? 50 - (Math.abs(v) / mx) * 50 : 50}%;width:${(Math.abs(v || 0) / mx) * 50}%;background:${v < 0 ? "var(--neg)" : "var(--pos)"}"></span></div></td></tr>`).join("")}
      <tr><th>Total</th><th class="r num">${pctPts(c.total_expected_return)}</th><th></th></tr></tbody></table>`;
  }

  function superior(alts) {
    if (!alts || !alts.length) return "";
    return `<div class="panel"><h2>Peers with a better comparable-basis risk/return</h2><div class="table-wrap"><table><thead><tr><th>Peer</th><th>Type</th><th class="r">12m (comparable)</th><th class="r">Beta</th><th class="r">Vol</th></tr></thead><tbody>${alts.map((a) => `<tr><td><b>${esc(a.symbol)}</b> <span class="muted">${esc(a.company_name)}</span></td><td>${esc(a.comparison_type.replaceAll("_", " ").toLowerCase())}</td><td class="r">${pctPts(a.peer_expected_return_12m, 1)}</td><td class="r">${num(a.peer_beta)}</td><td class="r">${num(a.peer_volatility, 1)}%</td></tr>`).join("")}</tbody></table></div><p class="muted" style="font-size:12px">Same heuristic formula (risk-free + ROE spread) for the stock and its peers.</p></div>`;
  }

  // ---------- explanation ----------
  function renderExplanation(exp, target) {
    const titles = { summary: "Summary", fundamentals: "Fundamentals", technicals: "Technicals", news_and_market: "News and market", risks: "Risks and caveats", answer: "Answer" };
    const cites = exp.citations || {};
    const chip = (c) => { const f = cites[c] || {}; return `<span class="cite" data-tip="${esc(`${f.text || ""} — ${f.source || ""}${f.analysis_id ? " (analysis #" + f.analysis_id + ")" : ""}`)}">${esc(c)}</span>`; };
    let html = `<div class="badges" style="margin-bottom:10px">
      <span class="badge ${exp.mode === "llm" ? "info" : "warn"}">${exp.mode === "llm" ? "local LLM · " + esc(exp.model) : "deterministic summary"}</span>
      <span class="badge ${exp.grounding.sentences_dropped ? "warn" : "pos"}">${exp.grounding.sentences_kept} grounded sentence(s)${exp.grounding.sentences_dropped ? ", " + exp.grounding.sentences_dropped + " removed" : ""}</span></div>`;
    for (const [name, sents] of Object.entries(exp.sections || {})) {
      if (!sents.length) continue;
      html += `<h3>${titles[name] || esc(name)}</h3><p>${sents.map((s) => `${esc(s.text)} ${s.cites.map(chip).join("")}`).join(" ")}</p>`;
    }
    if ((exp.warnings || []).length) html += `<div class="note">${exp.warnings.map(esc).join("<br>")}</div>`;
    if ((exp.grounding.dropped || []).length) {
      html += `<details style="margin-top:10px"><summary class="muted">Removed sentences (not supported by the data)</summary><ul class="signals">${exp.grounding.dropped.map((d) => `<li class="negative">${esc(d.text)} <span class="ev">${esc(d.reason)}</span></li>`).join("")}</ul></details>`;
    }
    html += `<details style="margin-top:10px"><summary class="muted">Sources (${Object.keys(cites).length})</summary><ul class="sources">${Object.entries(cites).map(([k, f]) => `<li><span class="cite">${esc(k)}</span> ${esc(f.text)} <span class="ev">${esc(f.source)}${f.analysis_id ? " · analysis #" + f.analysis_id : ""}</span></li>`).join("")}</ul></details>`;
    target.innerHTML = html;
    target.querySelectorAll(".cite[data-tip]").forEach((c) => {
      c.addEventListener("mouseenter", (ev) => { const t = $("#tooltip"); t.textContent = c.dataset.tip; t.hidden = false; t.style.left = Math.min(ev.clientX + 12, innerWidth - 440) + "px"; t.style.top = ev.clientY + 14 + "px"; });
      c.addEventListener("mouseleave", () => ($("#tooltip").hidden = true));
    });
  }

  function loadExplain() {
    const box = $("#tab-explain");
    box.innerHTML = `<div class="grid two"><div class="panel explain" id="exp-main"></div><div class="panel"><h2>Ask about this analysis</h2>
      <p class="muted">Answers use only this analysis's data, with citations. Examples: “Is it expensive vs its history?”, “Why is the 12-month estimate what it is?”</p>
      <form id="ask" class="ask"><input id="q" type="text" maxlength="500" placeholder="Your question"><button class="primary">Ask</button></form><div id="answer" class="explain" style="margin-top:12px"></div></div></div>`;
    if (state.explanation) renderExplanation(state.explanation, $("#exp-main"));
    else { $("#exp-main").innerHTML = '<div class="spinner"></div>'; fetchExplain(null, $("#exp-main")); }
    $("#ask").addEventListener("submit", (ev) => { ev.preventDefault(); const q = $("#q").value.trim(); if (q) { $("#answer").innerHTML = '<div class="spinner"></div>'; fetchExplain(q, $("#answer")); } });
  }
  async function fetchExplain(question, target) {
    try {
      const exp = await api("/explain", { method: "POST", body: JSON.stringify({ symbol: state.symbol, as_of_date: state.asof, question }) });
      renderExplanation(exp, target);
    } catch (e) { target.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }

  // ---------- fundamentals ----------
  async function loadFundamental() {
    const box = $("#tab-fundamental");
    box.innerHTML = '<div class="spinner"></div>';
    try {
      const r = await api(`/fundamental/${encodeURIComponent(state.symbol)}${qs()}`);
      const rep = r.output.research_report;
      if (!rep) { box.innerHTML = '<p class="muted">Research report unavailable.</p>'; return; }
      const sc = r.output.scorecard || {};
      const order = ["business_quality", "growth", "margins", "balance_sheet", "cash_flow", "valuation", "red_flags"];
      let html = `<div class="stack"><div class="panel"><h2>Summary</h2><p>${esc(rep.summary)}</p>
        <div class="badges"><span class="badge info">Scorecard ${num(sc.overall_fundamental_score, 1)}/100 · ${esc(sc.health_grade)}</span>${rep.is_financial ? '<span class="badge warn">Lender: bank-specific metrics limited</span>' : ""}<span class="badge">as of ${esc(rep.as_of_date)} · analysis #${r.analysis_id}</span></div></div>
        <div class="grid two"><div class="panel"><h2>Thesis points</h2><ul class="signals">${rep.thesis.map((s) => sig(s)).join("") || '<li class="neutral">None in the data.</li>'}</ul></div>
        <div class="panel"><h2>Risks</h2><ul class="signals">${rep.risks.map((s) => sig(s)).join("") || '<li class="neutral">None in the data.</li>'}</ul>
        <h3 style="margin-top:12px">Monitor</h3><ul>${rep.monitorables.map((m) => `<li>${esc(m)}</li>`).join("")}</ul></div></div>`;
      for (const k of order) {
        const s = rep.sections[k];
        if (!s) continue;
        html += `<details class="section" ${k === "valuation" || k === "business_quality" ? "open" : ""}><summary><h3>${esc(s.title)}</h3><span class="badge">${esc(s.assessment)}</span></summary>
          ${s.signals.length ? `<ul class="signals">${s.signals.map(sig).join("")}</ul>` : ""}
          ${k === "valuation" ? '<div id="val-chart" style="margin:10px 0"></div>' : ""}
          <div class="table-wrap"><table><thead><tr><th>Metric</th><th class="r">Value</th><th>Period</th><th>Source</th></tr></thead><tbody>
          ${s.metrics.map((m) => `<tr><td>${esc(m.label)}${m.note ? ` <span class="muted" title="${esc(m.note)}">ⓘ</span>` : ""}</td><td class="r num">${fmtMetric(m)}</td><td class="muted">${esc(m.period)}</td><td class="ev">${esc(m.source)}</td></tr>`).join("")}
          </tbody></table></div>${yearTable(s.table, k)}</details>`;
      }
      html += `<div class="panel"><h3>Data gaps and method</h3><ul>${rep.data_gaps.concat(rep.methodology_notes).map((g) => `<li class="muted">${esc(g)}</li>`).join("")}</ul></div></div>`;
      box.innerHTML = html;
      const vt = (rep.sections.valuation || {}).table || [];
      if (vt.length && $("#val-chart")) {
        const series = [{ name: rep.is_financial ? "P/B" : "P/E (TTM, filed data)", points: vt.map((r) => ({ x: date(r.month), y: rep.is_financial ? r.pb : r.pe })) }];
        const med = (rep.sections.valuation.metrics.find((m) => m.key === (rep.is_financial ? "pb_hist_median" : "pe_hist_median")) || {}).value;
        Charts.lineChart($("#val-chart"), { series, yFormat: (v) => v.toFixed(1) + "x", height: 200, refLine: med ? { y: med, label: `median ${med.toFixed(1)}x` } : null });
      }
    } catch (e) { box.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }
  const sig = (s) => `<li class="${esc(s.polarity)}">${esc(s.text)} ${s.evidence && s.evidence.length ? `<span class="ev">${s.evidence.map(esc).join(", ")}</span>` : ""}</li>`;
  function yearTable(rows, key) {
    if (!rows || !rows.length || key === "valuation") return "";
    // jsonb does not keep key order, so put the period column first
    const cols = Object.keys(rows[0]).sort((a, b) => (a === "year" ? -1 : b === "year" ? 1 : 0));
    const fmt = (c, v) => (v == null ? "–" : typeof v === "string" ? esc(v) : /margin|roe|roce|pct|turnover/.test(c) && Math.abs(v) < 5 ? pctFrac(v) : num(v, /_cr$|days/.test(c) ? 0 : 2));
    return `<div class="table-wrap" style="margin-top:8px"><table><thead><tr>${cols.map((c) => `<th class="${c === "year" ? "" : "r"}">${esc(c.replaceAll("_", " "))}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td class="${c === "year" ? "" : "r num"}">${fmt(c, r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  // ---------- technical ----------
  async function loadTechnical() {
    const box = $("#tab-technical");
    box.innerHTML = '<div class="spinner"></div>';
    try {
      const r = await api(`/technical/${encodeURIComponent(state.symbol)}${qs()}`);
      const o = r.output, fc = o.price_forecast || {}, cd = o.chart_data || {};
      const ho = ((fc.validation || {}).holdout) || {};
      const ts = o.technical_state || {};
      const vrow = (name, m) => m ? `<tr><td>${esc(name)}</td><td class="r">${pctFrac(m.hit_rate)}</td><td class="r">${num(m.ic_mean, 3)}</td><td class="r">${num(m.ic_t, 2)}</td><td class="r">${pctFrac(m.coverage_80)}</td><td class="r">${num(m.pinball, 3)}</td></tr>` : "";
      box.innerHTML = `<div class="stack">
        <div class="panel"><h2>Price, moving averages and ${fc.forecast_horizon_days || 21}-day forecast band</h2><div id="tech-chart"></div>
          <p class="muted" style="font-size:12px">${esc(fc.methodology || "")}</p></div>
        <div class="note ${fc.is_heuristic === false ? "info" : ""}">${esc(fc.skill_assessment || "This forecast is a statistical baseline and has not been validated.")}</div>
        <div class="grid two">
          <div class="panel"><h2>Out-of-sample record (${esc(ho.period || "n/a")})</h2><div class="table-wrap"><table><thead><tr><th>Model</th><th class="r">Hit rate</th><th class="r">IC</th><th class="r">IC t</th><th class="r">80% band coverage</th><th class="r">Pinball</th></tr></thead>
            <tbody>${vrow("This model", ho.model)}${vrow("GBM baseline", ho.gbm_baseline)}${vrow("Zero return", ho.zero_return)}</tbody></table></div>
            <p class="muted" style="font-size:12px">Holdout dates were never used to choose the model. IC t below 2 means no reliable ranking skill.</p></div>
          <div class="panel"><h2>Forecast</h2><table><tbody>
            <tr><th>Model</th><td>${esc(fc.model_version)}</td></tr>
            <tr><th>Median move</th><td class="${sign(fc.expected_forward_return_pct)}">${pctPts(fc.expected_forward_return_pct)}</td></tr>
            <tr><th>10th–90th range</th><td>₹${num(fc.lower_bound_terminal_10th)} – ₹${num(fc.upper_bound_terminal_90th)}</td></tr>
            <tr><th>GBM baseline</th><td>${pctPts((fc.baseline_comparison || {}).expected_forward_return_pct)} (₹${num((fc.baseline_comparison || {}).lower_bound_terminal_10th)} – ₹${num((fc.baseline_comparison || {}).upper_bound_terminal_90th)})</td></tr>
            ${Object.entries(fc.feature_contributions || {}).map(([k, v]) => `<tr><th>${esc(k.replaceAll("_", " "))}</th><td class="${sign(v)}">${pctPts(v, 3)}</td></tr>`).join("")}
          </tbody></table></div>
        </div>
        <div class="grid two">
          <div class="panel"><h2>Technical state</h2><table><tbody>${Object.entries(ts).filter(([, v]) => typeof v === "string").map(([k, v]) => `<tr><th>${esc(k.replaceAll("_", " "))}</th><td>${esc(v)}</td></tr>`).join("")}</tbody></table></div>
          <div class="panel"><h2>Synthesis</h2><p>${esc((o.synthesis || {}).headline_condition)}</p>
            <ul class="signals">${((o.synthesis || {}).supporting_evidence || []).map((s) => `<li class="neutral">${esc(s)}</li>`).join("")}${((o.synthesis || {}).conflicting_evidence || []).map((s) => `<li class="negative">${esc(s)}</li>`).join("")}</ul></div>
        </div></div>`;
      const dates = (cd.dates || []).map(date);
      const series = [
        { name: "Close", color: Charts.css("--series-1"), points: (cd.close_prices || []).map((y, i) => ({ x: dates[i], y })) },
        { name: "EMA 50", color: Charts.css("--series-3"), width: 1.2, points: (cd.ema50 || []).map((y, i) => ({ x: dates[i], y })) },
        { name: "EMA 200", color: Charts.css("--series-2"), width: 1.2, points: (cd.ema200 || []).map((y, i) => ({ x: dates[i], y })) },
      ];
      const path = fc.forecast_path || [];
      if (path.length) series.push({ name: "Forecast median", color: Charts.css("--series-1"), dash: "5 4", points: [{ x: dates.at(-1), y: fc.current_price }].concat(path.map((p) => ({ x: date(p.forecast_date), y: p.median_bound_50th }))) });
      Charts.lineChart($("#tech-chart"), {
        series, height: 300, yFormat: (v) => "₹" + v.toFixed(0),
        band: path.length ? { name: "10th–90th", points: [{ x: dates.at(-1), lo: fc.current_price, hi: fc.current_price }].concat(path.map((p) => ({ x: date(p.forecast_date), lo: p.lower_bound_10th, hi: p.upper_bound_90th }))) } : null,
      });
    } catch (e) { box.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }

  // ---------- news ----------
  async function loadNews() {
    const box = $("#tab-news");
    box.innerHTML = '<div class="progress"><div class="spinner"></div><div>Collecting news from Google News, Economic Times, Moneycontrol, NSE filings and GDELT, then measuring past price reactions. GDELT allows one request every 5 seconds, so this can take up to a minute.</div></div>';
    try {
      const r = await api(`/news/${encodeURIComponent(state.symbol)}${qs()}`);
      const o = r.output, ms = o.multi_source_sentiment || {}, es = o.event_study || {}, rb = o.relative_behaviour || {};
      const car = (c) => c && c.n ? `<span class="${sign(c.mean_pct)}">${pctPts(c.mean_pct)}</span> <span class="muted">(t ${c.t_stat ?? "–"}, n ${c.n})</span>` : "–";
      const relRow = (name, x) => {
        const y = x["1y"] || {}, y3 = x["3y"] || {};
        return `<tr><td><b>${esc(name)}</b></td><td class="r">${num(y.beta)}</td><td class="r">${num(y3.beta)}</td><td class="r">${num(y.correlation)}</td><td class="r">${num(y.r_squared)}</td><td class="r ${sign(y.alpha_annual_pct)}">${pctPts(y.alpha_annual_pct, 1)}</td><td class="r">${num(y.idiosyncratic_vol_pct, 1)}%</td><td class="r">${num(y.up_capture)} / ${num(y.down_capture)}</td></tr>`;
      };
      box.innerHTML = `<div class="stack">
        <div class="kpis">
          ${kpi("News tone", `<span class="${sign(ms.score)}">${num(ms.score, 2)}</span>`, `${esc(ms.label)} · ${ms.window_days || 30} days to ${esc(ms.as_of)}`)}
          ${kpi("Stories", num(ms.stories, 0), `${num(ms.items, 0)} items after removing duplicates`)}
          ${kpi("Sources", Object.keys(ms.by_source || {}).length, Object.entries(ms.by_source || {}).map(([k, v]) => `${esc(k.replace("_", " "))} ${v}`).join(" · "))}
          ${kpi("Sentiment validated?", es.sentiment_validation && es.sentiment_validation.direction_agreement != null ? pctFrac(es.sentiment_validation.direction_agreement, 0) : "–", esc((es.sentiment_validation || {}).interpretation || (es.sentiment_validation || {}).note || ""))}
        </div>
        <div class="panel"><h2>Top stories</h2><div class="table-wrap"><table><thead><tr><th>Date</th><th>Headline</th><th>Type</th><th class="r">Tone</th><th>Sources</th></tr></thead><tbody>
          ${(ms.top_stories || []).map((t) => { const u = safeUrl(t.url); return `<tr><td class="muted">${esc(t.published_at.slice(0, 10))}</td><td>${u ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${esc(t.title)}</a>` : esc(t.title)}${t.duplicates > 1 ? ` <span class="badge">${t.duplicates} reports</span>` : ""}</td><td>${esc(t.event_type)}</td><td class="r ${sign(t.sentiment)}">${num(t.sentiment, 2)}</td><td class="muted">${t.sources.map(esc).join(", ")}</td></tr>`; }).join("")}
        </tbody></table></div><p class="muted" style="font-size:12px">${esc(o.methodology || "")}</p></div>
        <div class="panel"><h2>How this stock moves vs its benchmarks</h2><div class="table-wrap"><table><thead><tr><th>Benchmark</th><th class="r">Beta 1y</th><th class="r">Beta 3y</th><th class="r">Corr</th><th class="r">R²</th><th class="r">Alpha / yr</th><th class="r">Idio vol</th><th class="r">Up / down capture</th></tr></thead>
          <tbody>${Object.entries(rb).map(([k, v]) => relRow(k, v)).join("")}</tbody></table></div>
          <div id="beta-chart" style="margin-top:10px"></div>
          ${Object.entries(rb).map(([k, v]) => `<p class="muted" style="margin:4px 0">${esc(k)}: relative strength ${Object.entries(v.relative_strength_pct || {}).map(([w, x]) => `${w} <span class="${sign(x)}">${pctPts(x, 1)}</span>`).join(", ")}${v.abnormal_return_pct ? ` · abnormal return last 21d <span class="${sign(v.abnormal_return_pct.last_21)}">${pctPts(v.abnormal_return_pct.last_21, 1)}</span>, 63d <span class="${sign(v.abnormal_return_pct.last_63)}">${pctPts(v.abnormal_return_pct.last_63, 1)}</span>` : ""}</p>`).join("")}
        </div>
        <div class="grid two">
          <div class="panel"><h2>This stock's past reactions to news</h2><p class="muted">${num((es.company || {}).events, 0)} events · abnormal return vs NIFTY 500</p><div class="table-wrap"><table><thead><tr><th>Type</th><th>Day 0–1</th><th>Day 0–5</th></tr></thead><tbody>
            ${((es.company || {}).by_event_type || []).map((g) => `<tr><td>${esc(g.group)}</td><td>${car(g.car_0_1)}</td><td>${car(g.car_0_5)}</td></tr>`).join("") || '<tr><td colspan="3" class="muted">Not enough events yet.</td></tr>'}
          </tbody></table></div></div>
          <div class="panel"><h2>All stocks: reaction by event type</h2><div class="table-wrap"><table><thead><tr><th>Type</th><th>Day 0–1</th><th>Day 0–5</th><th>Day 0–20</th></tr></thead><tbody>
            ${(es.by_event_type || []).map((g) => `<tr><td>${esc(g.group)}</td><td>${car(g.car_0_1)}</td><td>${car(g.car_0_5)}</td><td>${car(g.car_0_20)}</td></tr>`).join("")}
          </tbody></table></div><p class="muted" style="font-size:12px">${esc(es.method || "")}</p></div>
        </div>
        <div class="panel"><h2>Recent events and the price reaction</h2><div class="table-wrap"><table><thead><tr><th>Day</th><th>Headline</th><th>Type</th><th class="r">Tone</th><th class="r">AR 0–1</th><th class="r">AR 0–5</th></tr></thead><tbody>
          ${((es.company || {}).recent || []).map((e) => `<tr><td class="muted">${esc(e.event_day)}</td><td>${esc(e.title)}</td><td>${esc(e.event_type)}</td><td class="r">${num(e.sentiment, 2)}</td><td class="r ${sign(e.car_0_1_pct)}">${pctPts(e.car_0_1_pct)}</td><td class="r ${sign(e.car_0_5_pct)}">${pctPts(e.car_0_5_pct)}</td></tr>`).join("")}
        </tbody></table></div></div></div>`;
      const colors = [Charts.css("--series-1"), Charts.css("--series-3")];
      const s = Object.entries(rb).map(([k, v], i) => ({ name: `63-day beta vs ${k}`, color: colors[i % 2], points: (v.rolling_beta_63d || []).map((p) => ({ x: date(p.date), y: p.beta })) }));
      if (s.length) Charts.lineChart($("#beta-chart"), { series: s, height: 200, yFormat: (v) => v.toFixed(2), refLine: { y: 1 } });
    } catch (e) { box.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }

  // ---------- market ----------
  async function loadMarket() {
    const box = $("#tab-market");
    box.innerHTML = '<div class="spinner"></div>';
    try {
      const r = await api(`/market${qs()}`);
      const o = r.output, reg = o.market_regime || {}, syn = o.synthesis || {};
      const rot = Array.isArray(o.sector_rotation) ? o.sector_rotation : [];
      box.innerHTML = `<div class="stack">
        <div class="kpis">
          ${kpi("Regime", esc(reg.regime_name), `confidence ${num(reg.regime_confidence, 2)} · ${esc(o.analysis_date)}`)}
          ${kpi("Market health", num(reg.overall_market_health, 1), "0–100 composite")}
          ${kpi("Trend", num(reg.trend_score, 1), "NIFTY moving-average alignment")}
          ${kpi("Breadth", num(reg.breadth_score, 1), "sector participation")}
          ${kpi("Volatility", num(reg.volatility_score, 1), "100 = calm")}
          ${kpi("Macro stress", num(reg.macro_stress_score, 1), "USD/INR and crude")}
        </div>
        <div class="panel"><h2>${esc(syn.headline_verdict || "Market synthesis")}</h2><p>${esc(reg.regime_characteristics_summary)}</p>
          <p class="muted" style="font-size:12px">${esc((reg.evidence_breakdown || {}).transition_probability_method || "")}</p></div>
        <div class="panel"><h2>Sector rotation</h2><div class="table-wrap"><table><thead><tr><th>Sector</th><th>Quadrant</th><th class="r">Rank</th><th class="r">Leadership</th><th class="r">RS ratio</th><th>Stage</th></tr></thead><tbody>
          ${rot.map((s) => `<tr><td><b>${esc(s.sector_name)}</b></td><td>${esc(s.quadrant)}</td><td class="r">${s.current_rank} <span class="muted">(${s.rank_change > 0 ? "+" : ""}${s.rank_change})</span></td><td class="r">${num(s.leadership_score, 1)}</td><td class="r">${num(s.relative_strength_ratio, 1)}</td><td class="muted">${esc(s.lifecycle_stage_summary)}</td></tr>`).join("")}
        </tbody></table></div></div></div>`;
    } catch (e) { box.innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  }

  // ---------- landing: model card ----------
  (async function modelCard() {
    try {
      const r = await api("/models/technical");
      const m = r.holdout.model, b = r.holdout.gbm_baseline;
      $("#model-card").innerHTML = `<div class="panel"><h2>Technical model, out-of-sample</h2><p class="muted">Holdout ${esc(r.holdout_period.first)} to ${esc(r.holdout_period.last)}, ${r.universe_size} stocks. Selected: ${esc(r.selected.model)} on ${esc(r.selected.feature_set)}.</p>
        <table><thead><tr><th></th><th class="r">Hit rate</th><th class="r">IC (t)</th><th class="r">80% band coverage</th></tr></thead><tbody>
        <tr><td>Model</td><td class="r">${pctFrac(m.hit_rate)}</td><td class="r">${num(m.ic_mean, 3)} (${num(m.ic_t, 2)})</td><td class="r">${pctFrac(m.coverage_80)}</td></tr>
        <tr><td>GBM baseline</td><td class="r">${pctFrac(b.hit_rate)}</td><td class="r">${num(b.ic_mean, 3)} (${num(b.ic_t, 2)})</td><td class="r">${pctFrac(b.coverage_80)}</td></tr></tbody></table></div>`;
    } catch (e) {}
  })();

  // Deep link: #SYMBOL[@YYYY-MM-DD][/tab]
  const h = decodeURIComponent(location.hash.slice(1));
  if (h) {
    const [left, tab] = h.split("/");
    const [sym, asof] = left.split("@");
    if (sym) { $("#symbol").value = sym; if (asof) $("#asof").value = asof; runAnalysis(sym, asof || null, false).then(() => tab && state.rr && openTab(tab)); }
  }
})();
