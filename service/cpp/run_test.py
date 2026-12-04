#!/usr/bin/env python3
"""A service is tested by a client talking to a server: build both, start the server, run the
client, clean up. On a local socket where there is one; on Windows, over TCP."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import WINDOWS, build, listening, program, run, scratch_socket, server  # noqa: E402

HERE = Path(__file__).resolve().parent

import os      # noqa: E402
import shutil  # noqa: E402

PORT = 54327
CLIENT = program("service/cpp", "service_client")

build("service_server", "service_client")
if WINDOWS:
    with server("-a", "localhost", "-p", PORT, ready=lambda: listening(PORT)):
        run(CLIENT, "-a", "localhost", "-p", PORT)
else:
    path = scratch_socket()
    try:
        with server("-s", path, ready=lambda: os.path.exists(path)):
            run(CLIENT, "-s", path)
    finally:
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
