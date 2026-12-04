#!/usr/bin/env python3
"""Two reads from one stream, in one expression: the order is not the stream's.

A reader consumes its stream as it goes, so two reads give their values in the order they run.
C++ does not always fix that order:

  - the arguments of a call are unsequenced: `make(read(r), read(r))` may read either first,
    on every compiler;
  - the elements of a braced list are evaluated left to right, even when the list calls a
    constructor -- but MSVC evaluates class-type arguments taken by value right to left there.
    `return {read(r, tag<std::string>{}), read(r, tag<std::string>{})};` swaps the two fields
    under MSVC, silently when both have one type;
  - a pack expansion of a read, `std::tuple<T...>{read(r, tag<T>{})...}`, is the same list.

clang and gcc evaluate these in the order written, so a round trip passes on macOS and Linux and
fails only under MSVC. This check does not depend on the compiler: it refuses the shape. A read
is written in its own statement, into a local, and the locals are combined afterwards:

    auto a_{read(r, tag<A>{})};
    auto b_{read(r, tag<B>{})};
    return {std::move(a_), b_};

What it reads: the C++ every site rendered (`*/cpp/generated`, `consumers/*/*/generated`), and
the runtime's sources (`REPO_VIPER`, else the sibling com.digitalsubstrate.viper), whose static
reader the generated code calls. A part not at hand is skipped, and said so.

What counts as a read: a method `read…`/`decode…` called on an object (`s->readUInt8()`), or a
free function `read…`/`decode…` whose first argument is a reader (`r`, `reader`,
`streamReading`, `decoder`, `decoding`). A conversion from a value already decoded is not a
read, and two of them in one call are fine.

What it accepts, since the language sequences it: a comma fold `(write(w, e), ...)`, the two
branches of `?:`, the operands of `&&` and `||`, a condition and the statement it guards.

    read_order.py              the sites' generated C++ and the runtime
    read_order.py <path>...    these files or directories instead

Exit status: 0 when nothing is refused, 1 when something is, 2 when there was nothing to read.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIPER = Path(os.environ.get("REPO_VIPER") or ROOT.parent / "com.digitalsubstrate.viper")

READERS = {"r", "reader", "streamReading", "decoder", "decoding"}
METHOD_READ = re.compile(r"(->|\.)\s*(read|decode)\w*\s*\($")
FREE_READ = re.compile(r"(?<![\w>.])(read|decode)\w*\s*(<[^()]*>)?\s*\($")
OPENING, CLOSING = "({[", ")}]"


def strip(text: str) -> str:
    """The code without comments, literals or preprocessor lines; offsets are kept, so a line
    number stays true."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i)); i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j])); i = j
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(c + " " * (j - i - 2) + c if j - i >= 2 else c); i = j
        elif c == "#" and (i == 0 or text[text.rfind("\n", 0, i) + 1:i].strip() == ""):
            j = i
            while True:
                k = text.find("\n", j)
                k = n if k < 0 else k
                if text[j:k].rstrip().endswith("\\") and k < n:
                    j = k + 1
                    continue
                break
            out.append(re.sub(r"[^\n]", " ", text[i:k])); i = k
        else:
            out.append(c); i += 1
    return "".join(out)


class Group:
    """A bracketed span: its opening character, where it starts, and its top-level parts."""
    def __init__(self, kind: str, start: int):
        self.kind, self.start = kind, start
        self.items: list = []            # characters (as (offset, char)) and nested groups


def parse(code: str) -> Group:
    top = Group("", 0)
    stack = [top]
    for i, c in enumerate(code):
        if c in OPENING:
            g = Group(c, i)
            stack[-1].items.append(g)
            stack.append(g)
        elif c in CLOSING:
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].items.append((i, c))
    return top


def text_before(items: list, k: int, width: int = 80) -> str:
    """The characters just before item k, nested groups shown as their brackets."""
    parts = []
    for item in reversed(items[max(0, k - width):k]):
        parts.append(item[1] if isinstance(item, tuple) else item.kind + CLOSING[OPENING.index(item.kind)])
    return "".join(reversed(parts))


def is_block(g: Group) -> bool:
    """A brace group holding statements, not a list: a `;` at its top level."""
    return g.kind == "{" and any(isinstance(it, tuple) and it[1] == ";" for it in g.items)


def first_argument(g: Group) -> str:
    chars = []
    for it in g.items:
        if isinstance(it, tuple):
            if it[1] == ",":
                break
            chars.append(it[1])
        else:
            break
    return "".join(chars).strip()


def reads(items: list) -> list:
    """Offsets of the reads in this run of items, nested lists included, blocks excluded."""
    found = []
    for k, it in enumerate(items):
        if isinstance(it, tuple):
            continue
        if it.kind == "(":
            before = text_before(items, k) + "("
            if METHOD_READ.search(before) or (FREE_READ.search(before) and first_argument(it) in READERS):
                found.append(it.start)
        if not is_block(it):
            found.extend(reads(it.items))
    return found


def split(items: list, separator: str) -> list:
    parts, current = [], []
    for it in items:
        if isinstance(it, tuple) and it[1] == separator:
            parts.append(current); current = []
        else:
            current.append(it)
    parts.append(current)
    return parts


def flat(items: list) -> str:
    return "".join(it[1] if isinstance(it, tuple) else it.kind for it in items)


def sequenced(items: list) -> bool:
    """An expression whose operators sequence its reads: `?:`, `&&`, `||`, or a guarded statement."""
    text = flat(items)
    return bool(re.search(r"\?|&&|\|\||\b(if|while|for|switch|return)\b\s*\(", text))


def defects(g: Group, found: list) -> None:
    # A call's arguments or a braced list: a parenthesis or brace group with no `;` of its own
    # (which would make it a block, or a `for` header).
    if g.kind in ("(", "{") and not any(isinstance(it, tuple) and it[1] == ";" for it in g.items):
        elements = split(g.items, ",")
        with_reads = [e for e in elements if reads(e)]
        if len(with_reads) >= 2:
            found.append((reads(with_reads[1])[0], "two reads in one argument list or braced list"))
        for e in elements:
            if reads(e) and flat(e).rstrip().endswith("..."):
                found.append((reads(e)[0], "a read in a pack expansion"))
    # Within one statement or one element: two reads at the same level, not sequenced.
    for part in split(g.items, ";" if g.kind == "" or is_block(g) else ","):
        top = [it.start for k, it in enumerate(part) if not isinstance(it, tuple) and it.kind == "("
               and (METHOD_READ.search(text_before(part, k) + "(")
                    or (FREE_READ.search(text_before(part, k) + "(") and first_argument(it) in READERS))]
        if len(top) >= 2 and not sequenced(part):
            found.append((top[1], "two reads as operands of one expression"))
    for it in g.items:
        if not isinstance(it, tuple):
            defects(it, found)


def check(text: str) -> list:
    """(line, reason) for each defect in a C++ source."""
    code = strip(text)
    found: list = []
    defects(parse(code), found)
    return sorted({(code.count("\n", 0, offset) + 1, reason) for offset, reason in found})


# What the check must refuse and what it must accept, checked before anything is read: a check
# that cannot fail proves nothing.
REFUSED = [
    "S read(Reader & r, tag<S>) { return {read(r, tag<std::string>{}), read(r, tag<int>{})}; }",
    "template<class... T> std::tuple<T...> read(Reader & r, tag<std::tuple<T...>>) "
    "{ return std::tuple<T...>{read(r, tag<T>{})...}; }",
    "auto p = make(s->readUInt8(), s->readString());",
    "auto s = readString(streamReading) + readString(streamReading);",
]
ACCEPTED = [
    "S read(Reader & r, tag<S>) { auto a_{read(r, tag<A>{})};\n auto b_{read(r, tag<B>{})};\n"
    " return {std::move(a_), b_}; }",
    "if (!result.emplace(std::move(key), read(r, tag<V>{})).second) throw x;",
    "if (streamReading->readBool()) return streamReading->readString();",
    "std::apply([&](auto const &... e) { (write(w, e), ...); }, v);",
    "((I == index ? (void)(result = V{std::in_place_index<I>, read(r, tag<T>{})}) : void()), ...);",
    "return TypeMap::make(decodeType(node.child(\"key\")), decodeType(node.child(\"value\")));",
    "auto v{codec::decode<T>(codec::encode(a))}; auto w = f(codec::decode<A>(x), codec::decode<B>(y));",
    "// return {read(r, tag<A>{}), read(r, tag<B>{})};\nint x;",
]


def selftest() -> list:
    wrong = [f"not refused: {s[:70]}" for s in REFUSED if not check(s)]
    wrong += [f"refused: {s[:70]} ({check(s)})" for s in ACCEPTED if check(s)]
    return wrong


def sources() -> dict:
    groups = {}
    generated = sorted(p for pattern in ("*/cpp/generated/*", "*/*/*/generated/*")
                       for p in ROOT.glob(pattern) if p.suffix in (".hpp", ".cpp"))
    groups["generated C++"] = generated
    runtime = VIPER / "src" / "Viper"
    groups["runtime"] = sorted(p for p in runtime.glob("*") if p.suffix in (".hpp", ".cpp")) if runtime.is_dir() else []
    return groups


def main() -> int:
    paths = [Path(a).resolve() for a in sys.argv[1:]]
    wrong = selftest()
    if wrong:
        for line in wrong:
            print(f"FAILED self-test, {line}")
        return 1

    failed = read = False
    groups = {str(p): sorted(q for q in ([p] if p.is_file() else p.rglob("*")) if q.suffix in (".hpp", ".cpp"))
              for p in paths} if paths else sources()
    for name, files in groups.items():
        if not files:
            where = ("nothing rendered; render the sites first" if name == "generated C++" else
                     f"no runtime at {VIPER}; set REPO_VIPER" if name == "runtime" else "no C++ source")
            print(f"skipped: {name}: {where}")
            continue
        read = True
        found = [(f, line, reason) for f in files for line, reason in check(f.read_text(errors="replace"))]
        if found:
            failed = True
            print(f"FAILED {name}: {len(found)} read(s) out of order, in {len(files)} files")
            for f, line, reason in found:
                shown = next((f.relative_to(b) for b in (ROOT, VIPER) if f.is_relative_to(b)), f)
                print(f"   {shown}:{line}: {reason}")
        else:
            print(f"ok   {name}: {len(files)} files, every read in its own statement")
    if failed:
        return 1
    return 0 if read else 2


if __name__ == "__main__":
    raise SystemExit(main())
