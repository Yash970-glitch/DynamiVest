// App shell: intro animation, sidebar navigation, hash router, global search, freshness chip, clock.
import { api, cached, esc, num, pct, cls, fmtDate, ago, h, icon, settings, applyTheme, countUp, LOGO } from "./util.js";
import * as home from "./pages/home.js";
import * as indices from "./pages/indices.js";
import * as settingsPage from "./pages/settings.js";
import { hub, placeholder, newsPage, MODULES } from "./pages/modules.js";
import * as fundamental from "./pages/fundamental.js";
import * as technical from "./pages/technical.js";
import * as newsSentiment from "./pages/newsSentiment.js";
import * as marketSentiment from "./pages/marketSentiment.js";
import * as riskReward from "./pages/riskReward.js";
import * as portfolio from "./pages/portfolio.js";
import * as screener from "./pages/screener.js";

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
    const name = settings.get("displayName") || "";
    const el = h(`<div id="intro" class="login" role="dialog" aria-label="Sign in to DynamiVest">
      <section class="lg-brand">
        <div class="lg-logo">${LOGO}<span>DynamiVest</span></div>
        <div class="lg-copy">
          <h1>Trading feels hard?<br><span>We've got you covered.</span></h1>
          <ul>
            <li>${icon("technical")}<div><b>Technical</b><span>Levels, setups and how the stock moved after similar ones</span></div></li>
            <li>${icon("fundamental")}<div><b>Fundamental</b><span>Statements with growth on every line, peers and the full report</span></div></li>
            <li>${icon("market")}<div><b>Market and news</b><span>Regime, breadth, volatility and headlines in one view</span></div></li>
          </ul>
        </div>
        <svg class="lg-chart" viewBox="0 0 600 160" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="lgFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#2f7cf6" stop-opacity=".25"/><stop offset="1" stop-color="#2f7cf6" stop-opacity="0"/></linearGradient></defs>
          <path class="fill" d=""/><path class="trace" d=""/></svg>
        <div class="lg-foot" data-foot>NIFTY 50 · loading…</div>
      </section>
      <section class="lg-form">
        <form class="lg-card" autocomplete="off">
          <div class="lg-mark">${LOGO}</div>
          <h2>Welcome${name ? ` back, ${esc(name.split(" ")[0])}` : ""}</h2>
          <p class="lg-sub">Open your DynamiVest workspace</p>
          <label for="lg-name">Display name</label>
          <input id="lg-name" name="name" type="text" maxlength="40" placeholder="How should we greet you?" value="${esc(name)}">
          <button type="submit" class="lg-btn">Enter workspace</button>
          <div class="lg-meta"><span><i class="dot"></i><span data-api>Checking data…</span></span></div>
          <p class="lg-note">Local workspace on this computer. There are no accounts or passwords; the name is only used to greet you.</p>
        </form>
        <div class="lg-legal">End-of-day data · Not investment advice</div>
      </section>
    </div>`);
    document.body.append(el);
    if (reduce) el.classList.add("still");
    const input = el.querySelector("#lg-name");
    setTimeout(() => input.focus(), reduce ? 0 : 450);

    cached("/dashboard/indices/NIF50/candles", 300_000).then((r) => {
      const c = r.candles.slice(-250).map((x) => x.c);
      const lo = Math.min(...c), hi = Math.max(...c), W = 600, H = 160;
      const d = c.map((v, i) => `${i ? "L" : "M"}${((i / (c.length - 1)) * W).toFixed(1)},${(10 + (1 - (v - lo) / (hi - lo || 1)) * (H - 20)).toFixed(1)}`).join("");
      el.querySelector(".lg-chart .trace").setAttribute("d", d);
      el.querySelector(".lg-chart .fill").setAttribute("d", `${d}L${W},${H}L0,${H}Z`);
      el.querySelector(".lg-chart").classList.add("ready");
      const q = r.quote;
      el.querySelector("[data-foot]").innerHTML = `NIFTY 50 <b>${num(q.last)}</b> <span class="${cls(q.change_pct)}">${pct(q.change_pct)}</span> <span class="muted">· 1Y ${pct(q.returns["1Y"])} · close ${fmtDate(q.as_of, { day: "numeric", month: "short" })}</span>`;
    }).catch(() => {});
    api("/dashboard/freshness").then((f) => {
      el.querySelector("[data-api]").textContent = `Connected · ${num(f.companies, 0)} companies · prices to ${fmtDate(f.index_prices, { day: "numeric", month: "short" })}`;
      el.querySelector(".lg-meta .dot").classList.add("ok");
    }).catch(() => { el.querySelector("[data-api]").textContent = "API not reachable"; });

    let done = false;
    const finish = () => {
      if (done) return; done = true;
      settings.set("displayName", input.value.trim());
      try { sessionStorage.setItem("dv.introSeen", "1"); } catch (_) {}
      el.classList.add("leaving");
      setTimeout(() => el.remove(), reduce ? 0 : 500);
      window.dispatchEvent(new Event("dv:greet"));
      resolve();
    };
    el.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); finish(); });
  });
}

// ------------------------------------------------------------------ shell
const NAV = [
  { href: "#/", icon: "home", label: "Home", match: "" },
  { href: "#/hub", icon: "grid", label: "Agent dashboard", match: "hub" },
  { href: "#/indices", icon: "index", label: "Indices", match: "indices" },
  { href: "#/news", icon: "news", label: "News", match: "news" },
  { href: "#/m/screener", icon: "screener", label: "Screener", match: "m/screener" },
  { section: "Specialist agents" },
  ...MODULES.filter((m) => m.specialist).map((m) => ({ href: `#/m/${m.id}`, icon: m.icon, label: m.label, match: `m/${m.id}`, soon: false })),
  { section: "Decision agents" },
  ...MODULES.filter((m) => !m.specialist && m.id !== "screener").map((m) => ({ href: `#/m/${m.id}`, icon: m.icon, label: m.label, match: `m/${m.id}`, soon: false })),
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
        <a class="avatar" href="#/settings" data-avatar title="Settings"></a>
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
  const greet = () => {
    const n = (settings.get("displayName") || "").trim();
    const av = app.querySelector("[data-avatar]");
    av.textContent = n ? n.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase() : "DV";
    av.title = n ? `${n} · Settings` : "Settings";
  };
  greet();
  window.addEventListener("dv:greet", greet);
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
  const MOD_PAGES = {
    fundamental,
    technical,
    "news-sentiment": newsSentiment,
    "market-sentiment": marketSentiment,
    "risk-reward": riskReward,
    portfolio,
    screener,
  };
  if (key === "m" && MOD_PAGES[params[0]]) { page = MOD_PAGES[params[0]]; params = params.slice(1); }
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
