// Formatting, DOM and settings helpers shared by every page.

export const API = "/api/v1";

export async function api(path, opts = {}) {
  const r = await fetch(API + path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) {}
    throw new Error(msg);
  }
  return r.json();
}

// Small in-memory cache so moving between pages does not refetch everything.
const cache = new Map();
export async function cached(path, ttlMs = 60_000) {
  const hit = cache.get(path);
  if (hit && Date.now() - hit.t < ttlMs) return hit.p;
  const p = api(path).catch((e) => { cache.delete(path); throw e; });
  cache.set(path, { t: Date.now(), p });
  return p;
}
export function invalidate(prefix) { for (const k of cache.keys()) if (k.startsWith(prefix)) cache.delete(k); }

// ------------------------------------------------------------- settings
const DEFAULTS = {
  theme: "dark",            // dark | light | system
  intro: "session",         // always | session | never
  newsPollSeconds: 60,
  defaultIndex: "NIF50",
  numberFormat: "en-IN",    // en-IN (lakh/crore grouping) | en-US
  reduceMotion: false,
  heatPeriod: "1D",
  newsKind: "headlines",
};
export const settings = {
  get(k) {
    try { const v = JSON.parse(localStorage.getItem("dv.settings") || "{}"); return k in v ? v[k] : DEFAULTS[k]; }
    catch (_) { return DEFAULTS[k]; }
  },
  set(k, val) {
    try {
      const v = JSON.parse(localStorage.getItem("dv.settings") || "{}");
      v[k] = val; localStorage.setItem("dv.settings", JSON.stringify(v));
    } catch (_) {}
    window.dispatchEvent(new CustomEvent("dv:settings", { detail: { k, val } }));
  },
  reset() { try { localStorage.removeItem("dv.settings"); } catch (_) {} },
};

export function applyTheme() {
  let t = settings.get("theme");
  if (t === "system") t = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  document.documentElement.dataset.theme = t;
  document.documentElement.dataset.motion = settings.get("reduceMotion") ? "reduce" : "";
}

// ------------------------------------------------------------- formatting
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function num(v, d = 2) {
  if (v == null || !isFinite(v)) return "—";
  return Number(v).toLocaleString(settings.get("numberFormat"), { minimumFractionDigits: d, maximumFractionDigits: d });
}
export function pct(v, d = 2, sign = true) {
  if (v == null || !isFinite(v)) return "—";
  return `${sign && v > 0 ? "+" : ""}${num(v, d)}%`;
}
export function signed(v, d = 2) {
  if (v == null || !isFinite(v)) return "—";
  return `${v > 0 ? "+" : ""}${num(v, d)}`;
}
export const cls = (v) => (v == null || !isFinite(v) ? "flat" : v > 0 ? "up" : v < 0 ? "down" : "flat");

export function fmtDate(d, opts = { day: "numeric", month: "short", year: "numeric" }) {
  if (!d) return "—";
  const x = typeof d === "string" && d.length === 10 ? new Date(d + "T00:00:00") : new Date(d);
  return x.toLocaleDateString("en-IN", opts);
}
export function ago(ts) {
  if (!ts) return "";
  const s = (Date.now() - new Date(ts).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d ago`;
  return fmtDate(ts, { day: "numeric", month: "short" });
}
export function daysBetween(a, b) { return Math.round((new Date(b) - new Date(a)) / 864e5); }

export function h(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; }

export function sparkline(values, w = 160, h = 32) {
  if (!values || values.length < 2) return `<svg class="spark" viewBox="0 0 ${w} ${h}"></svg>`;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - 2 - ((v - lo) / span) * (h - 4)]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  const up = values[values.length - 1] >= values[0];
  const col = up ? "var(--up)" : "var(--down)";
  const id = "sg" + Math.random().toString(36).slice(2, 8);
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".28"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs>
    <path d="${d}L${w},${h}L0,${h}Z" fill="url(#${id})"/><path d="${d}" fill="none" stroke="${col}" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`;
}

// Count-up animation for headline numbers.
export function countUp(el, to, fmt, ms = 900) {
  if (to == null || !isFinite(to) || settings.get("reduceMotion")) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 3);
    el.textContent = fmt(to * e);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

export function heatColor(v, scale = 3) {
  if (v == null || !isFinite(v)) return "var(--panel-2)";
  const k = Math.max(-1, Math.min(1, v / scale));
  const a = 0.25 + Math.abs(k) * 0.7;
  return k >= 0 ? `rgba(18, 160, 112, ${a})` : `rgba(222, 62, 72, ${a})`;
}

export const ICONS = {
  home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  index: '<path d="M3 17l5-5 4 4 8-8"/><path d="M14 8h6v6"/>',
  news: '<rect x="3" y="4" width="15" height="16" rx="2"/><path d="M18 8h3v10a2 2 0 0 1-2 2"/><path d="M7 8h7M7 12h7M7 16h4"/>',
  screener: '<path d="M4 5h16l-6 7v6l-4 2v-8z"/>',
  technical: '<path d="M6 3v18M6 7h-2v8h2M12 3v18M12 5h-2v6h2M18 3v18M18 10h-2v9h2"/>',
  fundamental: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  sentiment: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1.1-4.6A8 8 0 1 1 21 12z"/><path d="M9 11h.01M15 11h.01M9.5 14.5c1.4 1 3.6 1 5 0"/>',
  market: '<circle cx="12" cy="12" r="9"/><path d="M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18M3 12h18"/>',
  risk: '<path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z"/><path d="M9 12l2 2 4-4"/>',
  portfolio: '<path d="M12 3v9l7 4"/><circle cx="12" cy="12" r="9"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  classic: '<path d="M4 4h16v16H4z"/><path d="M4 9h16M9 9v11"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
};
export const icon = (name, extra = "") =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" ${extra}>${ICONS[name] || ""}</svg>`;

export const LOGO = `<svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="lg1" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#4f7dff"/><stop offset="1" stop-color="#a78bfa"/></linearGradient></defs>
  <rect x="2" y="2" width="60" height="60" rx="16" fill="url(#lg1)"/>
  <path d="M17 44V26M17 30h0" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".55"/>
  <rect x="14" y="30" width="6" height="10" rx="1.5" fill="#fff" opacity=".55"/>
  <path d="M29 42V20" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".8"/>
  <rect x="26" y="24" width="6" height="12" rx="1.5" fill="#fff" opacity=".8"/>
  <path d="M41 38V14" stroke="#fff" stroke-width="3" stroke-linecap="round"/>
  <rect x="38" y="17" width="6" height="14" rx="1.5" fill="#fff"/>
  <path d="M12 50c10-2 22-8 38-26" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round"/>
  <path d="M43 22l8-1-1 8" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
