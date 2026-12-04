#!/usr/bin/env python3
"""The consumers' invariants, in C++: each line `ok ...`, or the reason and a non-zero exit.

I2 and I3 read the symbols each object file leaves undefined: with `nm` and `c++filt` where they
are (macOS, Linux), with Visual Studio's `dumpbin`, which undecorates the names itself, on
Windows. Without either, the object files are not read, and a `skipped:` line says so.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from testing import BUILD, build, fail, program, run, say  # noqa: E402

HERE = Path(__file__).resolve().parent


def files(pattern: str, directory: Path) -> list:
    return sorted(p for p in directory.glob(pattern) if p.is_file())


def names(pattern: str, paths) -> list:
    """The lines of code that match a pattern, comments aside: a comment may point to the other usage."""
    found = []
    for path in paths:
        for line in path.read_text(errors="replace").splitlines():
            if re.search(pattern, line) and not re.match(r"\s*//", line):
                found.append(line)
    return found


def undefined_symbols(path: Path):
    """The symbols an object file leaves undefined, their names undecorated; None without a tool."""
    if shutil.which("nm"):
        listing = subprocess.run(["nm", "-u", str(path)], capture_output=True, text=True, check=True).stdout
        if shutil.which("c++filt"):
            listing = subprocess.run(["c++filt"], input=listing, capture_output=True, text=True, check=True).stdout
        return listing.splitlines()
    if shutil.which("dumpbin"):
        listing = subprocess.run(["dumpbin", "/symbols", str(path)], capture_output=True, text=True, check=True).stdout
        return [line for line in listing.splitlines() if "UNDEF" in line and "External" in line]
    return None


build("consumers_database_app", "consumers_commit_app")
commit_generated = HERE / "commit-app" / "generated"
database_generated = HERE / "database-app" / "generated"

# I1: no generated module mixes two usages; the reading usage writes nothing.
if names(r"Viper_Database\.hpp", files("*commit_attachments*", commit_generated)):
    fail("I1: commit_attachments includes Viper_Database")
if names(r"Commit|CommitAttachmentMutating", files("*database_attachments*", database_generated)):
    fail("I1: database_attachments names Commit")
if files("*database_attachments*", commit_generated):
    fail("I1: the Commit application renders database_attachments")
if files("*commit_attachments*", database_generated):
    fail("I1: the Database application renders commit_attachments")
for app in ("commit-app", "database-app"):
    if names(r"CommitAttachmentMutating|Viper_Database\.hpp|Commit", files("*_reads.*", HERE / app / "generated")):
        fail(f"I1: {app}'s reads write or name Commit")
say("ok I1: commit_attachments, database_attachments and reads each hold one usage")

# I2: the library includes none of the application's attachments, and calls none.
if any("_attachments" in line for line in names(r"#include", files("*", HERE / "library" / "src"))):
    fail("I2: the library includes an application attachments header")
objects = sorted(p for p in (BUILD / "consumers" / "cpp" / "CMakeFiles" / "consumers_database_app.dir").rglob("*")
                 if p.suffix in (".o", ".obj"))
symbols = {o: undefined_symbols(o) for o in objects}
readable = all(s is not None for s in symbols.values())
if readable:
    for o in objects:
        if "library" in o.as_posix() and any(re.search(r"database_attachments|commit_attachments", s) for s in symbols[o]):
            fail(f"I2: {o.name} calls the application's attachments")
else:
    say("skipped: I2 and I3 on the object files: neither nm nor dumpbin is on the PATH")
say("ok I2: the library reads through the reading usage only")

# I3: the Database application references nothing of Commit, generated or its own, nor the
# library compiled in it. On its object files: the viper runtime it links carries Commit whole.
if names(r"Commit|CommitAttachmentMutating", files("*", database_generated) + files("*", HERE / "database-app" / "src")):
    fail("I3: Commit named in the Database application's sources")
if readable:
    for o in objects:
        if any(re.search(r"Viper::Commit|Viper::CommitAttachmentMutating", s) for s in symbols[o]):
            fail(f"I3: {o.name} references Commit")
say("ok I3: the Database application and the library compiled in it reference nothing of Commit")

# I4: the same documents, read by the library from a Database and from a Commit state.
database_out = run(program("consumers/cpp", "consumers_database_app"), capture=True)
commit_out = run(program("consumers/cpp", "consumers_commit_app"), capture=True)
if not database_out.strip():
    fail("I4: the library read nothing")
if database_out != commit_out:
    fail(f"I4: the reads differ\n{database_out}---\n{commit_out}")
say(f"ok I4: the library reads the same from a Database and from a Commit state "
    f"({len(database_out.splitlines())} documents)")
