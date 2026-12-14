#!/usr/bin/env python3
"""Pipeline granularity analysis (category 1): a register row after every
1, 2 or 3 stages, with the fully parallel network as the "no cut" end point.

    python3 analysis/granularity.py

Reads   arch/pipelined/results/metrics.csv, arch/parallel/results/metrics.csv
        (written by common/flow/metrics.py -- nothing is measured here)
Writes  results/granularity.csv
        docs/granularity.md                 tables and the numbers quoted in
                                            the text, all computed here
        docs/fig/granularity_tradeoff.svg/.png
        docs/fig/granularity_area_W16.svg/.png
"""
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common", "flow"))
import flowlib as fl          # noqa: E402  (also changes to the repository root)

COLUMNS = [
    "w", "arch", "variant", "cut_every_stages", "register_rows", "ff_bits",
    "area_um2", "ge", "area_reg_um2", "area_cmp_um2", "area_mux_ctrl_um2", "reg_area_pct",
    "crit_delay_ns", "delay_per_stage_ns", "latency_cycles", "latency_ns",
    "cycles_per_set", "throughput_per_ns", "area_time_um2_ns",
    "area_vs_k1", "delay_vs_k1", "area_time_vs_k1",
]

# colours: chart palette checked with the dataviz validator (light surface)
INK = "#191919"
INK2 = "#666666"
GRID = "#e6e6e6"
RAMP = {8: "#84b9f3", 16: "#257de0", 32: "#0f4a96"}       # ordinal ramp, one hue
PARTS = [("area_reg_um2", "registers", "#257de0"),
         ("area_cmp_um2", "compare logic", "#f47230"),
         ("area_mux_ctrl_um2", "MUX and control", "#00b894")]


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load():
    stages = (fl.N.bit_length() - 1) * fl.N.bit_length() // 2
    rows = []
    for name in ("pipelined", "parallel"):
        arch = fl.load_arch(name)
        path = os.path.join(fl.results_dir(arch), "metrics.csv")
        if not os.path.isfile(path):
            sys.exit("ERROR: %s not found -- run common/flow/metrics.py first" % path)
        for r in csv.DictReader(open(path)):
            var = fl.variant(arch, r["variant"])
            k = var["top_params"].get("PIPE_EVERY", 0) or stages
            if r["sim_status"] != "PASS" or r["synth_status"] != "PASS":
                sys.exit("ERROR: %s %s W=%s is not PASS in %s" % (name, r["variant"], r["w"], path))
            area, d = num(r["area_um2"]), num(r["crit_delay_ns"])
            lat, cps = int(r["latency_cycles_actual"]), int(r["cycles_per_set_actual"])
            rows.append({
                "w": int(r["w"]), "arch": name, "variant": r["variant"],
                "cut_every_stages": k, "register_rows": lat,
                "ff_bits": int(r["ff_bits_actual"]),
                "area_um2": area, "ge": num(r["ge"]),
                "area_reg_um2": num(r["area_reg_um2"]), "area_cmp_um2": num(r["area_cmp_um2"]),
                "area_mux_ctrl_um2": num(r["area_mux_ctrl_um2"]),
                "reg_area_pct": round(100.0 * num(r["area_reg_um2"]) / area, 1),
                "crit_delay_ns": d, "delay_per_stage_ns": round(d / k, 4),
                "latency_cycles": lat, "latency_ns": round(lat * d, 4),
                "cycles_per_set": cps,
                "throughput_per_ns": num(r["throughput_per_ns"]),
                "area_time_um2_ns": num(r["area_time_um2_ns"]),
            })
    for r in rows:
        ref = [x for x in rows if x["w"] == r["w"] and x["cut_every_stages"] == 1][0]
        r["area_vs_k1"] = round(r["area_um2"] / ref["area_um2"], 3)
        r["delay_vs_k1"] = round(r["crit_delay_ns"] / ref["crit_delay_ns"], 3)
        r["area_time_vs_k1"] = round(r["area_time_um2_ns"] / ref["area_time_um2_ns"], 3)
    rows.sort(key=lambda r: (r["w"], r["cut_every_stages"]))
    return rows, stages


def klabel(r, stages):
    return "no cut" if r["cut_every_stages"] == stages else "k = %d" % r["cut_every_stages"]


# ----------------------------------------------------------------------------
# figures
# ----------------------------------------------------------------------------
def ticks(v, _pos=None):
    """Axis numbers: in full below 10,000, compact (10K) from there on."""
    if abs(v) >= 10000:
        return ("%g" % (v / 1000.0)) + "K"
    if abs(v) >= 1000:
        return "{:,.0f}".format(v)
    return "%g" % v


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bdbdbd")
        ax.spines[s].set_linewidth(0.8)
    ax.tick_params(colors=INK2, labelsize=9, length=3, width=0.8)
    ax.set_axisbelow(True)


def fig_tradeoff(rows, stages, stem):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["svg.hashsalt"] = "bitonic"        # same file on every run
    panels = [("area_um2", "Cell area (µm²)"),
              ("crit_delay_ns", "Critical-path delay (ns)"),
              ("area_time_um2_ns", "Area × cycles per set × delay (µm²·ns)")]
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 3.9), dpi=110)
    xs = sorted({r["cut_every_stages"] for r in rows})
    for ax, (col, title) in zip(axes, panels):
        style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        top = 0
        for w in sorted(RAMP):
            pts = [(r["cut_every_stages"], r[col]) for r in rows if r["w"] == w]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=RAMP[w], linewidth=2,
                    marker="o", markersize=8.5, markeredgecolor="white", markeredgewidth=2,
                    solid_capstyle="round", solid_joinstyle="round", zorder=3)
            ax.annotate("W = %d" % w, pts[-1], xytext=(9, 0), textcoords="offset points",
                        va="center", ha="left", fontsize=9.5, color=INK)
            top = max(top, max(p[1] for p in pts))
        ax.set_xlim(0.6, stages + 1.6)
        ax.set_ylim(0, top * 1.08)
        ax.yaxis.set_major_formatter(FuncFormatter(ticks))
        ax.set_xticks(xs)
        ax.set_xticklabels([("%d" % x) if x != stages else "%d\n(no cut)" % x for x in xs])
        ax.set_title(title, fontsize=10.5, color=INK, loc="left", pad=10)
        ax.set_xlabel("stages between register rows, k", fontsize=9.5, color=INK2)
    fig.suptitle("Pipeline granularity, bitonic network N = %d: one register row after every k stages"
                 % fl.N, fontsize=12, color=INK, x=0.012, ha="left")
    fig.text(0.012, 0.012, "Yosys + ABC, Nangate 45 nm typical. Delay: longest combinational path from ABC "
             "(no clk-to-Q, setup or wiring). k = %d is the fully parallel network." % stages,
             fontsize=8.5, color=INK2, ha="left")
    fig.tight_layout(rect=(0, 0.045, 1, 0.94), w_pad=2.2)
    fig.savefig(stem + ".svg", facecolor="white", metadata={"Date": None})
    fig.savefig(stem + ".png", facecolor="white", dpi=160)
    plt.close(fig)


def fig_area(rows, stages, w, stem):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["svg.hashsalt"] = "bitonic"        # same file on every run
    sel = [r for r in rows if r["w"] == w]
    fig, ax = plt.subplots(figsize=(9.4, 3.3), dpi=110)
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ys = list(range(len(sel)))[::-1]
    for y, r in zip(ys, sel):
        left = 0.0
        for col, _, colour in PARTS:
            v = r[col]
            ax.barh(y, v, left=left, height=0.42, color=colour, edgecolor="white", linewidth=2, zorder=3)
            if v > 0.09 * max(x["area_um2"] for x in sel):       # label only where it fits
                ax.text(left + v / 2, y, "%.0f" % v, ha="center", va="center", fontsize=8.5,
                        color="white" if colour == "#257de0" else INK, zorder=4)
            left += v
        ax.text(left + 60, y, "%.0f µm²" % r["area_um2"], ha="left", va="center", fontsize=9.5, color=INK)
    ax.set_yticks(ys)
    ax.set_yticklabels(["%s  (%d register rows)" % (klabel(r, stages), r["register_rows"]) for r in sel],
                       fontsize=9.5, color=INK)
    ax.set_xlim(0, max(r["area_um2"] for r in sel) * 1.16)
    ax.xaxis.set_major_formatter(FuncFormatter(ticks))
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.6, len(sel) - 0.4)
    ax.set_xlabel("cell area (µm²)", fontsize=9.5, color=INK2)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in PARTS]
    ax.legend(handles, [n for _, n, _ in PARTS], loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3,
              frameon=False, fontsize=9.5, labelcolor=INK, handlelength=1.1, handleheight=1.0, columnspacing=2.2)
    fig.suptitle("Where the area goes, N = %d, W = %d: a register row after every k stages" % (fl.N, w),
                 fontsize=12, color=INK, x=0.012, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(stem + ".svg", facecolor="white", metadata={"Date": None})
    fig.savefig(stem + ".png", facecolor="white", dpi=160)
    plt.close(fig)


# ----------------------------------------------------------------------------
# report
# ----------------------------------------------------------------------------
def table(header, body):
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    for r in body:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def f(v, nd=1):
    return ("%%.%df" % nd) % v


def breakeven(a, b):
    """Fixed delay per cycle (ns) added to both at which a and b have the same
    area x delay product; None if a is better for every non-negative value."""
    da = a["area_um2"] - b["area_um2"]
    if da <= 0:
        return None
    t = (b["area_time_um2_ns"] - a["area_time_um2_ns"]) / da
    return t if t > 0 else None


def flat_range():
    """Spread of the fully flattened reference synthesis against the official
    one, over every configuration (from flow_check.csv)."""
    da, dd = [], []
    for name in ("pipelined", "parallel"):
        path = os.path.join("arch", name, "results", "flow_check.csv")
        if not os.path.isfile(path):
            return "(%s 不存在,沒有對照數據)" % path
        for r in csv.DictReader(open(path)):
            da.append(float(r["area_flat_vs_official_pct"]))
            dd.append(float(r["delay_flat_vs_official_pct"]))
    sg = lambda v: ("+" if v >= 0 else "−") + ("%.1f%%" % abs(v))
    return "%d 個組態中面積相差 %s 到 %s,延遲相差 %s 到 %s" % (
        len(da), sg(min(da)), sg(max(da)), sg(min(dd)), sg(max(dd)))


def report(rows, stages):
    main = [r for r in rows if r["w"] == fl.MAIN_W]
    by = {(r["w"], r["cut_every_stages"]): r for r in rows}
    L = []
    L += ["# Pipeline granularity analysis:每 1、2、3 級切一刀的面積與延遲比較", "",
          "本檔由 `analysis/granularity.py` 產生,表格與文字中的數字都由 `arch/*/results/metrics.csv` 算出,請勿手改。", "",
          "## 比較對象", "",
          "N = %d 的 bitonic 網路共 S = %d 級,每級 %d 個 CAE。在每 k 級之後放一排暫存器(cutset pipelining),"
          "k = 1、2、3 三種切法用同一份 RTL(`PIPE_EVERY` 參數)產生;k = %d 是網路內部完全不切的全平行基準,列為對照。"
          % (fl.N, stages, fl.N // 2, stages),
          "所有組態在輸入端都另有一排輸入暫存器,因此暫存器排數是 1 + ⌈S/k⌉,每排 N·W + 1 位元(資料加 valid)。", "",
          "量測方法與指標定義見 [metrics.md](metrics.md);延遲是 ABC 回報的最長組合路徑,"
          "不含正反器的 clk→Q 與 setup 時間,也不含繞線。", "",
          "## 主要比較點:N = %d,W = %d" % (fl.N, fl.MAIN_W), ""]
    body = []
    for r in main:
        body.append([klabel(r, stages), r["register_rows"], r["ff_bits"], f(r["area_um2"]), f(r["ge"], 0),
                     "%s (%s%%)" % (f(r["area_reg_um2"]), f(r["reg_area_pct"])),
                     f(r["area_cmp_um2"]), f(r["area_mux_ctrl_um2"]),
                     f(r["crit_delay_ns"], 4), f(r["delay_per_stage_ns"], 4),
                     r["latency_cycles"], f(r["latency_ns"], 2),
                     f(r["throughput_per_ns"], 2), f(r["area_time_um2_ns"], 0)])
    L += [table(["切法", "暫存器排數", "暫存器位元數", "面積 (µm²)", "GE", "暫存器面積 (占比)",
                 "比較邏輯 (µm²)", "MUX 與控制 (µm²)", "關鍵路徑延遲 (ns)", "每級延遲 (ns)",
                 "延遲週期數", "延遲週期數 × 關鍵路徑 (ns)", "吞吐量 (筆/ns)", "面積時間乘積 (µm²·ns)"], body), "",
          "以 k = 1 為 1 的相對值:", "",
          table(["切法", "面積", "關鍵路徑延遲", "面積時間乘積"],
                [[klabel(r, stages), f(r["area_vs_k1"], 3), f(r["delay_vs_k1"], 3), f(r["area_time_vs_k1"], 3)]
                 for r in main]), "",
          "![面積、關鍵路徑延遲與面積時間乘積對切割間隔 k](fig/granularity_tradeoff.png)", "",
          "![W = %d 的面積組成](fig/granularity_area_W%d.png)" % (fl.MAIN_W, fl.MAIN_W), ""]

    k1, k2, k3, kb = (by[(fl.MAIN_W, k)] for k in (1, 2, 3, stages))
    L += ["## 觀察(W = %d)" % fl.MAIN_W, ""]
    obs = []
    obs.append("**暫存器是面積差異的來源。** 四種切法的 CAE 數相同(%d 個),比較邏輯面積完全相同(%s µm²);"
               "暫存器面積由 k = 1 的 %s µm²(占 %s%%)降到 k = 2 的 %s µm²(%s%%)、k = 3 的 %s µm²(%s%%)、不切的 %s µm²(%s%%)。"
               "暫存器位元數與理論值 (1 + ⌈S/k⌉)·(N·W + 1) 一致:%d、%d、%d、%d。"
               % (fl.N // 2 * stages, f(k1["area_cmp_um2"]),
                  f(k1["area_reg_um2"]), f(k1["reg_area_pct"]), f(k2["area_reg_um2"]), f(k2["reg_area_pct"]),
                  f(k3["area_reg_um2"]), f(k3["reg_area_pct"]), f(kb["area_reg_um2"]), f(kb["reg_area_pct"]),
                  k1["ff_bits"], k2["ff_bits"], k3["ff_bits"], kb["ff_bits"]))
    obs.append("**總面積:** k = 2 比 k = 1 少 %s%%,k = 3 少 %s%%,不切少 %s%%。"
               "「MUX 與控制」這一項(%s、%s、%s、%s µm²)不是定值,因為 ABC 對每一段組合邏輯分別做對映與緩衝,"
               "所以總面積的差異不完全等於暫存器面積的差異。"
               % (f(100 * (1 - k2["area_vs_k1"])), f(100 * (1 - k3["area_vs_k1"])), f(100 * (1 - kb["area_vs_k1"])),
                  f(k1["area_mux_ctrl_um2"]), f(k2["area_mux_ctrl_um2"]), f(k3["area_mux_ctrl_um2"]), f(kb["area_mux_ctrl_um2"])))
    obs.append("**關鍵路徑延遲大致與 k 成正比:** k = 2、3、%d 的延遲是 k = 1 的 %s、%s、%s 倍;"
               "換算成每級延遲是 %s、%s、%s、%s ns。合成後網表中暫存器之間最多串接的 CAE 級數與 k 相同(見各架構的 `theory_check.md`)。"
               % (stages, f(k2["delay_vs_k1"], 2), f(k3["delay_vs_k1"], 2), f(kb["delay_vs_k1"], 2),
                  f(k1["delay_per_stage_ns"], 3), f(k2["delay_per_stage_ns"], 3),
                  f(k3["delay_per_stage_ns"], 3), f(kb["delay_per_stage_ns"], 3)))
    obs.append("**吞吐量:** 每種切法每個週期都接受一組輸入(每組週期數 = 1,模擬實測),所以吞吐量只由關鍵路徑延遲決定:"
               "%s、%s、%s、%s 筆/ns。" % (f(k1["throughput_per_ns"], 2), f(k2["throughput_per_ns"], 2),
                                          f(k3["throughput_per_ns"], 2), f(kb["throughput_per_ns"], 2)))
    obs.append("**延遲週期數與時間:** 延遲週期數是 %d、%d、%d、%d(模擬實測,等於暫存器排數)。"
               "若時脈週期取關鍵路徑延遲,輸入到輸出的時間是 %s、%s、%s、%s ns:切得越細,以時間計的延遲在這個延遲模型下反而越短,"
               "因為每個組態都固定多一排輸入暫存器,時脈週期越長,這一排占掉的時間越多。"
               % (k1["latency_cycles"], k2["latency_cycles"], k3["latency_cycles"], kb["latency_cycles"],
                  f(k1["latency_ns"], 2), f(k2["latency_ns"], 2), f(k3["latency_ns"], 2), f(kb["latency_ns"], 2)))
    order = sorted(main, key=lambda r: r["area_time_um2_ns"])
    obs.append("**面積時間乘積:** 由小到大是 %s;k = 2、3、%d 分別是 k = 1 的 %s、%s、%s 倍。"
               "在這組數據裡,多切一刀增加的暫存器面積比例小於關鍵路徑縮短的比例。"
               % ("、".join("%s(%s)" % (klabel(r, stages), f(r["area_time_um2_ns"], 0)) for r in order),
                  stages, f(k2["area_time_vs_k1"], 2), f(k3["area_time_vs_k1"], 2), f(kb["area_time_vs_k1"], 2)))
    L += ["%d. %s" % (i + 1, o) for i, o in enumerate(obs)]
    L += ["", "## 這個結論對暫存器時序開銷有多敏感", "",
          "ABC 的延遲不含正反器的 clk→Q 與 setup 時間。實際時脈週期是「關鍵路徑延遲 + 每週期固定開銷 t」,"
          "t 對切得細的組態比較不利。下表列出 t 要多大,k = 1 的面積時間乘積才會被另一種切法追平"
          "(由 A₁·(d₁ + t) = A₂·(d₂ + t) 解出;本流程沒有量測 t)。", ""]
    body = []
    for w in fl.WIDTHS:
        a = by[(w, 1)]
        cells = ["W = %d" % w]
        for k in (2, 3, stages):
            t = breakeven(a, by[(w, k)])
            cells.append("不會追平" if t is None else "%s ns(k = 1 關鍵路徑的 %s 倍)" % (f(t, 2), f(t / a["crit_delay_ns"], 1)))
        body.append(cells)
    L += [table(["", "對 k = 2", "對 k = 3", "對不切 (k = %d)" % stages], body), "",
          "## 所有位元寬度", ""]
    body = []
    for r in rows:
        body.append([r["w"], klabel(r, stages), r["ff_bits"], f(r["area_um2"]), f(r["ge"], 0), f(r["reg_area_pct"]) + "%",
                     f(r["crit_delay_ns"], 4), f(r["delay_per_stage_ns"], 4), r["latency_cycles"], f(r["latency_ns"], 2),
                     f(r["throughput_per_ns"], 2), f(r["area_time_um2_ns"], 0),
                     f(r["area_vs_k1"], 3), f(r["delay_vs_k1"], 3), f(r["area_time_vs_k1"], 3)])
    L += [table(["W", "切法", "暫存器位元數", "面積 (µm²)", "GE", "暫存器面積占比", "關鍵路徑延遲 (ns)", "每級延遲 (ns)",
                 "延遲週期數", "延遲週期數 × 關鍵路徑 (ns)", "吞吐量 (筆/ns)", "面積時間乘積 (µm²·ns)",
                 "面積 / k=1", "延遲 / k=1", "面積時間乘積 / k=1"], body), ""]
    same = all(sorted((r for r in rows if r["w"] == w), key=lambda r: r["area_time_um2_ns"])
               == sorted((r for r in rows if r["w"] == w), key=lambda r: r["cut_every_stages"]) for w in fl.WIDTHS)
    mono_area = all(by[(w, 1)]["area_um2"] > by[(w, 2)]["area_um2"] > by[(w, 3)]["area_um2"] > by[(w, stages)]["area_um2"]
                    for w in fl.WIDTHS)
    L += ["- 面積時間乘積由小到大的順序在 W = 8、16、32 %s。" % ("都是 k = 1、2、3、不切" if same else "並不相同,見上表"),
          "- 面積 %s。" % ("在三種位元寬度下都隨 k 增加而單調下降" if mono_area else "並非在每種位元寬度下都隨 k 單調下降,見上表"),
          "", "## 解讀這些數字時要保留的地方", "",
          "- 延遲是 ABC 以元件庫查表算出的最長組合路徑,不含 clk→Q、setup、繞線與時脈偏移;上一節的敏感度表就是為此而列。",
          "- 面積是標準元件面積總和,不含繞線與時脈樹。",
          "- 合成時保留比較器模組 `cmp_gt` 的邊界(為了計數 CAE 與拆分面積),比較器與 MUX 之間不做跨邊界最佳化;"
          "攤平後再合成的對照結果在 `arch/*/results/flow_check.csv`,%s。" % flat_range(),
          "- 只做了 N = 8;k 只有 1、2、3 與不切四個點。",
          "", "資料:`results/granularity.csv`。", ""]
    return "\n".join(L)


def main():
    fl.banner("pipeline granularity analysis")
    rows, stages = load()
    fl.write_csv(os.path.join("results", "granularity.csv"), rows, COLUMNS)
    os.makedirs(os.path.join("docs", "fig"), exist_ok=True)
    fig_tradeoff(rows, stages, os.path.join("docs", "fig", "granularity_tradeoff"))
    fig_area(rows, stages, fl.MAIN_W, os.path.join("docs", "fig", "granularity_area_W%d" % fl.MAIN_W))
    with open(os.path.join("docs", "granularity.md"), "w") as fh:
        fh.write(report(rows, stages))
    for r in rows:
        print("  W=%-2d %-7s FF %5d  area %9.1f um2 (reg %4.1f%%)  delay %.4f ns  latency %d cyc = %.2f ns  "
              "ATP %8.0f  vs k=1: area %.3f delay %.3f ATP %.3f"
              % (r["w"], klabel(r, stages), r["ff_bits"], r["area_um2"], r["reg_area_pct"], r["crit_delay_ns"],
                 r["latency_cycles"], r["latency_ns"], r["area_time_um2_ns"], r["area_vs_k1"], r["delay_vs_k1"],
                 r["area_time_vs_k1"]))
    print("granularity: %d rows -> results/granularity.csv, docs/granularity.md, docs/fig/" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
