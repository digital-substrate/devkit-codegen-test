#!/usr/bin/env python3
"""The consumers' invariants, in Python: each line `ok ...`, or the reason and a non-zero exit.

Both applications' packages are named `shop`: each runs in its own interpreter.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import PYTHON, environment, fail, program, run, say  # noqa: E402

HERE = Path(__file__).resolve().parent


def names(pattern: str, paths) -> list:
    """The names the code of these files uses that match a pattern, comments and docstrings aside."""
    paths = list(paths)
    if not paths:
        return []
    listing = run(PYTHON, HERE / "code_names.py", *paths, capture=True)
    return [name for name in listing.splitlines() if re.fullmatch(pattern, name)]


database_package = HERE / "database-app" / "generated" / "shop"
commit_package = HERE / "commit-app" / "generated" / "shop"

# I1: no generated module mixes two usages.
if (database_package / "store" / "commit_attachments.py").exists():
    fail("I1: the Database application renders commit_attachments")
if (commit_package / "store" / "database_attachments.py").exists():
    fail("I1: the Commit application renders database_attachments")
if names(r"CommitAttachmentMutating|Commit.*|commit_attachments", [database_package / "store" / "database_attachments.py"]):
    fail("I1: database_attachments names Commit")
for app in ("commit-app", "database-app"):
    if names(r"CommitAttachmentMutating|Commit.*|_set_in_.*|_update|_delete",
             [HERE / app / "generated" / "shop" / "store" / "reads.py"]):
        fail(f"I1: {app}'s reads write or name Commit")
say("ok I1: commit_attachments, database_attachments and reads each hold one usage")

# I2: the library imports none of the application's attachments.
if names(r".*_attachments", sorted((HERE / "library" / "src").glob("*.py"))):
    fail("I2: the library imports an application attachments module")
say("ok I2: the library reads through the reading usage only")

# I3: the Database application's modules name nothing of Commit -- its runtime aside, which every
# usage shares (_codegen), as the viper runtime is shared in C++.
modules = [p for p in sorted(database_package.rglob("*.py")) if "_codegen" not in p.parts]
if names(r"CommitAttachmentMutating|Commit.*|commit_attachments", modules + [HERE / "apps" / "database_app.py"]):
    fail("I3: Commit named in the Database application")
say("ok I3: the Database application names nothing of Commit")

# The library is typed against the reading usage: mypy --strict, beside each application.
if subprocess.run([PYTHON, "-m", "mypy", "--version"], capture_output=True).returncode == 0:
    with tempfile.TemporaryDirectory() as cache:
        for app in ("database-app", "commit-app"):
            checked = subprocess.run([PYTHON, "-m", "mypy", "--strict", "--cache-dir", cache, "-m", "library_describe"],
                                     env=environment(MYPYPATH=[HERE / app / "generated", HERE / "library" / "src"]),
                                     capture_output=True, text=True)
            if checked.returncode:
                fail(f"mypy --strict: the library beside {app}")
    say("ok the library passes mypy --strict beside either application")
else:
    say(f"skipped: mypy --strict on the library: no mypy for {PYTHON}")

# I4: the same documents, read by the library from a Database and from a Commit state.
library = [HERE / "library" / "src", HERE]
database_out = run(PYTHON, HERE / "apps" / "database_app.py", capture=True,
                   env=environment(PYTHONPATH=[HERE / "database-app" / "generated", *library]))
commit_out = run(PYTHON, HERE / "apps" / "commit_app.py", capture=True,
                 env=environment(PYTHONPATH=[HERE / "commit-app" / "generated", *library]))
if not database_out.strip():
    fail("I4: the library read nothing")
if database_out != commit_out:
    fail(f"I4: the reads differ\n{database_out}---\n{commit_out}")
say(f"ok I4: the library reads the same from a Database and from a Commit state "
    f"({len(database_out.splitlines())} documents)")

# The C++ library reads the same documents: the same text, in both languages.
cpp = program("consumers/cpp", "consumers_database_app")
if cpp.exists():
    cpp_out = run(cpp, capture=True)
    if database_out != cpp_out:
        fail(f"the Python and C++ libraries read differently\n{database_out}---\n{cpp_out}")
    say("ok the Python library reads what the C++ library reads")
