# Reproduce a change

Start from the installation in the README. Keep inputs synthetic and include a minimal reproducible command, Python and NumPy versions, expected outcome and observed outcome in a bug report. Avoid sending participant recordings, notes or identifiers.

Run the package tests locally. To exercise the browser's interval support and evidence transfer, install the optional test dependency and browser.

```sh
python -m unittest discover -s tests -v
python -m pip install playwright==1.62.0
python -m playwright install chromium
python tools/check_browser.py examples/Modulation_Lab.html
```

To produce release artifacts in a clean source folder, run the following commands. The check installs the wheel into the current environment. Substitute `--verify-only` to inspect artifact membership without installing it.

```sh
python -m pip install build==1.3.0
python -m build
python tools/check_release.py dist
```

The workflow exercises installation from a wheel built through the source archive, the CLI, generated and imported examples and the regression suite. Linux Python 3.12 additionally tests Chromium. Use the exact numerical dependency version in the README when comparing generated numerical output across revisions. Platform and math-library versions can affect the last digits of generated sinusoidal samples. Screenshots illustrate the genuine offline example. Tests use the underlying saved numbers and accessible controls.
