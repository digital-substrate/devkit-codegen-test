#!/usr/bin/env python3
"""The tests are given the rendered package: they do not guess where it is."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import PYTHON, environment, run, say  # noqa: E402

HERE = Path(__file__).resolve().parent

generated = HERE / "generated"
for test in sorted((HERE / "test").glob("*.py")):
    say(f"── {test.name}")
    run(PYTHON, test, generated, cwd=HERE, env=environment(PYTHONPATH=[generated]))
