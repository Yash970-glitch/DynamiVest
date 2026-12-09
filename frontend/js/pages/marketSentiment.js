// Market Sentiment workspace: regime diagnostics, transition probabilities, RRG sector rotation,
// forward sector bias, cross-asset spillovers, historical analogues, and stored regime timeline.
import { api, esc, num, pct, cls, fmtDate, ago, h, icon } from "../util.js";

export const title = "Market Sentiment";

function regimeCls(name) {
  const s = String(name || "");
  if (/expansion/i.test(s)) return "up";
  if (/risk-off|bear/i.test(s)) return "down";
  if (/pullback|volatile/i.test(s)) return "warn";
  return "accent";
}

function quadBadge(q) {
  const s = String(q || "");
  const c = /leading/i.test(s) ? "up" : /emerging|improv/i.test(s) ? "accent" : /weak/i.test(s) ? "warn" : "down";
  return `<span class="badge ${c}">${esc(s)}</span>`;
}

function rrgChart(sectors) {
  if (!sectors || !sectors.length) return '<div class="note">No sector rotation data available.</div>';
  const W = 540, H = 310, p = 36;
  const xs = sectors.map((s) => s.relative_strength_ratio ?? 100);
  const ys = sectors.map((s) => s.momentum_acceleration ?? 0);
  const dx = Math.max(2.5, ...xs.map((x) => Math.abs(x - 100))) * 1.18;
  const dy = Math.max(1.5, ...ys.map((y) => Math.abs(y))) * 1.22;
  const X = (v) => p + ((v - (100 - dx)) / (2 * dx)) * (W - p * 2);
  const Y = (v) => p + (1 - (v - (-dy)) / (2 * dy)) * (H - p * 2);
  const cx = X(100), cy = Y(0);
  const col = (q) => (/leading/i.test(q) ? "var(--up)" : /emerging|improv/i.test(q) ? "var(--accent)" : /weak/i.test(q) ? "var(--warn)" : "var(--down)");

  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    <rect x="${cx}" y="${p}" width="${W - p - cx}" height="${cy - p}" fill="var(--up)" opacity=".06"/>
    <rect x="${p}" y="${p}" width="${cx - p}" height="${cy - p}" fill="var(--accent)" opacity=".06"/>
    <rect x="${cx}" y="${cy}" width="${W - p - cx}" height="${H - p - cy}" fill="var(--warn)" opacity=".06"/>
    <rect x="${p}" y="${cy}" width="${cx - p}" height="${H - p - cy}" fill="var(--down)" opacity=".06"/>
    <line x1="${p}" x2="${W - p}" y1="${cy}" y2="${cy}" stroke="var(--border-strong)" stroke-dasharray="4 3"/>
    <line x1="${cx}" x2="${cx}" y1="${p}" y2="${H - p}" stroke="var(--border-strong)" stroke-dasharray="4 3"/>
    <text x="${W - p - 6}" y="${p + 14}" text-anchor="end" class="bx" style="fill:var(--up)">LEADING</text>
    <text x="${p + 6}" y="${p + 14}" text-anchor="start" class="bx" style="fill:var(--accent)">EMERGING</text>
    <text x="${W - p - 6}" y="${H - p - 6}" text-anchor="end" class="bx" style="fill:var(--warn)">WEAKENING</text>
    <text x="${p + 6}" y="${H - p - 6}" text-anchor="start" class="bx" style="fill:var(--down)">LAGGING</text>
    <text x="${W / 2}" y="${H - 8}" text-anchor="middle" class="bx">Relative Strength Ratio vs NIFTY 500 (100 = parity)</text>
    ${sectors.map((s) => {
      const px = X(s.relative_strength_ratio ?? 100), py = Y(s.momentum_acceleration ?? 0), c = col(s.quadrant);
      const short = (s.sector_name || s.sector_symbol || "").replace("NIFTY ", "");
      return `<g data-sym="${esc(s.sector_symbol)}" style="cursor:pointer">
        <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="5.5" fill="${c}" opacity=".85" stroke="var(--panel)" stroke-width="1.5">
          <title>${esc(s.sector_name)} (${esc(s.quadrant)}): RS ${num(s.relative_strength_ratio, 2)}, Mom ${num(s.momentum_acceleration, 2)}, Rank #${s.current_rank}</title>
        </circle>
        <text x="${(px + 8).toFixed(1)}" y="${(py + 3).toFixed(1)}" class="bl" style="font-size:9.5px">${esc(short)}</text>
      </g>`;
    }).join("")}
  </svg>`;
}

function historyTimeline(history, activeDate) {
  if (!history || history.length < 2) return '<div class="note">Only one snapshot stored so far.</div>';
  const W = 760, H = 135, pl = 34, pr = 12, pt = 12, pb = 22;
  const X = (i) => pl + (i / (history.length - 1)) * (W - pl - pr);
  const Y = (v) => pt + (1 - Math.max(0, Math.min(100, v ?? 50)) / 100) * (H - pt - pb);
  const path = (key) => history.map((r, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(r[key]).toFixed(1)}`).join("");
  const activeIdx = history.findIndex((r) => r.data_as_of === activeDate);
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    ${[25, 50, 75].map((v) => `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${pl - 6}" y="${Y(v) + 3}" text-anchor="end" class="bx">${v}</text>`).join("")}
    <path d="${path("health")}" fill="none" stroke="var(--accent)" stroke-width="2"/>
    <path d="${path("trend")}" fill="none" stroke="var(--up)" stroke-width="1.1" opacity=".55"/>
    <path d="${path("breadth")}" fill="none" stroke="var(--warn)" stroke-width="1.1" opacity=".55"/>
    ${activeIdx >= 0 ? `<line x1="${X(activeIdx)}" x2="${X(activeIdx)}" y1="${pt}" y2="${H - pb}" stroke="var(--text)" stroke-dasharray="3 2"/>` : ""}
    ${history.map((r, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(r.health).toFixed(1)}" r="3.5" fill="var(--accent)" opacity="${r.data_as_of === activeDate ? 1 : 0.01}" data-date="${r.data_as_of}" style="cursor:pointer"><title>${fmtDate(r.data_as_of)}: ${esc(r.regime_name)} · Health ${num(r.health, 1)}</title></circle>`).join("")}
    <text x="${pl}" y="${H - 5}" class="bx">${fmtDate(history[0].data_as_of, { day: "numeric", month: "short", year: "2-digit" })}</text>
    <text x="${W - pr}" y="${H - 5}" text-anchor="end" class="bx">${fmtDate(history[history.length - 1].data_as_of, { day: "numeric", month: "short", year: "2-digit" })}</text>
  </svg>`;
}

export async function render(view, params) {
  let activeDate = params[0] || "";
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("market", 'width="16" height="16"')}<b>Market Sentiment &amp; Regime</b><span class="muted" data-asof></span></div>
      <div style="margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <label class="note" for="ms-date">Snapshot</label>
        <select id="ms-date" aria-label="Snapshot date"></select>
        <button class="btn" data-refresh title="Re-run Market Sentiment agent on latest stored data">${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Run latest</button>
      </div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading stored Market Sentiment regime, RRG rotation and cross-asset spillovers…</div></div></div></div>
  </div>`);
  view.append(wrap);

  async function load(refresh = false) {
    const body = wrap.querySelector("[data-body]");
    let data;
    try {
      data = refresh
        ? await api(`/market-hub/refresh${activeDate ? `?as_of_date=${encodeURIComponent(activeDate)}` : ""}`, { method: "POST" })
        : await api(`/market-hub/overview${activeDate ? `?as_of_date=${encodeURIComponent(activeDate)}` : ""}`);
    } catch (e) {
      body.innerHTML = `<div class="err">${esc(e.message)}</div>`;
      return;
    }

    const cur = data.current, o = cur.output || {}, reg = o.market_regime || {}, syn = o.synthesis || {};
    const eb = reg.evidence_breakdown || {}, tp = reg.transition_probabilities || {};
    const rot = o.sector_rotation || [], fwd = o.sector_forward_bias_20d || [];
    const sp = o.cross_asset_spillovers || [], ana = o.historical_analogues || [];
    const hist = data.history || [];
    activeDate = cur.data_as_of;

    wrap.querySelector("[data-asof]").textContent = `· ${fmtDate(cur.data_as_of)} · ${hist.length} stored snapshots`;
    const sel = wrap.querySelector("#ms-date");
    sel.innerHTML = [...hist].reverse().map((r) => `<option value="${esc(r.data_as_of)}" ${r.data_as_of === cur.data_as_of ? "selected" : ""}>${fmtDate(r.data_as_of)} · ${esc(r.regime_name || "")} (${num(r.health, 0)})</option>`).join("");

    const pillars = [
      ["Trend", reg.trend_score, "var(--accent)"],
      ["Breadth", reg.breadth_score, "var(--accent-2)"],
      ["Volatility health", reg.volatility_score, "var(--up)"],
      ["Macro stress", reg.macro_stress_score, "var(--down)"],
    ];
    const tpEntries = Object.entries(tp).sort((a, b) => b[1] - a[1]);

    body.innerHTML = `<div class="grid">
      <section class="panel verdict" style="grid-template-columns:minmax(0,1.35fr) minmax(0,1fr)">
        <div class="vleft">
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <span class="badge ${regimeCls(reg.regime_name)}">${esc(reg.regime_name || "—")}</span>
            <span class="badge accent">${esc(syn.primary_regime_bias || "—")}</span>
            <span class="badge">Confidence ${reg.regime_confidence != null ? num(reg.regime_confidence * 100, 0) + "%" : "—"}</span>
            <span class="badge">Connectedness ${num(o.system_connectedness_pct, 1)}%</span>
          </div>
          <h3 style="margin:8px 0 6px">${esc(syn.headline_verdict || "Market Regime Synthesis")}</h3>
          <p class="muted">${esc(reg.regime_characteristics_summary || "")}</p>
          <div class="chips" style="margin-top:8px">
            ${(syn.current_leaders || []).map((s) => `<span class="badge up">Leader: ${esc(s)}</span>`).join("")}
            ${(syn.emerging_leaders || []).map((s) => `<span class="badge accent">Emerging: ${esc(s)}</span>`).join("")}
            ${(syn.vulnerable_sectors || []).map((s) => `<span class="badge down">Vulnerable: ${esc(s)}</span>`).join("")}
          </div>
          <div class="note" style="margin-top:8px">Analysis #${cur.analysis_id} · data as of ${fmtDate(cur.data_as_of)} · run ${ago(cur.analysis_timestamp)}</div>
        </div>
        <div class="vscores">
          <div style="text-align:center;background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius);padding:14px 10px">
            <div class="bignum ${reg.overall_market_health >= 65 ? "up" : reg.overall_market_health >= 45 ? "" : "down"}">${num(reg.overall_market_health, 1)}</div>
            <div class="note">Market health / 100</div>
          </div>
          <div class="vbars">
            ${pillars.map(([k, v, c]) => `<div class="bar-row"><span class="muted">${k}</span><div class="track"><div class="fill" style="width:${v ?? 0}%;background:${c}"></div></div><span class="n mono">${num(v, 0)}</span></div>`).join("")}
          </div>
        </div>
      </section>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Regime evidence &amp; feature store</h3><span class="asof">As of ${fmtDate(cur.data_as_of)}</span></div>
          <div class="panel-b">
            <div class="mgrid" style="margin-top:0">
              <div><span>NIFTY 50 close</span><b class="mono">${num(eb.nifty_close)}</b></div>
              <div><span>NIFTY EMA 50 / 200</span><b class="mono">${num(eb.nifty_ema_50, 0)} / ${num(eb.nifty_ema_200, 0)}</b></div>
              <div><span>India VIX</span><b class="mono">${num(eb.india_vix, 2)}</b></div>
              <div><span>20D realized vol</span><b class="mono">${eb.realized_vol_20d_annualized == null ? "—" : num(eb.realized_vol_20d_annualized, 1) + "%"}</b></div>
              <div><span>Sectors &gt; 50 EMA</span><b class="mono">${eb.sectors_above_50ema_pct == null ? "—" : num(eb.sectors_above_50ema_pct, 1) + "%"}</b></div>
              <div><span>Sectors +20D</span><b class="mono">${eb.sectors_positive_20d_pct == null ? "—" : num(eb.sectors_positive_20d_pct, 1) + "%"}</b></div>
              <div><span>USD/INR 20D</span><b class="mono ${cls(-(eb.usdinr_20d_return_pct ?? 0))}">${pct(eb.usdinr_20d_return_pct, 2)}</b></div>
              <div><span>Crude Oil 20D</span><b class="mono">${pct(eb.crude_oil_20d_return_pct, 2)}</b></div>
            </div>
            <h4 class="sub">Regime transition probabilities</h4>
            <div class="vbars">${tpEntries.map(([k, v]) => `<div class="bar-row" style="grid-template-columns:195px 1fr 48px"><span class="muted">${esc(k)}</span><div class="track"><div class="fill" style="width:${(v * 100).toFixed(1)}%;background:var(--accent)"></div></div><span class="n mono">${num(v * 100, 0)}%</span></div>`).join("")}</div>
          </div></section>

        <section class="panel"><div class="panel-h"><h3>Executive narrative, watchpoints &amp; invalidation</h3></div>
          <div class="panel-b">
            <div class="kv" style="margin-top:0">
              <span class="k">Trend assessment</span><span class="v" style="text-align:right;font-weight:500">${esc(syn.market_trend_assessment || "—")}</span>
              <span class="k">Breadth evaluation</span><span class="v" style="text-align:right;font-weight:500">${esc(syn.market_breadth_evaluation || "—")}</span>
              <span class="k">Macro transmission</span><span class="v" style="text-align:right;font-weight:500">${esc(syn.macro_transmission_summary || "—")}</span>
            </div>
            ${(syn.key_cross_asset_watchpoints || []).length ? `<h4 class="sub">Cross-asset watchpoints</h4><ul class="sigs">${syn.key_cross_asset_watchpoints.map((w) => `<li class="neu">${esc(w)}</li>`).join("")}</ul>` : ""}
            ${(syn.regime_invalidation_triggers || []).length ? `<h4 class="sub">Regime invalidation triggers</h4><ul class="sigs">${syn.regime_invalidation_triggers.map((w) => `<li class="neg">${esc(w)}</li>`).join("")}</ul>` : ""}
          </div></section>
      </div>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Relative Rotation Graph (RRG)</h3><span class="asof">Click a sector to open chart</span></div>
          <div class="panel-b" data-rrg>${rrgChart(rot)}</div></section>

        <section class="panel"><div class="panel-h"><h3>Sector rotation &amp; 20D forward bias</h3><span class="asof">${rot.length} sectors</span></div>
          <div class="fscroll" style="max-height:360px;overflow:auto"><table class="t dense"><thead><tr><th>#</th><th>Sector</th><th>Quadrant</th><th class="r">Lead</th><th class="r">RS</th><th class="r">ΔRank</th><th class="r">20D Win%</th><th class="r">Exp Excess</th></tr></thead><tbody>
            ${rot.map((s) => {
              const fb = fwd.find((f) => f.sector_symbol === s.sector_symbol) || {};
              return `<tr data-sym="${esc(s.sector_symbol)}"><td class="muted mono">${s.current_rank}</td><td><b>${esc(s.sector_name)}</b></td><td>${quadBadge(s.quadrant)}</td>
                <td class="r mono">${num(s.leadership_score, 1)}</td><td class="r mono">${num(s.relative_strength_ratio, 1)}</td>
                <td class="r mono ${cls(s.rank_change)}">${s.rank_change > 0 ? "+" : ""}${s.rank_change ?? "—"}</td>
                <td class="r mono">${fb.historical_win_rate_pct != null ? num(fb.historical_win_rate_pct, 0) + "%" : "—"}</td>
                <td class="r mono ${cls(fb.expected_excess_return_pct)}">${pct(fb.expected_excess_return_pct, 2)}</td></tr>`;
            }).join("")}
          </tbody></table></div></section>
      </div>

      <section class="panel"><div class="panel-h"><h3>Cross-asset spillovers &amp; lead-lag transmission</h3><span class="asof">System connectedness: ${num(o.system_connectedness_pct, 1)}% · ${sp.length} pairs</span></div>
        <div class="fscroll" style="max-height:340px;overflow:auto"><table class="t dense"><thead><tr><th>Pair</th><th>Strength</th><th class="r">Corr 20D</th><th class="r">Corr 60D</th><th class="r">Corr 252D</th><th>Status</th><th>Lead-lag</th><th>Role</th></tr></thead><tbody>
          ${sp.map((x) => `<tr><td><b>${esc(x.asset_pair)}</b><div class="muted sub1" style="max-width:260px" title="${esc(x.economic_rationale)}">${esc(x.economic_rationale)}</div></td>
            <td><span class="badge ${x.is_statistically_significant ? "accent" : ""}">${esc(x.relationship_strength)}</span></td>
            <td class="r mono ${cls(x.correlation_20d)}">${num(x.correlation_20d, 2)}</td>
            <td class="r mono ${cls(x.correlation_60d)}">${num(x.correlation_60d, 2)}</td>
            <td class="r mono ${cls(x.correlation_252d)}">${num(x.correlation_252d, 2)}</td>
            <td>${esc(x.correlation_status)}${x.is_relationship_reversal ? ' <span class="badge warn">reversal</span>' : ""}</td>
            <td class="muted">${esc(x.lead_lag_summary || `${x.optimal_lag_days}d`)}</td>
            <td><span class="badge">${esc(x.transmission_role)}</span></td></tr>`).join("") || '<tr><td colspan="8" class="muted">No spillover pairs stored.</td></tr>'}
        </tbody></table></div></section>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Historical multi-asset analogues</h3><span class="asof">Subsequent NIFTY returns</span></div>
          <div class="fscroll"><table class="t dense"><thead><tr><th>#</th><th>Date</th><th class="r">Sim.</th><th class="r">+5D</th><th class="r">+20D</th><th class="r">+60D</th><th>Outperformers</th></tr></thead><tbody>
            ${ana.map((a) => `<tr title="${esc(a.historical_context_summary || "")}">
              <td class="mono muted">${a.match_rank}</td><td><b>${fmtDate(a.historical_date)}</b><div class="muted sub1" style="max-width:220px">${esc(a.key_historical_takeaway || a.historical_context_summary || "")}</div></td>
              <td class="r mono">${num(a.similarity_pct, 1)}%</td>
              <td class="r mono ${cls(a.subsequent_market_return_5d)}">${pct(a.subsequent_market_return_5d, 2)}</td>
              <td class="r mono ${cls(a.subsequent_market_return_20d)}">${pct(a.subsequent_market_return_20d, 2)}</td>
              <td class="r mono ${cls(a.subsequent_market_return_60d)}">${pct(a.subsequent_market_return_60d, 2)}</td>
              <td>${(a.top_outperforming_sectors_20d || []).slice(0, 3).map((s) => `<span class="tag">${esc(s)}</span>`).join("")}</td></tr>`).join("") || '<tr><td colspan="7" class="muted">No historical analogues stored.</td></tr>'}
          </tbody></table></div></section>

        <section class="panel"><div class="panel-h"><h3>Stored market health timeline</h3><span class="asof">Blue = Health · Green = Trend · Amber = Breadth · click a point</span></div>
          <div class="panel-b" data-timeline>${historyTimeline(hist, cur.data_as_of)}</div></section>
      </div>
    </div>`;

    body.querySelectorAll("[data-sym]").forEach((el) => el.addEventListener("click", () => { location.hash = `#/indices/${encodeURIComponent(el.dataset.sym)}`; }));
    body.querySelectorAll("[data-date]").forEach((el) => el.addEventListener("click", () => { activeDate = el.dataset.date; load(); }));
  }

  wrap.querySelector("#ms-date").addEventListener("change", (e) => { activeDate = e.target.value; load(); });
  wrap.querySelector("[data-refresh]").addEventListener("click", async (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "Running…";
    await load(true);
    b.disabled = false; b.innerHTML = `${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Run latest`;
  });

  await load();
}
