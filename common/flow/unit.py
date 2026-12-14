#!/usr/bin/env python3
"""Checks of the shared foundation that do not belong to one architecture.

    python3 common/flow/unit.py

  1. reference model: common/model/bitonic_ref.py self-check (hand-written
     golden table, network structure, 0-1 principle, random data vs sorted())
  2. compare-and-exchange elements: common/tb/tb_cae.sv drives cae (both
     directions) and cae_dir with the same operands, W = 4 (every pair),
     8, 16, 32, on Icarus Verilog and on Verilator
  3. lint of the shared RTL modules on their own (Verilator -Wall)

Results : results/unit.csv, results/unit.json
Logs    : results/logs/unit_*.log
"""
import io
import os
import re
import sys
from contextlib import redirect_stdout

import flowlib as fl
import bitonic_ref as ref

CAE_RTL = ["common/rtl/cmp_gt.v", "common/rtl/cae.v", "common/rtl/cae_dir.v"]
CAE_TB = "common/tb/tb_cae.sv"
CAE_WIDTHS = [4, 8, 16, 32]
NRAND = 20000
COLUMNS = ["test", "w", "simulator", "status", "pairs", "checks", "fail",
           "same_as_icarus", "problems", "log"]
LOGS = os.path.join("results", "logs")


def expected_pairs(w):
    return (1 << (2 * w)) if w <= 5 else 100 + NRAND


def run_cae(w, sim):
    out = os.path.join(fl.BUILD, "unit", "cae_W%d" % w)
    os.makedirs(out, exist_ok=True)
    log = os.path.join(out, "%s.log" % sim)
    if sim == "icarus":
        vvp = os.path.join(out, "tb.vvp")
        rc, _ = fl.run(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-o", vvp,
                        "-P", "tb_cae.W=%d" % w, "-P", "tb_cae.NRAND=%d" % NRAND,
                        "-s", "tb_cae"] + CAE_RTL + [CAE_TB], log + ".build")
        text = fl.read(log + ".build")
        if rc == 0:
            rc, _ = fl.run(["vvp", "-n", vvp], log + ".run")
            text += fl.read(log + ".run")
    else:
        mdir = os.path.join(out, "obj_dir")
        rc, _ = fl.run(["verilator", "--binary", "--timing", "-Wall", "-Wno-fatal",
                        "-Wno-TIMESCALEMOD", "--build-jobs", "2", "--top-module", "tb_cae",
                        "-GW=%d" % w, "-GNRAND=%d" % NRAND, "-Mdir", mdir, "-o", "tb"]
                       + CAE_RTL + [CAE_TB], log + ".build")
        text = "\n".join(l for l in fl.read(log + ".build").splitlines()
                         if not re.match(r"\s*(g\+\+|ccache|make|ar |ranlib|rm |echo |/usr/bin/python3|ln )", l)) + "\n"
        if rc == 0:
            rc, _ = fl.run([os.path.join(mdir, "tb")], log + ".run")
            text += fl.read(log + ".run")
    with open(log, "w") as f:
        f.write(text)
    lines = [l.strip() for l in text.splitlines() if l.startswith("TB_")]
    kv = {}
    for l in lines:
        if l.startswith("TB_COUNTS"):
            kv = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", l)}
    result = next((l.split()[1] for l in lines if l.startswith("TB_RESULT")), None)
    problems = []
    if rc != 0:
        problems.append("%s exit status %d" % (sim, rc))
    if result != "PASS":
        problems.append("testbench reports %s" % result)
    if kv.get("pairs") != expected_pairs(w) or kv.get("checks") != 2 * expected_pairs(w):
        problems.append("%s pairs / %s checks, expected %d / %d"
                        % (kv.get("pairs"), kv.get("checks"), expected_pairs(w), 2 * expected_pairs(w)))
    if kv.get("fail", 1) != 0:
        problems.append("%s failing checks" % kv.get("fail"))
    dst = os.path.join(LOGS, "unit_cae_W%d_%s.log" % (w, sim))
    fl.copy_log(log, dst)
    return {"test": "cae + cae_dir", "w": w, "simulator": sim,
            "status": "PASS" if not problems else "FAIL", "pairs": kv.get("pairs"),
            "checks": kv.get("checks"), "fail": kv.get("fail"),
            "problems": problems, "log": dst, "_lines": lines}


def lint_shared():
    rows = []
    for top, files, params in (
            ("cmp_gt", ["common/rtl/cmp_gt.v"], ["-GW=16"]),
            ("cae", ["common/rtl/cmp_gt.v", "common/rtl/cae.v"], ["-GW=16", "-GASCEND=1"]),
            ("cae", ["common/rtl/cmp_gt.v", "common/rtl/cae.v"], ["-GW=16", "-GASCEND=0"]),
            ("cae_dir", ["common/rtl/cmp_gt.v", "common/rtl/cae_dir.v"], ["-GW=16"])):
        name = "%s%s" % (top, "".join(p.replace("-G", "_").replace("=", "") for p in params))
        log = os.path.join(fl.BUILD, "unit", "lint_%s.log" % name)
        rc, _ = fl.run(["verilator", "--lint-only", "-Wall", "--top-module", top] + params + files, log)
        warn = [l for l in fl.read(log).splitlines() if l.startswith("%Warning") or l.startswith("%Error")]
        dst = os.path.join(LOGS, "unit_lint_%s.log" % name)
        fl.copy_log(log, dst)
        problems = (["verilator exit status %d" % rc] if rc else []) + warn[:3]
        rows.append({"test": "lint %s %s" % (top, " ".join(p[2:] for p in params)), "simulator": "verilator",
                     "status": "PASS" if not problems else "FAIL", "problems": problems, "log": dst})
    return rows


def main():
    fl.banner("shared foundation: reference model, CAE unit test, lint")
    os.makedirs(LOGS, exist_ok=True)
    rows = []
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            ref.self_check()
        ok, msg = True, buf.getvalue().strip()
    except AssertionError as e:
        ok, msg = False, "self-check failed: %s" % (e,)
    log = os.path.join(LOGS, "unit_model.log")
    with open(log, "w") as f:
        f.write("$ python3 common/model/bitonic_ref.py --self-check\n%s\n" % msg)
    rows.append({"test": "reference model self-check", "simulator": "python",
                 "status": "PASS" if ok else "FAIL", "problems": [] if ok else [msg], "log": log})
    print("  %-34s %s  %s" % ("reference model", rows[-1]["status"], msg))

    items = [(w, s) for w in CAE_WIDTHS for s in ("icarus", "verilator")]
    res = fl.pmap(lambda it: run_cae(*it), items, fl.jobs_default())
    by = {(r["w"], r["simulator"]): r for r in res}
    same_w = {w: by[(w, "icarus")]["_lines"] == by[(w, "verilator")]["_lines"]
              and bool(by[(w, "icarus")]["_lines"]) for w in CAE_WIDTHS}
    for r in res:
        same = same_w[r["w"]]
        r["same_as_icarus"] = same
        if not same and r["simulator"] == "verilator":
            r["problems"].append("result lines differ from Icarus (Icarus stands; open question)")
            if r["status"] == "PASS":
                r["status"] = "CHECK"
        del r["_lines"]
        print("  %-34s %s  %s pairs, %s checks, %s failing%s"
              % ("cae + cae_dir W=%d %s" % (r["w"], r["simulator"]), r["status"], r["pairs"], r["checks"], r["fail"],
                 "" if not r["problems"] else "  <- " + "; ".join(r["problems"])))
        rows.append(r)
    for r in lint_shared():
        print("  %-34s %s%s" % (r["test"], r["status"], "" if not r["problems"] else "  <- " + "; ".join(r["problems"])))
        rows.append(r)

    fl.write_json(os.path.join("results", "unit.json"), {
        "tools": fl.tool_versions(), "rows": rows})
    fl.write_csv(os.path.join("results", "unit.csv"), rows, COLUMNS)
    bad = [r for r in rows if r["status"] != "PASS"]
    print("shared foundation: %d of %d checks PASS -> results/unit.csv" % (len(rows) - len(bad), len(rows)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
