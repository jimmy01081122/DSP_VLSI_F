#!/usr/bin/env python3
"""Shared helpers of the flow scripts (common/flow/*.py).

All flow scripts are meant to run inside the tool container, from any
directory:

    env/run.sh python3 common/flow/run_all.py

Paths in results and logs are relative to the repository root.
"""
import csv
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUILD = "build"                                   # scratch, not committed
LIB = "lib/nangate45/NangateOpenCellLibrary_typical.lib"
ABC_CONSTR = "common/flow/abc.constr"
NAND2 = "NAND2_X1"                                # gate-equivalent reference

N = 8                     # the project simulates and synthesises N = 8 only
WIDTHS = [8, 16, 32]
MAIN_W = 16               # main comparison point: N = 8, W = 16

sys.path.insert(0, os.path.join(ROOT, "common", "model"))
sys.path.insert(0, os.path.join(ROOT, "common", "flow"))
os.chdir(ROOT)


# ----------------------------------------------------------------------------
# architectures
# ----------------------------------------------------------------------------
def arch_names():
    """Every directory arch/<name>/ with an arch.py, except the template."""
    out = []
    for name in sorted(os.listdir("arch")):
        if name.startswith("_") or name.startswith("."):
            continue
        if os.path.isfile(os.path.join("arch", name, "arch.py")):
            out.append(name)
    return out


REQUIRED = ["NAME", "TITLE", "TOP", "RTL", "ADAPTER", "VARIANTS", "theory"]


def load_arch(name):
    """Import arch/<name>/arch.py and check that it is complete."""
    name = os.path.basename(os.path.normpath(name))
    path = os.path.join("arch", name, "arch.py")
    if not os.path.isfile(path):
        sys.exit("ERROR: %s not found (known architectures: %s)"
                 % (path, ", ".join(arch_names())))
    spec = importlib.util.spec_from_file_location("arch_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    missing = [k for k in REQUIRED if not hasattr(mod, k)]
    if missing:
        sys.exit("ERROR: %s does not define %s" % (path, ", ".join(missing)))
    if mod.NAME != name:
        sys.exit("ERROR: %s: NAME = %r, but the directory is called %r"
                 % (path, mod.NAME, name))
    for f in list(mod.RTL) + [mod.ADAPTER]:
        if not os.path.isfile(f):
            sys.exit("ERROR: %s lists %s, which does not exist" % (path, f))
    ids = [v["id"] for v in mod.VARIANTS]
    if len(set(ids)) != len(ids) or not ids:
        sys.exit("ERROR: %s: variant ids must be unique and non-empty" % path)
    mod.dir = os.path.join("arch", name)
    return mod


def variant(arch, vid):
    for v in arch.VARIANTS:
        if v["id"] == vid:
            return v
    sys.exit("ERROR: architecture %s has no variant %r" % (arch.NAME, vid))


def tag(arch, var, w, n=N):
    return "%s_%s_N%d_W%d" % (arch.NAME, var["id"], n, w)


def configs(arch, widths=None, variants=None):
    """[(variant, W)] in a fixed order."""
    out = []
    for var in arch.VARIANTS:
        if variants and var["id"] not in variants:
            continue
        for w in (widths or WIDTHS):
            out.append((var, w))
    return out


def results_dir(arch):
    d = os.path.join(arch.dir, "results")
    os.makedirs(os.path.join(d, "logs"), exist_ok=True)
    return d


# ----------------------------------------------------------------------------
# running tools
# ----------------------------------------------------------------------------
def run(cmd, log, timeout=1800, env=None):
    """Run cmd (list) from the repository root; stdout + stderr go to `log`.
    Returns (exit status, seconds)."""
    os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
    t0 = time.time()
    with open(log, "w") as f:
        f.write("$ %s\n" % " ".join(cmd))
        f.flush()
        try:
            p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL, timeout=timeout,
                               cwd=ROOT, env=env)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            f.write("\nTIMEOUT after %d s\n" % timeout)
            rc = 124
        except FileNotFoundError as e:
            f.write("\n%s\n" % e)
            rc = 127
    return rc, time.time() - t0


def read(path):
    with open(path, errors="replace") as f:
        return f.read()


def jobs_default():
    return max(1, min(4, os.cpu_count() or 1))


def pmap(fn, items, jobs):
    """Ordered map over a small thread pool (the work is done by child
    processes, so threads are enough)."""
    if jobs <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        return list(ex.map(fn, items))


def tool_versions():
    """Versions of the tools in this environment (one line each)."""
    def first(cmd, pat=None):
        try:
            out = subprocess.run(cmd, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=60,
                                 stdin=subprocess.DEVNULL).stdout.decode(
                                     errors="replace")
        except (OSError, subprocess.TimeoutExpired):
            return "not found"
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if pat:
            lines = [l for l in lines if re.search(pat, l)]
        return lines[0] if lines else "?"
    return {
        "iverilog": first(["iverilog", "-V"], r"Icarus Verilog version"),
        "verilator": first(["verilator", "--version"]),
        "yosys": first(["yosys", "-V"]),
        "abc": first(["yosys-abc", "-q", "version"], r"ABC"),
        "graphviz": first(["dot", "-V"]),
        "rsvg-convert": first(["rsvg-convert", "--version"]),
        "python": first([sys.executable, "--version"]),
    }


def sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ----------------------------------------------------------------------------
# result files
# ----------------------------------------------------------------------------
def write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def read_json(path, default=None):
    if not os.path.isfile(path):
        return default
    with open(path) as f:
        return json.load(f)


def write_csv(path, rows, columns):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([fmt(r.get(c, "")) for c in columns])
    os.replace(tmp, path)


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return ("%.6f" % v).rstrip("0").rstrip(".")
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v)
    return str(v)


def copy(src, dst):
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    shutil.copyfile(src, dst)


def copy_log(src, dst):
    """Copy a tool log into a results directory, without the location of the
    checkout (the same run gives the same log on every computer)."""
    text = read(src)
    for prefix in (ROOT + "/", ROOT):
        text = text.replace(prefix, "")
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    with open(dst, "w") as f:
        f.write(text)


def banner(text):
    print("\n== %s" % text, flush=True)
