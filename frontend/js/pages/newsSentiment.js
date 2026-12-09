// News & Sentiment workspace: decision-ready catalyst feed, News-vs-Price alignment,
// impact drivers with rationale, deduplicated weighted stories, relative behaviour, and event studies.
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon } from "../util.js";

export const title = (params) => (params[0] ? `${params[0].toUpperCase()} · News & Sentiment` : "News & Sentiment");

const go = (sym) => (location.hash = `#/m/news-sentiment${sym ? "/" + encodeURIComponent(sym) : ""}`);
const safeUrl = (u) => (typeof u === "string" && /^https?:\/\//i.test(u) ? u : null);

function dirBadge(dir) {
  const d = String(dir || "NEUTRAL").toUpperCase();
  const c = d.includes("POSITIVE") ? "up" : d.includes("NEGATIVE") ? "down" : d === "MIXED" ? "warn" : "";
  return `<span class="badge ${c}">${esc(d.replace(/_/g, " "))}</span>`;
}

function alignBadge(a) {
  if (a === "aligned") return '<span class="badge up" title="Price moved in the same direction as news impact">Aligned</span>';
  if (a === "divergent") return '<span class="badge warn" title="Price moved opposite to news tone (priced in / contrarian)">Divergent</span>';
  if (a === "muted") return '<span class="badge" title="Price reaction muted despite directional news">Muted</span>';
  return '<span class="badge">Neutral</span>';
}

function stockSearch(placeholder = "Search any company for News & Sentiment decision dossier") {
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

function dailyToneChart(rows) {
  if (!rows || !rows.length) return '<div class="note">No daily news items in this window.</div>';
  const W = 580, H = 155, pl = 38, pr = 12, pb = 22, pt = 12;
  const maxC = Math.max(...rows.map((r) => r.count || 0), 1);
  const bw = (W - pl - pr) / rows.length;
  const Yc = (v) => pt + (1 - v / maxC) * (H - pb - pt);
  const Ys = (v) => pt + (1 - ((v ?? 0) + 0.5)) * (H - pb - pt);
  const bars = rows.map((r, i) => {
    const x = pl + i * bw + 1, w = Math.max(1.5, bw - 2), y = Yc(r.count);
    const col = (r.mean_sentiment ?? 0) > 0.03 ? "var(--up)" : (r.mean_sentiment ?? 0) < -0.03 ? "var(--down)" : "var(--accent)";
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${(H - pb - y).toFixed(1)}" rx="1.5" fill="${col}" opacity=".55"><title>${fmtDate(r.date)}: ${num(r.count, 0)} items · tone ${num(r.mean_sentiment, 3)} (${r.positive}+ / ${r.negative}-)</title></rect>`;
  }).join("");
  const pts = rows.filter((r) => r.mean_sentiment != null).map((r, i) => {
    const idx = rows.indexOf(r);
    return `${i ? "L" : "M"}${(pl + idx * bw + bw / 2).toFixed(1)},${Ys(Math.max(-0.5, Math.min(0.5, r.mean_sentiment))).toFixed(1)}`;
  }).join("");
  const lbl = (i) => rows[i] ? `<text x="${(pl + i * bw + bw / 2).toFixed(1)}" y="${H - 5}" text-anchor="middle" class="bx">${fmtDate(rows[i].date, { day: "numeric", month: "short" })}</text>` : "";
  return `<svg class="fbars" viewBox="0 0 ${W} ${H}">
    <line x1="${pl}" x2="${W - pr}" y1="${Ys(0)}" y2="${Ys(0)}" stroke="var(--border-strong)" stroke-dasharray="3 3"/>
    <text x="${pl - 6}" y="${pt + 6}" text-anchor="end" class="bx">${num(maxC, 0)}</text>
    <text x="${pl - 6}" y="${H - pb}" text-anchor="end" class="bx">0</text>
    ${bars}${pts ? `<path d="${pts}" fill="none" stroke="var(--text)" stroke-width="1.6"/>` : ""}${lbl(0)}${lbl(Math.floor(rows.length / 2))}${lbl(rows.length - 1)}
  </svg>`;
}

function carCell(c) {
  if (!c || !c.n) return '<span class="muted">—</span>';
  const sig = Math.abs(c.t_stat || 0) >= 2;
  return `<span class="mono ${cls(c.mean_pct)}">${sig ? "<b>" : ""}${pct(c.mean_pct, 2)}${sig ? "</b>" : ""}</span> <span class="muted" style="font-size:11px">(${c.share_positive != null ? Math.round(c.share_positive * 100) + "%+ · " : ""}t ${c.t_stat ?? "—"}, n ${num(c.n, 0)})</span>`;
}

// ------------------------------------------------------------------ universe overview
async function overview(view) {
  let days = 30, toneFilter = "all", etFilter = "all";
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("sentiment", 'width="16" height="16"')}<b>News &amp; Sentiment</b><span class="muted" data-asof></span></div>
      <div class="seg" data-days>${[7, 30, 90].map((d) => `<button data-d="${d}" class="${d === days ? "on" : ""}">${d}D</button>`).join("")}</div>
      <div data-search style="flex:1;max-width:440px;margin-left:auto"></div>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading actionable catalysts, agent impact scores, and event study validation…</div></div></div></div>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(stockSearch());

  async function load() {
    const body = wrap.querySelector("[data-body]");
    body.innerHTML = '<div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading News &amp; Sentiment decision matrix…</div></div></div>';
    let d;
    try { d = await cached(`/news-hub/overview?days=${days}`, 120_000); }
    catch (e) { body.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

    wrap.querySelector("[data-asof]").textContent = `· ${num(d.totals.news_items, 0)} items · latest ${fmtDate(d.latest_published_at, { day: "numeric", month: "short", year: "numeric" })}`;
    const es = d.event_study || {}, sv = es.sentiment_validation || {};
    const feed = d.actionable_feed || [];
    const feedTypes = [...new Set(feed.map((f) => f.event_type).filter(Boolean))];

    const paintFeed = () => {
      const list = feed.filter((f) => {
        if (toneFilter === "pos" && !(f.sentiment > 0.05)) return false;
        if (toneFilter === "neg" && !(f.sentiment < -0.05)) return false;
        if (etFilter !== "all" && f.event_type !== etFilter) return false;
        return true;
      });
      body.querySelector("[data-feed]").innerHTML = list.length ? `<table class="t dense"><thead><tr><th>Date</th><th>Company</th><th>Type</th><th>Headline &amp; score driver</th><th class="r">Tone</th></tr></thead><tbody>
        ${list.map((f) => {
          const u = safeUrl(f.url);
          return `<tr ${f.symbol ? `data-go="${esc(f.symbol)}"` : ""}>
            <td class="muted">${fmtDate(f.published_at, { day: "numeric", month: "short" })}</td>
            <td>${f.symbol ? `<b>${esc(f.symbol)}</b><div class="muted sub1">${esc(f.source)}</div>` : `<span class="muted">${esc(f.source)}</span>`}</td>
            <td><span class="badge ${f.sentiment > 0.15 ? "up" : f.sentiment < -0.15 ? "down" : ""}">${esc((f.event_type || "general").replace(/_/g, " "))}</span></td>
            <td style="white-space:normal;min-width:260px">${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">${esc(f.title)}</a>` : esc(f.title)}
              ${f.rationale ? `<div class="muted" style="font-size:11px">Driver: <i>"${esc(f.rationale)}"</i></div>` : ""}</td>
            <td class="r mono ${cls(f.sentiment)}"><b>${f.sentiment == null ? "—" : (f.sentiment > 0 ? "+" : "") + num(f.sentiment, 2)}</b></td>
          </tr>`;
        }).join("")}</tbody></table>` : '<div class="panel-b muted">No actionable catalysts match this filter.</div>';
    };

    body.innerHTML = `<div class="grid">
      <section class="panel"><div class="panel-h"><h3>Decision calibration: does news tone move prices?</h3><span class="asof">Measured across ${num(es.events, 0)} historical event clusters</span></div>
        <div class="stats" style="border-top:0">
          <div><div class="k">Direction agreement (Day 0–1)</div><div class="v">${sv.direction_agreement != null ? num(sv.direction_agreement * 100, 1) + "%" : "—"}</div></div>
          <div><div class="k">Rank correlation (Spearman)</div><div class="v">${sv.spearman != null ? num(sv.spearman, 3) : "—"}</div></div>
          <div><div class="k">Actionable catalysts (${d.window_days}D)</div><div class="v">${num(feed.length, 0)}</div></div>
          <div><div class="k">Agent-covered companies</div><div class="v">${num(d.totals.agent_companies, 0)}</div></div>
          <div><div class="k">Precomputed CAR returns</div><div class="v">${num(d.totals.event_returns, 0)}</div></div>
          <div><div class="k">Validation takeaway</div><div class="v" style="font-size:12px;font-weight:600">${esc(sv.interpretation || sv.note || "—")}</div></div>
        </div></section>

      <section class="panel"><div class="panel-h"><h3>News &amp; Sentiment agent decision matrix</h3><span class="asof">${d.covered_companies.length} companies · News impact vs Price move · click row to open dossier</span></div>
        <div class="fscroll" style="max-height:420px;overflow:auto"><table class="t dense"><thead><tr><th>Company</th><th>Signal</th><th class="r">Impact</th><th class="r">Tone</th><th class="r">1D / 5D Price</th><th>News vs Price</th><th>Top Catalyst Driver</th><th class="r">As of</th></tr></thead><tbody>
          ${d.covered_companies.map((c) => `<tr data-go="${esc(c.symbol)}">
            <td><b>${esc(c.symbol)}</b><div class="muted sub1">${esc(c.sector || c.company_name || "")}</div></td>
            <td>${dirBadge(c.dominant_direction)}</td>
            <td class="r mono ${cls(c.net_financial_impact_score)}"><b>${c.net_financial_impact_score == null ? "—" : (c.net_financial_impact_score > 0 ? "+" : "") + num(c.net_financial_impact_score, 0)}</b></td>
            <td class="r mono ${cls(c.multi_source_score ?? c.average_article_sentiment)}">${num(c.multi_source_score ?? c.average_article_sentiment, 2)}</td>
            <td class="r mono"><span class="${cls(c.ret_1d_pct)}">${pct(c.ret_1d_pct, 1)}</span> / <span class="${cls(c.ret_5d_pct)}">${pct(c.ret_5d_pct, 1)}</span></td>
            <td>${alignBadge(c.price_alignment)}</td>
            <td style="white-space:normal;max-width:360px"><div style="font-size:12px;line-height:1.35">${esc(c.top_driver || "—")}</div>
              ${c.top_rationale ? `<span class="muted" style="font-size:10.5px">Driver keyword: "${esc(c.top_rationale)}"</span>` : ""}</td>
            <td class="r muted">${fmtDate(c.data_as_of, { day: "numeric", month: "short" })}</td>
          </tr>`).join("") || '<tr><td colspan="8" class="muted">No stored News agent analyses yet.</td></tr>'}
        </tbody></table></div></section>

      <div class="grid two">
        <section class="panel">
          <div class="panel-h"><h3>Actionable catalyst feed (routine disclosures excluded)</h3>
            <div class="seg" style="margin-left:auto" data-tone>
              <button data-t="all" class="on">All</button>
              <button data-t="pos">Bullish</button>
              <button data-t="neg">Bearish</button>
            </div>
          </div>
          <div class="panel-b" style="padding:8px 12px;border-bottom:1px solid var(--border)">
            <div class="chips" data-etchips>
              <button class="chip on" data-et="all">All types</button>
              ${feedTypes.map((et) => `<button class="chip" data-et="${esc(et)}">${esc(et.replace(/_/g, " "))}</button>`).join("")}
            </div>
          </div>
          <div class="fscroll" style="max-height:420px;overflow:auto" data-feed></div>
        </section>

        <section class="panel"><div class="panel-h"><h3>Which catalysts actually move prices? (Event study)</h3><span class="asof">Abnormal return vs NIFTY 500 · bold = |t| ≥ 2</span></div>
          <div class="fscroll"><table class="t dense"><thead><tr><th>Event type</th><th>CAR [0,1]</th><th>CAR [0,5]</th><th>CAR [0,20]</th></tr></thead><tbody>
            ${(es.by_event_type || []).map((g) => `<tr><td><b>${esc(g.group.replace(/_/g, " "))}</b></td><td>${carCell(g.car_0_1)}</td><td>${carCell(g.car_0_5)}</td><td>${carCell(g.car_0_20)}</td></tr>`).join("")}
          </tbody></table></div>
          <div class="panel-h" style="border-top:1px solid var(--border)"><h3>Abnormal return by lexicon sentiment</h3></div>
          <div class="fscroll"><table class="t dense"><thead><tr><th>Sentiment</th><th>CAR [0,1]</th><th>CAR [0,5]</th><th>CAR [0,20]</th></tr></thead><tbody>
            ${(es.by_sentiment || []).map((g) => `<tr><td><b>${esc(g.group)}</b></td><td>${carCell(g.car_0_1)}</td><td>${carCell(g.car_0_5)}</td><td>${carCell(g.car_0_20)}</td></tr>`).join("")}
          </tbody></table></div>
        </section>
      </div>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Most active companies in actionable news (${d.window_days}D)</h3><span class="asof">Excludes routine meeting disclosures</span></div>
          <div class="fscroll" style="max-height:340px;overflow:auto"><table class="t dense"><thead><tr><th>Company</th><th class="r">Stories</th><th class="r">Catalysts</th><th class="r">Pos / Neg</th><th class="r">Mean tone</th><th class="r">Latest</th></tr></thead><tbody>
            ${d.top_companies.map((c) => `<tr data-go="${esc(c.symbol)}"><td><b>${esc(c.symbol)}</b><div class="muted sub1">${esc(c.company_name || "")}</div></td>
              <td class="r mono">${num(c.items, 0)}</td><td class="r mono">${num(c.catalysts, 0)}</td>
              <td class="r mono"><span class="up">${c.positive}</span> / <span class="down">${c.negative}</span></td>
              <td class="r mono ${cls(c.mean_sentiment)}">${num(c.mean_sentiment, 3)}</td><td class="r muted">${ago(c.latest_at)}</td></tr>`).join("")}
          </tbody></table></div></section>

        <section class="panel"><div class="panel-h"><h3>Daily volume &amp; tone (${d.window_days}D)</h3></div>
          <div class="panel-b">${dailyToneChart(d.daily_tone)}
            <h4 class="sub">Sources</h4>
            <table class="t dense"><thead><tr><th>Source</th><th class="r">Items</th><th class="r">+ / −</th><th class="r">Mean tone</th></tr></thead><tbody>
              ${d.by_source.map((s) => `<tr><td>${esc(s.source)}</td><td class="r mono">${num(s.count, 0)}</td><td class="r mono"><span class="up">${s.positive}</span> / <span class="down">${s.negative}</span></td><td class="r mono ${cls(s.mean_sentiment)}">${num(s.mean_sentiment, 3)}</td></tr>`).join("")}
            </tbody></table>
          </div></section>
      </div>
    </div>`;

    paintFeed();
    body.addEventListener("click", (e) => {
      const tb = e.target.closest("[data-t]");
      if (tb) { toneFilter = tb.dataset.t; body.querySelectorAll("[data-t]").forEach((x) => x.classList.toggle("on", x === tb)); paintFeed(); return; }
      const eb = e.target.closest("[data-et]");
      if (eb) { etFilter = eb.dataset.et; body.querySelectorAll("[data-et]").forEach((x) => x.classList.toggle("on", x === eb)); paintFeed(); return; }
      const tr = e.target.closest("[data-go]");
      if (tr && tr.dataset.go) go(tr.dataset.go);
    });
  }

  wrap.querySelector("[data-days]").addEventListener("click", (e) => {
    const b = e.target.closest("[data-d]"); if (!b) return;
    days = +b.dataset.d;
    wrap.querySelectorAll("[data-d]").forEach((x) => x.classList.toggle("on", x === b));
    load();
  });

  await load();
}

// ------------------------------------------------------------------ company dossier
async function companyView(view, sym) {
  const wrap = h(`<div class="ws">
    <div class="ws-bar">
      <div class="ws-title">${icon("sentiment", 'width="16" height="16"')}<b>${esc(sym)}</b><span class="muted">News &amp; Sentiment Decision Dossier</span></div>
      <div data-search style="width:260px;margin-left:auto"></div>
      <button class="btn" data-refresh title="Fetch live Google News, NSE filings & GDELT and re-score">${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Refresh live news</button>
      <a class="btn" href="#/m/news-sentiment">All coverage</a>
    </div>
    <div data-body><div class="panel"><div class="panel-b"><div class="loadrow"><span class="spin"></span> Loading News decision dossier, weighted stories, price alignment &amp; event study for ${esc(sym)}…</div></div></div></div>
  </div>`);
  view.append(wrap);
  wrap.querySelector("[data-search]").append(stockSearch("Switch company"));

  async function paint() {
    const body = wrap.querySelector("[data-body]");
    let d;
    try { d = await api(`/news-hub/company/${encodeURIComponent(sym)}`); }
    catch (e) { body.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }

    const c = d.company, ag = d.agent, out = (ag && ag.output) || {};
    const ms = (out.multi_source_sentiment && out.multi_source_sentiment.stories != null) ? out.multi_source_sentiment : (d.live_multi_source || {});
    const rb = d.relative_behaviour || out.relative_behaviour || {};
    const pc = d.price_context || {};
    const es = d.event_study || {}, sv = d.universe_validation || {};
    const reasons = out.impact_reasons || [];
    const topStories = ms.top_stories || [];
    const events = out.catalyst_events || [];
    const impact = out.net_financial_impact_score;
    const niftyRel = rb["NIFTY 50"] || Object.values(rb)[0] || {};
    const rsPct = niftyRel.relative_strength_pct || {}, abn = niftyRel.abnormal_return_pct || {};

    const posStudy = (es.by_sentiment || []).find((x) => x.group === "positive");
    const negStudy = (es.by_sentiment || []).find((x) => x.group === "negative");

    let itemMode = "actionable", eventTypeFilter = "all";
    const eventTypes = [...new Set(d.stored_items.map((x) => x.event_type).filter((x) => x && x !== "meeting_disclosure"))];

    const renderItems = () => {
      const list = d.stored_items.filter((it) => {
        if (itemMode === "actionable" && (it.event_type === "meeting_disclosure" || (it.event_type === "general" && Math.abs(it.sentiment || 0) < 0.15))) return false;
        if (itemMode === "filings" && it.source !== "nse_announcement") return false;
        if (itemMode === "headlines" && it.source === "nse_announcement") return false;
        if (eventTypeFilter !== "all" && it.event_type !== eventTypeFilter) return false;
        return true;
      });
      return list.length ? `<table class="t dense"><thead><tr><th>Date</th><th>Source</th><th>Type</th><th>Headline &amp; score driver</th><th class="r">Tone</th></tr></thead><tbody>
        ${list.map((it) => {
          const u = safeUrl(it.url);
          return `<tr><td class="muted">${fmtDate(it.published_at, { day: "numeric", month: "short", year: "2-digit" })}</td>
            <td><span class="badge">${esc(it.source)}</span></td>
            <td><span class="badge ${it.sentiment > 0.15 ? "up" : it.sentiment < -0.15 ? "down" : ""}">${esc((it.event_type || "general").replace(/_/g, " "))}</span></td>
            <td style="white-space:normal;min-width:260px">${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(it.title)}</a>` : esc(it.title)}
              ${it.rationale ? `<div class="muted" style="font-size:11px">Driver: <i>"${esc(it.rationale)}"</i></div>` : ""}</td>
            <td class="r mono ${cls(it.sentiment)}"><b>${it.sentiment == null ? "—" : (it.sentiment > 0 ? "+" : "") + num(it.sentiment, 2)}</b></td></tr>`;
        }).join("")}</tbody></table>` : '<div class="panel-b muted">No stored items match this filter. Try "All" to include routine meeting disclosures.</div>';
    };

    const align = impact != null && pc.ret_1d_pct != null
      ? ((impact > 10 && pc.ret_1d_pct > 0.5) || (impact < -10 && pc.ret_1d_pct < -0.5) ? "aligned"
        : (impact > 10 && pc.ret_1d_pct < -0.5) || (impact < -10 && pc.ret_1d_pct > 0.5) ? "divergent" : "muted")
      : "neutral";

    body.innerHTML = `<div class="grid">
      <section class="panel">
        <div class="panel-h">
          <h3>${esc(c.name)} <span class="badge">${esc(c.symbol)}</span></h3>
          ${ag ? dirBadge(out.dominant_direction) : dirBadge(ms.label)}
          ${alignBadge(align)}
          <span class="asof"><a href="#/m/fundamental/${encodeURIComponent(c.symbol)}">Fundamentals</a> · <a href="#/m/technical/${encodeURIComponent(c.symbol)}">Technical</a> · <a href="#/m/risk-reward/${encodeURIComponent(c.symbol)}">Risk &amp; Reward</a></span>
        </div>
        <div class="panel-b">
          <div class="grid three">
            <div style="background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius);padding:12px">
              <div class="sp-k">1. News &amp; Sentiment signal</div>
              <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:6px">
                <span class="bignum ${cls(impact ?? ms.score)}">${impact != null ? (impact > 0 ? "+" : "") + num(impact, 0) : num(ms.score, 2)}</span>
                <span class="muted">${impact != null ? "/ 100 net impact" : "weighted score (−1..+1)"}</span>
              </div>
              <div class="kv" style="margin-top:0">
                <span class="k">30D weighted tone (${ms.stories ?? 0} clusters / ${ms.items ?? 0} items)</span><span class="v mono ${cls(ms.score)}">${num(ms.score, 2)} (${esc(ms.label || "—")})</span>
                <span class="k">Agent confidence</span><span class="v mono">${out.confidence != null ? num(out.confidence * 100, 0) + "%" : "—"}</span>
                <span class="k">Catalyst mix</span><span class="v">${Object.entries(ms.by_event_type || {}).filter(([k]) => k !== "general" && k !== "meeting_disclosure").slice(0, 3).map(([k, v]) => `${k.replace(/_/g, " ")} (${v})`).join(", ") || "general news"}</span>
              </div>
            </div>

            <div style="background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius);padding:12px">
              <div class="sp-k">2. Price reaction vs News tone</div>
              <div style="display:flex;align-items:baseline;gap:10px;margin-bottom:6px">
                <span class="bignum">${pc.last_close != null ? "₹" + num(pc.last_close) : "—"}</span>
                <span class="mono ${cls(pc.ret_1d_pct)}">${pct(pc.ret_1d_pct, 2)} (1D)</span>
              </div>
              <div class="kv" style="margin-top:0">
                <span class="k">5D / 20D price move</span><span class="v mono"><span class="${cls(pc.ret_5d_pct)}">${pct(pc.ret_5d_pct, 1)}</span> / <span class="${cls(pc.ret_20d_pct)}">${pct(pc.ret_20d_pct, 1)}</span></span>
                <span class="k">Abnormal return vs NIFTY (21D / 63D)</span><span class="v mono"><span class="${cls(abn.last_21)}">${pct(abn.last_21, 1)}</span> / <span class="${cls(abn.last_63)}">${pct(abn.last_63, 1)}</span></span>
                <span class="k">Rel. strength vs NIFTY (3M / 12M)</span><span class="v mono"><span class="${cls(rsPct["3m"])}">${pct(rsPct["3m"], 1)}</span> / <span class="${cls(rsPct["12m"])}">${pct(rsPct["12m"], 1)}</span></span>
              </div>
            </div>

            <div style="background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius);padding:12px">
              <div class="sp-k">3. Does news move ${esc(c.symbol)}? (Historical CAR)</div>
              <div class="kv" style="margin-top:0">
                <span class="k">Positive news (CAR 0–5D)</span><span class="v">${posStudy ? carCell(posStudy.car_0_5) : '<span class="muted">&lt; 3 events</span>'}</span>
                <span class="k">Negative news (CAR 0–5D)</span><span class="v">${negStudy ? carCell(negStudy.car_0_5) : '<span class="muted">&lt; 3 events</span>'}</span>
                <span class="k">Total measured events</span><span class="v mono">${num(es.events, 0)}</span>
                <span class="k">Market-wide sentiment validity</span><span class="v">${sv.direction_agreement != null ? `${num(sv.direction_agreement * 100, 0)}% agree` : "—"}</span>
              </div>
              <p class="note" style="margin:6px 0 0">${esc(sv.interpretation || "")}</p>
            </div>
          </div>
          ${out.catalyst_summary ? `<p style="margin:10px 0 0;color:var(--text-2)">${esc(out.catalyst_summary)}${ag ? ` <span class="note">· as of ${fmtDate(ag.data_as_of)} (${ago(ag.analysis_timestamp)})</span>` : ""}</p>` : ""}
        </div>
      </section>

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Top deduplicated stories &amp; scoring drivers</h3><span class="asof">Weighted by recency &amp; source reliability</span></div>
          <div class="fscroll" style="max-height:380px;overflow:auto">
            ${topStories.length ? `<table class="t dense"><thead><tr><th>Date</th><th>Headline &amp; driver</th><th>Type</th><th class="r">Tone</th><th class="r">Wt</th></tr></thead><tbody>
              ${topStories.map((t) => {
                const u = safeUrl(t.url);
                return `<tr><td class="muted">${fmtDate(t.published_at, { day: "numeric", month: "short" })}</td>
                  <td style="white-space:normal;min-width:240px">${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(t.title)}</a>` : esc(t.title)}
                    ${t.duplicates > 1 ? ` <span class="badge">${t.duplicates} outlets</span>` : ""}
                    <div class="muted" style="font-size:11px">${(t.sources || [t.source]).map(esc).join(", ")}${t.rationale ? ` · driver: <i>"${esc(t.rationale)}"</i>` : ""}</div></td>
                  <td><span class="badge ${t.sentiment > 0.15 ? "up" : t.sentiment < -0.15 ? "down" : ""}">${esc((t.event_type || "general").replace(/_/g, " "))}</span></td>
                  <td class="r mono ${cls(t.sentiment)}"><b>${t.sentiment > 0 ? "+" : ""}${num(t.sentiment, 2)}</b></td>
                  <td class="r mono muted">${num(t.weight, 2)}</td></tr>`;
              }).join("")}</tbody></table>` : '<div class="panel-b muted">No recent weighted stories in the 30D window.</div>'}
          </div></section>

        <section class="panel"><div class="panel-h"><h3>Agent key impact drivers &amp; benchmark behaviour</h3></div>
          <div class="panel-b">
            ${reasons.length ? `<h4 class="sub" style="margin-top:0">Impact reasons flagged by agent</h4>
              <ul class="sigs">${reasons.map((r) => `<li class="${r.startsWith("[+") ? "pos" : r.startsWith("[-") ? "neg" : "neu"}">${esc(r)}</li>`).join("")}</ul>` : ""}
            ${Object.keys(rb).length ? `<h4 class="sub">Relative behaviour vs benchmarks</h4>
              <div class="fscroll"><table class="t dense"><thead><tr><th>Benchmark</th><th class="r">Beta 1Y</th><th class="r">Corr</th><th class="r">Alpha/yr</th><th class="r">Up/Dn Cap</th></tr></thead><tbody>
                ${Object.entries(rb).map(([name, x]) => {
                  const y = x["1y"] || {};
                  return `<tr><td><b>${esc(name)}</b></td><td class="r mono">${num(y.beta)}</td><td class="r mono">${num(y.correlation)}</td>
                    <td class="r mono ${cls(y.alpha_annual_pct)}">${pct(y.alpha_annual_pct, 1)}</td>
                    <td class="r mono">${num(y.up_capture)} / ${num(y.down_capture)}</td></tr>`;
                }).join("")}</tbody></table></div>` : ""}
          </div></section>
      </div>

      ${events.length ? `<section class="panel"><div class="panel-h"><h3>Structured catalyst events</h3><span class="asof">${events.length} events</span></div>
        <div class="panel-b" style="display:grid;gap:8px">${events.map((ev) => {
          const pi = ev.primary_impact || {};
          return `<div style="border:1px solid var(--border);border-radius:var(--radius);padding:9px 11px;background:var(--bg-2)">
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">${dirBadge(pi.direction)} <span class="badge accent">${esc(ev.catalyst_type || "")}</span>
              <span class="badge">Importance ${ev.importance_score ?? "—"}/100</span> <span class="badge">${esc(pi.time_horizon || "")}</span>
              <span class="muted" style="margin-left:auto;font-size:11px">${fmtDate(ev.published_at)}</span></div>
            <div style="font-weight:600;margin-top:4px">${esc(ev.headline)}</div>
            <div class="muted" style="font-size:12px">${esc(pi.reason || "")}</div>
          </div>`;
        }).join("")}</div></section>` : ""}

      <div class="grid two">
        <section class="panel"><div class="panel-h"><h3>Historical price reaction by event type</h3><span class="asof">${num(es.events, 0)} events vs NIFTY 500</span></div>
          <div class="fscroll"><table class="t dense"><thead><tr><th>Event type</th><th>CAR [0,1]</th><th>CAR [0,5]</th><th>CAR [0,20]</th></tr></thead><tbody>
            ${(es.by_event_type || []).map((g) => `<tr><td><b>${esc(g.group.replace(/_/g, " "))}</b></td><td>${carCell(g.car_0_1)}</td><td>${carCell(g.car_0_5)}</td><td>${carCell(g.car_0_20)}</td></tr>`).join("") || '<tr><td colspan="4" class="muted">Fewer than 3 clustered events per type.</td></tr>'}
          </tbody></table></div></section>

        <section class="panel"><div class="panel-h"><h3>Recent measured event reactions</h3><span class="asof">Abnormal return vs NIFTY 500</span></div>
          <div class="fscroll" style="max-height:280px;overflow:auto"><table class="t dense"><thead><tr><th>Day</th><th>Type</th><th>Headline</th><th class="r">AR 0–1</th><th class="r">AR 0–5</th></tr></thead><tbody>
            ${(es.recent || []).map((e) => `<tr><td class="muted">${fmtDate(e.event_day, { day: "numeric", month: "short" })}</td>
              <td><span class="badge">${esc((e.event_type || "general").replace(/_/g, " "))}</span></td>
              <td style="white-space:normal;min-width:190px">${esc(e.title)}</td>
              <td class="r mono ${cls(e.car_0_1_pct)}">${pct(e.car_0_1_pct, 2)}</td>
              <td class="r mono ${cls(e.car_0_5_pct)}">${pct(e.car_0_5_pct, 2)}</td></tr>`).join("") || '<tr><td colspan="5" class="muted">No precomputed event reactions stored.</td></tr>'}
          </tbody></table></div></section>
      </div>

      <section class="panel">
        <div class="panel-h"><h3>Stored news &amp; exchange filings for ${esc(c.symbol)}</h3>
          <div class="seg" style="margin-left:auto" data-srcfilter>
            <button data-f="actionable" class="on">Actionable catalysts</button>
            <button data-f="all">All (${d.stored_items.length})</button>
            <button data-f="headlines">Headlines</button>
            <button data-f="filings">NSE filings</button>
          </div>
        </div>
        ${eventTypes.length ? `<div class="panel-b" style="padding:8px 12px;border-bottom:1px solid var(--border)"><div class="chips" data-evfilter>
          <button class="chip on" data-ev="all">All event types</button>
          ${eventTypes.map((et) => `<button class="chip" data-ev="${esc(et)}">${esc(et.replace(/_/g, " "))}</button>`).join("")}
        </div></div>` : ""}
        <div class="fscroll" style="max-height:420px;overflow:auto" data-items>${renderItems()}</div>
      </section>
    </div>`;

    body.querySelector("[data-srcfilter]").addEventListener("click", (e) => {
      const b = e.target.closest("[data-f]"); if (!b) return;
      itemMode = b.dataset.f;
      body.querySelectorAll("[data-f]").forEach((x) => x.classList.toggle("on", x === b));
      body.querySelector("[data-items]").innerHTML = renderItems();
    });
    const evf = body.querySelector("[data-evfilter]");
    if (evf) {
      evf.addEventListener("click", (e) => {
        const b = e.target.closest("[data-ev]"); if (!b) return;
        eventTypeFilter = b.dataset.ev;
        body.querySelectorAll("[data-ev]").forEach((x) => x.classList.toggle("on", x === b));
        body.querySelector("[data-items]").innerHTML = renderItems();
      });
    }
  }

  wrap.querySelector("[data-refresh]").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true; btn.textContent = "Fetching live feeds…";
    try { await api(`/news/${encodeURIComponent(sym)}?refresh=true`); } catch (_) {}
    btn.disabled = false;
    btn.innerHTML = `${icon("refresh", 'width="13" height="13" style="vertical-align:-2px"')} Refresh live news`;
    paint();
  });

  await paint();
}

export async function render(view, params) {
  if (params[0]) return companyView(view, params[0].toUpperCase());
  return overview(view);
}
