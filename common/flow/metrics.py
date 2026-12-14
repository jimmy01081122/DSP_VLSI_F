#!/usr/bin/env python3
"""Build the result file of one architecture in the unified column set.

    python3 common/flow/metrics.py --arch pipelined     # one architecture
    python3 common/flow/metrics.py --all                # every architecture

Reads   arch/<name>/results/sim.json and synth.json (written by sim.py and
        synth.py) -- nothing is measured here.
Writes  arch/<name>/results/metrics.csv        unified columns, one row per
                                               variant and W
        arch/<name>/results/theory_check.md    theory against measurement
        results/metrics.csv                    all architectures, always

The columns are defined in docs/metrics.md; every category uses the same
ones, so that the files can be concatenated into the overall table.
"""
import argparse
import os
import sys

import flowlib as fl
import sim as simflow

COLUMNS = [
    "category", "arch", "variant", "n", "w",
    "area_um2", "ge",
    "area_reg_um2", "area_cmp_um2", "area_mux_ctrl_um2",
    "cae_theory", "cae_actual",
    "ff_bits_theory", "ff_bits_actual",
    "crit_delay_ns",
    "latency_cycles_theory", "latency_cycles_actual",
    "cycles_per_set_theory", "cycles_per_set_actual",
    "throughput_per_cycle", "throughput_per_ns",
    "area_time_um2_ns",
    "sim_status", "synth_status", "notes",
]

PAIRS = [("cae", "CAE count"), ("ff_bits", "register bits"),
         ("latency_cycles", "latency"), ("cycles_per_set", "cycles per set")]


def build(arch):
    rd = fl.results_dir(arch)
    simj = fl.read_json(os.path.join(rd, "sim.json"))
    synj = fl.read_json(os.path.join(rd, "synth.json"))
    sim_rows = simflow.summarize(simj["rows"]) if simj else {}
    syn_rows = {(r["variant"], r["w"]): r for r in synj["rows"]} if synj else {}
    notes_cfg = getattr(arch, "NOTES", {})
    rows = []
    for var, w in fl.configs(arch):
        th = arch.theory(fl.N, w, var)
        key = (var["id"], w)
        row = {"category": getattr(arch, "CATEGORY", ""), "arch": arch.NAME,
               "variant": var["id"], "n": fl.N, "w": w,
               "cae_theory": th["cae"], "ff_bits_theory": th["ff_bits"],
               "latency_cycles_theory": th["latency_cycles"],
               "cycles_per_set_theory": th["cycles_per_set"],
               "sim_status": "not run", "synth_status": "not run"}
        notes = []
        sv = sim_rows.get(key)
        if sv:
            row["sim_status"] = sv["status"]
            ic = sv["icarus"]            # Icarus is the reference simulator
            if ic:
                row["latency_cycles_actual"] = ic.get("latency_cycles_actual")
                row["cycles_per_set_actual"] = ic.get("cycles_per_set_actual")
            if sv["status"] == "CHECK":
                notes.append("simulators disagree or the second one failed; Icarus result used")
        sy = syn_rows.get(key)
        if sy:
            row["synth_status"] = sy["status"]
            for c in ("area_um2", "ge", "area_reg_um2", "area_cmp_um2",
                      "area_mux_ctrl_um2", "cae_actual", "ff_bits_actual",
                      "crit_delay_ns"):
                row[c] = sy.get(c)
        cps, d, a = row.get("cycles_per_set_actual"), row.get("crit_delay_ns"), row.get("area_um2")
        if cps:
            row["throughput_per_cycle"] = round(fl.N / cps, 4)
            if d:
                row["throughput_per_ns"] = round(fl.N / cps / d, 4)
                if a:
                    row["area_time_um2_ns"] = round(a * cps * d, 2)
        for k, label in PAIRS:
            t, m = row.get(k + "_theory"), row.get(k + "_actual")
            if m is not None and t != m:
                why = notes_cfg.get(k) or "no explanation given in arch.py (NOTES)"
                notes.append("%s: theory %s, measured %s -- %s" % (label, t, m, why))
        if sy and sy.get("netlist_cmp_depth") is not None \
                and sy["netlist_cmp_depth"] != sy.get("path_cmp_theory"):
            notes.append("comparators in series between registers: theory %s, measured %s -- %s"
                         % (sy.get("path_cmp_theory"), sy["netlist_cmp_depth"],
                            notes_cfg.get("path_stages") or "no explanation given in arch.py (NOTES)"))
        row["notes"] = notes
        rows.append(row)
    return rows, syn_rows


def md_table(header, body):
    out = ["| " + " | ".join(header) + " |",
           "| " + " | ".join("---" for _ in header) + " |"]
    for r in body:
        out.append("| " + " | ".join(fl.fmt(c) if c is not None else "–" for c in r) + " |")
    return "\n".join(out)


def pair(t, m):
    if m is None:
        return "%s / 未量到" % t
    return "%s / %s%s" % (t, m, "" if t == m else " ✗")


def theory_check(arch, rows, syn_rows):
    """Markdown: theory against measurement, all configurations."""
    th0 = arch.theory(fl.N, fl.MAIN_W, arch.VARIANTS[0])
    lines = [
        "# 理論值核對:%s" % getattr(arch, "TITLE_ZH", arch.TITLE),
        "",
        "本檔由 `common/flow/metrics.py` 產生,請勿手改。每一格是「理論值 / 實際值」;兩者不同時標 ✗,並在表後說明。",
        "",
        "- 理論值:`arch/%s/arch.py` 的 `theory()`,由架構的結構推得。" % arch.NAME,
        "- CAE 數(實際):合成後網表中比較器模組 `cmp_gt` 的個數。",
        "- 暫存器位元數(實際):合成後網表中正反器元件的個數。",
        "- 延遲週期數、每組週期數(實際):Icarus Verilog 模擬中由 testbench 量到的值。",
        "- 關鍵路徑串接的 CAE 級數(實際):合成後網表中,任兩個暫存器(或埠)之間的組合路徑最多經過幾個比較器;純結構量,與延遲模型無關。",
        "- 關鍵路徑延遲:ABC `stime` 回報的最長組合路徑延遲。延遲沒有理論值(理論上只知道串接的級數),所以只列實際值。",
        "- 「組態」指一種變體(variant)在一種位元寬度下的設計;本架構有 %d 種變體 × %d 種位元寬度。" % (len(arch.VARIANTS), len(fl.WIDTHS)),
        "",
    ]
    header = ["組態", "W", "CAE 數", "暫存器位元數", "延遲週期數", "每組週期數",
              "關鍵路徑串接的 CAE 級數", "關鍵路徑延遲 (ns)", "模擬", "合成"]
    def body_for(ws):
        body = []
        for r in rows:
            if r["w"] not in ws:
                continue
            sy = syn_rows.get((r["variant"], r["w"]), {})
            body.append([
                r["variant"], r["w"],
                pair(r["cae_theory"], r.get("cae_actual")),
                pair(r["ff_bits_theory"], r.get("ff_bits_actual")),
                pair(r["latency_cycles_theory"], r.get("latency_cycles_actual")),
                pair(r["cycles_per_set_theory"], r.get("cycles_per_set_actual")),
                pair(sy.get("path_cmp_theory", "–"), sy.get("netlist_cmp_depth")),
                r.get("crit_delay_ns"), r["sim_status"], r["synth_status"]])
        return body
    lines += ["## 主要比較點:N = %d,W = %d" % (fl.N, fl.MAIN_W), "",
              md_table(header, body_for([fl.MAIN_W])), "",
              "## 其他位元寬度", "",
              md_table(header, body_for([w for w in fl.WIDTHS if w != fl.MAIN_W])), ""]
    f = th0.get("formula", {})
    if f:
        logn = fl.N.bit_length() - 1
        lines += ["## 理論值的公式", "",
                  "N = %d 時 n = log2 N = %d,級數 S = n(n+1)/2 = %d。"
                  % (fl.N, logn, logn * (logn + 1) // 2), ""]
        per_var = []
        for var in arch.VARIANTS:
            fv = arch.theory(fl.N, fl.MAIN_W, var).get("formula", {})
            per_var.append([var["id"], var.get("title_zh", var["title"]),
                            fv.get("cae", "–"), fv.get("ff_bits", "–"),
                            fv.get("latency_cycles", "–"), fv.get("cycles_per_set", "–"),
                            fv.get("path_stages", "–")])
        lines += [md_table(["組態", "說明", "CAE 數", "暫存器位元數", "延遲週期數",
                            "每組週期數", "關鍵路徑串接的 CAE 級數"], per_var), ""]
    paths = []
    for r in rows:
        sy = syn_rows.get((r["variant"], r["w"]), {})
        if sy.get("path_end"):
            paths.append([r["variant"], r["w"], sy.get("crit_delay_ns"), "`%s`" % sy["path_end"],
                          pair(sy.get("path_cmp_theory", "–"), sy.get("path_cmp_actual"))])
    if paths:
        lines += ["## 關鍵路徑的終點", "",
                  "終點取自 ABC `stime -p`(延遲最大的那個暫存器輸入或輸出埠)。"
                  "「終點之前最多串接的 CAE 級數」是在同一份網表上算出的結構量:所有通到這個終點的路徑中,經過最多比較器的那一條。"
                  "ABC 印出的路徑清單沒有採用:它在某些閘會走到不是最晚到達的那個輸入(例如 MUX 的資料輸入,而真正最晚到的是來自比較器的選擇訊號),"
                  "所以清單上的元件與起點不可靠;`synth.csv` 的 `abc_trace_start` 欄只供除錯。", "",
                  md_table(["組態", "W", "延遲 (ns)", "終點", "終點之前最多串接的 CAE 級數(理論 / 實際)"], paths), ""]
    notes = [(r["variant"], r["w"], n) for r in rows for n in r["notes"]]
    lines += ["## 理論值與實際值不一致之處", ""]
    if notes:
        lines += ["- %s, W = %d:%s" % n for n in notes]
    else:
        lines += ["沒有:%d 個組態的 CAE 數、暫存器位元數、延遲週期數、每組週期數與關鍵路徑串接級數,理論值與實際值全部相同。" % len(rows)]
    missing = [(r["variant"], r["w"]) for r in rows
               if r["sim_status"] != "PASS" or r["synth_status"] != "PASS"]
    lines += ["", "## 沒有通過或沒有跑的組態", ""]
    if missing:
        lines += ["- %s, W = %d:模擬 %s,合成 %s" % (v, w, [r for r in rows if (r["variant"], r["w"]) == (v, w)][0]["sim_status"],
                                                  [r for r in rows if (r["variant"], r["w"]) == (v, w)][0]["synth_status"])
                  for v, w in missing]
    else:
        lines += ["沒有:%d 個組態的模擬(Icarus Verilog 與 Verilator)與合成都通過。" % len(rows)]
    lines += ["", "資料來源:`arch/%s/results/sim.csv`、`synth.csv`;log 在 `arch/%s/results/logs/`。" % (arch.NAME, arch.NAME), ""]
    return "\n".join(lines)


def run(arch):
    rows, syn_rows = build(arch)
    rd = fl.results_dir(arch)
    fl.write_csv(os.path.join(rd, "metrics.csv"), rows, COLUMNS)
    with open(os.path.join(rd, "theory_check.md"), "w") as f:
        f.write(theory_check(arch, rows, syn_rows))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--arch", help="directory name under arch/")
    g.add_argument("--all", action="store_true", help="every architecture, then results/metrics.csv")
    args = ap.parse_args()
    names = fl.arch_names() if args.all else [args.arch]
    fl.banner("metrics: %s" % ", ".join(names))
    every, bad = [], 0
    for name in names:
        arch = fl.load_arch(name)
        rows = run(arch)
        every += rows
        for r in rows:
            ok = r["sim_status"] == "PASS" and r["synth_status"] == "PASS" and not r["notes"]
            bad += not ok
            print("  %-26s area %10s um2  %8s GE  delay %7s ns  latency %s  cycles/set %s  "
                  "%s el/ns  ATP %s um2*ns  sim %s  synth %s%s"
                  % (fl.tag(arch, fl.variant(arch, r["variant"]), r["w"]), fl.fmt(r.get("area_um2")),
                     fl.fmt(r.get("ge")), fl.fmt(r.get("crit_delay_ns")),
                     fl.fmt(r.get("latency_cycles_actual")), fl.fmt(r.get("cycles_per_set_actual")),
                     fl.fmt(r.get("throughput_per_ns")), fl.fmt(r.get("area_time_um2_ns")),
                     r["sim_status"], r["synth_status"],
                     "" if not r["notes"] else "  <- " + "; ".join(r["notes"])))
    # the merged file always holds every architecture: with --arch the rows
    # of the others are rebuilt from their result files (not rewritten there)
    merged = []
    for name in fl.arch_names():
        if name in names:
            merged += [r for r in every if r["arch"] == name]
        else:
            merged += build(fl.load_arch(name))[0]
    fl.write_csv(os.path.join("results", "metrics.csv"), merged, COLUMNS)
    print("metrics: %d rows -> results/metrics.csv" % len(merged))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
