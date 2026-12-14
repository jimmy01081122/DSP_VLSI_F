#!/usr/bin/env python3
"""Check the tool environment (run inside the container: env/check.sh).

  1. tool versions against env/versions.lock
  2. the Nangate library file against lib/nangate45/SHA256SUMS
  3. one small job per tool: Icarus Verilog, Verilator, Yosys + ABC,
     Graphviz, rsvg-convert, matplotlib

    python3 env/check_env.py            compare
    python3 env/check_env.py --update   rewrite env/versions.lock

Exit status 0 only if everything matches and every job works.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "common", "flow"))
import flowlib as fl          # noqa: E402  (changes to the repository root)

LOCK = os.path.join("env", "versions.lock")
OUT = os.path.join(fl.BUILD, "check_env")


def versions():
    v = dict(fl.tool_versions())

    def first(cmd):
        try:
            out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, timeout=60).stdout.decode(errors="replace")
        except (OSError, subprocess.TimeoutExpired):
            return "not found"
        return (out.strip().splitlines() or ["?"])[0].strip()
    v["g++"] = first(["g++", "--version"])
    v["make"] = first(["make", "--version"])
    try:
        import matplotlib
        v["matplotlib"] = matplotlib.__version__
    except ImportError:
        v["matplotlib"] = "not found"
    return v


def read_lock():
    out = {}
    if os.path.isfile(LOCK):
        for line in open(LOCK):
            line = line.rstrip("\n")
            if line and not line.startswith("#") and "=" in line:
                k, val = line.split("=", 1)
                out[k.strip()] = val.strip()
    return out


def write_lock(v):
    image = [l.split("=", 1)[1].strip() for l in open(os.path.join("env", "image.conf"))
             if l.startswith("IMAGE=")][0]
    with open(LOCK, "w") as f:
        f.write("# Tool versions of the image %s (env/Dockerfile).\n" % image)
        f.write("# Written by `env/check.sh --update`; compared by `env/check.sh`.\n")
        for k in sorted(v):
            f.write("%s=%s\n" % (k, v[k]))


def job(name, fn, results):
    try:
        msg = fn()
        ok = True
    except Exception as e:                      # noqa: BLE001 -- report, do not stop
        msg, ok = "%s: %s" % (type(e).__name__, e), False
    results.append(ok)
    print("  %-4s %-22s %s" % ("ok" if ok else "FAIL", name, msg))


def sh(cmd, log):
    rc, _ = fl.run(cmd, os.path.join(OUT, log))
    if rc != 0:
        raise RuntimeError("exit status %d, see %s" % (rc, os.path.join(OUT, log)))
    return fl.read(os.path.join(OUT, log))


def check_library():
    sums = os.path.join(os.path.dirname(fl.LIB), "SHA256SUMS")
    n = 0
    for line in open(sums):
        if not line.strip():
            continue
        want, name = line.split()
        got = fl.sha256(os.path.join(os.path.dirname(fl.LIB), name))
        if got != want:
            raise RuntimeError("%s has sha256 %s, expected %s" % (name, got, want))
        n += 1
    return "%d file(s) match %s" % (n, sums)


def check_icarus():
    vvp = os.path.join(OUT, "cae.vvp")
    sh(["iverilog", "-g2012", "-o", vvp, "-P", "tb_cae.W=4", "-s", "tb_cae",
        "common/rtl/cmp_gt.v", "common/rtl/cae.v", "common/rtl/cae_dir.v", "common/tb/tb_cae.sv"], "iverilog.log")
    out = sh(["vvp", "-n", vvp], "vvp.log")
    if "TB_RESULT PASS" not in out:
        raise RuntimeError("the CAE unit test does not pass, see %s" % os.path.join(OUT, "vvp.log"))
    return "CAE unit test, W = 4: PASS"


def check_verilator():
    sh(["verilator", "--lint-only", "-Wall", "--top-module", "cae", "-GW=16",
        "common/rtl/cmp_gt.v", "common/rtl/cae.v"], "verilator.log")
    return "lint of cae: clean"


def check_yosys():
    ys = os.path.join(OUT, "cmp.ys")
    with open(ys, "w") as f:
        f.write("read_verilog common/rtl/cmp_gt.v\nchparam -set W 8 cmp_gt\n"
                "synth -top cmp_gt -flatten\nabc -liberty %s\nstat -liberty %s\n" % (fl.LIB, fl.LIB))
    out = sh(["yosys", "-q", "-l", os.path.join(OUT, "yosys.log"), ys], "yosys.console.log")
    out = fl.read(os.path.join(OUT, "yosys.log"))
    area = [l for l in out.splitlines() if "Chip area" in l]
    if not area:
        raise RuntimeError("no area in %s" % os.path.join(OUT, "yosys.log"))
    return "8-bit comparator mapped to Nangate 45 nm: %s" % area[-1].strip()


def check_graphviz():
    dot = os.path.join(OUT, "t.dot")
    with open(dot, "w") as f:
        f.write('digraph t { rankdir=LR; node [fontname="DejaVu Sans"]; a -> b; }\n')
    sh(["dot", "-Tsvg", "-o", os.path.join(OUT, "t.svg"), dot], "dot.log")
    sh(["rsvg-convert", "-o", os.path.join(OUT, "t.png"), os.path.join(OUT, "t.svg")], "rsvg.log")
    with open(os.path.join(OUT, "t.png"), "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("rsvg-convert did not write a PNG file")
    return "dot -> SVG -> PNG"


def check_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(2, 1.5))
    ax.plot([1, 2, 3], [1, 4, 9])
    fig.savefig(os.path.join(OUT, "plot.png"))
    plt.close(fig)
    return "plot written"


def main():
    update = "--update" in sys.argv[1:]
    os.makedirs(OUT, exist_ok=True)
    fl.banner("environment check")
    have = versions()
    results = []
    if update:
        write_lock(have)
        print("  wrote %s" % LOCK)
    lock = read_lock()
    if not lock:
        print("  FAIL %s is missing or empty (create it with env/check.sh --update)" % LOCK)
        results.append(False)
    for k in sorted(set(have) | set(lock)):
        ok = have.get(k) == lock.get(k)
        results.append(ok)
        print("  %-4s %-22s %s" % ("ok" if ok else "FAIL", k, have.get(k, "(not checked here)")))
        if not ok:
            print("       %-22s %s   <- env/versions.lock" % ("", lock.get(k, "(not listed)")))
    job("library file", check_library, results)
    job("iverilog + vvp", check_icarus, results)
    job("verilator", check_verilator, results)
    job("yosys + abc", check_yosys, results)
    job("graphviz + rsvg", check_graphviz, results)
    job("matplotlib", check_matplotlib, results)
    bad = results.count(False)
    print("environment check: %s" % ("PASS -- same tools as env/versions.lock, every tool works" if not bad
                                     else "FAIL (%d item(s)); if the versions differ, rebuild with env/build.sh --force" % bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
