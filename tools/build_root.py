#!/usr/bin/env python3
"""Puts rootsrc/*.py into scripts/machine-root.py, just before main(). The helper stays one file, which is all that an
installed helper fetches when it updates itself. Run it again after every change in rootsrc/; --check only compares."""
import ast
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BEGIN = "# >>> rootsrc: made by tools/build_root.py, change the files in rootsrc/ instead >>>\n"
END = "# <<< rootsrc <<<\n"
MAIN = "\ndef main():\n"
IMPORTS = "00_imports.py"
NAME = re.compile(r"[0-9]{2}_[a-z0-9_]+\.py")
LIMIT = 1_000_000  # the installed helper refuses a bigger file


class BuildError(Exception):
    pass


def core_of(text):
    """The helper without the generated block."""
    if BEGIN not in text and END not in text:
        return text
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise BuildError("the rootsrc marker lines in the helper are damaged")
    return text[:text.index(BEGIN)] + text[text.index(END) + len(END):]


def modules(folder, only=None):
    """[(file name, text)] sorted by name. only: keep just these, and always the 0x_ foundation files."""
    found = []
    for path in sorted(pathlib.Path(folder).glob("*.py")):
        if not NAME.fullmatch(path.name):
            raise BuildError(f"rootsrc/{path.name}: a module must be called NN_name.py")
        if only is None or path.name.startswith("0") or path.name in only:
            found.append((path.name, path.read_text(encoding="utf-8")))
    missing = set(only or ()) - {name for name, _ in found}
    if missing:
        raise BuildError(f"rootsrc has no {', '.join(sorted(missing))}")
    return found


def parse(name, text):
    try:
        return ast.parse(text, name)
    except (SyntaxError, ValueError) as exc:
        raise BuildError(f"{name}: {exc}") from None


def top_names(tree):
    """(names the file binds at the top level, names it imports)."""
    bound, imported = set(), set()
    todo = list(tree.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            imported.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif not isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            todo.extend(ast.iter_child_nodes(node))
    return bound - {"_"}, imported


def build(core, parts):
    """core: the helper without the block; parts: [(name, text)]. A module may never replace a name that already exists."""
    taken, imported = top_names(parse("machine-root.py", core))
    taken = {name: "machine-root.py" for name in taken | imported}
    for name, text in parts:
        tree = parse(name, text)
        bound, own = top_names(tree)
        if name != IMPORTS and any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree)):
            raise BuildError(f"{name}: imports belong in rootsrc/{IMPORTS}")
        if "main" in bound:
            raise BuildError(f"{name}: main() belongs to the helper")
        for found in sorted(bound):
            if found in taken:
                raise BuildError(f"{name}: {found} already exists in {taken[found]}; give it a name of its own")
        taken.update({found: name for found in bound | own})
    at = core.find(MAIN)
    if at < 0 or core.count(MAIN) != 1:
        raise BuildError("the helper must have exactly one main()")
    block = "".join(f"\n# ---- rootsrc/{name}\n{text.strip(chr(10))}\n\n" for name, text in parts)
    out = core[:at].rstrip("\n") + "\n\n\n" + BEGIN + block + END + "\n" + core[at:]
    parse("machine-root.py (built)", out)
    if len(out.encode("utf-8")) >= LIMIT:
        raise BuildError(f"the built helper is {len(out.encode('utf-8'))} bytes; it must stay below {LIMIT}")
    return out


def write(path, text):
    """In one step, so a full disk or a power cut leaves the old file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main(args=None, root=ROOT):
    args = sys.argv[1:] if args is None else args
    if args not in ([], ["--check"]):
        print("usage: build_root.py [--check]", file=sys.stderr)
        return 2
    target = root / "scripts" / "machine-root.py"
    try:
        old = target.read_text(encoding="utf-8")
        new = build(core_of(old), modules(root / "rootsrc"))
        if new == old:
            return 0
        if args:
            print("scripts/machine-root.py is not up to date: run python3 tools/build_root.py", file=sys.stderr)
            return 1
        write(target, new)
    except (BuildError, OSError, UnicodeDecodeError) as exc:
        print(f"build_root: {exc}", file=sys.stderr)
        return 1
    print(f"scripts/machine-root.py: {len(new.encode('utf-8'))} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
