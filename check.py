#!/usr/bin/env python3
"""One entry point: the six sites, rendered and tested.

There are fifteen `run_test.sh` and six `kibo.toml`; this renders every site through
kibo-project, runs every test, and gives a single verdict.

    check.py                render the six sites and run every test
    check.py features       one site only
    check.py --no-render    test what is already rendered, without regenerating
    check.py --edge-names   also run the edge names bench, a few minutes

What each site proves, and what it does not:

  features     the whole type system in one namespace, and the project's two suites
               474 Python tests, 465 TypeScript, written before this work and ported once
               proves nothing about pools: the model declares none
  service      two pools, and a running service: a C++ server, three clients
               the only test where generated code crosses a wire
               proves nothing about homonyms: only one meaningful namespace
  namespaces   six namespaces and their edges; two declare the same name
               the smallest statement of this work
               proves nothing about composites: its types do not cross
  crossing     a reference crossing a namespace INSIDE a composite
               a `map<Core::Grade, Parts::Colour>`, a `variant<Core::Colour, ...>`
               proves nothing about the service or the suites
  consumers    the shapes of the real consumers: a Commit application, a Database application,
               a library both compile, reading either base through the reading usage, Reads
               proves each gets its usage and nothing of the other, in C++ and Python

Parity, `tools/parity.py`: on every site with both packages, the Python and the TypeScript
packages expose the same members and document the same ones, the idioms the pack lists aside.

Across versions, `tools/crossversion.py`: a service built with the 1.2 line, called by the kibo 2
clients -- the wire both lines share.

Template Model, `tools/template_model.py`: every value a Template Model 1 template reads, read
again through Model 2 -- each change one the documentation lists.

Typing, `tools/typing_floor.py`: every site's Python package passes `mypy --strict` for this
Python and for the oldest its pyproject declares, and its tests run under that oldest Python when
one is at hand (PYTHON_FLOOR, or `python3.10` with dsviper). The TypeScript packages already
compile with their generated `"strict": true`.

Edge names, `tools/edge_names.py`: one small model per name a target may not take -- a keyword,
a name of the pack's own code, a primitive's name, a documentation with quotes -- in each family
of names; each target's output judged ok, refused explicitly, or silently wrong, and compared with
`tools/edge_names.expected`, where each defect is named. It renders some seven hundred small
outputs, so it runs only on request (`--edge-names`): when kibo's naming, a pack's reserved names
or the validation it declares change.

Read order, `tools/read_order.py`: no expression of the generated C++ or of the runtime reads a
stream twice -- two reads in one call or one braced list, or a read in a pack expansion, whose
order MSVC does not keep where clang and gcc do. A round trip catches that only under MSVC; this
refuses the shape on every platform.

None of the six proves that a developer of the target audience finds the output usable.
`pip install` and `tsc --strict` in an outside consumer are tested by hand for now, not here.
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Each site declares its generation in a `kibo.toml`, rendered by kibo-project, from the
# sibling checkout unless KIBO_PROJECT names the script.
KIBO_PROJECT = Path(os.environ.get("KIBO_PROJECT") or HERE.parent / "kibo-project" / "kibo_project.py")

sys.path.insert(0, str(HERE / "tools"))
from models import SITES                                # noqa: E402
from parity import SITES as PARITY_SITES                # noqa: E402
LANGUAGES = ("cpp", "python", "typescript")

GREEN, RED, GREY, RESET = "\033[32m", "\033[31m", "\033[90m", "\033[0m"


def result(output: str) -> str:
    """What the test said, in a few words.

    Each suite reports in its own format, and a wrong guess is worse than none: a C++ program
    that prints `ok` once has not passed "1 assertion", it compiled, linked and ran. The formats
    are therefore recognised explicitly, and anything unrecognised says so.
    """
    lines = [l.strip() for l in output.splitlines() if l.strip()]

    if any(l.startswith("add(32,10)") for l in lines):
        return "client ↔ server"

    for line in lines:
        if line.startswith("Ran ") and "test" in line:
            return f"{line.split()[1]} project tests"
        if line.startswith("ℹ pass "):
            return f"{line.split()[-1]} tests"

    if lines and lines[-1] == "ok":
        return "compiles, links, runs"

    oks = sum(1 for l in lines if l.startswith("ok"))
    if oks:
        return f"{oks} assertions"
    return f"passes, no recognised summary ({lines[-1][:28]})" if lines else "silent"


def run(command, directory, env=None):
    try:
        r = subprocess.run([str(c) for c in command], cwd=directory, env=env, capture_output=True, text=True)
    except OSError as e:                                # not found, or not a program this system runs
        return 1, f"{command[0]}: {e}\n"
    return r.returncode, r.stdout + r.stderr


# Windows runs no `run_test.sh`: there each test's steps run from here, cmake, the built programs,
# this Python and the site's node tools, the script staying the reference wherever bash is. What
# needs a Unix tool (nm, c++filt, a Unix socket) is not run, and the verdict says so.
WINDOWS = os.name == "nt"
BUILD = HERE / "build"


def program(directory: str, name: str) -> Path:
    """A program cmake built: in a folder per configuration under a multi-configuration
    generator (Visual Studio), else in the folder of its CMakeLists."""
    base = BUILD / directory
    candidates = (base / "Release" / f"{name}.exe", base / f"{name}.exe", base / name)
    return next((p for p in candidates if p.exists()), candidates[0])


def call(command, directory=HERE, pythonpath=None):
    env = {**os.environ, "PYTHONPATH": str(pythonpath)} if pythonpath else None
    return lambda: run(command, directory, env)


def build(*targets):
    return lambda: run_all(call(["cmake", "-S", HERE, "-B", BUILD]),
                           call(["cmake", "--build", BUILD, "--config", "Release", "--parallel", "--target", *targets]),
                           quiet=True)


def run_all(*steps, quiet=False):
    """Each step in turn, as `set -e` runs them: the first that fails ends the test. A quiet step
    shows its output only when it fails, as the scripts send cmake's to /dev/null."""
    output = ""
    for step in steps:
        code, out = step()
        if code:
            return code, output + out
        output += "" if quiet else out
    return 0, output


def with_server(port, client):
    """The service's server listening on a local port while the client runs."""
    def go():
        server = subprocess.Popen([str(program("service/cpp", "service_server")), "-a", "localhost", "-p", str(port)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(1)
            return client()
        finally:
            server.kill()
            server.wait()
    return go


def same_reads():
    """consumers I4: the library reads the same from a Database and from a Commit state."""
    code, database = run([program("consumers/cpp", "consumers_database_app")], HERE)
    if code:
        return code, database
    code, commit = run([program("consumers/cpp", "consumers_commit_app")], HERE)
    if code:
        return code, commit
    if not database.strip():
        return 1, "FAIL I4: the library read nothing\n"
    if database != commit:
        return 1, f"FAIL I4: the reads differ\n{database}---\n{commit}"
    return 0, f"ok I4: the library reads the same from a Database and from a Commit state ({len(database.splitlines())} documents)\n"


def tsc(directory: Path):
    """The site's own TypeScript compiler, as `./node_modules/.bin/tsc` in the scripts."""
    return directory / "node_modules" / ".bin" / "tsc.cmd"


def node_test(directory: Path):
    tests = sorted(str(p.relative_to(directory)) for p in (directory / "test").glob("*.mjs"))
    return run_all(call([tsc(directory), "-p", "generated/tsconfig.json"], directory),
                   call(["node", "--test", *tests], directory))


def native(site: str, language: str):
    """A site's test for one language, without bash: (code, output, what is not run), or None
    when none of it runs without bash."""
    directory = HERE / site / language
    generated = directory / "generated"
    python = sys.executable
    if language == "cpp":
        if site == "features":
            own = (generated / "features_demo_data.hpp").exists()
            targets = ["features_test", *(["features_contract"] if own else [])]
            return (*run_all(build(*targets), *([call([program("features/cpp", "features_contract")])] if own else []),
                             call([program("features/cpp", "features_test")])), None)
        single = {"namespaces": ("topology_test", []), "crossing": ("crossing_test", []),
                  "compat-1.2": ("compat_read", [HERE / "compat-1.2" / "Compat-1.2.cdb"])}
        if site in single:
            target, arguments = single[site]
            return (*run_all(build(target), call([program(f"{site}/cpp", target), *arguments])), None)
        if site == "service":
            client = call([program("service/cpp", "service_client"), "-a", "localhost", "-p", "54327"])
            return (*run_all(build("service_server", "service_client"), with_server(54327, client)),
                    "over TCP, not the Unix socket the script uses")
        if site == "consumers":
            return (*run_all(build("consumers_database_app", "consumers_commit_app"), same_reads),
                    "I1 to I3 need grep and nm")
    if language == "python":
        if site == "features":
            return (*run([python, "-m", "unittest", "discover", "tests"], directory,
                         {**os.environ, "PYTHONPATH": str(generated)}), None)
        if site in ("namespaces", "crossing"):
            tests = sorted((directory / "test").glob("*.py"))
            return (*run_all(*[call([python, t, generated], directory, generated) for t in tests]), None)
        if site == "service":
            client = call([python, "src/client.py", "localhost", "54328"], directory, generated)
            return (*run_all(build("service_server"), with_server(54328, client)), None)
    if language == "typescript":
        if site in ("features", "namespaces", "crossing"):
            return (*node_test(directory), None)
        if site == "service":
            return (*run_all(call([tsc(directory), "-p", "generated/tsconfig.json"], directory),
                             call([tsc(directory), "src/client.ts", "--outDir", "build", "--module", "nodenext",
                                   "--target", "es2022", "--moduleResolution", "nodenext", "--types", "node"], directory),
                             build("service_server"),
                             with_server(54329, call(["node", "build/client.js", "localhost", "54329"], directory))), None)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("site", nargs="?", choices=sorted(SITES), help="test only this site")
    parser.add_argument("--no-render", action="store_true",
                        help="test what is already rendered")
    parser.add_argument("--edge-names", action="store_true",
                        help="also run the edge names bench (a few minutes)")
    arguments = parser.parse_args()

    sites = [arguments.site] if arguments.site else list(SITES)
    failures = []
    not_run = []

    for site in sites:
        print(f"\n── {site}")
        directory = HERE / site

        if not arguments.no_render:
            code, output = run([sys.executable, str(KIBO_PROJECT), "generate"], directory)
            # kibo renders past what it cannot resolve -- a property a template reads that the
            # model does not have -- and says so; the text it wrote has a hole there. A first-party
            # template owes none.
            warnings = [line for line in output.splitlines() if line.strip().startswith("kibo: /")]
            if warnings and not code:
                code, output = 1, "\n".join(warnings)
            if code:
                print(f"   {RED}render      fails{RESET}")
                for line in output.splitlines()[-6:]:
                    print(f"      {line}")
                failures.append(f"{site}/render")
                continue

        for language in LANGUAGES:
            script = directory / language / "run_test.sh"
            if not script.exists():
                print(f"   {GREY}{language:11} no test{RESET}")
                continue

            note = None
            if WINDOWS:
                done = native(site, language)
                if done is None:
                    print(f"   {GREY}{language:11} not run: its run_test.sh needs bash{RESET}")
                    not_run.append(f"{site}/{language}")
                    continue
                code, output, note = done
                if note:
                    not_run.append(f"{site}/{language} ({note})")
            else:
                code, output = run(["./run_test.sh"], script.parent)
            if code:
                print(f"   {RED}{language:11} FAILED{RESET}")
                for line in output.splitlines()[-8:]:
                    print(f"      {line}")
                failures.append(f"{site}/{language}")
            else:
                print(f"   {GREEN}{language:11} {result(output)}{RESET}")

    # Parity: the Python and TypeScript packages of a site expose the same surface, the idioms
    # of the pack's DESIGN.md §7 aside. Read from what the sites above rendered.
    parity_sites = [s for s in sites if s in PARITY_SITES]
    if parity_sites:
        print("\n── parity")
        code, output = run([sys.executable, "tools/parity.py", *parity_sites], HERE)
        for line in output.splitlines():
            print(f"   {GREEN if line.startswith('ok') else RED}{line.rstrip()}{RESET}")
        if code:
            failures.append("parity")

    # The feature selection, in addition to the sites. No site renders `Base` without `Pool` on
    # a model that declares pools, yet that is what a pure Python application asks for.
    print("\n── feature selection")
    code, output = run([sys.executable, "tools/selection.py"], HERE)
    for line in output.splitlines():
        print(f"   {GREEN if 'ok' in line else RED}{line.strip()}{RESET}")
    if code:
        failures.append("selection")

    # Across versions: a service built with the 1.2 line, called by the kibo 2 clients. Skipped,
    # and said so, when the 1.2 line is not at hand.
    print("\n── across versions")
    code, output = run([sys.executable, "tools/crossversion.py"], HERE)
    for line in output.splitlines():
        colour = GREEN if line.startswith("ok") else (GREY if line.startswith("skipped") else RED)
        print(f"   {colour}{line.strip()}{RESET}")
    if code not in (0, 2):
        failures.append("crossversion")

    # The Python packages are fully annotated down to the oldest Python they declare, and run
    # there when such an interpreter is at hand. Skipped, and said so, without mypy.
    print("\n── typing")
    code, output = run([sys.executable, "tools/typing_floor.py"], HERE)
    for line in output.splitlines():
        colour = GREEN if line.startswith("ok") else (GREY if line.startswith("skipped") else RED)
        print(f"   {colour}{line.rstrip()}{RESET}")
    if code not in (0, 2):
        failures.append("typing")

    # Edge names: each target's verdict on names the DSM accepts, against the recorded ones.
    # On request only; skipped, and said so, without mypy, a C++ compiler or the TypeScript tooling.
    print("\n── edge names")
    if arguments.edge_names:
        code, output = run([sys.executable, "tools/edge_names.py"], HERE)
        for line in output.splitlines():
            colour = GREEN if line.startswith("ok") else (GREY if line.startswith("skipped") else RED)
            print(f"   {colour}{line.rstrip()}{RESET}")
        if code not in (0, 2):
            failures.append("edge names")
    else:
        print(f"   {GREY}skipped: --edge-names runs it, when naming or a pack's reserved names change{RESET}")

    # Read order: each read of a stream in its own statement, in the generated C++ and in the
    # runtime it calls. Read from what the sites above rendered; the runtime skipped, and said
    # so, when it is not at hand.
    print("\n── read order")
    code, output = run([sys.executable, "tools/read_order.py"], HERE)
    for line in output.splitlines():
        colour = GREEN if line.startswith("ok") else (GREY if line.startswith("skipped") else RED)
        print(f"   {colour}{line.rstrip()}{RESET}")
    if code not in (0, 2):
        failures.append("read order")

    # Template Model 1 to 2: every value a Model 1 template reads, through Model 2; each change
    # must be one the documentation lists. Skipped, and said so, without a kibo 1.2 jar.
    print("\n── template model")
    code, output = run([sys.executable, "tools/template_model.py"], HERE)
    for line in output.splitlines():
        colour = GREEN if line.startswith("ok") else (GREY if line.startswith("skipped") else RED)
        print(f"   {colour}{line.rstrip()}{RESET}")
    if code not in (0, 2):
        failures.append("template model")

    print()
    if not_run:
        print(f"{GREY}not run on Windows, or only in part: {', '.join(not_run)}{RESET}")
    if failures:
        print(f"{RED}{len(failures)} failure(s): {', '.join(failures)}{RESET}")
        return 1
    print(f"{GREEN}{'all pass':>42}{RESET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
