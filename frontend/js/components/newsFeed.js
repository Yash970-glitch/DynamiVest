// News column: polls the database on a fixed interval and slides new items in at the top.
import { api, esc, ago, fmtDate, settings, h, icon } from "../util.js";

const SOURCE = {
  economic_times: "Economic Times", moneycontrol: "Moneycontrol", google_news: "Google News",
  gdelt: "GDELT", marketaux: "Marketaux", nse_announcement: "NSE filing",
};
const KINDS = [["headlines", "Headlines"], ["filings", "Exchange filings"], ["all", "All"]];

// Some feeds deliver titles with HTML entities already escaped ("&amp;").
const _ta = document.createElement("textarea");
function decode(t) { _ta.innerHTML = t || ""; return _ta.value; }

function safeUrl(u) { try { const x = new URL(u); return /^https?:$/.test(x.protocol) ? x.href : null; } catch (_) { return null; } }

function itemHtml(it, fresh) {
  const u = safeUrl(it.url);
  const pub = it.source === "nse_announcement" ? "NSE filing" : (it.publisher && it.source === "google_news" ? it.publisher : SOURCE[it.source] || it.source);
  const tone = it.sentiment_label || "neutral";
  return `<a class="news-item${fresh ? " fresh" : ""}" ${u ? `href="${esc(u)}" target="_blank" rel="noopener noreferrer"` : ""} data-id="${it.id}">
    <div class="meta"><span class="sdot ${esc(tone)}" title="Headline tone (lexicon): ${esc(tone)}"></span><b>${esc(pub)}</b><span>·</span>
      <span title="${esc(new Date(it.published_at).toLocaleString("en-IN"))}">${ago(it.published_at)}</span></div>
    <div class="title">${esc(it.title)}</div>
    ${it.symbols && it.symbols.length ? `<div class="syms">${it.symbols.map((s) => `<span class="sym">${esc(s)}</span>`).join("")}</div>` : ""}
  </a>`;
}

export function newsFeed({ limit = 40, full = false, compact = false } = {}) {
  let kind = settings.get("newsKind");
  if (compact && kind === "all") kind = "headlines";
  const root = h(`<section class="panel news${compact ? " compact" : ""}"${full ? ' style="max-height:none"' : ""}>
    <div class="panel-h">
      <h2>${compact ? "Latest news" : "Market news"}</h2>
      <span class="live" style="margin-left:auto" title="The list re-reads the database on a fixed interval">
        <svg class="ring" viewBox="0 0 20 20"><circle class="bg" cx="10" cy="10" r="8"/><circle class="fg" cx="10" cy="10" r="8" stroke-dasharray="50.3" stroke-dashoffset="0"/></svg>
        <span class="cd"></span></span>
      <button class="btn" data-refresh title="Fetch the Economic Times and Moneycontrol feeds now" style="padding:4px 8px">${icon("refresh", 'width="14" height="14" style="vertical-align:-2px"')}</button>
    </div>
    <div class="news-tabs"><div class="seg">${KINDS.filter(([k]) => !compact || k !== "all").map(([k, l]) => `<button data-k="${k}" class="${k === kind ? "on" : ""}">${compact && k === "filings" ? "Filings" : l}</button>`).join("")}</div>
      ${compact ? '<a href="#/news" class="note" style="margin-left:auto">All news →</a>' : ""}</div>
    <div class="news-list"><div style="padding:14px">${'<div class="skeleton" style="height:46px;margin-bottom:10px"></div>'.repeat(6)}</div></div>
    <div class="note${compact ? " hidden" : ""}" style="padding:8px 14px;border-top:1px solid var(--border)" data-foot></div>
  </section>`);
  const list = root.querySelector(".news-list");
  const foot = root.querySelector("[data-foot]");
  const ringFg = root.querySelector(".ring .fg");
  const cdEl = root.querySelector(".cd");
  let maxId = null, timer = null, tick = null, nextAt = 0, stopped = false;

  function footer(state) {
    const st = state || {};
    const auto = st.enabled ? `Feeds auto-fetch every ${st.interval_minutes} min${st.last_run ? `, last ${ago(st.last_run)}` : ""}.` : "Feed auto-fetch is off (Settings).";
    foot.innerHTML = `Shows what is stored in the database. ${auto}`;
  }

  async function load(initial) {
    try {
      const params = new URLSearchParams({ kind, limit });
      const res = await api(`/dashboard/news?${params}`);
      // Feeds sometimes carry the same headline twice under different links.
      const seen = new Set([...list.querySelectorAll(".news-item .title")].map((e) => e.textContent.trim().toLowerCase()));
      if (initial || maxId == null) seen.clear();
      res.items.forEach((it) => (it.title = decode(it.title)));
      res.items = res.items.filter((it) => { const k = it.title.trim().toLowerCase(); if (seen.has(k)) return false; seen.add(k); return true; });
      footer(res.auto_refresh);
      if (initial || maxId == null) {
        list.innerHTML = res.items.length ? res.items.map((it) => itemHtml(it, false)).join("") : `<div class="empty-state">No ${kind} stored yet.</div>`;
      } else {
        const known = new Set([...list.querySelectorAll("[data-id]")].map((e) => +e.dataset.id));
        const fresh = res.items.filter((it) => !known.has(it.id) && it.id > maxId);
        if (fresh.length) {
          const frag = document.createElement("div");
          frag.innerHTML = fresh.map((it) => itemHtml(it, true)).join("");
          list.prepend(...frag.children);
          while (list.children.length > limit + 20) list.lastElementChild.remove();
          if (list.scrollTop > 40) {
            let pill = list.querySelector(".newpill");
            if (!pill) { pill = h(`<button class="newpill"></button>`); pill.onclick = () => { list.scrollTo({ top: 0, behavior: "smooth" }); pill.remove(); }; list.prepend(pill); }
            pill.textContent = `${fresh.length} new`;
          }
        }
      }
      maxId = res.max_id;
    } catch (e) {
      if (initial) list.innerHTML = `<div class="err">News unavailable: ${esc(e.message)}</div>`;
    }
  }

  function schedule() {
    clearTimeout(timer); clearInterval(tick);
    const secs = settings.get("newsPollSeconds");
    nextAt = Date.now() + secs * 1000;
    timer = setTimeout(async () => { if (stopped) return; await load(false); schedule(); }, secs * 1000);
    const paint = () => {
      const left = Math.max(0, (nextAt - Date.now()) / 1000);
      ringFg.style.strokeDashoffset = String(50.3 * (1 - left / secs));
      cdEl.textContent = `${Math.ceil(left)}s`;
    };
    paint(); tick = setInterval(paint, 1000);
  }

  root.querySelectorAll(".news-tabs button").forEach((b) => b.addEventListener("click", async () => {
    kind = b.dataset.k; settings.set("newsKind", kind);
    root.querySelectorAll(".news-tabs button").forEach((x) => x.classList.toggle("on", x === b));
    maxId = null; await load(true); schedule();
  }));
  root.querySelector("[data-refresh]").addEventListener("click", async (e) => {
    const btn = e.currentTarget; btn.disabled = true;
    try { await api("/dashboard/news/refresh-now", { method: "POST" }); } catch (_) {}
    await load(false); schedule(); btn.disabled = false;
  });
  const onSettings = (e) => { if (e.detail.k === "newsPollSeconds") schedule(); };
  window.addEventListener("dv:settings", onSettings);

  load(true).then(schedule);
  return { el: root, destroy() { stopped = true; clearTimeout(timer); clearInterval(tick); window.removeEventListener("dv:settings", onSettings); } };
}
