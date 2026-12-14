"""Load the browser version, run the public example and a bad file, and check results.

    python web/build.py web/dist && python tools/check_web.py web/dist

PYODIDE_DIR serves a local Pyodide "full" folder in place of jsDelivr (offline runs);
CHROME_PATH uses an installed Chrome instead of Playwright's.
"""
import functools
import http.server
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(dist):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(dist))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    failures = []
    with sync_playwright() as p:
        options = {"executable_path": os.environ["CHROME_PATH"]} if os.environ.get("CHROME_PATH") else {}
        browser = p.chromium.launch(**options)
        page = browser.new_page()
        page.on("pageerror", lambda error: failures.append(str(error)))
        local = os.environ.get("PYODIDE_DIR")
        if local:
            page.route("https://cdn.jsdelivr.net/pyodide/**",
                       lambda route: route.fulfill(path=str(Path(local) / route.request.url.rsplit("/", 1)[-1])))
        posts = []
        page.on("request", lambda r: posts.append(r.url) if r.method != "GET" else None)
        page.goto(base)
        page.wait_for_function("!document.getElementById('example').disabled", timeout=240000)
        page.click("#example")
        page.wait_for_selector("#results:not([hidden])", timeout=120000)
        rows = page.locator("#rates tr").count()
        summary = page.text_content("#summary")
        if rows != 8:
            failures.append(f"expected 8 minutes, got {rows}")
        if "pulses found" not in summary:
            failures.append(f"summary: {summary}")
        first = page.locator("#rates tr").first.text_content()
        if "22.8" not in first:
            failures.append(f"first minute row lacks the reference 22.8: {first}")
        head = page.text_content("#thead")
        if "Likely range" not in head or "Neural network" not in head:
            failures.append(f"learned columns missing from the default view: {head}")
        page.frame_locator("#lab").locator("body").wait_for()
        page.set_input_files("#file", files=[{"name": "bad.csv", "mimeType": "text/csv", "buffer": b"time,ppg\n0,1\n0.01,2\n"}])
        page.fill("#fs", "100")
        page.click("#run")
        page.wait_for_selector("#status.error", timeout=60000)
        if not page.text_content("#status").startswith("Could not estimate"):
            failures.append("bad file not reported")
        if posts:
            failures.append(f"non-GET requests: {posts}")
        page.screenshot(path=str(Path(dist).parent / "web-check.png"))
        browser.close()
    server.shutdown()
    if failures:
        print("\n".join(failures))
        return 1
    print("browser version ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
