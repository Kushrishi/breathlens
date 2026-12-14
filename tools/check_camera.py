"""Run the camera page in Chrome: the stored example, then a simulated camera.

    python tools/check_camera.py web/camera            # example only (fast)
    python tools/check_camera.py web/camera --camera   # also a fake camera fed from a video file

The fake camera plays a small Y4M video whose colour follows the stored example signal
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
        f, posts = run(page, base, "index.html?speed=8", 30000)
        page.click("#example")
        page.wait_for_function("document.getElementById('value').textContent.includes('breaths/min')", timeout=90000)
        page.wait_for_timeout(4000)
        check_reading(page, "example", f)
        page.screenshot(path=str(args.folder.parent/"camera-check-example.png"), full_page=True)
        failures += f + ([f"example: non-GET requests {posts}"] if posts else [])
        browser.close()

        if args.camera:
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
                page.click("#start")
                page.wait_for_function("document.getElementById('value').textContent.includes('breaths/min')",
                                       timeout=150000)
                page.wait_for_timeout(1000)
                check_reading(page, "fake camera", f)
                page.screenshot(path=str(args.folder.parent/"camera-check-live.png"), full_page=True)
                failures += f + ([f"camera: non-GET requests {posts}"] if posts else [])
                browser.close()
    server.shutdown()
    if failures:
        print("\n".join(failures))
        sys.exit(1)
    print("camera page checks passed")


if __name__ == "__main__":
    main()
