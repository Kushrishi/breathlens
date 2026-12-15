// SPDX-License-Identifier: GPL-3.0-or-later
// Phone camera to brightness samples: rear camera, torch, exposure lock, per-frame colour means.
// Nothing leaves the page: frames are averaged on a small canvas and discarded.

export const FS = 30;

/** Uniform 30 Hz clock from the first frame time, linear interpolation (as simulate.py). */
export function resampleUniform(times, values, fs = FS) {
  const n = Math.floor((times[times.length - 1] - times[0]) * fs) + 1;
  const out = new Float64Array(Math.max(n, 0));
  let j = 0;
  for (let i = 0; i < n; i++) {
    const t = times[0] + i / fs;
    while (j < times.length - 2 && times[j + 1] <= t) j++;
    if (t <= times[0]) { out[i] = values[0]; continue; }
    if (t >= times[times.length - 1]) { out[i] = values[values.length - 1]; continue; }
    const s = (values[j + 1] - values[j]) / (times[j + 1] - times[j]);
    out[i] = s * (t - times[j]) + values[j];
  }
  return out;
}

export class Camera {
  constructor(video) {
    this.video = video;
    this.canvas = document.createElement("canvas");
    this.canvas.width = 40; this.canvas.height = 30;
    this.ctx = this.canvas.getContext("2d", { willReadFrequently: true });
    this.listeners = [];
    this.running = false;
    this.lastTime = -1;
    this.info = { torch: false, exposureLocked: false, whiteBalanceLocked: false, label: "", width: 0, height: 0 };
  }

  static supported() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  onFrame(fn) { this.listeners.push(fn); }

  async open(deviceId) {
    const video = deviceId
      ? { deviceId: { exact: deviceId }, width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } }
      : { facingMode: { ideal: "environment" }, width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } };
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: false, video });
    this.track = this.stream.getVideoTracks()[0];
    this.video.srcObject = this.stream;
    this.video.muted = true;
    this.video.setAttribute("playsinline", "");
    await this.video.play();
    const s = this.track.getSettings ? this.track.getSettings() : {};
    this.info.deviceId = s.deviceId || deviceId || "";
    this.info.label = this.track.label || "";
    this.info.width = s.width || this.video.videoWidth;
    this.info.height = s.height || this.video.videoHeight;
    this.info.torch = await this.setTorch(true);
  }

  close() {
    if (this.track) this.setTorch(false).catch(() => {});
    if (this.stream) for (const t of this.stream.getTracks()) t.stop();
    this.stream = null; this.track = null;
  }

  /** Back cameras the browser lists (labels appear only after permission is granted). */
  async backCameras() {
    const all = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
    const back = all.filter((d) => /back|rear|environment|camera2 [0-9]+, facing back/i.test(d.label));
    return back.length ? back : all;
  }

  /**
   * Phones with several back lenses often open one that is not next to the light.
   * If the first camera has no light control, try the other back cameras for one that does.
   */
  async start(deviceId) {
    await this.open(deviceId);
    if (!deviceId && !this.info.torch) {
      try {
        const cams = (await this.backCameras()).filter((d) => d.deviceId && d.deviceId !== this.info.deviceId).slice(0, 4);
        for (const cam of cams) {
          this.close();
          await this.open(cam.deviceId);
          if (this.info.torch) break;
        }
      } catch { /* keep whichever camera is open */ }
      if (!this.track) await this.open();
    }
    this.lightOnAt = performance.now();
    this.running = true;
    this.loop();
    return this.info;
  }

  /** Switch to the next back camera; returns its info. */
  async next() {
    const cams = await this.backCameras();
    if (cams.length < 2) return this.info;
    const i = cams.findIndex((d) => d.deviceId === this.info.deviceId);
    const cam = cams[(i + 1) % cams.length];
    this.running = false;
    this.close();
    await this.open(cam.deviceId);
    this.lightOnAt = performance.now();
    this.running = true;
    this.loop();
    return this.info;
  }

  capabilities() {
    try { return this.track.getCapabilities ? this.track.getCapabilities() : {}; } catch { return {}; }
  }

  async setTorch(on) {
    const caps = this.capabilities();
    if (!caps.torch) return false;
    try {
      await this.track.applyConstraints({ advanced: [{ torch: on }] });
      return on;
    } catch { return false; }
  }

  /** Hold exposure and white balance where the browser allows it, so brightness follows blood, not the camera. */
  async lockExposure() {
    const caps = this.capabilities();
    const s = this.track.getSettings ? this.track.getSettings() : {};
    if (caps.exposureMode && caps.exposureMode.includes("manual") && s.exposureTime) {
      try {
        await this.track.applyConstraints({ advanced: [{ exposureMode: "manual", exposureTime: s.exposureTime }] });
        this.info.exposureLocked = true;
      } catch { /* keep automatic exposure */ }
    }
    if (caps.whiteBalanceMode && caps.whiteBalanceMode.includes("manual") && s.colorTemperature) {
      try {
        await this.track.applyConstraints({ advanced: [{ whiteBalanceMode: "manual", colorTemperature: s.colorTemperature }] });
        this.info.whiteBalanceLocked = true;
      } catch { /* keep automatic white balance */ }
    }
    return this.info.exposureLocked;
  }

  sample(time) {
    const v = this.video, w = v.videoWidth, h = v.videoHeight;
    if (!w || !h) return;
    // Centre 60% of the frame, averaged over a 40 x 30 canvas.
    this.ctx.drawImage(v, w * 0.2, h * 0.2, w * 0.6, h * 0.6, 0, 0, 40, 30);
    const d = this.ctx.getImageData(0, 0, 40, 30).data;
    let r = 0, g = 0, b = 0, r2 = 0;
    for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; b += d[i + 2]; r2 += d[i] * d[i]; }
    const n = d.length / 4;
    const frame = { t: time, r: r / n, g: g / n, b: b / n, rSpread: Math.sqrt(Math.max(r2 / n - (r / n) ** 2, 0)) };
    for (const fn of this.listeners) fn(frame);
  }

  loop() {
    const v = this.video;
    const gen = this.gen = (this.gen || 0) + 1; // a camera switch starts a new loop; old ones stop
    this.lastTime = -1;
    if (typeof v.requestVideoFrameCallback === "function") {
      const step = (now, meta) => {
        if (!this.running || gen !== this.gen) return;
        const t = Number.isFinite(meta.mediaTime) && meta.mediaTime > 0 ? meta.mediaTime
          : Number.isFinite(meta.captureTime) ? meta.captureTime / 1000 : now / 1000;
        if (t > this.lastTime) { this.lastTime = t; this.sample(t); }
        v.requestVideoFrameCallback(step);
      };
      v.requestVideoFrameCallback(step);
    } else {
      let last = -1;
      const step = (now) => {
        if (!this.running || gen !== this.gen) return;
        if (v.currentTime !== last) { last = v.currentTime; this.sample(now / 1000); }
        requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }

  stop() {
    this.running = false;
    this.close();
    this.video.srcObject = null;
  }
}

/** Plays a stored 30 Hz brightness signal as if it came from the camera (for the example and tests). */
export class Playback {
  constructor(values, speed = 1) {
    this.values = values; this.speed = speed; this.listeners = []; this.running = false;
    this.info = { torch: false, exposureLocked: false, whiteBalanceLocked: false, label: "Stored example", width: 0, height: 0 };
  }
  onFrame(fn) { this.listeners.push(fn); }
  async start() {
    this.running = true; let i = 0; const t0 = performance.now();
    const tick = () => {
      if (!this.running) return;
      const due = Math.min(this.values.length, Math.floor((performance.now() - t0) / 1000 * FS * this.speed));
      for (; i < due; i++) {
        const g = this.values[i];
        const frame = { t: i / FS, r: 250, g, b: 20, rSpread: 3 };
        for (const fn of this.listeners) fn(frame);
      }
      if (i >= this.values.length) { this.running = false; for (const fn of this.listeners) fn(null); return; }
      setTimeout(tick, 33);
    };
    tick();
    return this.info;
  }
  async lockExposure() { return false; }
  async backCameras() { return []; }
  stop() { this.running = false; }
}
