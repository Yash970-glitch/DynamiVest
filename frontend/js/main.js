// App shell: intro animation, sidebar navigation, hash router, global search, freshness chip, clock.
import { api, cached, esc, num, pct, cls, fmtDate, h, icon, settings, applyTheme, LOGO } from "./util.js";
import * as home from "./pages/home.js";
import * as indices from "./pages/indices.js";
import * as settingsPage from "./pages/settings.js";
import { hub, placeholder, newsPage, MODULES } from "./pages/modules.js";

applyTheme();
matchMedia("(prefers-color-scheme: light)").addEventListener("change", applyTheme);

// ------------------------------------------------------------------ intro
const TAGLINE = "Trading feels hard? We've got you covered.";

function shouldShowIntro() {
  const mode = settings.get("intro");
  if (mode === "never") return false;
  if (mode === "always") return true;
  try { return !sessionStorage.getItem("dv.introSeen"); } catch (_) { return true; }
}

function playIntro() {
  return new Promise((resolve) => {
    const reduce = settings.get("reduceMotion") || matchMedia("(prefers-reduced-motion: reduce)").matches;
    const el = h(`<div id="intro" role="dialog" aria-label="Welcome to DynamiVest">
      <div class="intro-grid"></div>
      <div class="intro-ticker" data-tick></div>
      <svg class="intro-line" viewBox="0 0 1200 300" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="introStroke" x1="0" x2="1"><stop offset="0" stop-color="#4f7dff" stop-opacity=".2"/><stop offset=".6" stop-color="#7aa2ff"/><stop offset="1" stop-color="#b59bff"/></linearGradient>
          <linearGradient id="introFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#5b8cff" stop-opacity=".22"/><stop offset="1" stop-color="#5b8cff" stop-opacity="0"/></linearGradient>
        </defs>
        <path class="fillarea" d=""/><path class="trace" d=""/>
      </svg>
      <div class="intro-center">
        <div class="intro-logo">${LOGO}</div>
        <h1 class="intro-word">DynamiVest</h1>
        <div class="intro-tag"><span data-type></span><span class="caret"></span></div>
        <div class="intro-sub">Four specialist agents. One clear view of the market.</div>
        <div class="intro-enter"><button class="btn-enter">Enter the dashboard →</button></div>
      </div>
      <button class="intro-skip">Skip intro</button>
    </div>`);
    document.body.append(el);

    // A climbing, noisy path for the background trace (decorative only).
    let y = 230, d = "M0," + y, pts = [];
    for (let x = 0; x <= 1200; x += 20) {
      y += (Math.sin(x / 70) * 9) + (Math.random() - 0.62) * 22;
      y = Math.max(40, Math.min(270, y));
      pts.push([x, y]);
    }
    d = pts.map((p, i) => `${i ? "L" : "M"}${p[0]},${p[1].toFixed(1)}`).join("");
    el.querySelector(".trace").setAttribute("d", d);
    el.querySelector(".fillarea").setAttribute("d", d + "L1200,300L0,300Z");

    // Real numbers on the intro's top line.
    cached("/dashboard/indices", 120_000).then((qs) => {
      const pick = qs.filter((q) => ["NIF50", "SNSXSENSEX", "NIFBAN", "INDVIX"].includes(q.symbol));
      el.querySelector("[data-tick]").innerHTML = pick.map((q) => `${esc(q.name)} ${num(q.last)} <span style="color:${q.change_pct >= 0 ? "#22c38e" : "#f0525a"}">${pct(q.change_pct)}</span>`).join(" &nbsp;·&nbsp; ")
        + (pick[0] ? ` &nbsp;·&nbsp; close of ${fmtDate(pick[0].as_of)}` : "");
    }).catch(() => {});

    let done = false;
    const finish = () => {
      if (done) return; done = true;
      try { sessionStorage.setItem("dv.introSeen", "1"); } catch (_) {}
      el.classList.add("leaving");
      setTimeout(() => { el.remove(); document.removeEventListener("keydown", onKey); }, reduce ? 0 : 650);
      resolve();
    };
    const onKey = (e) => { if (["Enter", "Escape", " "].includes(e.key)) finish(); };
    document.addEventListener("keydown", onKey);
    el.querySelector(".btn-enter").onclick = finish;
    el.querySelector(".intro-skip").onclick = finish;

    const typeEl = el.querySelector("[data-type]");
    if (reduce) {
      typeEl.textContent = TAGLINE;
      el.querySelector(".intro-sub").classList.add("show");
      el.querySelector(".intro-enter").classList.add("show");
      return;
    }
    let i = 0;
    setTimeout(function type() {
      if (done) return;
      typeEl.textContent = TAGLINE.slice(0, ++i);
      if (i < TAGLINE.length) setTimeout(type, TAGLINE[i - 1] === "?" ? 380 : 38);
      else {
        el.querySelector(".intro-sub").classList.add("show");
        setTimeout(() => el.querySelector(".intro-enter").classList.add("show"), 350);
        setTimeout(finish, 2600); // auto-enter if the visitor does nothing
      }
    }, 950);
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
  ...MODULES.filter((m) => m.specialist).map((m) => ({ href: `#/m/${m.id}`, icon: m.icon, label: m.label, match: `m/${m.id}`, soon: true })),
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
  </div>`);
  document.body.append(app);
  app.querySelector(".menu-btn").onclick = () => document.body.classList.toggle("nav-open");
  app.querySelector(".content").addEventListener("click", () => document.body.classList.remove("nav-open"));

  const clock = app.querySelector("[data-clock]");
  const tickClock = () => (clock.textContent = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }) + " IST");
  tickClock(); setInterval(tickClock, 30_000);

  api("/dashboard/freshness").then((f) => {
    const chip = app.querySelector("[data-fresh]");
    chip.querySelector(".txt").innerHTML = `End-of-day data · Indices ${fmtDate(f.index_prices, { day: "numeric", month: "short" })} · Stocks ${fmtDate(f.stock_prices, { day: "numeric", month: "short" })}`;
    chip.title = `Not live. Index closes run to ${fmtDate(f.index_prices)}, stock closes to ${fmtDate(f.stock_prices)}. News last stored ${new Date(f.news).toLocaleString("en-IN")}.`;
  }).catch(() => { app.querySelector("[data-fresh] .txt").textContent = "API unreachable"; });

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
      .concat(cs.map((c) => ({ title: c.symbol, sub: c.name, kind: "Company", href: `/ui/classic/#${encodeURIComponent(c.symbol)}/overview` })));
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
  const page = ROUTES[key] || home;
  const params = parts.slice(1);
  if (current && current.destroy) current.destroy();
  current = null;
  const view = document.getElementById("view");
  view.innerHTML = "";
  view.classList.remove("page-enter"); void view.offsetWidth; view.classList.add("page-enter");
  const t = typeof page.title === "function" ? page.title(params) : page.title;
  document.querySelector(".topbar h1").textContent = t;
  document.title = `${t} · DynamiVest`;
  const match = key === "m" ? `m/${params[0]}` : key;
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
