#!/usr/bin/env python3
"""Lint the synthesizable RTL of one architecture.

    python3 common/flow/lint.py --arch pipelined

For every variant and every W (N = 8):
  * Verilator  --lint-only -Wall
  * Icarus Verilog -g2005 -Wall (the RTL is plain Verilog-2001 / 2005)

A message listed in LINT_WAIVERS of arch/<name>/arch.py (regular expression
plus reason) is reported as waived; any other warning makes the row FAIL.

Results : arch/<name>/results/lint.csv
Logs    : arch/<name>/results/logs/lint_<tag>.log
"""
import argparse
import os
import re
import sys

import flowlib as fl

COLUMNS = ["arch", "variant", "n", "w", "status", "verilator_warnings",
           "icarus_warnings", "waived", "problems", "log"]


def lint(arch, var, w):
    t = fl.tag(arch, var, w)
    out = os.path.join(fl.BUILD, "lint", t)
    os.makedirs(out, exist_ok=True)
    params = {"N": fl.N, "W": w}
    params.update(var["top_params"])
    vl = os.path.join(out, "verilator.log")
    rc_v, _ = fl.run(["verilator", "--lint-only", "-Wall", "--top-module", arch.TOP]
                     + ["-G%s=%d" % kv for kv in sorted(params.items())] + list(arch.RTL), vl)
    iv = os.path.join(out, "icarus.log")
    cmd = ["iverilog", "-g2005", "-Wall", "-Wno-timescale", "-tnull", "-s", arch.TOP]
    for k, v in sorted(params.items()):
        cmd += ["-P", "%s.%s=%d" % (arch.TOP, k, v)]
    rc_i, _ = fl.run(cmd + list(arch.RTL), iv)
    # one message per warning: Verilator continues a message on following lines
    vmsgs = []
    for l in fl.read(vl).splitlines():
        if (l.startswith("%Warning") or l.startswith("%Error")) \
                and not l.startswith("%Error: Exiting due to"):
            vmsgs.append(l)
    imsgs = [l for l in fl.read(iv).splitlines()[1:] if re.search(r"warning|error", l, re.I)]
    waivers = getattr(arch, "LINT_WAIVERS", [])
    waived, problems = [], []
    for m in vmsgs + imsgs:
        hit = [why for pat, why in waivers if re.search(pat, m)]
        if hit:
            waived.append("%s [%s]" % (re.sub(r"^%Warning-", "", m)[:110], hit[0]))
        else:
            problems.append(m[:160])
    if rc_i != 0:
        problems.insert(0, "iverilog exit status %d" % rc_i)
    if rc_v != 0 and not vmsgs:
        problems.insert(0, "verilator exit status %d" % rc_v)
    dst = os.path.join(fl.results_dir(arch), "logs", "lint_%s.log" % t)
    with open(os.path.join(out, "lint.log"), "w") as f:
        f.write(fl.read(vl) + "\n" + fl.read(iv))
    fl.copy_log(os.path.join(out, "lint.log"), dst)
    return {"arch": arch.NAME, "variant": var["id"], "n": fl.N, "w": w,
            "status": "PASS" if not problems else "FAIL",
            "verilator_warnings": len(vmsgs), "icarus_warnings": len(imsgs),
            "waived": waived, "problems": problems, "log": dst}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arch", required=True, help="directory name under arch/")
    args = ap.parse_args()
    arch = fl.load_arch(args.arch)
    todo = fl.configs(arch)
    fl.banner("lint: %s (%d configurations, Verilator -Wall + Icarus -Wall)" % (arch.NAME, len(todo)))
    rows = fl.pmap(lambda it: lint(arch, *it), todo, fl.jobs_default())
    for r in rows:
        print("  %-26s %s  verilator %d warning(s), icarus %d, waived %d%s"
              % (fl.tag(arch, fl.variant(arch, r["variant"]), r["w"]), r["status"],
                 r["verilator_warnings"], r["icarus_warnings"], len(r["waived"]),
                 "" if not r["problems"] else "  <- " + "; ".join(r["problems"][:2])))
    fl.write_csv(os.path.join(fl.results_dir(arch), "lint.csv"), rows, COLUMNS)
    bad = [r for r in rows if r["status"] != "PASS"]
    print("lint %s: %d of %d configurations PASS -> %s"
          % (arch.NAME, len(rows) - len(bad), len(rows), os.path.join(fl.results_dir(arch), "lint.csv")))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
