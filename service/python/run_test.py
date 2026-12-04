#!/usr/bin/env python3
"""The Python client talks to the C++ server from cpp/. There is only one server: the
protocol does not depend on the language of either side."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import PYTHON, build, environment, run, tcp_server  # noqa: E402

HERE = Path(__file__).resolve().parent

PORT = 54328

build("service_server")
with tcp_server(PORT):
    run(PYTHON, "src/client.py", "localhost", PORT, cwd=HERE, env=environment(PYTHONPATH=[HERE / "generated"]))
