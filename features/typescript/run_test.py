#!/usr/bin/env python3
"""Compiles the generated package, then runs the suite against the compiled output."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import node_tests  # noqa: E402

HERE = Path(__file__).resolve().parent

node_tests(HERE)
