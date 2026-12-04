#!/usr/bin/env python3
"""The TypeScript client talks to the C++ server. One server for all three languages: the
protocol does not depend on the language of either side."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import build, run, tcp_server, tsc  # noqa: E402

HERE = Path(__file__).resolve().parent

PORT = 54329

run(tsc(HERE), "-p", "generated/tsconfig.json", cwd=HERE)
run(tsc(HERE), "src/client.ts", "--outDir", "build", "--module", "nodenext", "--target", "es2022",
    "--moduleResolution", "nodenext", "--types", "node", cwd=HERE)
build("service_server")
with tcp_server(PORT):
    run("node", "build/client.js", "localhost", PORT, cwd=HERE)
