"""What every `run_test.py` shares: build the C++, find a program it built, run a step, start the
service's server and wait until it listens.

A test is a run of steps, each ending the test when it fails, with its exit status, as a shell
script under `set -e` would. Their output goes through as it comes: `check.py` reads it. Nothing
here needs a Unix tool, so each test runs on macOS, Linux and Windows alike; what cannot run on
a system says so in a line starting with `skipped:`, which `check.py` reports.

This module runs under the oldest Python a site declares (`tools/typing_floor.py` runs the Python
tests there), so it uses nothing newer than Python 3.10.
"""
import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
WINDOWS = os.name == "nt"
PYTHON = sys.executable


def say(line: str) -> None:
    print(line, flush=True)


def fail(message: str) -> None:
    """End the test: the reason, then a non-zero exit."""
    say(f"FAIL {message}")
    sys.exit(1)


def environment(**variables):
    """This process's environment, with these variables set; a list is joined as a path."""
    extra = {k: os.pathsep.join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)
             for k, v in variables.items()}
    return {**os.environ, **extra}


def run(*command, cwd=None, env=None, capture=False, quiet=False):
    """Run a command. Its output goes through, unless captured (and returned) or quiet (shown only
    if it fails). A command that fails, or cannot start, ends the test with its status."""
    command = [str(c) for c in command]
    piped = capture or quiet
    try:
        r = subprocess.run(command, cwd=cwd, env=env, text=True,
                           stdout=subprocess.PIPE if piped else None,
                           stderr=subprocess.STDOUT if quiet else None)
    except OSError as e:
        say(f"{command[0]}: {e}")
        sys.exit(1)
    if r.returncode:
        if piped and r.stdout:
            sys.stdout.write(r.stdout)
        sys.stdout.flush()
        sys.exit(r.returncode)
    return r.stdout if capture else None


def build(*targets: str) -> None:
    """Configure the laboratory's CMake project under build/ and build these targets, quietly."""
    run("cmake", "-S", ROOT, "-B", BUILD, quiet=True)
    run("cmake", "--build", BUILD, "--config", "Release", "--parallel", "--target", *targets, quiet=True)


def program(directory: str, name: str) -> Path:
    """A program cmake built, from its CMakeLists' directory relative to the laboratory: in a
    folder per configuration under a multi-configuration generator (Visual Studio)."""
    base = BUILD / directory
    candidates = [base / "Release" / f"{name}.exe", base / f"{name}.exe", base / name]
    return next((p for p in candidates if p.exists()), candidates[-1])


def tsc(directory: Path) -> Path:
    """The site's own TypeScript compiler: npm writes a .cmd beside it for Windows."""
    return directory / "node_modules" / ".bin" / ("tsc.cmd" if WINDOWS else "tsc")


def node_tests(directory: Path) -> None:
    """Compile the generated package, then run the tests against the compiled output."""
    run(tsc(directory), "-p", "generated/tsconfig.json", cwd=directory)
    tests = sorted(p.relative_to(directory).as_posix() for p in (directory / "test").glob("*.mjs"))
    run("node", "--test", *tests, cwd=directory)


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=0.2):
            return True
    except OSError:
        return False


@contextlib.contextmanager
def server(*arguments, ready):
    """The service's C++ server, running while the block runs; `ready()` says it listens. It is
    stopped however the block ends."""
    process = subprocess.Popen([str(program("service/cpp", "service_server")), *map(str, arguments)])
    try:
        for _ in range(100):
            if ready() or process.poll() is not None:
                break
            time.sleep(0.1)
        if process.poll() is not None:
            fail(f"the server stopped at start (status {process.returncode})")
        if not ready():
            fail("the server did not listen within 10 s")
        yield
    finally:
        process.kill()
        process.wait()


def tcp_server(port: int):
    return server("-a", "localhost", "-p", port, ready=lambda: listening(port))


def scratch_socket() -> str:
    """A path where no file is, for a Unix socket: short, as a socket path must be."""
    return os.path.join(tempfile.mkdtemp(prefix="svc"), "s")
