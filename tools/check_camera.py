"""Run the camera page in Chrome: the stored example, then a simulated camera.

    python tools/check_camera.py web/camera            # example only (fast)
    python tools/check_camera.py web/camera --camera   # also a fake camera fed from a video file

A second page on the same fake camera receives simulated shaking (motion events);
its readings must be withheld because the phone was moving. The fake camera plays a small Y4M video whose colour follows the stored example signal
(with per-pixel noise so the frame mean is not stuck on whole 8-bit steps). Both runs
must give a reading near the example's reference (about 21 to 23 breaths/min) with a
90% range, and the page must make no request other than GET.
CHROME_PATH uses an installed Chrome instead of Playwright's.
"""
import argparse
import functools
import http.server
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright


SHAKE = """
setInterval(() => {
  const j = () => (Math.random() - 0.5) * 3;  // about 0.9 m/s^2 SD, like a car on a road
  window.dispatchEvent(new DeviceMotionEvent("devicemotion",
    {accelerationIncludingGravity: {x: j(), y: 9.81 + j(), z: j()}, interval: 16}));
}, 16);
"""


def write_y4m(path, values, w=160, h=120, seed=0):
    rng = np.random.default_rng(seed)
    with open(path, "wb") as f:
        f.write(f"YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420jpeg\n".encode())
        for v in values:
            g = 60+(v-200.0)
            r = 200+0.6*(v-200.0)
            b = 20.0
            R = r+rng.normal(0, 2, (h, w))
            G = g+rng.normal(0, 2, (h, w))
            B = b+rng.normal(0, 2, (h, w))
            Y = 0.299*R+0.587*G+0.114*B
            U = -0.168736*R-0.331264*G+0.5*B+128
            V = 0.5*R-0.418688*G-0.081312*B+128
            U = U.reshape(h//2, 2, w//2, 2).mean(axis=(1, 3))
            V = V.reshape(h//2, 2, w//2, 2).mean(axis=(1, 3))
            f.write(b"FRAME\n")
            for plane in (Y, U, V):
                f.write(np.clip(np.round(plane), 0, 255).astype(np.uint8).tobytes())


def write_flat_y4m(path, rgb, frames=90, w=160, h=120):
    """A still frame of one colour: a lens covered but unlit, or washed out by stray light."""
    R, G, B = rgb
    Y = 0.299*R+0.587*G+0.114*B
    U = -0.168736*R-0.331264*G+0.5*B+128
    V = 0.5*R-0.418688*G-0.081312*B+128
    planes = b"".join(np.full(n, round(v), np.uint8).tobytes() for v, n in ((Y, w*h), (U, w*h//4), (V, w*h//4)))
    with open(path, "wb") as f:
        f.write(f"YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420jpeg\n".encode())
        f.write((b"FRAME\n"+planes)*frames)


def run(page, base, path, timeout):
    failures = []
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.method != "GET" else None)
    page.on("pageerror", lambda e: failures.append(f"page error: {e}"))
    page.goto(base+path)
    page.wait_for_selector("body[data-ready=true]", timeout=30000)
    return failures, posts


def check_reading(page, label, failures):
    result = page.evaluate("window.__breathlens.result()")
    if not result or result["value"] is None:
        failures.append(f"{label}: no reading: {result}")
        return
    if not 18 <= result["value"] <= 26:
        failures.append(f"{label}: reading {result['value']} far from the reference (about 22)")
    if not result["range"] or not result["range"]["low"] <= result["value"] <= result["range"]["high"]:
        failures.append(f"{label}: range missing or not around the value: {result['range']}")
    for key in ("value", "unit", "range", "evidence", "limits"):
        if key not in result:
            failures.append(f"{label}: result lacks {key}")
    print(label, json.dumps(result))


TRACK_STREAMS = """
window.__streams = [];
const open = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
navigator.mediaDevices.getUserMedia = async (wanted) => {
  await new Promise((resolve) => setTimeout(resolve, 500));  // a slow camera, or a question on screen
  const stream = await open(wanted);
  window.__streams.push(stream);
  return stream;
};
"""


COUNT_CAMERA = """
window.__cameraAsks = 0;
if (navigator.mediaDevices) {
  const ask = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = (wanted) => { window.__cameraAsks += 1; return ask(wanted); };
}
"""


def check_paused(page, failures):
    """While the live reading is suspended: no live controls on screen, and the camera is never asked for."""
    for sel in ("#start", "#handoff", "#no-camera", "#pace"):
        if page.is_visible(sel):
            failures.append(f"paused: {sel} is visible")
    asks = page.evaluate("window.__cameraAsks")
    if asks:
        failures.append(f"paused: the page asked for the camera {asks} time(s)")


def check_stopping(pw, exe, base):
    """Stop must leave no camera on, whenever it is pressed; a refused camera must say how to fix it."""
    failures = []
    browser = pw.chromium.launch(**exe, args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"])
    for label, wait in (("while the camera opens", 100), ("just after it opens", 520), ("while measuring", 2500)):
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.grant_permissions(["camera"], origin=base.rstrip("/"))
        page = ctx.new_page()
        page.add_init_script(TRACK_STREAMS)
        f, _ = run(page, base, "index.html", 30000)
        page.click("#start")
        page.wait_for_timeout(wait)
        page.click("#stop")
        page.wait_for_timeout(2000)
        live = page.evaluate("window.__streams.flatMap((s) => s.getTracks()).filter((t) => t.readyState === 'live').length")
        if live:
            f.append(f"stop {label}: {live} camera track(s) still on")
        if "Stopped before the first reading" not in page.text_content("#guide"):
            f.append(f"stop {label}: guide said {page.text_content('#guide')!r}")
        failures += f
        ctx.close()
    page = browser.new_page()
    page.add_init_script("navigator.mediaDevices.getUserMedia = async () => "
                         "{ throw new DOMException('denied', 'NotAllowedError'); };")
    f, _ = run(page, base, "index.html", 30000)
    page.click("#start")
    page.wait_for_selector("#intro-error:not([hidden])", timeout=5000)
    if "blocked" not in page.text_content("#intro-error") or not page.is_visible("#start"):
        f.append(f"refused camera: {page.text_content('#intro-error')!r}")
    failures += f
    # Until its files are loaded, Start is visibly off instead of ignoring taps.
    page = browser.new_page()
    page.route("**/range-model.json", lambda route: route.abort())
    page.goto(base+"index.html")
    page.wait_for_selector("#intro-error:not([hidden])", timeout=10000)
    if page.is_enabled("#start") or "reload" not in page.text_content("#intro-error"):
        failures.append("missing model file: Start is on, or the message does not say to reload")
    browser.close()
    return failures


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder", type=Path)
    p.add_argument("--camera", action="store_true")
    args = p.parse_args(argv)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(args.folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    failures = []
    exe = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**exe)
        page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.add_init_script(COUNT_CAMERA)
        f, posts = run(page, base, "index.html?speed=8", 30000)
        # 1 Jan 2027: the live camera reading is suspended (LIVE_PAUSED in app.js).
        paused = not page.is_visible("#start")
        page.click("#example")
        page.wait_for_function("document.getElementById('value').textContent.includes('breaths/min')", timeout=90000)
        page.wait_for_timeout(4000)
        check_reading(page, "example", f)
        if page.is_visible("#video"):
            f.append("example: camera preview shown for the stored example")
        page.screenshot(path=str(args.folder.parent/"camera-check-example.png"), full_page=True)
        if paused:
            check_paused(page, f)
        failures += f + ([f"example: non-GET requests {posts}"] if posts else [])
        browser.close()
        if paused:
            print("live camera reading is paused: checked that it stays off; live checks not run")
        else:
            failures += check_stopping(pw, exe, base)

        if args.camera and not paused:
            example = json.loads((args.folder/"example-signal.json").read_text())["brightness"]
            with tempfile.TemporaryDirectory() as tmp:
                video = Path(tmp)/"finger.y4m"
                write_y4m(video, example[:30*85])
                browser = pw.chromium.launch(**exe, args=[
                    "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                    f"--use-file-for-fake-video-capture={video}"])
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
                ctx.grant_permissions(["camera"], origin=base.rstrip("/"))
                page = ctx.new_page()
                f, posts = run(page, base, "index.html", 30000)
                # A second page on the same fake camera, shaken through simulated motion events.
                ctx2 = browser.new_context(viewport={"width": 390, "height": 844})
                ctx2.grant_permissions(["camera"], origin=base.rstrip("/"))
                shaken = ctx2.new_page()  # own window, so neither page is in a background tab
                shaken.add_init_script(SHAKE)
                f2, posts2 = run(shaken, base, "index.html", 30000)
                page.click("#start")
                shaken.click("#start")
                shaken.wait_for_function("document.getElementById('guide').textContent.includes('phone is moving')",
                                         timeout=30000)
                if not page.is_visible("#video"):
                    f.append("camera: preview not visible")
                if page.is_visible("#switch"):
                    f.append("camera: switch button shown with one camera")
                page.wait_for_function("document.getElementById('value').textContent.includes('breaths/min')",
                                       timeout=150000)
                page.wait_for_timeout(1000)
                check_reading(page, "fake camera", f)
                page.screenshot(path=str(args.folder.parent/"camera-check-live.png"), full_page=True)
                shaken.wait_for_function("document.getElementById('value').textContent.length > 0", timeout=60000)
                moved = shaken.evaluate("window.__breathlens.result()")
                if not moved or not moved["withheld"] or "moving" not in moved["withheld"]:
                    f2.append(f"shaken camera: reading not withheld for motion: {moved}")
                else:
                    print("shaken camera", json.dumps(moved["withheld"]))
                failures += f + f2 + ([f"camera: non-GET requests {posts + posts2}"] if posts or posts2 else [])
                browser.close()
                # Placement feedback: a covered but unlit lens, and light leaking round the finger.
                for name, rgb, expect in (("dark", (8, 4, 3), "covered but dark"),
                                          ("washed out", (250, 235, 225), "getting round your finger")):
                    still = Path(tmp)/"still.y4m"
                    write_flat_y4m(still, rgb)
                    browser = pw.chromium.launch(**exe, args=[
                        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                        f"--use-file-for-fake-video-capture={still}"])
                    ctx = browser.new_context(viewport={"width": 390, "height": 844})
                    ctx.grant_permissions(["camera"], origin=base.rstrip("/"))
                    page = ctx.new_page()
                    f3, _ = run(page, base, "index.html", 30000)
                    page.click("#start")
                    try:
                        page.wait_for_function(f"document.getElementById('guide').textContent.includes({expect!r})",
                                               timeout=20000)
                        print(f"{name} lens:", page.text_content("#guide"))
                    except Exception:
                        f3.append(f"{name} lens: guide said {page.text_content('#guide')!r}")
                    failures += f3
                    browser.close()
    server.shutdown()
    if failures:
        print("\n".join(failures))
        sys.exit(1)
    print("camera page checks passed")


if __name__ == "__main__":
    main()
