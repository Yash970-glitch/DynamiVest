// App shell: intro animation, sidebar navigation, hash router, global search, freshness chip, clock.
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon, settings, applyTheme, countUp, LOGO } from "./util.js";
import * as home from "./pages/home.js";
import * as indices from "./pages/indices.js";
import * as settingsPage from "./pages/settings.js";
import { hub, placeholder, newsPage, MODULES } from "./pages/modules.js";
import * as fundamental from "./pages/fundamental.js";
import * as technical from "./pages/technical.js";

applyTheme();
matchMedia("(prefers-color-scheme: light)").addEventListener("change", applyTheme);

// ------------------------------------------------------------------ intro

function shouldShowIntro() {
  const mode = settings.get("intro");
  if (mode === "never") return false;
  if (mode === "always") return true;
  try { return !sessionStorage.getItem("dv.introSeen"); } catch (_) { return true; }
}

function playIntro() {
  return new Promise((resolve) => {
    const reduce = settings.get("reduceMotion") || matchMedia("(prefers-reduced-motion: reduce)").matches;
    const words = (t, cls = "") => t.split(" ").map((w, i) => `<span class="w ${cls}" style="--i:${i}">${esc(w)}</span>`).join(" ");
    const el = h(`<div id="intro" role="dialog" aria-label="Welcome to DynamiVest">
      <div class="mesh"><i></i><i></i><i></i></div>
      <div class="intro-grid"></div>
      <header class="in-top">
        <div class="in-brand">${LOGO}<span>DynamiVest</span></div>
        <span class="in-pill"><span class="dot"></span><span data-fresh>Loading data…</span></span>
      </header>
      <main class="in-main">
        <section class="in-copy">
          <div class="in-eyebrow">Multi-agent research for Indian equities</div>
          <h1 class="in-h1"><span class="ln">${words("Trading feels hard?")}</span><span class="ln grad">${words("We've got you covered.", "g")}</span></h1>
          <p class="in-lead">Four specialist agents read the charts, the financial statements, the news and the whole market. A risk &amp; reward engine weighs what they find, and the portfolio agents turn it into positions. Every number comes from your own database.</p>
          <div class="in-cta">
            <button class="btn-enter" data-enter><span>Enter dashboard</span><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M13 6l6 6-6 6"/></svg><i class="auto"></i></button>
            <button class="in-ghost" data-enter>Skip intro <kbd>Enter</kbd></button>
          </div>
          <div class="in-stats">
            <div><b data-n="companies">—</b><span>NIFTY 500 companies</span></div>
            <div><b data-n="statements">—</b><span>financial statements</span></div>
            <div><b data-n="news_items">—</b><span>news items &amp; filings</span></div>
            <div><b data-n="agent_analyses">—</b><span>agent analyses stored</span></div>
          </div>
        </section>
        <section class="in-card">
          <div class="in-card-h"><div><div class="muted" style="font-size:11px;font-weight:600;letter-spacing:.06em">NIFTY 50 · 1 YEAR</div>
            <div class="in-px" data-px>—</div></div><div class="in-ch" data-ch></div></div>
          <svg class="in-chart" viewBox="0 0 520 190" preserveAspectRatio="none" aria-hidden="true">
            <defs><linearGradient id="inFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#5b8cff" stop-opacity=".35"/><stop offset="1" stop-color="#5b8cff" stop-opacity="0"/></linearGradient>
              <linearGradient id="inStroke" x1="0" x2="1"><stop offset="0" stop-color="#5b8cff"/><stop offset="1" stop-color="#a78bfa"/></linearGradient></defs>
            <g class="gl">${[38, 76, 114, 152].map((y) => `<line x1="0" x2="520" y1="${y}" y2="${y}"/>`).join("")}</g>
            <path class="fill" d=""/><path class="trace" d=""/><circle class="headdot" r="4" cx="-10" cy="-10"/>
          </svg>
          <div class="in-pipe">
            ${[["Technical", "technical"], ["Fundamental", "fundamental"], ["News", "sentiment"], ["Market", "market"]].map(([l, ic], i) => `<div class="ag" style="--i:${i}">${icon(ic)}<span>${l}</span><em>✓</em></div>`).join("")}
            <div class="flow"><span></span></div>
            <div class="ag big" style="--i:4">${icon("risk")}<span>Risk &amp; Reward</span><em>✓</em></div>
            <div class="ag big" style="--i:5">${icon("portfolio")}<span>Portfolio</span><em>✓</em></div>
          </div>
          <div class="in-regime" data-regime>&nbsp;</div>
        </section>
      </main>
      <footer class="in-foot">End-of-day data · Not investment advice · Built on point-in-time, validated models</footer>
    </div>`);
    document.body.append(el);
    if (reduce) el.classList.add("still");

    const fmtK = (n) => (n >= 1e5 ? `${num(n / 1000, 0)}K` : num(n, 0));
    api("/dashboard/freshness").then((f) => {
      el.querySelector("[data-fresh]").textContent = `End-of-day data · indices to ${fmtDate(f.index_prices, { day: "numeric", month: "short", year: "numeric" })}`;
      el.querySelectorAll("[data-n]").forEach((b) => {
        const v = f[b.dataset.n];
        if (v == null) return;
        if (reduce) b.textContent = fmtK(v); else countUp(b, v, fmtK, 1400);
      });
    }).catch(() => {});
    cached("/dashboard/indices/NIF50/candles", 300_000).then((r) => {
      const c = r.candles.slice(-250).map((x) => x.c);
      const lo = Math.min(...c), hi = Math.max(...c), W = 520, H = 190;
      const pts = c.map((v, i) => [(i / (c.length - 1)) * W, 12 + (1 - (v - lo) / (hi - lo || 1)) * (H - 24)]);
      const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
      el.querySelector(".trace").setAttribute("d", d);
      el.querySelector(".fill").setAttribute("d", `${d}L${W},${H}L0,${H}Z`);
      const last = pts[pts.length - 1], dot = el.querySelector(".headdot");
      dot.setAttribute("cx", last[0]); dot.setAttribute("cy", last[1]);
      const q = r.quote;
      el.querySelector("[data-px]").textContent = num(q.last);
      el.querySelector("[data-ch]").innerHTML = `<span class="${cls(q.change_pct)}">${pct(q.change_pct)} today</span><span class="${cls(q.returns["1Y"])}">${pct(q.returns["1Y"])} 1Y</span><span class="muted">close ${fmtDate(q.as_of, { day: "numeric", month: "short" })}</span>`;
      el.querySelector(".in-card").classList.add("ready");
    }).catch(() => {});
    cached("/dashboard/market-overview", 120_000).then((ov) => {
      const rg = ov.regime;
      if (rg) el.querySelector("[data-regime]").innerHTML = `Market Sentiment agent: <b>${esc(rg.regime_name)}</b> · market health ${num(rg.overall_market_health, 0)}/100 · ${esc(rg.posture || "")}`;
    }).catch(() => {});

    let done = false, autoT;
    const finish = () => {
      if (done) return; done = true;
      clearTimeout(autoT);
      try { sessionStorage.setItem("dv.introSeen", "1"); } catch (_) {}
      el.classList.add("leaving");
      setTimeout(() => { el.remove(); document.removeEventListener("keydown", onKey); }, reduce ? 0 : 750);
      resolve();
    };
    const onKey = (e) => { if (["Enter", "Escape", " "].includes(e.key)) { e.preventDefault(); finish(); } };
    document.addEventListener("keydown", onKey);
    el.querySelectorAll("[data-enter]").forEach((b) => (b.onclick = finish));
    if (!reduce) autoT = setTimeout(finish, 11000); // auto-continue; the button shows the countdown
  });
}

// ------------------------------------------------------------------ shell
const NAV = [
  { href: "#/", icon: "home", label: "Home", match: "" },
  { href: "#/hub", icon: "grid", label: "Agent dashboard", match: "hub" },
  { href: "#/indices", icon: "index", label: "Indices", match: "indices" },
  { href: "#/news", icon: "news", label: "News", match: "news" },
  { href: "#/m/screener", icon: "screener", label: "Screener", match: "m/screener", soon: true },
  { section: "Specialist agents" },
  ...MODULES.filter((m) => m.specialist).map((m) => ({ href: `#/m/${m.id}`, icon: m.icon, label: m.label, match: `m/${m.id}`, soon: !["fundamental", "technical"].includes(m.id) })),
  { section: "Decision agents" },
  ...MODULES.filter((m) => !m.specialist && m.id !== "screener").map((m) => ({ href: `#/m/${m.id}`, icon: m.icon, label: m.label, match: `m/${m.id}`, soon: true })),
];

function shell() {
  const app = h(`<div id="app">
    <nav class="sidebar" aria-label="Main">
      <a class="brand" href="#/" style="text-decoration:none">${LOGO}<div>DynamiVest<small>Market intelligence</small></div></a>
      <div class="nav">${NAV.map((n) => n.section ? `<div class="nav-label">${n.section}</div>`
        : `<a href="${n.href}" data-match="${n.match}">${icon(n.icon)}<span>${n.label}</span>${n.soon ? '<span class="soon" title="Page to be designed in the next stage">next</span>' : ""}</a>`).join("")}</div>
      <div class="spacer"></div>
      <div class="nav nav-bottom">
        <a href="/ui/classic/">${icon("classic")}<span>Classic analysis</span></a>
        <a href="#/settings" data-match="settings">${icon("settings")}<span>Settings</span></a>
      </div>
    </nav>
    <div class="main">
      <header class="topbar">
        <button class="menu-btn" aria-label="Menu">${icon("menu", 'width="18" height="18"')}</button>
        <h1>Home</h1>
        <div class="search">${icon("search")}<input type="search" placeholder="Search indices or companies" aria-label="Search" autocomplete="off"><div class="search-results hidden"></div></div>
        <div class="fresh-chip" data-fresh><span class="dot"></span><span class="txt">Loading data dates…</span></div>
        <span class="clock" data-clock></span>
      </header>
      <main class="content" id="view"></main>
    </div>
    <footer class="statusbar"><span data-api>● connecting</span><span data-sb-dates></span><span class="sp"></span><span>End-of-day data · not live</span><span data-sb-clock></span></footer>
  </div>`);
  document.body.append(app);
  app.querySelector(".menu-btn").onclick = () => document.body.classList.toggle("nav-open");
  app.querySelector(".content").addEventListener("click", () => document.body.classList.remove("nav-open"));

  const clock = app.querySelector("[data-clock]");
  const tickClock = () => (clock.textContent = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }) + " IST");
  tickClock(); setInterval(tickClock, 30_000);

  const sbClock = app.querySelector("[data-sb-clock]");
  const tickSb = () => (sbClock.textContent = new Date().toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }) + " IST");
  tickSb(); setInterval(tickSb, 1000);
  api("/dashboard/freshness").then((f) => {
    app.querySelector("[data-api]").innerHTML = '<span class="ok">●</span> API online';
    app.querySelector("[data-sb-dates]").textContent = `IDX ${f.index_prices} · EQ ${f.stock_prices} · NEWS ${ago(f.news)} · ${f.companies} cos`;
    const chip = app.querySelector("[data-fresh]");
    chip.querySelector(".txt").innerHTML = `End-of-day data · Indices ${fmtDate(f.index_prices, { day: "numeric", month: "short" })} · Stocks ${fmtDate(f.stock_prices, { day: "numeric", month: "short" })}`;
    chip.title = `Not live. Index closes run to ${fmtDate(f.index_prices)}, stock closes to ${fmtDate(f.stock_prices)}. News last stored ${new Date(f.news).toLocaleString("en-IN")}.`;
  }).catch(() => { app.querySelector("[data-fresh] .txt").textContent = "API unreachable"; app.querySelector("[data-api]").innerHTML = '<span class="down">●</span> API offline'; });

  setupSearch(app.querySelector(".search"));
  return app;
}

function setupSearch(box) {
  const input = box.querySelector("input"), out = box.querySelector(".search-results");
  let seq = 0, items = [], idx = -1;
  const close = () => { out.classList.add("hidden"); idx = -1; };
  const go = (it) => { close(); input.value = ""; it.href.startsWith("#") ? (location.hash = it.href) : (location.href = it.href); };
  const paint = () => {
    out.innerHTML = items.length ? items.map((it, i) => `<button data-i="${i}" class="${i === idx ? "sel" : ""}"><b>${esc(it.title)}</b><span class="muted" style="font-size:12px">${esc(it.sub || "")}</span><span class="kind">${it.kind}</span></button>`).join("")
      : `<div class="note" style="padding:10px 12px">No matches</div>`;
    out.classList.remove("hidden");
  };
  input.addEventListener("input", async () => {
    const q = input.value.trim(), my = ++seq;
    if (!q) return close();
    const [qs, cs] = await Promise.all([
      cached("/dashboard/indices", 120_000).catch(() => []),
      api(`/companies?q=${encodeURIComponent(q)}&limit=6`).catch(() => []),
    ]);
    if (my !== seq) return;
    const ql = q.toLowerCase();
    items = qs.filter((x) => x.available && (x.name.toLowerCase().includes(ql) || x.symbol.toLowerCase().includes(ql))).slice(0, 4)
      .map((x) => ({ title: x.name, sub: num(x.last), kind: "Index", href: `#/indices/${x.symbol}` }))
      .concat(cs.map((c) => ({ title: c.symbol, sub: c.name, kind: "Company", href: `#/m/fundamental/${encodeURIComponent(c.symbol)}` })));
    idx = items.length ? 0 : -1;
    paint();
  });
  input.addEventListener("keydown", (e) => {
    if (out.classList.contains("hidden")) return;
    if (e.key === "ArrowDown") { idx = Math.min(items.length - 1, idx + 1); paint(); e.preventDefault(); }
    if (e.key === "ArrowUp") { idx = Math.max(0, idx - 1); paint(); e.preventDefault(); }
    if (e.key === "Enter" && items[idx]) go(items[idx]);
    if (e.key === "Escape") close();
  });
  out.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) go(items[+b.dataset.i]); });
  input.addEventListener("blur", () => setTimeout(close, 150));
}

// ------------------------------------------------------------------ router
const ROUTES = {
  "": home, home,
  indices,
  news: newsPage,
  hub,
  m: placeholder,
  settings: settingsPage,
};
let current = null;

async function route() {
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const key = parts[0] || "";
  let page = ROUTES[key] || home;
  let params = parts.slice(1);
  // Agent pages that have been designed replace their placeholder.
  if (key === "m" && params[0] === "fundamental") { page = fundamental; params = params.slice(1); }
  if (key === "m" && params[0] === "technical") { page = technical; params = params.slice(1); }
  if (current && current.destroy) current.destroy();
  current = null;
  const view = document.getElementById("view");
  view.innerHTML = "";
  view.classList.remove("page-enter"); void view.offsetWidth; view.classList.add("page-enter");
  const t = typeof page.title === "function" ? page.title(params) : page.title;
  document.querySelector(".topbar h1").textContent = t;
  document.title = `${t} · DynamiVest`;
  const match = key === "m" ? `m/${parts[1]}` : key;
  document.querySelectorAll(".nav a[data-match]").forEach((a) => a.classList.toggle("active", a.dataset.match === match));
  window.scrollTo(0, 0);
  try { current = (await page.render(view, params)) || null; }
  catch (e) { view.innerHTML = `<div class="err">Something went wrong: ${esc(e.message)}</div>`; console.error(e); }
}

window.addEventListener("dv:intro", () => playIntro());

(async function boot() {
  const app = shell();
  window.addEventListener("hashchange", route);
  route();
  if (shouldShowIntro()) await playIntro();
  else app.style.transition = "none";
  app.classList.add("ready");
})();
