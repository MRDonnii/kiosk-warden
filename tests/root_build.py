"""The helper as it will be built (core of scripts/machine-root.py plus rootsrc/), in a temporary file.

    SRC = root_build.build()                       # path, every module
    SRC = root_build.build(only=["64_disks.py"])   # only the foundation (0x_) and the named modules
    module = root_build.load(only=["64_disks.py"]) # a fresh module object each time
"""
import atexit
import importlib.util
import itertools
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_root  # noqa: E402

_built = {}
_numbers = itertools.count()


def build(only=None):
    key = None if only is None else tuple(sorted(only))
    if key not in _built:
        core = build_root.core_of((ROOT / "scripts" / "machine-root.py").read_text(encoding="utf-8"))
        text = build_root.build(core, build_root.modules(ROOT / "rootsrc", None if key is None else list(key)))
        folder = tempfile.mkdtemp(prefix="kw-root-")
        atexit.register(shutil.rmtree, folder, True)
        path = pathlib.Path(folder) / "machine-root.py"
        path.write_text(text, encoding="utf-8")
        _built[key] = str(path)
    return _built[key]


def load(only=None):
    spec = importlib.util.spec_from_file_location(f"machine_root_build_{next(_numbers)}", build(only))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
