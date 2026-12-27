"""Check wheel/sdist scope and install the built wheel into the invoking environment."""
import argparse
import subprocess
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

PACKAGE = "breathlens_modulation/"
ASSETS = {"lab.css", "lab.js", "lab.html", "overview.css", "overview.js", "inter-regular.woff2",
          "interdisplay-semibold.woff2", "confidence_model.json", "neural_rate.npz"}
EXPECTED = {PACKAGE + name for name in ("cli.py", "confidence.py", "count_advanced.py", "neural.py", "plateau.py", "ppg.py", "pulse_check.py", "spectral.py", "__init__.py")}
EXPECTED.update(PACKAGE + "assets/" + name for name in ASSETS)


def unique(root, suffix):
    found = list(root.glob(suffix))
    if len(found) != 1:
        raise ValueError(f"Expected one {suffix} in {root}")
    return found[0]


def verify(root):
    wheel, source = unique(root, "*.whl"), unique(root, "*.tar.gz")
    with ZipFile(wheel) as archive:
        contents = archive.namelist()
        package = {p for p in contents if ".dist-info/" not in p}
        if package != EXPECTED or len(contents) != len(set(contents)):
            raise ValueError("Unexpected runtime files")
        for suffix in ("licenses/LICENSE", "licenses/licenses/RRest-notice.txt", "licenses/licenses/Inter-OFL.txt", "METADATA", "RECORD"):
            if not any(p.endswith(".dist-info/" + suffix) for p in contents):
                raise ValueError(f"Wheel lacks {suffix}")
    with tarfile.open(source) as archive:
        names = {m.name.split("/", 1)[-1] for m in archive if m.isfile()}
        required = {"README.md", "CITATION.cff", "examples/triangle.csv", "examples/Modulation_Lab.html",
                    "tools/check_browser.py", "licenses/RRest-notice.txt", "licenses/Inter-OFL.txt", "tests/test_modulation.py",
                    "tests/test_ppg_hybrid.py"}
        if not required <= names:
            raise ValueError(f"Source distribution lacks {required - names}")
    return wheel


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    wheel = verify(args.directory)
    if not args.verify_only:
        subprocess.run([sys.executable, "-m", "pip", "install", str(wheel)], check=True)
