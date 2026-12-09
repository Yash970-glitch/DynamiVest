// Agent dashboard (hub) and the placeholder pages behind each module until they are designed.
import { cached, esc, num, fmtDate, ago, h, icon } from "../util.js";

export const MODULES = [
  { id: "technical", label: "Technical Analyst", icon: "technical", agents: ["TECHNICAL"], specialist: true,
    blurb: "Price structure, trend, momentum and volatility for each stock, with walk-forward validated forecast bands." },
  { id: "fundamental", label: "Fundamental Analyst", icon: "fundamental", agents: ["FUNDAMENTAL"], specialist: true,
    blurb: "Research-analyst report: growth, margins, cash conversion, balance-sheet health, forensics and peer benchmarks." },
  { id: "news-sentiment", label: "News & Sentiment", icon: "sentiment", agents: ["NEWS"], specialist: true,
    blurb: "Multi-source news per company, deduplicated and scored, with event studies of how prices reacted." },
  { id: "market-sentiment", label: "Market Sentiment", icon: "market", agents: ["MARKET_INTELLIGENCE"], specialist: true,
    blurb: "Market regime, breadth, volatility, cross-asset transmission and sector rotation for the whole market." },
  { id: "risk-reward", label: "Risk & Reward", icon: "risk", agents: ["RISK_REWARD"],
    blurb: "Combines the four specialists into an expected return range, downside risk and a reward-to-risk verdict." },
  { id: "portfolio", label: "Construction & Rebalancing", icon: "portfolio", agents: ["PORTFOLIO_CONSTRUCTION", "PORTFOLIO_REBALANCE", "PORTFOLIO_EVALUATION"],
    blurb: "Builds portfolios under constraints, evaluates them and proposes risk-driven rebalancing trades." },
  { id: "screener", label: "Screener", icon: "screener", agents: [],
    blurb: "Filter the NIFTY 500 universe on technical and fundamental features." },
];

function facts(mod, data) {
  if (mod.id === "screener") {
    const s = data.screener;
    return [["Companies", num(s.companies, 0)], ["With technical features", num(s.with_technical_features, 0)], ["With fundamentals", num(s.with_fundamental_features, 0)]];
  }
  const rows = data.agents.filter((a) => mod.agents.includes(a.agent));
  const analyses = rows.reduce((t, a) => t + a.analyses, 0);
  const ents = rows.reduce((t, a) => Math.max(t, a.entities), 0);
  const asof = rows.map((a) => a.data_as_of).filter(Boolean).sort().pop();
  const last = rows.map((a) => a.last_run).filter(Boolean).sort().pop();
  const entLabel = rows[0] && rows[0].entity_type === "PORTFOLIO" ? "Portfolios" : rows[0] && rows[0].entity_type === "MARKET" ? "Scope" : "Companies covered";
  return [
    ["Stored analyses", num(analyses, 0)],
    [entLabel, rows[0] && rows[0].entity_type === "MARKET" ? "Whole market" : num(ents, 0)],
    ["Data as of", asof ? fmtDate(asof, { day: "numeric", month: "short" }) : "—"],
    ["Last run", last ? ago(last) : "never"],
  ];
}

function hcard(mod, data, href, ready) {
  const f = facts(mod, data);
  return `<a class="hcard" href="${href}">
    ${ready ? '<span class="badge up tag">Ready</span>' : mod.specialist ? '<span class="badge accent tag">Specialist</span>' : ""}
    <div class="ic">${icon(mod.icon)}</div><h3>${esc(mod.label)}</h3><p>${esc(mod.blurb)}</p>
    <div class="facts">${f.map(([k, v]) => `<div><b>${v}</b>${esc(k)}</div>`).join("")}</div></a>`;
}

export const hub = {
  title: "Agent dashboard",
  async render(view) {
    const wrap = h(`<div class="grid">
      <div class="hero"><h2>Every agent, one place</h2><p>Four specialist agents analyse each company and the market; Risk &amp; Reward combines them, and the portfolio agents build and rebalance. Counts below are read from the agent evidence store.</p></div>
      <div class="grid hub" data-cards>${'<div class="skeleton" style="height:190px"></div>'.repeat(6)}</div></div>`);
    view.append(wrap);
    let data;
    try { data = await cached("/dashboard/agents", 60_000); }
    catch (e) { wrap.querySelector("[data-cards]").innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
    const extra = [
      { id: "indices", label: "Indices", icon: "index", blurb: "Every stored index with charts and period returns.", href: "#/indices" },
      { id: "news", label: "News", icon: "news", blurb: "Headlines and exchange filings as they reach the database.", href: "#/news" },
    ];
    const readyMods = new Set(["fundamental", "technical", "news-sentiment", "market-sentiment", "risk-reward", "portfolio", "screener"]);
    wrap.querySelector("[data-cards]").innerHTML =
      MODULES.map((m) => hcard(m, data, `#/m/${m.id}`, readyMods.has(m.id))).join("") +
      extra.map((m) => `<a class="hcard" href="${m.href}"><div class="ic">${icon(m.icon)}</div><h3>${m.label}</h3><p>${m.blurb}</p><div class="facts"><div><b>Open</b>ready now</div></div></a>`).join("");
  },
};

export const placeholder = {
  title: (params) => (MODULES.find((m) => m.id === params[0]) || {}).label || "Module",
  async render(view, params) {
    const mod = MODULES.find((m) => m.id === params[0]);
    if (!mod) { view.append(h(`<div class="empty-state">Unknown page.</div>`)); return; }
    const wrap = h(`<div class="grid">
      <div class="hero"><div style="display:flex;gap:14px;align-items:center"><div class="hcard" style="padding:0;border:0;background:none;cursor:default"><div class="ic">${icon(mod.icon)}</div></div>
        <div><h2>${esc(mod.label)}</h2><p>${esc(mod.blurb)}</p></div></div></div>
      <section class="panel"><div class="panel-h"><h3>What the database holds today</h3></div><div class="panel-b"><div class="hcard" style="border:0;padding:0;cursor:default;background:none" data-facts><div class="skeleton" style="height:50px"></div></div></div></section>
      <section class="panel"><div class="empty-state">${icon("grid")}<h3 style="color:var(--text);margin:10px 0 4px">This page is the next stage</h3>
        <p style="max-width:520px;margin:0 auto">Tell me what you want to see here and I will build it on these same agent outputs.${mod.agents.length && mod.id !== "market-sentiment" && mod.id !== "portfolio" ? ` Until then, per-company output is in the <a href="/ui/classic/">classic analysis view</a>.` : ""}</p></div></section>
    </div>`);
    view.append(wrap);
    try {
      const data = await cached("/dashboard/agents", 60_000);
      wrap.querySelector("[data-facts]").innerHTML = `<div class="facts" style="border:0;margin:0;padding:0">${facts(mod, data).map(([k, v]) => `<div><b>${v}</b>${esc(k)}</div>`).join("")}</div>`;
    } catch (e) { wrap.querySelector("[data-facts]").innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  },
};

export const newsPage = {
  title: "News",
  async render(view) {
    const { newsFeed } = await import("../components/newsFeed.js");
    const feed = newsFeed({ limit: 100, full: true });
    view.append(feed.el);
    return feed;
  },
};
