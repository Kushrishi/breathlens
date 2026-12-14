"""Assemble the browser version: page, wheel and the public example in one folder.

    python web/build.py web/dist

Serve the folder over HTTP (for example ``python -m http.server -d web/dist``). The
page loads Pyodide, NumPy and SciPy from jsDelivr, then installs this package from
the bundled wheel.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def build(output):
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "-q", "-w", str(output), str(ROOT)],
                   check=True)
    wheels = list(output.glob("breathlens_modulation-*.whl"))
    page = (WEB / "index.html").read_text(encoding="utf-8")
    if len(wheels) != 1 or f'const WHEEL = "{wheels[0].name}";' not in page:
        raise SystemExit("web/index.html WHEEL constant does not match the built wheel")
    for name in ("index.html", "example-bidmc_01.csv", "example-reference.json", "README.md"):
        shutil.copyfile(WEB / name, output / name)
    shutil.copytree(WEB / "camera", output / "camera", ignore=shutil.ignore_patterns("package.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
