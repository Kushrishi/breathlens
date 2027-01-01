// SPDX-License-Identifier: GPL-3.0-or-later
// Keeps the page usable offline once installed. Network first, so updates arrive when online.
const CACHE = "breathlens-camera-v10";
const FILES = ["./index.html", "./app.js", "./capture.js", "./core.js", "./filters.js", "./quality.js", "./qr.js",
  "./quality-model.json", "./range-model.json", "./evidence.json", "./example-signal.json",
  "./manifest.webmanifest", "./icon-192.png", "./icon-512.png", "./phone.png"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((keys) =>
  Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  e.respondWith(fetch(e.request).then((res) => {
    const copy = res.clone();
    if (res.ok) caches.open(CACHE).then((c) => c.put(e.request, copy));
    return res;
  }).catch(() => caches.match(e.request)));
});
