#!/usr/bin/env python3
"""Run the complete flow.

    python3 common/flow/run_all.py                    # everything
    python3 common/flow/run_all.py --arch pipelined   # one architecture
    python3 common/flow/run_all.py --skip sim         # leave a step out

Steps, in this order (each is also a script of its own in common/flow/):

    unit      shared foundation: reference model, CAE unit test   (all only)
    lint      Verilator and Icarus lint of the RTL
    sim       Icarus Verilog (reference) and Verilator, all tests
    synth     Yosys + ABC, Nangate 45 nm
    metrics   unified result files, theory check tables
    diagram   block diagrams (N = 8, W = 16)
    analysis  every analysis/*.py                                 (all only)

A step that fails does not stop the run; the summary at the end lists what
passed, what failed and what was not run.  The exit status is 0 if no step
failed (steps left out with --arch, --skip or --only do not count as
failures).  A complete run also writes results/run_summary.csv.

With --arch the steps that concern all architectures together (unit,
analysis) are not run; the merged results/metrics.csv is still rewritten
from the result files of all architectures.  Run the script without options
before committing results, so that the analysis is up to date as well.
"""
import argparse
import glob
import os
import subprocess
import sys
import time

import flowlib as fl

STEPS = ["unit", "lint", "sim", "synth", "metrics", "diagram", "analysis"]
PER_ARCH = {"lint": "lint.py", "sim": "sim.py", "synth": "synth.py", "diagram": "diagram.py"}


def call(label, cmd, rows):
    t0 = time.time()
    rc = subprocess.call([sys.executable] + cmd)
    rows.append({"step": label, "status": "PASS" if rc == 0 else "FAIL",
                 "exit_status": rc, "seconds": round(time.time() - t0, 1),
                 "command": "python3 " + " ".join(cmd)})
    sys.stdout.flush()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arch", action="append", help="architecture (default: all)")
    ap.add_argument("--skip", action="append", default=[], choices=STEPS, help="step to leave out")
    ap.add_argument("--only", action="append", default=[], choices=STEPS, help="run only these steps")
    args = ap.parse_args()
    every = not args.arch
    names = args.arch or fl.arch_names()
    for n in names:
        fl.load_arch(n)                       # fail early on a broken arch.py
    steps = [s for s in STEPS if s not in args.skip and (not args.only or s in args.only)]
    rows = []
    here = os.path.join("common", "flow")
    for step in STEPS:
        if step not in steps:
            rows.append({"step": step, "status": "NOT RUN", "command": "(left out on the command line)"})
            continue
        if step == "unit":
            if every:
                call("unit", [os.path.join(here, "unit.py")], rows)
            else:
                rows.append({"step": step, "status": "NOT RUN", "command": "(only with all architectures)"})
        elif step in PER_ARCH:
            for n in names:
                call("%s %s" % (step, n), [os.path.join(here, PER_ARCH[step]), "--arch", n], rows)
        elif step == "metrics":
            if every:
                call("metrics", [os.path.join(here, "metrics.py"), "--all"], rows)
            else:
                for n in names:
                    call("metrics %s" % n, [os.path.join(here, "metrics.py"), "--arch", n], rows)
        elif step == "analysis":
            scripts = sorted(glob.glob(os.path.join("analysis", "*.py")))
            if every:
                for sc in scripts:
                    call("analysis %s" % os.path.basename(sc)[:-3], [sc], rows)
            else:
                rows.append({"step": step, "status": "NOT RUN", "command": "(only with all architectures)"})
    fl.banner("summary")
    for r in rows:
        print("  %-28s %-8s %7s s   %s" % (r["step"], r["status"], r.get("seconds", "-"), r["command"]))
    if every and not args.skip and not args.only:
        fl.write_csv(os.path.join("results", "run_summary.csv"), rows,
                     ["step", "status", "exit_status", "command"])
        fl.write_json(os.path.join("results", "tools.json"), fl.tool_versions())
    ran = [r for r in rows if r["status"] != "NOT RUN"]
    bad = [r for r in ran if r["status"] != "PASS"]
    skipped = [r["step"] for r in rows if r["status"] == "NOT RUN"]
    print("run_all: %d of %d steps PASS%s%s" % (
        len(ran) - len(bad), len(ran),
        "" if not bad else " -- FAIL: " + ", ".join(r["step"] for r in bad),
        "" if not skipped else " -- not run: " + ", ".join(skipped)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
