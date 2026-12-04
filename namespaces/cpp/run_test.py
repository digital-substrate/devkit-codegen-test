#!/usr/bin/env python3
"""Builds the generated library and runs the test programme."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import build, program, run  # noqa: E402

HERE = Path(__file__).resolve().parent

build("topology_test")
run(program("namespaces/cpp", "topology_test"))
