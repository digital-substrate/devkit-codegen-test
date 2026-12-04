#!/usr/bin/env python3
"""Builds the generated library and runs the test programs.

features_contract is written against this site's own model (all.dsm); it is built and run only
when that model is the one generated, so the site can also check another folder of definitions."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import build, program, run  # noqa: E402

HERE = Path(__file__).resolve().parent

own_model = (HERE / "generated" / "features_demo_data.hpp").exists()
build("features_test", *(["features_contract"] if own_model else []))
if own_model:
    run(program("features/cpp", "features_contract"))
run(program("features/cpp", "features_test"))
