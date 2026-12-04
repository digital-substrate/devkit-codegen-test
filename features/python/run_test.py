#!/usr/bin/env python3
"""The generated package is under generated/; it is not installed, so it is put on the path."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import PYTHON, environment, run  # noqa: E402

HERE = Path(__file__).resolve().parent

run(PYTHON, "-m", "unittest", "discover", "tests", cwd=HERE, env=environment(PYTHONPATH=[HERE / "generated"]))
