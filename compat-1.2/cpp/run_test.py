#!/usr/bin/env python3
"""The database is opened read-only: the test never modifies it."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import build, program, run  # noqa: E402

HERE = Path(__file__).resolve().parent

build("compat_read")
run(program("compat-1.2/cpp", "compat_read"), HERE.parent / "Compat-1.2.cdb")
