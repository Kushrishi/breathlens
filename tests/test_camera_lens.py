"""The phone page must open the main back camera, the one beside the flash.

Runs rankBackCameras from web/camera/capture.js under Node (skipped when Node is
missing) on camera lists as Android Chrome and iOS Safari name them.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
SCRIPT = """
import { rankBackCameras } from %s;
const lists = JSON.parse(process.argv[1]);
console.log(JSON.stringify(lists.map((l) => rankBackCameras(l).map((d) => d.deviceId))));
"""


def ranked(lists):
    url = json.dumps((ROOT / "web" / "camera" / "capture.js").as_uri())
    run = subprocess.run([NODE, "--input-type=module", "-e", SCRIPT % url, json.dumps(lists)],
                         capture_output=True, text=True, check=True)
    return json.loads(run.stdout)


@unittest.skipUnless(NODE, "Node.js is not installed")
class MainLensFirst(unittest.TestCase):
    def test_android_lowest_camera_number_first(self):
        cams = [{"label": f"camera2 {n}, facing back", "deviceId": str(n)} for n in (3, 0, 2)]
        self.assertEqual(ranked([cams])[0], ["0", "2", "3"])

    def test_ios_named_secondary_lenses_last(self):
        cams = [{"label": "Back Ultra Wide Camera", "deviceId": "u"},
                {"label": "Back Telephoto Camera", "deviceId": "t"},
                {"label": "Back Camera", "deviceId": "m"}]
        self.assertEqual(ranked([cams])[0][0], "m")

    def test_unlabelled_keeps_browser_order(self):
        cams = [{"label": "", "deviceId": "x"}, {"label": "", "deviceId": "y"}]
        self.assertEqual(ranked([cams])[0], ["x", "y"])


if __name__ == "__main__":
    unittest.main()
