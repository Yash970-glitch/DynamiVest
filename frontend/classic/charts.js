/* Minimal dependency-free SVG charts: line/area series with an optional band, hover crosshair. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function niceTicks(min, max, count) {
    if (!isFinite(min) || !isFinite(max)) return [];
    if (min === max) { min -= 1; max += 1; }
    const span = max - min;
    const step0 = Math.pow(10, Math.floor(Math.log10(span / count)));
    const err = (count * step0) / span;
    const step = step0 * (err <= 0.15 ? 10 : err <= 0.35 ? 5 : err <= 0.75 ? 2 : 1);
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(+v.toFixed(10));
    return out;
  }

  /**
   * lineChart(container, {
   *   series: [{name, color, dash, points: [{x: Date|number, y}]}],
   *   band: {color, points: [{x, lo, hi}]},
   *   yFormat, xFormat, height, refLine: {y, label}
   * })
   */
  function lineChart(container, opts) {
    container.innerHTML = "";
    container.classList.add("chart");
    const W = Math.max(container.clientWidth || 640, 320);
    const H = opts.height || 260;
    const m = { t: 10, r: 14, b: 26, l: 56 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const all = [];
    (opts.series || []).forEach((s) => s.points.forEach((p) => p.y != null && isFinite(p.y) && all.push(p)));
    const band = opts.band && opts.band.points ? opts.band.points.filter((p) => p.lo != null && p.hi != null) : [];
    if (!all.length && !band.length) { container.innerHTML = '<p class="muted">No data.</p>'; return; }
    const xs = all.map((p) => +p.x).concat(band.map((p) => +p.x));
    const ys = all.map((p) => p.y).concat(band.flatMap((p) => [p.lo, p.hi]));
    if (opts.refLine) ys.push(opts.refLine.y);
    let x0 = Math.min(...xs), x1 = Math.max(...xs);
    let y0 = Math.min(...ys), y1 = Math.max(...ys);
    const pad = (y1 - y0) * 0.06 || 1;
    y0 -= pad; y1 += pad;
    if (x0 === x1) x1 = x0 + 1;
    const X = (v) => m.l + ((+v - x0) / (x1 - x0)) * iw;
    const Y = (v) => m.t + (1 - (v - y0) / (y1 - y0)) * ih;
    const yf = opts.yFormat || ((v) => v.toLocaleString(undefined, { maximumFractionDigits: 2 }));
    const shortSpan = x1 - x0 < 400 * 864e5;
    const xf = opts.xFormat || ((v) => {
      const d = new Date(v);
      return shortSpan
        ? d.toLocaleDateString(undefined, { day: "numeric", month: "short" })
        : d.toLocaleDateString(undefined, { month: "short", year: "2-digit" });
    });

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.label || "chart" }, container);
    const grid = el("g", { class: "grid" }, svg);
    const axis = el("g", { class: "axis" }, svg);
    niceTicks(y0, y1, 5).forEach((t) => {
      el("line", { x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }, grid);
      const tx = el("text", { x: m.l - 6, y: Y(t) + 4, "text-anchor": "end" }, axis);
      tx.textContent = yf(t);
    });
    const nx = Math.max(2, Math.floor(iw / 110));
    for (let i = 0; i <= nx; i++) {
      const v = x0 + ((x1 - x0) * i) / nx;
      const tx = el("text", { x: X(v), y: H - 6, "text-anchor": i === 0 ? "start" : i === nx ? "end" : "middle" }, axis);
      tx.textContent = xf(v);
    }
    if (opts.refLine) {
      el("line", { x1: m.l, x2: W - m.r, y1: Y(opts.refLine.y), y2: Y(opts.refLine.y), stroke: css("--muted"), "stroke-dasharray": "4 4", "stroke-width": 1 }, svg);
      if (opts.refLine.label) {
        const t = el("text", { x: W - m.r, y: Y(opts.refLine.y) - 4, "text-anchor": "end", fill: css("--muted"), "font-size": 11 }, svg);
        t.textContent = opts.refLine.label;
      }
    }
    if (band.length) {
      const top = band.map((p) => `${X(p.x)},${Y(p.hi)}`).join(" ");
      const bot = band.slice().reverse().map((p) => `${X(p.x)},${Y(p.lo)}`).join(" ");
      el("polygon", { points: `${top} ${bot}`, fill: opts.band.color || css("--band"), stroke: "none" }, svg);
    }
    (opts.series || []).forEach((s) => {
      const pts = s.points.filter((p) => p.y != null && isFinite(p.y));
      if (!pts.length) return;
      el("polyline", {
        points: pts.map((p) => `${X(p.x)},${Y(p.y)}`).join(" "),
        fill: "none", stroke: s.color || css("--series-1"), "stroke-width": s.width || 1.8,
        "stroke-dasharray": s.dash || "", "stroke-linejoin": "round", "stroke-linecap": "round",
      }, svg);
    });

    // Hover
    const tip = document.getElementById("tooltip");
    const cross = el("line", { y1: m.t, y2: m.t + ih, stroke: css("--muted"), "stroke-width": 1, opacity: 0 }, svg);
    const hit = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" }, svg);
    const xsSorted = Array.from(new Set(xs)).sort((a, b) => a - b);
    hit.addEventListener("mousemove", (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * W;
      const xv = x0 + ((px - m.l) / iw) * (x1 - x0);
      let best = xsSorted[0];
      for (const v of xsSorted) if (Math.abs(v - xv) < Math.abs(best - xv)) best = v;
      cross.setAttribute("x1", X(best)); cross.setAttribute("x2", X(best)); cross.setAttribute("opacity", 0.5);
      const rows = [];
      (opts.series || []).forEach((s) => {
        const p = s.points.find((q) => +q.x === best);
        if (p && p.y != null) rows.push(`<span style="color:${s.color || css("--series-1")}">■</span> ${s.name}: <b>${yf(p.y)}</b>`);
      });
      const b = band.find((q) => +q.x === best);
      if (b) rows.push(`${opts.band.name || "Band"}: ${yf(b.lo)} – ${yf(b.hi)}`);
      tip.innerHTML = `<div class="muted">${new Date(best).toLocaleDateString()}</div>${rows.join("<br>")}`;
      tip.hidden = false;
      tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - 260) + "px";
      tip.style.top = ev.clientY + 14 + "px";
    });
    hit.addEventListener("mouseleave", () => { tip.hidden = true; cross.setAttribute("opacity", 0); });

    if (opts.legend !== false) {
      const lg = document.createElement("div");
      lg.className = "legend";
      (opts.series || []).forEach((s) => {
        lg.insertAdjacentHTML("beforeend", `<span><span class="sw" style="background:${s.color || css("--series-1")}"></span>${s.name}</span>`);
      });
      if (band.length) lg.insertAdjacentHTML("beforeend", `<span><span class="sw" style="background:${opts.band.color || css("--band")};height:8px"></span>${opts.band.name || "Band"}</span>`);
      container.appendChild(lg);
    }
  }

  window.Charts = { lineChart, css };
})();
