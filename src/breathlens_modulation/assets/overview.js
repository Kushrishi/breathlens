// SPDX-License-Identifier: GPL-3.0-or-later
// Shared, read-only recording navigator. Rates are located at interval endpoints.
const BreathLensOverview = (() => {
  const finite = Number.isFinite;
  const rate = (value) =>
    finite(value) ? Number(value.toFixed(2)).toString() : "—";
  function clock(t) {
    const [whole, fraction] = t.toFixed(8).split(".");
    const s = Number(whole);
    return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
      .slice(s >= 3600 ? 0 : 1)
      .map((v) => String(v).padStart(2, "0"))
      .join(":") + (Number(fraction) ? "." + fraction.replace(/0+$/, "") : "");
  }
  function assessment(row, names) {
    const values = [row.a, row.b],
      held = values
        .map((v, i) => (!finite(v) ? names[i] : null))
        .filter(Boolean);
    if (held.length)
      return {
        issue: true,
        label: "Output unavailable",
        text: held.join(" and ") + " supplied no rate for this endpoint.",
      };
    if (finite(row.ref)) {
      const deltas = values.map((v) => v - row.ref),
        i = Math.abs(deltas[0]) > Math.abs(deltas[1]) ? 0 : 1;
      if (Math.abs(deltas[i]) > 5)
        return {
          issue: true,
          label: "Large error",
          text:
            names[i] +
            " is " +
            rate(Math.abs(deltas[i])) +
            " breaths/min " +
            (deltas[i] > 0 ? "above" : "below") +
            " the reference.",
        };
    }
    if (Math.abs(row.a - row.b) > 2)
      return {
        issue: true,
        label: "Method disagreement",
        text:
          "The two estimates differ by " +
          rate(Math.abs(row.a - row.b)) +
          " breaths/min.",
      };
    return {
      issue: false,
      label: "Paired output",
      text: finite(row.ref)
        ? "Both estimates are available for comparison with the reference."
        : "Both estimates are available. Reference accuracy is unassessed.",
    };
  }
  function applyTheme(button) {
    const media = matchMedia("(prefers-color-scheme: dark)");
    let preferred;
    try {
      preferred = localStorage.getItem("breathlens.appearance.v1");
    } catch {}
    function paint() {
      const dark = preferred ? preferred === "dark" : media.matches;
      document.documentElement.dataset.theme = dark ? "dark" : "light";
      button.textContent = dark ? "Light mode" : "Dark mode";
    }
    button.onclick = () => {
      preferred =
        document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem("breathlens.appearance.v1", preferred);
      } catch {}
      paint();
    };
    media.addEventListener("change", paint);
    paint();
  }
  function create(root, jump) {
    const uid = "recording-endpoint-plot";
    root.innerHTML =
      '<div class="map-heading"><h2>Recording overview</h2><button type="button" class="next-issue">Next exception →</button></div><div class="map-key"><span class="key-a"></span><span class="key-b"></span><span class="key-r">Reference</span><small class="map-gaps" hidden></small><small class="map-unit">breaths/min</small></div><svg class="map-plot" viewBox="0 0 640 66" preserveAspectRatio="none" role="img" aria-label="Respiratory rates at interval endpoints"></svg><div class="map-clock"><span></span><label>Interval endpoint <input type="range" min="1" step="1"></label><span></span></div>';
    const svg = root.querySelector("svg"),
      slider = root.querySelector("input"),
      jumpIssue = root.querySelector("button");
    const bounds = root.querySelectorAll(".map-clock>span");
    let rows = [],
      names = [],
      active = 0,
      issues = [],
      marker,
      xFor;
    svg.id = uid;
    slider.setAttribute("aria-controls", uid);
    function node(tag, attrs, text) {
      const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
      if (text !== undefined) el.textContent = text;
      svg.append(el);
      return el;
    }
    function draw() {
      svg.replaceChildren();
      marker = null;
      if (!rows.length) return;
      const first = rows[0].end,
        last = rows.at(-1).end;
      let low = Infinity,
        high = -Infinity;
      for (const r of rows)
        for (const v of [r.a, r.b, r.ref])
          if (finite(v)) {
            low = Math.min(low, v);
            high = Math.max(high, v);
          }
      if (!finite(low)) {
        low = 0;
        high = 1;
      } else if (low === high) {
        low = Math.max(0, low - 1);
        high += 1;
      }
      const width = Math.max(180, svg.clientWidth);
      // Gutter wide enough for the longer tick label (11 px monospace is about 6.7 px a character).
      const tickEnd = Math.max(30, 4 + 6.7 * Math.max(rate(low).length, rate(high).length)),
        plotLeft = tickEnd + 6;
      svg.setAttribute("viewBox", "0 0 " + width + " 66");
      xFor = (t) =>
        last === first
          ? width / 2
          : plotLeft + ((width - plotLeft - 6) * (t - first)) / (last - first);
      const y = (v) => 52 - (42 * (v - low)) / (high - low);
      for (const v of [low, high]) {
        node("line", {
          x1: plotLeft,
          x2: width - 6,
          y1: y(v),
          y2: y(v),
          class: "map-grid",
        });
        node(
          "text",
          { x: tickEnd, y: y(v) + 3, "text-anchor": "end", class: "map-tick" },
          rate(v),
        );
      }
      for (const key of ["ref", "b", "a"]) {
        let previousEnd = null;
        const parts = [];
        for (const r of rows) {
          if (!finite(r[key])) {
            previousEnd = null;
            continue;
          }
          const x = xFor(r.end),
            py = y(r[key]);
          parts.push(
            (previousEnd !== null && finite(r.start) && r.start <= previousEnd + 1e-8 ? "L" : "M") +
              x.toFixed(2) +
              " " +
              py.toFixed(2) +
              " l0.35 0",
          );
          previousEnd = r.end;
        }
        node("path", { d: parts.join(" "), class: "map-series series-" + key });
      }
      // Endpoint glyphs distinguish two coincident estimates at reviewable zoom.
      if (rows.length <= 36) {
        for (const r of rows) {
          const x = xFor(r.end);
          if (finite(r.a) && finite(r.b) && Math.abs(r.a - r.b) > 2)
            node("line", {
              x1: x,
              x2: x,
              y1: y(r.a),
              y2: y(r.b),
              class: "map-distance",
            });
          if (finite(r.b))
            node("circle", { cx: x, cy: y(r.b), r: 3.4, class: "map-point-b" });
          if (finite(r.a))
            node("circle", {
              cx: x,
              cy: y(r.a),
              r: 1.85,
              class: "map-point-a",
            });
        }
      }
      for (const r of rows)
        if (!finite(r.a) || !finite(r.b)) {
          const x = xFor(r.end);
          node("line", { x1: x, x2: x, y1: 57, y2: 62, class: "map-missing" });
        }
      marker = node("line", { y1: 2, y2: 63, class: "map-selected" });
    }
    function select(index) {
      active = index;
      if (index < 0 || index >= rows.length) return;
      slider.value = String(index + 1);
      jumpIssue.disabled = !issues.length || (issues.length === 1 && issues[0] === index);
      slider.setAttribute(
        "aria-valuetext",
        clock(rows[index].end) + " interval endpoint",
      );
      marker?.setAttribute("x1", xFor(rows[index].end));
      marker?.setAttribute("x2", xFor(rows[index].end));
    }
    function setData(data, labels) {
      rows = data;
      names = labels;
      active = 0;
      root.querySelector(".key-a").textContent = names[0];
      root.querySelector(".key-b").textContent = names[1];
      root.querySelector(".key-r").hidden = !rows.some((r) => finite(r.ref));
      slider.max = String(Math.max(1, rows.length));
      slider.disabled = rows.length < 2;
      issues = rows.flatMap((r, i) => assessment(r, names).issue ? [i] : []);
      jumpIssue.disabled = !issues.length;
      const gaps = rows.filter((r, i) => i > 0 && finite(r.start) && r.start > rows[i - 1].end + 1e-8);
      const gapLabel = root.querySelector(".map-gaps");
      gapLabel.hidden = !gaps.length;
      gapLabel.textContent = gaps.length === 1 ? "1 recording gap" : gaps.length + " recording gaps";
      bounds[0].textContent = rows.length ? clock(rows[0].end) : "—";
      bounds[1].textContent = rows.length ? clock(rows.at(-1).end) : "—";
      draw();
      select(0);
    }
    slider.oninput = () => jump(Number(slider.value) - 1);
    svg.addEventListener("click", (event) => {
      if (!rows.length) return;
      const box = svg.getBoundingClientRect(),
        pos = event.clientX - box.left;
      // Endpoints are ordered by recording time. Prefer the earlier endpoint on ties.
      let low = 0, high = rows.length - 1;
      while (low < high) {
        const mid = Math.floor((low + high) / 2);
        if (xFor(rows[mid].end) < pos) low = mid + 1;
        else high = mid;
      }
      const prev = Math.max(0, low - 1);
      jump(Math.abs(xFor(rows[prev].end) - pos) <= Math.abs(xFor(rows[low].end) - pos) ? prev : low);
    });
    jumpIssue.onclick = () => {
      if (!jumpIssue.disabled) jump(issues.find(i => i > active) ?? issues[0]);
    };
    new ResizeObserver(() => {
      draw();
      select(active);
    }).observe(svg);
    return { setData, select };
  }
  return { create, assessment, applyTheme, clock, rate };
})();
