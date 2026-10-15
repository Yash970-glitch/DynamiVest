// Settings: appearance, intro, news refresh (browser poll + server feed fetch), markets, data freshness.
import { api, cached, esc, fmtDate, ago, h, settings, applyTheme, invalidate } from "../util.js";

export const title = "Settings";

const sel = (k, opts) => `<select data-k="${k}">${opts.map(([v, l]) => `<option value="${v}" ${String(settings.get(k)) === String(v) ? "selected" : ""}>${l}</option>`).join("")}</select>`;
const sw = (k) => `<label class="switch"><input type="checkbox" data-k="${k}" ${settings.get(k) ? "checked" : ""}><span></span></label>`;
const row = (b, s, ctl) => `<div class="set-row"><div class="lbl"><b>${b}</b><span>${s}</span></div>${ctl}</div>`;

export async function render(view) {
  let quotes = [];
  try { quotes = (await cached("/dashboard/indices", 120_000)).filter((q) => q.available); } catch (_) {}
  const wrap = h(`<div class="grid settings">
    <section class="panel"><div class="panel-h"><h3>Appearance</h3></div>
      ${row("Theme", "Dark trading desk, light, or follow the system.", sel("theme", [["dark", "Dark"], ["light", "Light"], ["system", "System"]]))}
      ${row("Reduce motion", "Turns off the ticker scroll and most animations.", sw("reduceMotion"))}
      ${row("Number format", "Indian grouping (1,23,456.00) or international (123,456.00).", sel("numberFormat", [["en-IN", "Indian"], ["en-US", "International"]]))}
    </section>
    <section class="panel"><div class="panel-h"><h3>Sign-in screen</h3></div>
      ${row("Show the sign-in screen", "The welcome screen when you open DynamiVest.", sel("intro", [["always", "Every time"], ["session", "Once per browser session"], ["never", "Never"]]))}
      ${row("Display name", "Used to greet you; there are no accounts.", `<input type="text" data-k="displayName" value="${esc(settings.get("displayName") || "")}" maxlength="40" style="background:var(--panel-2);color:var(--text);border:1px solid var(--border);border-radius:3px;padding:6px 10px">`)}
      ${row("Show it now", "Open the sign-in screen again.", `<button class="btn" data-replay>Open</button>`)}
    </section>
    <section class="panel"><div class="panel-h"><h3>News</h3></div>
      ${row("News column refresh", "How often the page re-reads news from the database.", sel("newsPollSeconds", [[30, "Every 30 seconds"], [60, "Every minute"], [120, "Every 2 minutes"], [300, "Every 5 minutes"]]))}
      <div class="set-row"><div class="lbl"><b>Fetch new headlines automatically</b><span data-feedinfo>The server pulls Economic Times and Moneycontrol RSS feeds into the database.</span></div>
        <select data-feedint>${[5, 10, 15, 30, 60].map((m) => `<option value="${m}">every ${m} min</option>`).join("")}</select>
        <label class="switch"><input type="checkbox" data-feed><span></span></label></div>
      ${row("Fetch now", "Pull the feeds once, right away.", `<button class="btn" data-fetchnow>Fetch now</button>`)}
    </section>
    <section class="panel"><div class="panel-h"><h3>Markets</h3></div>
      ${row("Default index on Home", "The chart Home opens with.", sel("defaultIndex", quotes.map((q) => [q.symbol, q.name])))}
    </section>
    <section class="panel"><div class="panel-h"><h3>Data freshness</h3><span class="asof">Read from the database</span></div><div class="panel-b" data-fresh><div class="skeleton" style="height:120px"></div></div></section>
    <section class="panel"><div class="panel-h"><h3>About</h3></div>
      ${row("Classic analysis view", "The earlier single-company UI with every agent tab.", `<a class="btn" href="/ui/classic/">Open</a>`)}
      ${row("API documentation", "Every endpoint this app reads from.", `<a class="btn" href="/docs" target="_blank" rel="noopener">Open</a>`)}
      ${row("Reset preferences", "Restore the defaults on this browser.", `<button class="btn" data-reset>Reset</button>`)}
    </section>
  </div>`);
  view.append(wrap);

  wrap.addEventListener("change", (e) => {
    const k = e.target.dataset.k;
    if (!k) return;
    let v = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    if (k === "newsPollSeconds") v = +v;
    settings.set(k, v);
    if (["theme", "reduceMotion"].includes(k)) applyTheme();
    if (k === "displayName") window.dispatchEvent(new Event("dv:greet"));
    if (k === "numberFormat") invalidate("");
  });
  wrap.querySelector("[data-replay]").onclick = () => window.dispatchEvent(new Event("dv:intro"));
  wrap.querySelector("[data-reset]").onclick = () => { settings.reset(); applyTheme(); location.reload(); };

  // server-side feed refresher
  const feed = wrap.querySelector("[data-feed]"), feedInt = wrap.querySelector("[data-feedint]"), info = wrap.querySelector("[data-feedinfo]");
  const showFeed = (st) => {
    feed.checked = !!st.enabled; feedInt.value = String(st.interval_minutes);
    const res = st.last_result && !st.last_result.error
      ? Object.entries(st.last_result).map(([s, r]) => `${s.replace("_", " ")}: ${r.error ? "error" : `${r.new} new`}`).join(", ") : st.last_result && st.last_result.error ? "last attempt failed" : "";
    info.textContent = `The server pulls Economic Times and Moneycontrol RSS feeds into the database. ${st.last_run ? `Last fetch ${ago(st.last_run)}${res ? ` (${res})` : ""}.` : "Not fetched since the server started."} Resets to on when the server restarts.`;
  };
  const save = async () => showFeed(await api("/dashboard/news/auto-refresh", { method: "POST", body: JSON.stringify({ enabled: feed.checked, interval_minutes: +feedInt.value }) }));
  feed.addEventListener("change", save); feedInt.addEventListener("change", save);
  api("/dashboard/news/auto-refresh").then(showFeed).catch(() => {});
  wrap.querySelector("[data-fetchnow]").onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = "Fetching…";
    try { const r = await api("/dashboard/news/refresh-now", { method: "POST" }); if (r.state) showFeed(r.state); } catch (_) {}
    e.target.disabled = false; e.target.textContent = "Fetch now";
  };

  try {
    const f = await api("/dashboard/freshness");
    const rows = [
      ["Index prices (daily close)", fmtDate(f.index_prices)],
      ["Stock prices (daily close)", fmtDate(f.stock_prices)],
      ["Market analysis", fmtDate(f.market_analysis)],
      ["Latest news item", f.news ? `${new Date(f.news).toLocaleString("en-IN")} (${ago(f.news)})` : "—"],
      ["Last news fetch", f.news_fetched ? ago(f.news_fetched) : "—"],
      ["Last fundamental run", f.fundamentals ? ago(f.fundamentals) : "—"],
      ["Companies in universe", f.companies],
    ];
    wrap.querySelector("[data-fresh]").innerHTML = `<div class="kv" style="margin:0">${rows.map(([k, v]) => `<span class="k">${k}</span><span class="v">${esc(v)}</span>`).join("")}</div>`;
  } catch (e) { wrap.querySelector("[data-fresh]").innerHTML = `<span class="err">${esc(e.message)}</span>`; }
}
