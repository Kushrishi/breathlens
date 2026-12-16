"""Offline browser regression for interval support and investigation transfer.
Run after installing Playwright and its Chromium browser (see CONTRIBUTING.md).
"""
import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def sealed(item):
    body = json.dumps(item, separators=(",", ":"), allow_nan=False)
    return {"body": body, "sha256": hashlib.sha256(body.encode()).hexdigest()}


def exercise(example, browser_path=None, output=None, baseline=False):
    html = example.read_text(encoding="utf-8")
    envelope = json.loads(re.search(r'<script[^>]*id="data"[^>]*>(.*?)</script>', html, re.S)[1])
    item = json.loads(envelope["body"])
    # Keep original synthetic observations and alter only their declared recording clock.
    item["intervals"] = item["intervals"][:4]
    for i, interval in enumerate(item["intervals"]):
        shift = 0.5 if i < 2 else 60.5
        interval["start"] += shift
        interval["end"] += shift
    wrapper = sealed(item)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        root = Path(tmp)
        file = root / "clock-fixture.json"
        file.write_text(json.dumps(wrapper), encoding="utf-8")
        launch = {"executable_path": browser_path} if browser_path else {}
        browser = playwright.chromium.launch(**launch)
        page = browser.new_page(offline=True, viewport={"width": 1280, "height": 960}, color_scheme="light")
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: requests.append(req.url) if req.url.startswith(("https:", "http:")) else None)
        page.goto(example.resolve().as_uri())
        page.wait_for_selector(".signal")
        # Chart labels stay inside their plot: two-decimal rates once lost their first digit.
        clipped = page.evaluate("""() => {
          const host = document.createElement('div'); host.style.width = '600px'; document.body.append(host);
          const map = BreathLensOverview.create(host, () => {});
          map.setData([{start: 0, end: 60, a: 21.64, b: 11.9}, {start: 60, end: 120, a: 11.9, b: 21.64}], ['A', 'B']);
          const out = [];
          for (const svg of document.querySelectorAll('svg')) {
            const box = svg.getBoundingClientRect();
            if (!box.width) continue;
            for (const t of svg.querySelectorAll('text')) {
              const r = t.getBoundingClientRect();
              if (r.width && (r.left < box.left - 0.5 || r.right > box.right + 0.5)) out.push(t.textContent);
            }
          }
          host.remove();
          return out;
        }""")
        assert not clipped, f"chart labels cut off: {clipped}"
        page.locator("#file").set_input_files(file)
        page.wait_for_function("document.querySelector('#window').textContent.includes('00:00.5')")
        page.locator(".map-clock input").focus()
        page.keyboard.press("End")
        label = page.locator(".map-clock input").get_attribute("aria-valuetext")
        segments = page.locator(".series-a").get_attribute("d").count("M")
        no_other_exception = page.locator(".next-issue").is_disabled()
        if output:
            output.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(output / "clock-workflow.png"))
            page.locator("#map").screenshot(path=str(output / "overview.png"))
        if baseline:
            assert segments == 1 and label == "05:01 interval endpoint"
        else:
            assert segments == 2 and label == "05:00.5 interval endpoint"
            assert no_other_exception and page.locator(".map-gaps").inner_text() == "1 recording gap"
            page.locator("#time").focus()
            page.keyboard.press("End")
            assert page.locator("#readout").inner_text() == "05:00.25"
            page.locator("#note").fill("Independent synthetic clock check")
            with page.expect_download() as result:
                page.click("#save")
            case = root / "case.json"
            result.value.save_as(case)
            recovered = json.loads(json.loads(case.read_bytes())["body"])
            assert recovered["recording"]["intervals"] == [item["intervals"][-1]]
            assert recovered["originDigest"] == wrapper["sha256"]
            page.locator("#file").set_input_files(case)
            page.wait_for_function("document.querySelector('#metadata').textContent.startsWith('1 complete interval ·')")
            assert page.locator("#time").input_value() == "239"
            assert page.locator("#note").input_value() == recovered["note"]
            assert page.locator(".map-gaps").is_hidden()
            assert page.evaluate("BreathLensOverview.clock(3599.999999999)") == "01:00:00"
            assert page.evaluate("BreathLensOverview.clock(3660.125)") == "01:01:00.125"
        assert not errors and not requests
        browser.close()
    return dict(segments=segments, endpoint=label, other_exception_button_disabled=no_other_exception,
                page_errors=errors, network_requests=requests)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", type=Path)
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(exercise(args.example, args.browser, args.output), indent=2))
