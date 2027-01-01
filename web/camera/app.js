// SPDX-License-Identifier: GPL-3.0-or-later
// The camera page: finger detection, quality feedback, readings every 3 s with a 90% range,
// and an optional paced-breathing check. Runs entirely in the browser.
import { Camera, Playback, resampleUniform, FS } from "./capture.js";
import { modulationChannels, estimatesHybrid, windowChannels, median, FS_OUT } from "./core.js";
import { qualityFeatures, qualityProbability } from "./quality.js";
import { drawQr } from "./qr.js";

const WINDOW = 64, SETTLE = 2, KEEP = 130, PROCESS = 120, STEP = 3;
const MAX_LIGHT = 180, NO_FINGER_LIMIT = 30;   // seconds: the phone's light gets hot
const MOTION_LIMIT = 0.15, MOTION_SHARE = 0.2; // m/s^2 SD within a second; share of a window
const DONE_AFTER = 30; // seconds of readings after the first one; then the page shows a final result
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const SPEED = Math.max(1, Number(params.get("speed")) || 1); // tests play the example faster
const fmt = (v) => (Math.round(v * 10) / 10).toFixed(1);
const whole = (v) => String(Math.round(v));

let model = null, ranges = null, evidence = null;
let source = null, state = null, pacer = null, wakeLock = null;
// 1 Jan 2027: the live camera reading is suspended; only the stored example runs.
// Set to false (and remove .live-only{display:none} in index.html) to restore it.
const LIVE_PAUSED = true;
let run = 0; // goes up on every start and stop, so a start that was overtaken can tell

const ua = navigator.userAgent;
const IOS = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const ANDROID = /Android/i.test(ua);
const DESKTOP = !IOS && !ANDROID && !matchMedia("(pointer: coarse)").matches && !(navigator.maxTouchPoints > 0);
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const scrollToEl = (el) => el.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });

/** Write text only when it changes, so the page does not churn the DOM every frame. */
function setText(el, text) { if (el.textContent !== text) el.textContent = text; }
/** The one status line screen readers hear. It changes only when the state changes. */
function announce(text) { setText($("status"), text); }
/** A quality or motion state is announced once it has held for two seconds in a row. */
function announceSteady(key, text) {
  if (state.pendingKey === key) { if (state.saidKey !== key) { state.saidKey = key; announce(text); } }
  else state.pendingKey = key;
}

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
    pendingKey: null, saidKey: null, firstGiven: null, saidValue: null, saidAt: -Infinity, finished: false,
  };
}

// ---------- start / stop ----------
async function start(kind) {
  if (LIVE_PAUSED && kind !== "example") return;
  stop();
  const mine = run;
  const paced = kind !== "example" && $("pace").value !== "off" ? Number($("pace").value) : null;
  state = freshState(paced);
  clearError();
  show("live");
  resetLive();
  scrollToEl($("live"));
  setGuide("Starting the camera...");
  try {
    if (kind === "example") {
      const data = await fetch(new URL("example-signal.json", import.meta.url)).then((r) => r.json());
      if (mine !== run) return;
      source = new Playback(data.brightness, SPEED);
      state.example = data;
      $("live-source").textContent = "Stored example: a hospital pulse recording made to look like a phone camera. Reference about 22 breaths/min.";
    } else {
      source = new Camera($("video"));
      $("live-source").textContent = "";
      holdScreen();
      await startMotion();
      if (mine !== run) return;
    }
    source.onFrame(onFrame);
    const info = await source.start();
    if (mine !== run) return;
    $("detail-camera").textContent = info.label || "camera";
  $("lens-name").textContent = info.label ? `Using: ${info.label}. ` : "";
    showCamera(info, kind);
    if (kind !== "example") source.backCameras().then((cams) => { $("switch-row").hidden = cams.length < 2; }).catch(() => {});
    if (paced) startPacer(paced);
    const first = kind === "example" ? "Playing the example."
      : DESKTOP ? "Cover this computer's camera with one fingertip." : "Cover the back camera and the light with one fingertip.";
    setGuide(first);
    announce(kind === "example" ? "Playing the stored example." : "Camera on. " + first);
  } catch (error) {
    if (mine !== run) return; // stopped while the camera was starting: not an error
    stop();
    show("intro");
    showError(error);
  }
}

function stop() {
  run += 1;
  if (source) source.stop();
  source = null;
  stopPacer();
  stopMotion();
  releaseScreen();
  $("switch-row").hidden = true;
}

// ---------- keep the screen on while measuring ----------
async function holdScreen() {
  if (!("wakeLock" in navigator)) return;
  try {
    const lock = await navigator.wakeLock.request("screen");
    if (source instanceof Camera) wakeLock = lock; else lock.release().catch(() => {});
  } catch { /* not allowed here (battery saver, no user gesture): the run goes on */ }
}
function releaseScreen() {
  if (wakeLock) wakeLock.release().catch(() => {});
  wakeLock = null;
}

// ---------- camera errors, with steps to fix them ----------
function errorAdvice(error) {
  const name = (error && error.name) || "";
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return ["Camera access is blocked for this page.",
      IOS ? "On iPhone: tap the aA button in the address bar, then Website Settings, and set Camera to Allow. If that does not help, open the Settings app, then Safari (or your browser), then Camera, and choose Allow or Ask. Then press Start again."
        : ANDROID ? "On Android: tap the icon to the left of the address, then Permissions, and turn Camera on. If the browser itself has no camera access, open the Settings app, then Apps, your browser, Permissions, Camera. Then press Start again."
        : "Allow the camera in this browser's site settings (usually the icon to the left of the address), then press Start again."];
  }
  if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError") {
    return ["The camera is busy or could not be opened.",
      "Close other apps or tabs that use the camera (video calls, the Camera app), then press Start again." +
      (ANDROID ? " If it still fails, close and reopen the browser." : IOS ? " If it still fails, close and reopen Safari." : "")];
  }
  if (name === "NotFoundError" || name === "OverconstrainedError" || name === "DevicesNotFoundError") {
    return ["No suitable camera was found.", "Open this page on a phone with a back camera, or try the stored example."];
  }
  if (name === "NotSupportedError" || name === "TypeError") {
    return ["This browser cannot use the camera on this page.",
      (IOS ? "Open it in Safari" : ANDROID ? "Open it in Chrome" : "Open it on a phone, in Safari on iPhone or Chrome on Android") +
      ", and check that the address starts with https. You can also try the stored example."];
  }
  return ["The camera could not start" + (error && error.message ? ": " + error.message : "."),
    "Press Start to try again, or try the stored example."];
}
function showError(error) {
  const [what, fix] = errorAdvice(error);
  const box = $("intro-error");
  box.replaceChildren();
  for (const [text, cls] of [[what, "error"], [fix, ""]]) {
    const p = document.createElement("p");
    p.textContent = text; if (cls) p.className = cls;
    box.append(p);
  }
  box.hidden = false;
  window.scrollTo(0, 0);
}
function clearError() { $("intro-error").hidden = true; $("intro-error").replaceChildren(); }

function showCamera(info, kind) {
  $("detail-camera").textContent = info.label || "camera";
  $("detail-torch").textContent = kind === "example" ? "not used" : info.torch ? "on" : "not available for this camera in this browser";
  $("preview").hidden = kind === "example";
  const note = $("torch-note");
  note.hidden = kind === "example" || info.torch;
  note.textContent = DESKTOP ? "This camera has no light. Hold your fingertip over it with a bright lamp behind your finger. A phone with its light works much better."
    : IOS ? "The browser could not turn on the light (on iPhone it needs iOS 17.4 or later). Sit facing a bright lamp or window so light shines through your fingertip."
    : "This browser could not turn on the light for this camera. Sit facing a bright lamp or window so light shines through your fingertip.";
}

async function switchCamera() {
  if (!(source instanceof Camera)) return;
  const mine = run;
  $("switch").disabled = true;
  try {
    const info = await source.next();
    if (mine !== run) return;
    showCamera(info, "camera");
    const paced = state.paced;
    state = freshState(paced);
    setGuide("Switched camera. Cover the lens whose preview turns evenly red.");
    announce("Switched camera.");
  } catch (error) {
    if (mine === run) setGuide("Could not switch camera: " + (error.message || error));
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
  if (!source) return; // stopped while the question was on screen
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
    if (state.collectFrom !== null) {
      setGuide("Finger lifted. Cover the camera and the light again to restart the minute.");
      announce("Finger lifted. Cover the camera again to restart the minute.");
      state.pendingKey = state.saidKey = null;
    } else if (source instanceof Camera && frame.r + frame.g + frame.b < 45) {
      // Covered but dark: the finger is on a lens but little light passes through it.
      const lit = source.info && source.info.torch;
      setGuide(DESKTOP || !lit ? "The lens looks covered but dark. Shine a bright lamp or window light through your fingertip." :
        "The lens looks covered but dark, so the light is not reaching it. Slide the same fingertip so it covers the flash as well as this lens." +
        ($("switch-row").hidden ? "" : " If your finger already covers both, press Switch camera: this may be a different lens."));
    } else if (source instanceof Camera && frame.r > 200 && frame.g > 150 && frame.rSpread !== undefined && frame.rSpread / frame.r < 0.15) {
      // Evenly washed out, not red: light reaches the lens around the finger, not through it.
      setGuide("Too bright and not red: light is getting round your finger. Lay the fingertip flat so it seals the whole lens, pressing lightly.");
    } else if (DESKTOP) setGuide("Find the lens: cover the camera until the small preview turns evenly red, with a bright lamp behind your finger.");
    else setGuide("Find the lens: cover the back camera until the small preview turns evenly red. Use the main lens, with your fingertip reaching the flash too." +
      ($("switch-row").hidden ? "" : " If the preview stays dark, press Switch camera below it."));
    state.fingerSince = null; state.collectFrom = null; state.channel = null; state.perSecond = [];
    setProgress(0); setQuality(null); return;
  }
  if (state.fingerSince === null) { state.fingerSince = frame.t; announce("Finger found. Hold still."); }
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
  if (moving) announceSteady("moving", "The phone is moving. Rest it on something steady.");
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
  if (!moving) announceSteady(q.p >= model.threshold ? "good" : "weak", q.p >= model.threshold
    ? (have < WINDOW ? "Good signal. Keep still." : "Good signal.") : "Weak pulse. Press lightly and keep the hand still.");
  if (have < WINDOW) {
    if (have >= WINDOW - 30 && have < WINDOW - 29) announce("30 seconds to the first reading.");
    setGuide(moving ? still : q.p >= model.threshold ? `Good signal. Keep still, about ${Math.ceil(WINDOW - have)} s to the first reading.` : weak);
    return;
  }
  setGuide(moving ? still : q.p >= model.threshold ? "Good signal. The reading updates every 3 s. The page finishes on its own about 30 s after the first reading, or you can stop now." : weak);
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
  if (!r.withheld && state.firstGiven !== null && now - state.firstGiven >= DONE_AFTER) {
    finish("Finished: the readings have had 30 seconds to settle. Start over for another reading.");
  }
}

// ---------- output ----------
function show(view) {
  for (const v of ["intro", "live"]) $(v).hidden = v !== view;
}
function setGuide(text) { setText($("guide"), text); }
function setMeter(frame, finger) {
  const even = frame.rSpread === undefined ? 1 : Math.max(0, 1 - frame.rSpread / Math.max(frame.r, 1) / 0.5);
  $("meter-red").style.width = `${Math.min(100, frame.r / 2.55).toFixed(0)}%`;
  $("meter-even").style.width = `${(100 * even).toFixed(0)}%`;
  $("meter").dataset.ok = finger && even > 0.5 ? "yes" : "no";
}
function setProgress(f) {
  const ring = $("ring-arc"), c = 2 * Math.PI * 34;
  const dash = `${(c * f).toFixed(1)} ${c.toFixed(1)}`;
  if (ring.getAttribute("stroke-dasharray") !== dash) ring.setAttribute("stroke-dasharray", dash);
  setText($("ring-text"), f >= 1 ? "live" : `${Math.round(f * WINDOW)} s`);
}
function setQuality(q) {
  const el = $("quality");
  if (!q) { setText(el, "Pulse: looking"); el.dataset.level = "none"; setText($("pulse"), "--"); return; }
  const good = q.p >= model.threshold;
  setText(el, good ? "Pulse signal: good" : "Pulse signal: weak");
  el.dataset.level = good ? "good" : "weak";
  setText($("pulse"), Number.isFinite(q.hr) ? whole(q.hr) : "--");
}

function renderReading(r) {
  const card = $("result");
  card.hidden = false;
  if (r.withheld) {
    $("value").textContent = "No reading";
    $("range").textContent = `Withheld: ${r.withheld}. Keep still; a new reading comes every 3 s.`;
  } else {
    $("value").textContent = `${whole(r.value)} breaths/min`;
    $("range").textContent = r.range ? `90% range ${whole(r.range[0])} to ${whole(r.range[1])}, not yet tested on real phones` : "no range";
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
  // Pin the latest reading in the dark panel, where the eyes already are.
  $("band-reading").hidden = false;
  setText($("band-value"), r.withheld ? "No reading" : `${whole(r.value)} breaths/min`);
  setText($("band-range"), r.withheld ? `Withheld: ${r.withheld}.` : r.range ? `90% range ${whole(r.range[0])} to ${whole(r.range[1])}, not yet tested on real phones` : "no range");
  if (!r.withheld) {
    const said = whole(r.value);
    if (state.firstGiven === null) {
      state.firstGiven = r.t;
      if (navigator.vibrate && !state.example) try { navigator.vibrate(60); } catch { /* not allowed */ }
      announce(`First reading: ${said} breaths per minute` + (r.range ? `, 90% range ${whole(r.range[0])} to ${whole(r.range[1])}.` : "."));
      state.saidValue = said; state.saidAt = r.t;
    } else if (said !== state.saidValue && r.t - state.saidAt >= 15) {
      announce(`Reading: ${said} breaths per minute.`);
      state.saidValue = said; state.saidAt = r.t;
    }
  } else {
    announce(`Reading withheld: ${r.withheld}.`);
  }
  drawRates(r);
  drawChannels(r);
  drawHistory();
}

function finish(text) {
  stop();
  $("stop").textContent = "Start over";
  setGuide(text);
  if (!state || state.finished) return;
  state.finished = true;
  if (state.paced && state.latest && !state.latest.withheld) saveCheck(state.latest, state.paced);
  if (state.latest) showFinal(state.latest, text);
  else announce(text);
}

/** The end state: the last reading on its own, with a range bar, Share and Start over. */
function showFinal(r, text) {
  $("band").hidden = true; $("stop-row").hidden = true;
  $("final").hidden = false; $("final-extra").hidden = false;
  $("done-note").textContent = text;
  const scale = (v) => `${(100 * Math.min(Math.max(v, 0), 40) / 40).toFixed(1)}%`;
  $("rangebar").hidden = !r.range;
  $("rangebar").nextElementSibling.hidden = !r.range;
  if (r.range) {
    $("rangebar-fill").style.left = scale(r.range[0]);
    $("rangebar-fill").style.width = `calc(${scale(r.range[1])} - ${scale(r.range[0])})`;
    $("rangebar-tick").style.left = scale(r.value);
  }
  $("share").hidden = !!r.withheld;
  $("share-note").textContent = "";
  scrollToEl($("result"));
  $("final-title").focus({ preventScroll: true });
  announce(text + " " + (r.withheld ? "No reading: " + r.withheld + "." :
    `Your reading: ${whole(r.value)} breaths per minute` + (r.range ? `, 90% range ${whole(r.range[0])} to ${whole(r.range[1])}.` : ".")));
}

function resetLive() {
  $("band").hidden = false; $("stop-row").hidden = false;
  $("final").hidden = true; $("final-extra").hidden = true;
  $("result").hidden = true; $("paced-result").hidden = true; $("band-reading").hidden = true; $("torch-note").hidden = true;
  $("copy-out").hidden = true;
  $("stop").textContent = "Stop";
}

function backToStart() {
  stop();
  show("intro");
  resetLive();
  announce("");
  window.scrollTo({ top: 0, behavior: reduceMotion() ? "auto" : "smooth" });
  $(LIVE_PAUSED ? "example" : "start").focus({ preventScroll: true });
}

async function share() {
  const r = state && state.latest;
  if (!r || r.withheld) return;
  const text = `My breathing rate: ${whole(r.value)} breaths/min` + (r.range ? ` (90% range ${whole(r.range[0])} to ${whole(r.range[1])}, not yet tested on real phones)` : "") +
    ", measured from my fingertip with BreathLens. In development. Not for clinical use.";
  const url = location.origin + location.pathname;
  if (navigator.share) {
    try { await navigator.share({ title: "BreathLens reading", text, url }); return; }
    catch (error) { if (error && error.name === "AbortError") return; }
  }
  try { await navigator.clipboard.writeText(`${text} ${url}`); $("share-note").textContent = "Copied to the clipboard."; }
  catch { $("share-note").textContent = `${text} ${url}`; }
}

// ---------- paced-breathing check ----------
function startPacer(rate) {
  const el = $("pacer"); el.hidden = false;
  const period = 60 / rate, t0 = performance.now();
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const tick = () => {
    const phase = (((performance.now() - t0) / 1000) % period) / period;
    const inhale = phase < 0.4; // breathe in for 40% of each cycle
    setText($("pacer-word"), inhale ? "Breathe in" : "Breathe out");
    const s = inhale ? phase / 0.4 : 1 - (phase - 0.4) / 0.6;
    if (!reduce) $("pacer-dot").style.transform = `scale(${(0.45 + 0.55 * (0.5 - 0.5 * Math.cos(Math.PI * s))).toFixed(3)})`;
    pacer = requestAnimationFrame(tick);
  };
  $("pacer-rate").textContent = `${rate} breaths/min`;
  tick();
}
function stopPacer() { if (pacer) cancelAnimationFrame(pacer); pacer = null; $("pacer").hidden = true; }

/** Saved checks, or none when this browser blocks storage (some private modes). */
function savedChecks() {
  try { return JSON.parse(localStorage.getItem("breathlens-checks") || "[]"); } catch { return []; }
}
function saveCheck(r, paced) {
  const log = savedChecks();
  log.push({ when: new Date().toISOString(), guided: paced, value: Number(fmt(r.value)),
    low: r.range ? Number(fmt(r.range[0])) : null, high: r.range ? Number(fmt(r.range[1])) : null,
    channel: state.channel, torch: $("detail-torch").textContent, ua: navigator.userAgent });
  try { localStorage.setItem("breathlens-checks", JSON.stringify(log)); } catch { /* storage blocked */ }
  renderChecks();
}
function renderChecks() {
  const log = savedChecks();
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
  ctx.font = "12px T, system-ui, sans-serif"; ctx.fillStyle = css("--muted"); ctx.textAlign = "center";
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
  const list = (vals) => (vals || []).filter(Number.isFinite).map(whole).join(", ") || "none";
  $("rates").setAttribute("aria-label", `The six estimates, in breaths/min. Counted: ${list(r.cta)}. Spectrum peak: ${list(r.ar)}.` +
    (Number.isFinite(r.value) ? ` Their median: ${whole(r.value)}.` : "") + (r.range ? ` 90% range ${whole(r.range[0])} to ${whole(r.range[1])}.` : ""));
}

function drawChannels(r) {
  const [ctx, w, h] = canvasCtx("channels");
  if (!r.seg) return;
  const names = ["Baseline", "Pulse height", "Pulse timing"], rowH = h / 3;
  ctx.font = "12px T, system-ui, sans-serif"; ctx.textAlign = "left";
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
  const t0 = rs[0].t, t1 = rs[rs.length - 1].t || t0 + 1, span = Math.max(t1 - t0, 1);
  const top = Math.min(60, Math.max(30, 10 * Math.ceil(Math.max(...rs.map((r) => (r.range ? r.range[1] : r.value))) / 10)));
  const L = 28, R = 40, T = 8, B = 20;
  const X = (t) => L + (w - L - R) * (t - t0) / span, Y = (v) => h - B - (h - B - T) * Math.min(v, top) / top;
  ctx.font = "12px T, system-ui, sans-serif"; ctx.fillStyle = css("--muted");
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (let v = 0; v <= top; v += 10) { ctx.fillText(String(v), L - 6, Y(v)); ctx.fillStyle = css("--line"); ctx.fillRect(L, Y(v), w - L - R, 1); ctx.fillStyle = css("--muted"); }
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left"; ctx.fillText("0 s", L, h - 4);
  ctx.textAlign = "right"; ctx.fillText(`${Math.round(span)} s`, w - R, h - 4);
  ctx.fillStyle = css("--band");
  rs.forEach((r) => { if (r.range) ctx.fillRect(X(r.t) - 2, Y(r.range[1]), 4, Y(r.range[0]) - Y(r.range[1])); });
  ctx.strokeStyle = css("--ink"); ctx.lineWidth = 1.5; ctx.beginPath();
  rs.forEach((r, j) => (j ? ctx.lineTo(X(r.t), Y(r.value)) : ctx.moveTo(X(r.t), Y(r.value))));
  ctx.stroke();
  const last = rs[rs.length - 1];
  ctx.fillStyle = css("--ink"); ctx.beginPath(); ctx.arc(X(last.t), Y(last.value), 3, 0, 2 * Math.PI); ctx.fill();
  ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.font = "600 12px T, system-ui, sans-serif";
  ctx.fillText(whole(last.value), X(last.t) + 6, Y(last.value));
  const vals = rs.map((r) => r.value);
  $("history").setAttribute("aria-label", `${rs.length} readings over ${Math.round(span)} seconds, from ${whole(Math.min(...vals))} to ` +
    `${whole(Math.max(...vals))} breaths/min. Latest ${whole(last.value)}` + (last.range ? `, 90% range ${whole(last.range[0])} to ${whole(last.range[1])}.` : "."));
}

// ---------- wiring ----------
async function main() {
  try { await loadModels(); } catch (error) {
    $("intro-error").textContent = "Part of this page did not load. Check your connection, then reload the page.";
    $("intro-error").hidden = false; $("loading").hidden = true; return;
  }
  $("loading").hidden = true;
  $("example").disabled = false;
  const canCamera = Camera.supported() && window.isSecureContext;
  $("start").disabled = LIVE_PAUSED || !canCamera;
  if (!canCamera && !LIVE_PAUSED) $("no-camera").hidden = false;
  $("start").addEventListener("click", () => start("camera"));
  $("example").addEventListener("click", () => start("example"));
  $("switch").addEventListener("click", switchCamera);
  $("stop").addEventListener("click", () => {
    if (source) finish(state.latest ? "Stopped. This is the last reading before you stopped."
      : "Stopped before the first reading, which takes about 70 seconds. Press Start over to try again.");
    else backToStart();
  });
  $("again").addEventListener("click", backToStart);
  $("share").addEventListener("click", share);
  $("copy").addEventListener("click", async () => {
    const m = machineResult(); if (!m) return;
    const text = JSON.stringify(m, null, 1);
    try { await navigator.clipboard.writeText(text); $("copy").textContent = "Copied"; } catch { $("copy-out").hidden = false; $("copy-out").textContent = text; }
    setTimeout(() => { $("copy").textContent = "Copy result as JSON"; }, 2000);
  });
  // Leaving the page turns the camera off, but the reading so far stays on screen.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && source instanceof Camera) finish("Stopped because the page went to the background. " +
      (state.latest ? "This is the last reading before that." : "There was no reading yet. Press Start over to try again."));
  });
  if (DESKTOP && !LIVE_PAUSED) showHandoff();
  renderChecks();
  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register(new URL("sw.js", import.meta.url)).catch(() => {});
  }
  document.body.dataset.ready = "true";
}
main();

function showHandoff() {
  const here = location.origin + location.pathname.replace(/index\.html$/, "");
  $("handoff-url").href = here;
  // Break only after a slash, never inside a word.
  const shown = here.replace(/^https?:\/\//, "").replace(/\/$/, "").split("/");
  $("handoff-url").replaceChildren(...shown.flatMap((part, i) => i ? [document.createElement("wbr"), "/" + part] : [part]));
  if (drawQr($("qr"), here)) { $("qr").hidden = false; $("handoff-qr-hint").hidden = false; }
  $("handoff").hidden = false;
}

// Exposed for the browser test.
window.__breathlens = { state: () => state, result: machineResult };
