// SPDX-License-Identifier: GPL-3.0-or-later
// The camera page: finger detection, quality feedback, readings every 3 s with a 90% range,
// and an optional paced-breathing check. Runs entirely in the browser.
import { Camera, Playback, resampleUniform, FS } from "./capture.js";
import { modulationChannels, estimatesHybrid, windowChannels, median, FS_OUT } from "./core.js";
import { qualityFeatures, qualityProbability } from "./quality.js";

const WINDOW = 64, SETTLE = 2, KEEP = 130, PROCESS = 120, STEP = 3;
const MAX_LIGHT = 180, NO_FINGER_LIMIT = 30;   // seconds: the phone's light gets hot
const MOTION_LIMIT = 0.15, MOTION_SHARE = 0.2; // m/s^2 SD within a second; share of a window
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const SPEED = Math.max(1, Number(params.get("speed")) || 1); // tests play the example faster
const fmt = (v) => (Math.round(v * 10) / 10).toFixed(1);
const whole = (v) => String(Math.round(v));

let model = null, ranges = null, evidence = null;
let source = null, state = null, pacer = null;

async function loadModels() {
  const get = (name) => fetch(new URL(name, import.meta.url)).then((r) => { if (!r.ok) throw new Error(name); return r.json(); });
  [model, ranges, evidence] = await Promise.all([get("quality-model.json"), get("range-model.json"), get("evidence.json")]);
}

function freshState(paced) {
  return {
    frames: { t: [], r: [], g: [], b: [] },
    fingerSince: null, collectFrom: null, channel: null, lockedExposure: false,
    perSecond: [], lastSecond: -1, lastReading: -Infinity, readings: [],
    paced, latest: null, done: false,
    startedAt: performance.now(), noFingerSince: performance.now(),
    motion: { samples: [], seconds: [], available: false },
  };
}

// ---------- start / stop ----------
async function start(kind) {
  stop();
  const paced = kind !== "example" && $("pace").value !== "off" ? Number($("pace").value) : null;
  state = freshState(paced);
  show("live");
  $("result").hidden = true; $("paced-result").hidden = true; $("stop").textContent = "Stop";
  setGuide("Starting the camera...");
  try {
    if (kind === "example") {
      const data = await fetch(new URL("example-signal.json", import.meta.url)).then((r) => r.json());
      source = new Playback(data.brightness, SPEED);
      state.example = data;
      $("live-source").textContent = "Stored example: a hospital pulse recording made to look like a phone camera. Reference about 22 breaths/min.";
    } else {
      source = new Camera($("video"));
      $("live-source").textContent = "";
      await startMotion();
    }
    source.onFrame(onFrame);
    const info = await source.start();
    $("detail-camera").textContent = info.label || "camera";
    showCamera(info, kind);
    if (kind !== "example") source.backCameras().then((cams) => { $("switch").hidden = cams.length < 2; }).catch(() => {});
    if (paced) startPacer(paced);
    setGuide(kind === "example" ? "Playing the example." : "Cover the back camera and the light with one fingertip.");
  } catch (error) {
    show("intro");
    const msg = error && error.name === "NotAllowedError" ? "Camera permission was declined. Allow the camera for this page and try again."
      : error && error.name === "NotFoundError" ? "No camera was found. Try the stored example instead."
      : "The camera could not start: " + (error.message || error);
    $("intro-error").textContent = msg;
    $("intro-error").hidden = false;
  }
}

function stop() {
  if (source) source.stop();
  source = null;
  stopPacer();
  stopMotion();
  $("switch").hidden = true;
}

function showCamera(info, kind) {
  $("detail-camera").textContent = info.label || "camera";
  $("detail-torch").textContent = kind === "example" ? "not used" : info.torch ? "on" : "not available for this camera in this browser";
  $("preview").hidden = kind === "example";
}

async function switchCamera() {
  if (!(source instanceof Camera)) return;
  $("switch").disabled = true;
  try {
    const info = await source.next();
    showCamera(info, "camera");
    const paced = state.paced;
    state = freshState(paced);
    setGuide("Switched camera. Cover the lens whose preview turns evenly red.");
  } catch (error) {
    setGuide("Could not switch camera: " + (error.message || error));
  } finally { $("switch").disabled = false; }
}

// ---------- motion (cars, walking, a hand that is not rested) ----------
function onMotion(e) {
  const a = e.accelerationIncludingGravity || e.acceleration;
  if (!a || a.x === null) return;
  state.motion.available = true;
  state.motion.samples.push(Math.hypot(a.x, a.y, a.z));
}
async function startMotion() {
  try {
    if (typeof DeviceMotionEvent !== "undefined" && typeof DeviceMotionEvent.requestPermission === "function") {
      await DeviceMotionEvent.requestPermission(); // iPhone asks once; must follow a tap
    }
  } catch { /* declined: readings go ahead without the motion check */ }
  window.addEventListener("devicemotion", onMotion);
}
function stopMotion() { window.removeEventListener("devicemotion", onMotion); }

/** SD of acceleration over the last second, or null without a motion sensor. */
function motionThisSecond(now) {
  const m = state.motion, x = m.samples;
  m.samples = [];
  if (x.length < 5) return null;
  const mu = x.reduce((a, b) => a + b, 0) / x.length;
  const sd = Math.sqrt(x.reduce((a, b) => a + (b - mu) ** 2, 0) / x.length);
  m.seconds.push({ t: now, sd });
  while (m.seconds.length && m.seconds[0].t < now - KEEP) m.seconds.shift();
  $("detail-motion").textContent = "on";
  return sd;
}

// ---------- per-frame work ----------
function onFrame(frame) {
  if (!state) return;
  if (frame === null) { finish("The example has ended."); return; }
  const f = state.frames;
  f.t.push(frame.t); f.r.push(frame.r); f.g.push(frame.g); f.b.push(frame.b);
  while (f.t.length && f.t[f.t.length - 1] - f.t[0] > KEEP) { f.t.shift(); f.r.shift(); f.g.shift(); f.b.shift(); }
  const wall = (performance.now() - state.startedAt) / 1000;
  if (source instanceof Camera && wall > MAX_LIGHT) {
    finish("Stopped after 3 minutes so the light does not get too warm. Start again for another reading."); return;
  }
  const finger = frame.r > 30 && frame.r / (frame.r + frame.g + frame.b + 1e-9) > 0.5;
  setMeter(frame, finger);
  if (finger) state.noFingerSince = performance.now();
  else if (source instanceof Camera && (performance.now() - state.noFingerSince) / 1000 > NO_FINGER_LIMIT) {
    finish("No fingertip for 30 seconds, so the camera and light were turned off. Press Start over to try again."); return;
  }
  if (!finger) {
    if (state.collectFrom !== null) setGuide("Finger lifted. Cover the camera and the light again to restart the minute.");
    else setGuide("Find the lens: cover the back camera until the small preview turns evenly red. On phones with several lenses this is usually the largest one, and the light may be a little to the side. If the light is near another lens, try Switch camera.");
    state.fingerSince = null; state.collectFrom = null; state.channel = null; state.perSecond = [];
    setProgress(0); setQuality(null); return;
  }
  if (state.fingerSince === null) state.fingerSince = frame.t;
  if (state.collectFrom === null) {
    if (frame.t - state.fingerSince < SETTLE) { setGuide("Finger found. Hold still..."); return; }
    state.collectFrom = frame.t;
    if (!state.lockedExposure && source.lockExposure) {
      state.lockedExposure = true;
      source.lockExposure().then((ok) => { $("detail-exposure").textContent = ok ? "held" : "automatic (this browser cannot hold it)"; });
    }
  }
  if (frame.rSpread !== undefined && frame.rSpread / frame.r > 0.25) setGuide("Partly covered. Slide your fingertip so it covers the whole lens.");
  drawTrace();
  const second = Math.floor(frame.t);
  if (second !== state.lastSecond) { state.lastSecond = second; everySecond(frame.t); }
}

function collected(channel, seconds) {
  const f = state.frames;
  let i = f.t.findIndex((t) => t >= state.collectFrom);
  if (i < 0) return null;
  if (seconds) { const from = f.t[f.t.length - 1] - seconds; while (i < f.t.length && f.t[i] < from) i++; }
  const t = f.t.slice(i), v = f[channel].slice(i);
  if (t.length < 2) return null;
  return resampleUniform(t, v, FS);
}

function everySecond(now) {
  const have = now - state.collectFrom;
  const moving = (motionThisSecond(now) ?? 0) > MOTION_LIMIT;
  const still = "The phone is moving. Rest your hand and phone on something steady. Readings pause while it moves (in a car or while walking they will not work).";
  setProgress(Math.min(have / WINDOW, 1));
  if (have < 10) { setGuide(moving ? still : `Hold still. Checking the signal (${Math.ceil(10 - have)} s)...`); return; }
  const check = (ch) => {
    const x = collected(ch, 10);
    if (!x || x.length < 300) return null;
    const seg = x.slice(x.length - 300);
    try {
      const q = qualityFeatures(Array.from(seg), FS);
      return { p: qualityProbability(model, q.features), hr: q.heartRate };
    } catch { return { p: 0, hr: NaN }; }
  };
  if (!state.channel) {
    const red = check("r"), green = check("g");
    state.channel = (green && red && green.p >= red.p) || (green && !red) ? "g" : "r";
    $("detail-channel").textContent = state.channel === "g" ? "green" : "red";
  }
  const q = check(state.channel);
  if (!q) return;
  state.perSecond.push({ t: now, p: q.p });
  setQuality(q);
  const weak = "Weak pulse. Press lightly (not hard), keep the hand still and rested.";
  if (have < WINDOW) {
    setGuide(moving ? still : q.p >= model.threshold ? `Good signal. Keep still, about ${Math.ceil(WINDOW - have)} s to the first reading.` : weak);
    return;
  }
  setGuide(moving ? still : q.p >= model.threshold ? "Good signal. The reading updates every 3 s; stop whenever you like." : weak);
  if (now - state.lastReading >= STEP - 0.01) { state.lastReading = now; reading(now); }
}

// ---------- a reading ----------
function rangeFor(d, sd) {
  for (const b of ranges.bins) if (sd >= b.sd_from && (b.sd_to === null || sd < b.sd_to)) return [d + b.low, d + b.high];
  return null;
}

function reading(now) {
  const x = collected(state.channel, PROCESS);
  if (!x) return;
  const seconds = x.length / FS;
  let res;
  try {
    const m = modulationChannels(Array.from(x), FS);
    const t0 = Math.floor((seconds - WINDOW) * FS_OUT) / FS_OUT;
    const seg = windowChannels(m.channels, t0, WINDOW);
    res = { ...estimatesHybrid(seg), seg };
  } catch (error) {
    res = { rate: NaN, error: error.message };
  }
  const window = state.perSecond.filter((s) => s.t > now - WINDOW);
  const quality = window.length ? median(window.map((s) => s.p)) : 0;
  let r = { t: now, value: res.rate, sd: res.sd, quality, cta: res.cta, ar: res.ar, seg: res.seg };
  const shaken = state.motion.seconds.filter((m) => m.t > now - WINDOW);
  const movingShare = shaken.length ? shaken.filter((m) => m.sd > MOTION_LIMIT).length / shaken.length : 0;
  r.moving = movingShare;
  if (movingShare > MOTION_SHARE) r.withheld = `the phone was moving for ${Math.round(100 * movingShare)}% of the last minute`;
  else if (!Number.isFinite(res.rate)) r.withheld = "the breathing signals were too irregular to count";
  else if (quality < model.threshold) r.withheld = "the pulse signal was weak for much of the last minute";
  else r.range = rangeFor(res.rate, res.sd);
  state.latest = r;
  state.readings.push(r);
  renderReading(r);
}

// ---------- output ----------
function show(view) {
  for (const v of ["intro", "live"]) $(v).hidden = v !== view;
}
function setGuide(text) { $("guide").textContent = text; }
function setMeter(frame, finger) {
  const even = frame.rSpread === undefined ? 1 : Math.max(0, 1 - frame.rSpread / Math.max(frame.r, 1) / 0.5);
  $("meter-red").style.width = `${Math.min(100, frame.r / 2.55).toFixed(0)}%`;
  $("meter-even").style.width = `${(100 * even).toFixed(0)}%`;
  $("meter").dataset.ok = finger && even > 0.5 ? "yes" : "no";
}
function setProgress(f) {
  const ring = $("ring-arc"), c = 2 * Math.PI * 34;
  ring.setAttribute("stroke-dasharray", `${(c * f).toFixed(1)} ${c.toFixed(1)}`);
  $("ring-text").textContent = f >= 1 ? "live" : `${Math.round(f * WINDOW)} s`;
}
function setQuality(q) {
  const el = $("quality");
  if (!q) { el.textContent = "Pulse: looking"; el.dataset.level = "none"; $("pulse").textContent = "--"; return; }
  const good = q.p >= model.threshold;
  el.textContent = good ? "Pulse signal: good" : "Pulse signal: weak";
  el.dataset.level = good ? "good" : "weak";
  $("pulse").textContent = Number.isFinite(q.hr) ? whole(q.hr) : "--";
}

function renderReading(r) {
  const card = $("result");
  card.hidden = false;
  if (r.withheld) {
    $("value").textContent = "No reading";
    $("range").textContent = `Withheld: ${r.withheld}. Keep still; a new reading comes every 3 s.`;
  } else {
    $("value").textContent = `${whole(r.value)} breaths/min`;
    $("range").textContent = r.range ? `90% range ${whole(r.range[0])} to ${whole(r.range[1])}` : "no range";
  }
  if (state.example) $("range").textContent += `. Reference for this recording: about ${whole(Math.min(...state.example.reference_per_minute))} to ${whole(Math.max(...state.example.reference_per_minute))} breaths/min.`;
  $("checked").textContent = evidence.checked;
  $("notchecked").textContent = evidence.not_checked;
  if (state.paced && !r.withheld) {
    const inside = r.range && r.range[0] <= state.paced && state.paced <= r.range[1];
    $("paced-result").hidden = false;
    $("paced-result").textContent = `You were guided at ${state.paced} breaths/min. ` +
      (inside ? "That is inside the range." : "That is outside the range.") +
      ` Error ${fmt(Math.abs(r.value - state.paced))} breaths/min.`;
  }
  drawRates(r);
  drawChannels(r);
  drawHistory();
}

function finish(text) {
  stop();
  $("stop").textContent = "Start over";
  setGuide(text);
  if (state && state.paced && state.latest && !state.latest.withheld) saveCheck(state.latest, state.paced);
}

// ---------- paced-breathing check ----------
function startPacer(rate) {
  const el = $("pacer"); el.hidden = false;
  const period = 60 / rate, t0 = performance.now();
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const tick = () => {
    const phase = (((performance.now() - t0) / 1000) % period) / period;
    const inhale = phase < 0.4; // breathe in for 40% of each cycle
    $("pacer-word").textContent = inhale ? "Breathe in" : "Breathe out";
    const s = inhale ? phase / 0.4 : 1 - (phase - 0.4) / 0.6;
    if (!reduce) $("pacer-dot").style.transform = `scale(${(0.45 + 0.55 * (0.5 - 0.5 * Math.cos(Math.PI * s))).toFixed(3)})`;
    pacer = requestAnimationFrame(tick);
  };
  $("pacer-rate").textContent = `${rate} breaths/min`;
  tick();
}
function stopPacer() { if (pacer) cancelAnimationFrame(pacer); pacer = null; $("pacer").hidden = true; }

function saveCheck(r, paced) {
  const log = JSON.parse(localStorage.getItem("breathlens-checks") || "[]");
  log.push({ when: new Date().toISOString(), guided: paced, value: Number(fmt(r.value)),
    low: r.range ? Number(fmt(r.range[0])) : null, high: r.range ? Number(fmt(r.range[1])) : null,
    channel: state.channel, torch: $("detail-torch").textContent, ua: navigator.userAgent });
  localStorage.setItem("breathlens-checks", JSON.stringify(log));
  renderChecks();
}
function renderChecks() {
  const log = JSON.parse(localStorage.getItem("breathlens-checks") || "[]");
  $("checks").hidden = log.length === 0;
  if (!log.length) return;
  const inside = log.filter((c) => c.low !== null && c.low <= c.guided && c.guided <= c.high).length;
  $("checks-summary").textContent = `Your guided checks on this device: ${inside} of ${log.length} inside the 90% range.`;
  $("checks-download").href = URL.createObjectURL(new Blob([JSON.stringify(log, null, 1)], { type: "application/json" }));
}

function machineResult() {
  const r = state && state.latest;
  if (!r) return null;
  return {
    value: r.withheld ? null : Number(fmt(r.value)), unit: "breaths/min",
    range: r.range ? { low: Number(fmt(r.range[0])), high: Number(fmt(r.range[1])), level: 0.9, method: ranges.name } : null,
    evidence: { level: evidence.level, label: evidence.level_label, data: evidence.data },
    limits: evidence.limits, withheld: r.withheld || null,
    guided_rate: state.paced, method: "BreathLens hybrid median, 64 s window, phone camera",
  };
}

// ---------- drawing ----------
function canvasCtx(id) {
  const c = $(id), dpr = window.devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const ctx = c.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
  return [ctx, w, h];
}
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function drawTrace() {
  const f = state.frames, ch = state.channel || "g";
  if (f.t.length < 10) return;
  const end = f.t[f.t.length - 1];
  let i = f.t.length - 1; while (i > 0 && f.t[i - 1] > end - 6) i--;
  const t = f.t.slice(i), v = f[ch].slice(i);
  // remove the slow level so the pulse fills the band
  const k = 15, base = v.map((_, j) => { let s = 0, n = 0; for (let q = Math.max(0, j - k); q <= Math.min(v.length - 1, j + k); q++) { s += v[q]; n++; } return s / n; });
  const y = v.map((_, j) => (v[Math.max(0, j - 1)] + v[j] + v[Math.min(v.length - 1, j + 1)]) / 3 - base[j]);
  const lo = Math.min(...y), hi = Math.max(...y), span = hi - lo || 1;
  const [ctx, w, h] = canvasCtx("trace");
  ctx.strokeStyle = css("--mark"); ctx.lineWidth = 2; ctx.beginPath();
  t.forEach((tt, j) => { const px = w * (1 - (end - tt) / 6), py = h * 0.12 + h * 0.76 * ((y[j] - lo) / span); j ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
  ctx.stroke();
}

function drawRates(r) {
  const [ctx, w, h] = canvasCtx("rates");
  const lo = 0, hi = 60, X = (v) => 16 + (w - 32) * (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo);
  ctx.font = "12px Manrope, system-ui, sans-serif"; ctx.fillStyle = css("--muted"); ctx.textAlign = "center";
  for (let v = 0; v <= 60; v += 10) { ctx.fillText(String(v), X(v), h - 4); ctx.fillRect(X(v), h - 22, 1, 5); }
  ctx.fillRect(16, h - 22, w - 32, 1);
  if (r.range) { ctx.fillStyle = css("--band"); ctx.fillRect(X(r.range[0]), 8, X(r.range[1]) - X(r.range[0]), h - 34); }
  const rows = [["counted", r.cta || []], ["spectrum", r.ar || []]];
  rows.forEach(([, vals], k) => vals.forEach((v) => {
    if (!Number.isFinite(v)) return;
    ctx.beginPath(); ctx.arc(X(v), 20 + k * 16, 5, 0, 2 * Math.PI);
    ctx.fillStyle = k ? css("--accent") : css("--mark"); ctx.fill();
  }));
  if (Number.isFinite(r.value)) { ctx.fillStyle = css("--ink"); ctx.fillRect(X(r.value) - 1, 6, 2, h - 30); }
}

function drawChannels(r) {
  const [ctx, w, h] = canvasCtx("channels");
  if (!r.seg) return;
  const names = ["Baseline", "Pulse height", "Pulse timing"], rowH = h / 3;
  ctx.font = "12px Manrope, system-ui, sans-serif"; ctx.textAlign = "left";
  r.seg.forEach((c, k) => {
    const a = Array.from(c), lo = Math.min(...a), hi = Math.max(...a), span = hi - lo || 1;
    ctx.fillStyle = css("--muted"); ctx.fillText(names[k], 0, k * rowH + 13);
    ctx.strokeStyle = css("--accent"); ctx.lineWidth = 1.5; ctx.beginPath();
    a.forEach((v, j) => { const px = 96 + (w - 100) * j / (a.length - 1), py = k * rowH + 4 + (rowH - 10) * (1 - (v - lo) / span); j ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
    ctx.stroke();
  });
}

function drawHistory() {
  const rs = state.readings.filter((r) => Number.isFinite(r.value) && !r.withheld);
  $("history-block").hidden = rs.length < 2;
  if (rs.length < 2) return;
  const [ctx, w, h] = canvasCtx("history");
  const t0 = rs[0].t, t1 = rs[rs.length - 1].t || t0 + 1;
  const X = (t) => 4 + (w - 8) * (t - t0) / Math.max(t1 - t0, 1), Y = (v) => h - 4 - (h - 8) * Math.min(v, 60) / 60;
  ctx.fillStyle = css("--band");
  rs.forEach((r) => { if (r.range) ctx.fillRect(X(r.t) - 2, Y(r.range[1]), 4, Y(r.range[0]) - Y(r.range[1])); });
  ctx.strokeStyle = css("--ink"); ctx.lineWidth = 1.5; ctx.beginPath();
  rs.forEach((r, j) => (j ? ctx.lineTo(X(r.t), Y(r.value)) : ctx.moveTo(X(r.t), Y(r.value))));
  ctx.stroke();
}

// ---------- wiring ----------
async function main() {
  try { await loadModels(); } catch (error) {
    $("intro-error").textContent = "The page could not load its model files: " + error.message; $("intro-error").hidden = false; return;
  }
  const canCamera = Camera.supported() && window.isSecureContext;
  $("start").disabled = !canCamera;
  if (!canCamera) $("no-camera").hidden = false;
  $("start").addEventListener("click", () => start("camera"));
  $("example").addEventListener("click", () => start("example"));
  $("switch").addEventListener("click", switchCamera);
  $("stop").addEventListener("click", () => {
    if (source) { finish("Stopped. The last reading stays below."); $("stop").textContent = "Start over"; }
    else { show("intro"); $("result").hidden = true; $("stop").textContent = "Stop"; }
  });
  $("copy").addEventListener("click", async () => {
    const m = machineResult(); if (!m) return;
    const text = JSON.stringify(m, null, 1);
    try { await navigator.clipboard.writeText(text); $("copy").textContent = "Copied"; } catch { $("copy-out").hidden = false; $("copy-out").textContent = text; }
    setTimeout(() => { $("copy").textContent = "Copy result as JSON"; }, 2000);
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden && source instanceof Camera) { finish("Paused because the page went to the background."); show("intro"); } });
  renderChecks();
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register(new URL("sw.js", import.meta.url)).catch(() => {});
  }
  document.body.dataset.ready = "true";
}
main();

// Exposed for the browser test.
window.__breathlens = { state: () => state, result: machineResult };
