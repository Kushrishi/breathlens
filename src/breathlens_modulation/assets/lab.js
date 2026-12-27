// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
const byId = (id) => document.getElementById(id);
const finite = Number.isFinite;
const HYBRID = "hybrid-median6-v1";
const names = ["Main estimate", "Strict estimate"];
const channels = ["Baseline", "Pulse height", "Beat timing"];
const SECOND = ", second method";
// The method's own name for each plain label, shown small beneath it.
function technical(name) {
  const hybrid = record.source.estimator === HYBRID;
  return {
    [names[0]]: hybrid ? "six-rate median" : "three-channel median",
    [names[1]]: hybrid ? "agreement median" : "agreement mean",
    [channels[0]]: "pulse floor",
    [channels[1]]: "pulse amplitude",
    [channels[2]]: "pulse interval",
  }[name] || (name.endsWith(SECOND) ? "autoregressive spectrum" : "");
}
function label(node, name) {
  node.textContent = name;
  const small = document.createElement("small");
  small.textContent = technical(name);
  if (small.textContent) node.append(small);
}
const ORIGINS = {
  "Generated analytic modulation": "Example signals made by a program",
  "Channels derived from raw PPG": "Signals taken from a pulse recording",
  "Imported modulation channels": "Breathing signals from a file",
};
const number = BreathLensOverview.rate;
const timeLabel = BreathLensOverview.clock;
const overview = BreathLensOverview.create(byId("map"), selectInterval);
let record,
  recordDigest,
  selected = 0,
  traces = [],
  notes = new Map(),
  sourceDigest,
  importVersion = 0;
async function digest(text) {
  const buffer = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(text),
  );
  return Array.from(new Uint8Array(buffer), (v) =>
    v.toString(16).padStart(2, "0"),
  ).join("");
}
function validate(data) {
  if (
    data?.schema !== "breathlens.modulation.v1" ||
    data.fs !== 4 ||
    typeof data.name !== "string" ||
    typeof data.source?.type !== "string" ||
    !Array.isArray(data.intervals) ||
    !data.intervals.length
  )
    throw Error("Expected a nonempty BreathLens 4 Hz modulation recording.");
  let previous = null;
  for (const row of data.intervals) {
    if (
      !finite(row.start) ||
      row.start < 0 ||
      !finite(row.end) ||
      Math.abs(row.end - row.start - 60) > 1e-8 ||
      (previous !== null && row.start < previous - 1e-8)
    )
      throw Error("The minute clock is inconsistent.");
    if (
      !(row.ref === null || (finite(row.ref) && row.ref >= 0)) ||
      !Array.isArray(row.rates) ||
      row.rates.length !== 5 ||
      !row.rates.every((v) => v === null || (finite(v) && v >= 0))
    )
      throw Error("A rate or reference is invalid.");
    if (
      row.spectral !== undefined &&
      (data.source.estimator !== HYBRID ||
        !Array.isArray(row.spectral) ||
        row.spectral.length !== 3 ||
        !row.spectral.every((v) => v === null || (finite(v) && v >= 0)))
    )
      throw Error("A spectral rate is invalid.");
    if (
      row.range !== undefined &&
      (!row.range ||
        !finite(row.range.low) ||
        !finite(row.range.high) ||
        !finite(row.range.level) ||
        row.range.low > row.range.high)
    )
      throw Error("A reading range is invalid.");
    if (
      row.neural !== undefined &&
      row.neural !== null &&
      !(finite(row.neural) && row.neural >= 0)
    )
      throw Error("A network rate is invalid.");
    if (data.source.estimator === HYBRID && row.spectral === undefined)
      throw Error("The hybrid estimator requires spectral rates.");
    if (
      !Array.isArray(row.traces) ||
      row.traces.length !== 3 ||
      row.traces.some(
        (t) =>
          !Array.isArray(t) ||
          t.length !== 240 ||
          t.some((v) => v !== null && !finite(v)),
      )
    )
      throw Error("Expected three 240-sample traces for each minute.");
    previous = row.end;
  }
}
function asRow(c) {
  return {
    start: c.start,
    end: c.end,
    a: c.rates[3],
    b: c.rates[4],
    ref: c.ref,
  };
}
async function openEnvelope(wrapper, version) {
  if (
    !wrapper ||
    typeof wrapper.body !== "string" ||
    typeof wrapper.sha256 !== "string" ||
    (await digest(wrapper.body)) !== wrapper.sha256
  )
    throw Error("The file content checksum failed.");
  const item = JSON.parse(wrapper.body);
  const excerpt = item.schema === "breathlens.modulation.investigation.v1";
  const data = excerpt ? item.recording : item;
  validate(data);
  if (
    excerpt &&
    (data.intervals.length !== 1 ||
      !Number.isInteger(item.cursor) ||
      item.cursor < 0 ||
      item.cursor > 239 ||
      typeof item.note !== "string" ||
      item.note.length > 1200 ||
      !/^[0-9a-f]{64}$/.test(item.originDigest))
  )
    throw Error("Invalid investigation context.");
  if (version !== importVersion) return;
  record = data;
  recordDigest = wrapper.sha256;
  sourceDigest = excerpt ? item.originDigest : recordDigest;
  notes = new Map(excerpt ? [[0, item.note]] : []);
  const hybrid = data.source.estimator === HYBRID;
  byId("origin").textContent =
    (ORIGINS[data.source.type] || data.source.type) +
    (data.source.estimator === "count-advanced-plateau-merge-v1"
      ? " · plateau-merging estimator (not RRest)"
      : hybrid
        ? " · method: RRest's Count Advanced plus AR spectra (hybrid)"
        : "");
  byId("metadata").textContent =
    data.name +
    " · " +
    data.intervals.length +
    " full minute" +
    (data.intervals.length === 1 ? "" : "s") +
    " · three breathing signals, 4 samples a second (4 Hz)";
  overview.setData(data.intervals.map(asRow), names);
  selectInterval(0, excerpt ? item.cursor : 120);
  byId("error").hidden = true;
}
function svgNode(tag, attrs, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}
function drawTrace(ch) {
  const width = Math.max(ch.svg.clientWidth, 160),
    left = 43,
    right = width - 8;
  const valid = ch.values.filter(finite);
  let low = valid.length ? Math.min(...valid) : 0,
    high = valid.length ? Math.max(...valid) : 1;
  if (low === high) {
    low -= 0.5;
    high += 0.5;
  }
  const x = (i) => left + ((right - left) * i) / 239,
    y = (v) => 52 - (43 * (v - low)) / (high - low);
  ch.position = x;
  ch.svg.setAttribute("viewBox", "0 0 " + width + " 76");
  ch.svg.replaceChildren();
  for (const level of [low, high])
    ch.svg.append(
      svgNode("line", { x1: left, x2: right, y1: y(level), y2: y(level) }),
      svgNode(
        "text",
        { x: left - 4, y: y(level) + 3, "text-anchor": "end" },
        number(level),
      ),
    );
  for (const i of [0, 120, 239])
    ch.svg.append(
      svgNode(
        "text",
        {
          x: x(i),
          y: 72,
          "text-anchor": i === 0 ? "start" : i === 239 ? "end" : "middle",
        },
        timeLabel(record.intervals[selected].start + i / 4),
      ),
    );
  let pen = false;
  const parts = [];
  for (const [i, v] of ch.values.entries()) {
    if (!finite(v)) {
      pen = false;
      continue;
    }
    parts.push((pen ? "L" : "M") + x(i).toFixed(2) + " " + y(v).toFixed(2));
    pen = true;
  }
  ch.marker = svgNode("line", { class: "position", y1: 0, y2: 57 });
  ch.svg.append(
    svgNode("path", { d: parts.join(" ") }),
    ch.marker,
  );
}
function cursor() {
  const i = Number(byId("time").value);
  const label = timeLabel(record.intervals[selected].start + i / 4);
  byId("readout").textContent = label;
  byId("time").setAttribute("aria-valuetext", label + " recording time");
  for (const ch of traces) {
    ch.marker.setAttribute("x1", ch.position(i));
    ch.marker.setAttribute("x2", ch.position(i));
    ch.read.textContent = finite(ch.values[i])
      ? Number(ch.values[i].toFixed(4)).toString()
      : "Missing";
  }
}
function selectInterval(index, position = 120) {
  if (!record) return;
  selected = index;
  overview.select(index);
  const c = record.intervals[index];
  byId("time").value = String(position);
  byId("note").value = notes.get(index) || "";
  byId("window").textContent = timeLabel(c.start) + " – " + timeLabel(c.end);
  let explanation = BreathLensOverview.assessment(asRow(c), names).text;
  const values = c.rates.slice(0, 3).concat(c.spectral || []);
  if (values.every(finite) && c.rates[4] === null) {
    const mean = values.reduce((s, v) => s + v, 0) / values.length;
    const sd = Math.sqrt(
      values.reduce((s, v) => s + (v - mean) ** 2, 0) / (values.length - 1),
    );
    explanation =
      (c.spectral ? "Six rates span " : "Channel rates span ") +
      number(Math.min(...values)) +
      "–" +
      number(Math.max(...values)) +
      "/min. Their spread (standard deviation) is " +
      number(sd) +
      "/min. The " +
      names[1].toLowerCase() +
      " is withheld above 4/min.";
  }
  if (c.range) {
    const half = (c.range.high - c.range.low) / 2;
    explanation +=
      " Likely range: " +
      number(c.range.low) +
      "–" +
      number(c.range.high) +
      "/min (" +
      Math.round(c.range.level * 100) +
      "%)" +
      (half > 3 ? ", wide, so check this minute." : ".");
  }
  byId("verdict").textContent = explanation;
  byId("outputs").replaceChildren();
  for (const [name, val] of [
    ...names.map((n, i) => [n, c.rates[i + 3]]),
    ...(c.range
      ? [[Math.round(c.range.level * 100) + "% range", c.range]]
      : []),
    ...(c.neural !== undefined ? [["Neural network", c.neural]] : []),
    // Show the reference only when the record carries one, so a recording
    // without a reference does not read as one that failed a check.
    ...(record.intervals.some((r) => finite(r.ref)) ? [["Reference", c.ref]] : []),
    ...channels.map((n, i) => [n, c.rates[i]]),
    ...(c.spectral || []).map((v, i) => [channels[i] + SECOND, v]),
  ]) {
    const row = document.createElement("div"),
      term = document.createElement("dt"),
      v = document.createElement("dd");
    label(term, name);
    v.textContent =
      val && typeof val === "object"
        ? number(val.low) + "–" + number(val.high) + " /min"
        : finite(val)
          ? number(val) + " /min"
          : name === "Reference"
            ? "Excluded"
            : "Withheld";
    if (v.textContent === "Withheld") v.className = "held";
    row.append(term, v);
    byId("outputs").append(row);
  }
  byId("traces").replaceChildren();
  traces = channels.map((name, k) => {
    const section = document.createElement("div"),
      head = document.createElement("div"),
      title = document.createElement("strong"),
      read = document.createElement("samp");
    section.className = "signal";
    head.className = "measure";
    label(title, name);
    const svg = svgNode("svg", {
      class: "chart",
      role: "img",
      "aria-label": name + " signal, in the recording's own units",
    });
    head.append(title, read);
    section.append(head, svg);
    byId("traces").append(section);
    const ch = { values: c.traces[k], svg, read };
    drawTrace(ch);
    svg.onclick = (e) => {
      const bounds = svg.getBoundingClientRect();
      byId("time").value = String(
        Math.round(
          239 *
            Math.max(
              0,
              Math.min(1, (e.clientX - bounds.left - 43) / (bounds.width - 51)),
            ),
        ),
      );
      cursor();
    };
    return ch;
  });
  cursor();
}
function error(message) {
  byId("error").textContent = message;
  byId("error").hidden = false;
}
byId("file").onchange = async () => {
  const version = ++importVersion;
  try {
    const f = byId("file").files[0];
    if (f) await openEnvelope(JSON.parse(await f.text()), version);
  } catch (e) {
    if (version === importVersion)
      error(e.message + " The previous recording remains open.");
  } finally {
    byId("file").value = "";
  }
};
byId("time").oninput = cursor;
byId("note").oninput = () => notes.set(selected, byId("note").value);
byId("save").onclick = async () => {
  try {
    const recording = { ...record, intervals: [record.intervals[selected]] };
    const body = JSON.stringify({
      schema: "breathlens.modulation.investigation.v1",
      originDigest: sourceDigest,
      recording,
      cursor: Number(byId("time").value),
      note: notes.get(selected) || "",
    });
    const bytes = JSON.stringify({ body, sha256: await digest(body) });
    const url = URL.createObjectURL(
      new Blob([bytes], { type: "application/json" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "BreathLens_modulation_investigation.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  } catch (e) {
    error(e.message);
  }
};
new ResizeObserver(() => {
  if (traces.length) {
    traces.forEach(drawTrace);
    cursor();
  }
}).observe(byId("traces"));
BreathLensOverview.applyTheme(byId("theme"));
openEnvelope(JSON.parse(byId("data").textContent), importVersion).catch((e) =>
  error(e.message),
);
// When embedded (the browser page), report the content height so the frame shows
// the whole review instead of clipping it.
if (window.parent !== window) document.documentElement.dataset.embedded = "";
if (window.parent !== window && typeof ResizeObserver === "function")
  new ResizeObserver(() =>
    window.parent.postMessage(
      { breathlensHeight: document.documentElement.scrollHeight },
      "*",
    ),
  ).observe(document.body);
