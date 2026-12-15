#!/usr/bin/env python3
"""Simulate one architecture with the shared testbench, on both simulators.

    python3 common/flow/sim.py --arch pipelined
    python3 common/flow/sim.py --arch pipelined --variant k2 --w 16

For every variant and every W (N = 8):

  1. common/model/gen_vectors.py writes the vectors (reference model)
  2. Icarus Verilog compiles and runs common/tb/tb_sorter.sv   (main result)
  3. Verilator compiles and runs the same testbench            (cross-check)
  4. the printed counts are checked against the vector files and against the
     theory of arch/<name>/arch.py; the two simulators must print identical
     result lines.  If they differ, the Icarus result stands and the
     configuration is marked CHECK (open question), as the project plan says.

Results : arch/<name>/results/sim.csv, sim.json
Logs    : arch/<name>/results/logs/sim_<tag>_<simulator>.log
Scratch : build/sim/<tag>/
"""
import argparse
import os
import re
import sys

import flowlib as fl
import bitonic_ref as ref
import gen_vectors as gv

TB = "common/tb/tb_sorter.sv"
SIMS = ["icarus", "verilator"]

COLUMNS = [
    "arch", "variant", "n", "w", "simulator", "status",
    "sets_accepted", "sets_checked", "sets_passed", "sets_failed",
    "sets_flushed",
    "golden_pass", "golden_stages_ok", "perm_sent", "perm_pass",
    "zero_one_pass", "random_pass", "edge_pass", "gap_pass", "reset_pass",
    "reset_flushed",
    "latency_cycles_theory", "latency_cycles_actual",
    "cycles_per_set_theory", "cycles_per_set_actual",
    "sim_cycles", "same_as_icarus", "problems", "log",
]


def vec_dir(w):
    return os.path.join(fl.BUILD, "vec", "N%d_W%d" % (fl.N, w))


def write_custom_golden(outdir, w, name, trace):
    path = os.path.join(outdir, "golden_%s.txt" % name)
    with open(path, "w") as f:
        f.write("%d\n" % (len(trace) - 1))
        for row in trace:
            f.write(gv.hexbus(row, w) + "\n")
    return path


def make_vectors(widths, arch=None):
    metas = {}
    ref.self_check(verbose=False)
    gtrace = getattr(arch, "GOLDEN_TRACE", None) if arch is not None else None
    for w in widths:
        metas[w] = gv.generate(w, vec_dir(w))
        gfile = "golden.txt"
        if gtrace is not None:
            gfile = "golden_%s.txt" % arch.NAME
            write_custom_golden(vec_dir(w), w, arch.NAME, gtrace)
        # the vector files are not committed (they are regenerated on every
        # run); their checksums are, so that a result can be tied to them
        metas[w]["sha256"] = {f: fl.sha256(os.path.join(vec_dir(w), f))
                              for f in ("stim.txt", gfile)}
    return metas


def plusargs(w, arch=None):
    gfile = "golden_%s.txt" % arch.NAME if (arch is not None and getattr(arch, "GOLDEN_TRACE", None) is not None) else "golden.txt"
    return ["+STIM=%s/stim.txt" % vec_dir(w), "+GOLD=%s/%s" % (vec_dir(w), gfile)]


def run_icarus(arch, var, w, out):
    log = os.path.join(out, "icarus.log")
    vvp = os.path.join(out, "tb.vvp")
    tb = getattr(arch, "TB", TB)
    tb_top = getattr(arch, "TB_TOP", "tb_sorter")
    gtrace = getattr(arch, "GOLDEN_TRACE", None)
    cmd = ["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-o", vvp,
           "-P", "%s.N=%d" % (tb_top, fl.N), "-P", "%s.W=%d" % (tb_top, w),
           "-P", "%s.P=%d" % (tb_top, var["tb_p"])]
    if gtrace is not None:
        cmd += ["-P", "%s.S=%d" % (tb_top, len(gtrace) - 1)]
    cmd += ["-s", tb_top] + list(arch.RTL) + [arch.ADAPTER, tb]
    rc, _ = fl.run(cmd, os.path.join(out, "icarus_build.log"))
    text = fl.read(os.path.join(out, "icarus_build.log"))
    if rc == 0:
        rc, _ = fl.run(["vvp", "-n", vvp] + plusargs(w, arch),
                       os.path.join(out, "icarus_run.log"))
        text += fl.read(os.path.join(out, "icarus_run.log"))
    with open(log, "w") as f:
        f.write(text)
    return rc, log


def run_verilator(arch, var, w, out):
    log = os.path.join(out, "verilator.log")
    mdir = os.path.join(out, "obj_dir")
    tb = getattr(arch, "TB", TB)
    tb_top = getattr(arch, "TB_TOP", "tb_sorter")
    gtrace = getattr(arch, "GOLDEN_TRACE", None)
    cmd = ["verilator", "--binary", "--timing", "-Wall", "-Wno-fatal",
           "-Wno-TIMESCALEMOD", "-Wno-BLKSEQ", "--build-jobs", "2",
           "--top-module", tb_top, "-GN=%d" % fl.N, "-GW=%d" % w,
           "-GP=%d" % var["tb_p"]]
    if gtrace is not None:
        cmd += ["-GS=%d" % (len(gtrace) - 1)]
    cmd += ["-Mdir", mdir, "-o", "tb"] + list(arch.RTL) + [arch.ADAPTER, tb]
    rc, _ = fl.run(cmd, os.path.join(out, "verilator_build.log"))
    # keep the tool messages, drop the long C++ compiler command lines
    text = "\n".join(l for l in fl.read(os.path.join(
        out, "verilator_build.log")).splitlines()
        if not re.match(r"\s*(g\+\+|ccache|make|ar |ranlib|rm |echo |/usr/bin/python3|ln )", l))
    text += "\n"
    if rc == 0:
        rc, _ = fl.run([os.path.join(mdir, "tb")] + plusargs(w, arch),
                       os.path.join(out, "verilator_run.log"))
        text += fl.read(os.path.join(out, "verilator_run.log"))
    with open(log, "w") as f:
        f.write(text)
    return rc, log


RUNNERS = {"icarus": run_icarus, "verilator": run_verilator}


def parse(text):
    """Collect the TB_ lines of one simulation log."""
    res = {"lines": [l.strip() for l in text.splitlines()
                     if l.startswith("TB_")],
           "cat": {}, "stage": [], "result": None}
    for l in res["lines"]:
        kv = dict(re.findall(r"(\w+)=(\S+)", l))
        key = l.split()[0]
        if key == "TB_CAT":
            res["cat"][int(kv["id"])] = {k: int(v) for k, v in kv.items()}
        elif key == "TB_STAGE":
            res["stage"].append({"s": int(kv["s"]), "got": kv["got"],
                                 "exp": kv["exp"], "ok": l.endswith(" OK")})
        elif key == "TB_RESULT":
            res["result"] = l.split()[1]
        elif key in ("TB_GOLDEN", "TB_LATENCY", "TB_INTERVAL", "TB_COUNTS",
                     "TB_CONFIG"):
            res[key[3:].lower()] = {k: int(v) for k, v in kv.items()}
    return res


def unpack(hexbus, w, n=fl.N):
    x = int(hexbus, 16)
    return [(x >> (i * w)) & ((1 << w) - 1) for i in range(n)]


def judge(p, meta, th, w, arch=None):
    """Problems of one parsed simulation (empty list = pass)."""
    bad = []
    need = ("config", "golden", "latency", "interval", "counts")
    miss = [k for k in need if k not in p]
    if miss or p["result"] is None or len(p["cat"]) != len(gv.CATS):
        return ["incomplete log (missing %s)" % ", ".join(miss or ["result"])]
    if p["result"] != "PASS":
        bad.append("testbench reports %s" % p["result"])
    gtrace = getattr(arch, "GOLDEN_TRACE", None) if arch is not None else None
    if gtrace is None:
        gtrace = ref.GOLDEN_N8
    s = len(gtrace) - 1
    c = p["config"]
    if (c["N"], c["W"], c["S"]) != (fl.N, w, s):
        bad.append("testbench ran N=%d W=%d S=%d" % (c["N"], c["W"], c["S"]))
    # every set of the vector file was offered and accepted
    for i, name in enumerate(gv.CATS):
        cat = p["cat"][i]
        if cat["sent"] != meta["sent"][name]:
            bad.append("%s: %d sets accepted, vector file has %d"
                       % (name, cat["sent"], meta["sent"][name]))
        if cat["fail"]:
            bad.append("%s: %d wrong outputs" % (name, cat["fail"]))
        if name != "reset":
            if cat["pass"] != cat["sent"] or cat["flushed"]:
                bad.append("%s: %d of %d sets correct, %d flushed"
                           % (name, cat["pass"], cat["sent"], cat["flushed"]))
        else:
            if cat["pass"] + cat["flushed"] != cat["sent"]:
                bad.append("reset: pass %d + flushed %d != sent %d"
                           % (cat["pass"], cat["flushed"], cat["sent"]))
            exp = th.get("flushed_per_reset")
            if exp is not None and cat["flushed"] != exp * meta["resets"]:
                bad.append("reset: %d sets flushed, theory %d x %d resets"
                           % (cat["flushed"], exp, meta["resets"]))
            if exp is None and cat["flushed"] < 1:
                bad.append("reset: no set was inside the design at rst")
    if meta["sent"]["perm"] != 40320:
        bad.append("vector file holds %d permutations" % meta["sent"]["perm"])
    # golden set: every stage seen exactly once, values equal to the
    # reference model trace (decoded here, independent of the testbench)
    g = p["golden"]
    if (g["stages"], g["seen_once"], g["ok"], g["bad"]) != (s, s, s, 0):
        bad.append("golden: %d of %d stages seen once, %d ok, %d bad"
                   % (g["seen_once"], s, g["ok"], g["bad"]))
    seen = sorted(st["s"] for st in p["stage"])
    if seen != list(range(1, s + 1)):
        bad.append("golden: stage lines for %s" % seen)
    for st in p["stage"]:
        if unpack(st["got"], w) != gtrace[st["s"]]:
            bad.append("golden: stage %d is %s, table says %s"
                       % (st["s"], unpack(st["got"], w), gtrace[st["s"]]))
    # measured cycle counts against the theory
    lat, ivl, cnt = p["latency"], p["interval"], p["counts"]
    if not (lat["min"] == lat["max"] == th["latency_cycles"]):
        bad.append("latency %d..%d cycles, theory %d"
                   % (lat["min"], lat["max"], th["latency_cycles"]))
    if not (ivl["min"] == ivl["max"] == th["cycles_per_set"]) or ivl["count"] < 1000:
        bad.append("interval %d..%d cycles over %d pairs, theory %d"
                   % (ivl["min"], ivl["max"], ivl["count"], th["cycles_per_set"]))
    for k in ("unexpected", "leftover", "xerr", "overflow", "timeout"):
        if cnt[k]:
            bad.append("%s = %d" % (k, cnt[k]))
    if cnt["accepted"] != cnt["checked"] + cnt["flushed"]:
        bad.append("accepted %d != checked %d + flushed %d"
                   % (cnt["accepted"], cnt["checked"], cnt["flushed"]))
    if cnt["accepted"] != sum(meta["sent"].values()):
        bad.append("accepted %d sets, vector file has %d"
                   % (cnt["accepted"], sum(meta["sent"].values())))
    return bad


def simulate(arch, var, w, meta, sims):
    t = fl.tag(arch, var, w)
    out = os.path.join(fl.BUILD, "sim", t)
    os.makedirs(out, exist_ok=True)
    th = arch.theory(fl.N, w, var)
    rows, parsed = [], {}
    for sim in sims:
        rc, log = RUNNERS[sim](arch, var, w, out)
        p = parse(fl.read(log))
        parsed[sim] = p
        problems = judge(p, meta, th, w, arch)
        if rc != 0:
            problems.insert(0, "%s exit status %d" % (sim, rc))
        dst = os.path.join(fl.results_dir(arch), "logs", "sim_%s_%s.log" % (t, sim))
        fl.copy_log(log, dst)
        row = {"arch": arch.NAME, "variant": var["id"], "n": fl.N, "w": w,
               "simulator": sim, "status": "PASS" if not problems else "FAIL",
               "latency_cycles_theory": th["latency_cycles"],
               "cycles_per_set_theory": th["cycles_per_set"],
               "problems": problems, "log": dst}
        if "counts" in p and len(p["cat"]) == len(gv.CATS):
            cat = {name: p["cat"][i] for i, name in enumerate(gv.CATS)}
            row.update({
                "sets_accepted": p["counts"]["accepted"],
                "sets_checked": p["counts"]["checked"],
                "sets_passed": sum(c["pass"] for c in cat.values()),
                "sets_failed": sum(c["fail"] for c in cat.values()),
                "sets_flushed": p["counts"]["flushed"],
                "golden_pass": cat["golden"]["pass"],
                "golden_stages_ok": p.get("golden", {}).get("ok"),
                "perm_sent": cat["perm"]["sent"],
                "perm_pass": cat["perm"]["pass"],
                "zero_one_pass": cat["zero_one"]["pass"],
                "random_pass": cat["random"]["pass"],
                "edge_pass": cat["edge"]["pass"],
                "gap_pass": cat["gap"]["pass"],
                "reset_pass": cat["reset"]["pass"],
                "reset_flushed": cat["reset"]["flushed"],
                "sim_cycles": p["counts"]["cycles"],
            })
            lat, ivl = p.get("latency"), p.get("interval")
            if lat and lat["min"] == lat["max"]:
                row["latency_cycles_actual"] = lat["min"]
            if ivl and ivl["min"] == ivl["max"]:
                row["cycles_per_set_actual"] = ivl["min"]
        rows.append(row)
    # cross-check: the two simulators must print the same result lines
    if "icarus" in parsed and "verilator" in parsed:
        same = parsed["icarus"]["lines"] == parsed["verilator"]["lines"] \
            and len(parsed["icarus"]["lines"]) > 0
        for row in rows:
            row["same_as_icarus"] = same
        if not same:
            v = rows[SIMS.index("verilator")] if len(rows) == 2 else rows[-1]
            v["problems"] = list(v["problems"]) + [
                "result lines differ from Icarus (Icarus stands; open question)"]
            if v["status"] == "PASS":
                v["status"] = "CHECK"
    return rows


def summarize(rows):
    """One verdict per configuration, used by metrics.py:
    PASS  both simulators pass and agree
    CHECK Icarus passes, the second simulator fails or differs
    FAIL  Icarus fails (or did not run)"""
    out = {}
    for r in rows:
        key = (r["variant"], r["w"])
        out.setdefault(key, {})[r["simulator"]] = r
    res = {}
    for key, d in out.items():
        ic, ve = d.get("icarus"), d.get("verilator")
        if ic is None or ic["status"] != "PASS":
            st = "FAIL"
        elif ve is None:
            st = "CHECK"
        elif ve["status"] == "PASS" and ve.get("same_as_icarus"):
            st = "PASS"
        else:
            st = "CHECK"
        res[key] = {"status": st, "icarus": ic, "verilator": ve}
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arch", required=True, help="directory name under arch/")
    ap.add_argument("--variant", action="append", help="variant id (default: all)")
    ap.add_argument("--w", type=int, action="append", help="bit width (default: 8 16 32)")
    ap.add_argument("--sim", choices=SIMS, action="append", help="default: both")
    ap.add_argument("--jobs", type=int, default=fl.jobs_default())
    args = ap.parse_args()

    arch = fl.load_arch(args.arch)
    todo = fl.configs(arch, args.w, args.variant)
    if not todo:
        sys.exit("ERROR: nothing to simulate")
    sims = args.sim or SIMS
    fl.banner("simulation: %s (%d configurations, %s)"
              % (arch.NAME, len(todo), " + ".join(sims)))
    metas = make_vectors(sorted({w for _, w in todo}), arch)

    def one(item):
        var, w = item
        rows = simulate(arch, var, w, metas[w], sims)
        for r in rows:
            print("  %-26s %-9s %-5s sets %s/%s  latency %s (theory %s)  "
                  "cycles/set %s (theory %s)%s"
                  % (fl.tag(arch, var, w), r["simulator"], r["status"],
                     r.get("sets_passed", "-"), r.get("sets_checked", "-"),
                     r.get("latency_cycles_actual", "-"),
                     r["latency_cycles_theory"],
                     r.get("cycles_per_set_actual", "-"),
                     r["cycles_per_set_theory"],
                     "" if not r["problems"] else "  <- " + "; ".join(r["problems"])),
                  flush=True)
        return rows

    new = [r for rows in fl.pmap(one, todo, args.jobs) for r in rows]

    # merge with rows of configurations that were not rerun
    rd = fl.results_dir(arch)
    old = fl.read_json(os.path.join(rd, "sim.json"), {}).get("rows", [])
    done = {(r["variant"], r["w"], r["simulator"]) for r in new}
    order = {(v["id"], w, s): i for i, (v, w, s) in enumerate(
        (v, w, s) for v, w in fl.configs(arch) for s in SIMS)}
    rows = [r for r in old if (r["variant"], r["w"], r["simulator"]) not in done
            and (r["variant"], r["w"], r["simulator"]) in order] + new
    rows.sort(key=lambda r: order.get((r["variant"], r["w"], r["simulator"]), 1e9))
    fl.write_json(os.path.join(rd, "sim.json"), {
        "arch": arch.NAME, "testbench": getattr(arch, "TB", TB), "categories": gv.CATS,
        "vectors": {str(w): {"sets": m["sent"], "resets": m["resets"], "sha256": m["sha256"]}
                    for w, m in metas.items()},
        "tools": {k: v for k, v in fl.tool_versions().items()
                  if k in ("iverilog", "verilator", "python")},
        "rows": rows})
    fl.write_csv(os.path.join(rd, "sim.csv"), rows, COLUMNS)

    verdict = summarize(new)
    n_pass = sum(v["status"] == "PASS" for v in verdict.values())
    n_check = sum(v["status"] == "CHECK" for v in verdict.values())
    n_fail = sum(v["status"] == "FAIL" for v in verdict.values())
    print("simulation %s: %d configurations PASS, %d CHECK, %d FAIL -> %s"
          % (arch.NAME, n_pass, n_check, n_fail, os.path.join(rd, "sim.csv")))
    return 0 if n_fail == 0 and n_check == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
