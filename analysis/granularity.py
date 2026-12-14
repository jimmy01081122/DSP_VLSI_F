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
    """Fixed delay per cycle t (ns), added to both, at which a and b have the
    same area x delay product: A_a (d_a + t) = A_b (d_b + t).

    Returns ("at", t), ("never", None) if a stays better for every t >= 0,
    or ("already", None) if b is at least as good without any overhead."""
    if b["area_time_um2_ns"] <= a["area_time_um2_ns"]:
        return "already", None
    da = a["area_um2"] - b["area_um2"]
    if da <= 0:
        return "never", None
    return "at", (b["area_time_um2_ns"] - a["area_time_um2_ns"]) / da


def load_flat(rows, stages):
    """Results of the fully flattened reference synthesis (flow_check.csv),
    keyed like the main rows.  Cycle counts are those of the main rows."""
    by = {(r["arch"], r["variant"], r["w"]): r for r in rows}
    flat, da, dd = {}, [], []
    for name in ("pipelined", "parallel"):
        path = os.path.join("arch", name, "results", "flow_check.csv")
        if not os.path.isfile(path):
            sys.exit("ERROR: %s not found -- run common/flow/synth.py first" % path)
        for c in csv.DictReader(open(path)):
            r = by[(name, c["variant"], int(c["w"]))]
            a, d = float(c["area_flat_um2"]), float(c["crit_delay_flat_ns"])
            flat[(r["w"], r["cut_every_stages"])] = {
                "w": r["w"], "cut_every_stages": r["cut_every_stages"],
                "area_um2": a, "crit_delay_ns": d,
                "delay_per_stage_ns": d / r["cut_every_stages"],
                "area_time_um2_ns": a * r["cycles_per_set"] * d,
                "area_pct": float(c["area_flat_vs_official_pct"]),
                "delay_pct": float(c["delay_flat_vs_official_pct"]),
                "arch": name}
    return flat


def sg(v):
    return ("+" if v >= 0 else "−") + ("%.1f%%" % abs(v))


def kzh(k, stages):
    return "不切(k = %d)" % stages if k == stages else "k = %d" % k


def strictly(vals):
    """'up', 'down' or 'mixed' for a sequence of numbers."""
    if all(a < b for a, b in zip(vals, vals[1:])):
        return "up"
    if all(a > b for a, b in zip(vals, vals[1:])):
        return "down"
    return "mixed"


def report(rows, stages):
    flat = load_flat(rows, stages)
    main = [r for r in rows if r["w"] == fl.MAIN_W]
    by = {(r["w"], r["cut_every_stages"]): r for r in rows}
    ks = [1, 2, 3, stages]
    ncae = fl.N // 2 * stages
    L = []
    L += ["# Pipeline granularity analysis:每 1、2、3 級切一刀的面積與延遲比較", "",
          "本檔由 `analysis/granularity.py` 產生,請勿手改。表格與文字裡的數字都由結果檔算出"
          "(`arch/*/results/metrics.csv` 與 `flow_check.csv`);文字敘述是針對目前這組數據寫的,"
          "其中「是否單調」「順序是否相同」這類判斷由腳本依數據決定,其餘的說明在數據改變後需要重新檢查。", "",
          "## 比較對象", "",
          "N = %d 的 bitonic 網路共 S = %d 級,每級 %d 個 CAE。在每 k 級之後放一排暫存器(cutset pipelining),"
          "k = 1、2、3 三種切法用同一份 RTL(`PIPE_EVERY` 參數)產生;網路內部完全不切的全平行基準相當於 k = %d,列為對照,以下稱「不切」。"
          % (fl.N, stages, fl.N // 2, stages),
          "所有組態在輸入端都另有一排輸入暫存器,因此暫存器排數是 1 + ⌈S/k⌉,每排 N·W + 1 位元(資料加 valid)。", "",
          "量測方法與指標定義見 [metrics.md](metrics.md)。延遲是 ABC 回報的最長組合路徑,"
          "不含正反器的 clk→Q 與 setup 時間,也不含繞線。", "",
          "## 主要比較點:N = %d,W = %d" % (fl.N, fl.MAIN_W), ""]
    body = []
    for r in main:
        body.append([kzh(r["cut_every_stages"], stages), r["register_rows"], r["ff_bits"], f(r["area_um2"]), f(r["ge"], 0),
                     "%s (%s%%)" % (f(r["area_reg_um2"]), f(r["reg_area_pct"])),
                     f(r["area_cmp_um2"]), f(r["area_mux_ctrl_um2"]),
                     f(r["crit_delay_ns"], 4), f(r["delay_per_stage_ns"], 4),
                     r["latency_cycles"], f(r["latency_ns"], 4),
                     f(r["throughput_per_ns"], 3), f(r["area_time_um2_ns"], 0)])
    L += [table(["切法", "暫存器排數", "暫存器位元數", "面積 (µm²)", "GE", "暫存器面積 (占比)",
                 "比較邏輯 (µm²)", "MUX 與控制 (µm²)", "關鍵路徑延遲 (ns)", "每級延遲 (ns)",
                 "延遲週期數", "延遲週期數 × 關鍵路徑 (ns)", "吞吐量 (筆/ns)", "面積時間乘積 (µm²·ns)"], body), "",
          "以 k = 1 為 1 的相對值:", "",
          table(["切法", "面積", "關鍵路徑延遲", "面積時間乘積"],
                [[kzh(r["cut_every_stages"], stages), f(r["area_vs_k1"], 3), f(r["delay_vs_k1"], 3), f(r["area_time_vs_k1"], 3)]
                 for r in main]), "",
          "![面積、關鍵路徑延遲與面積時間乘積對切割間隔 k](fig/granularity_tradeoff.png)", "",
          "![W = %d 的面積組成](fig/granularity_area_W%d.png)" % (fl.MAIN_W, fl.MAIN_W), ""]

    k1, k2, k3, kb = (by[(fl.MAIN_W, k)] for k in ks)
    others = (k2, k3, kb)
    L += ["## 觀察(W = %d)" % fl.MAIN_W, ""]
    obs = []
    obs.append("**暫存器。** 四種切法的 CAE 數相同(%d 個),差別在暫存器:暫存器位元數是 %d、%d、%d、%d,"
               "與理論值 (1 + ⌈S/k⌉)·(N·W + 1) 一致;暫存器面積是 %s、%s、%s、%s µm²,占總面積 %s%%、%s%%、%s%%、%s%%。"
               % (ncae, k1["ff_bits"], k2["ff_bits"], k3["ff_bits"], kb["ff_bits"],
                  f(k1["area_reg_um2"]), f(k2["area_reg_um2"]), f(k3["area_reg_um2"]), f(kb["area_reg_um2"]),
                  f(k1["reg_area_pct"]), f(k2["reg_area_pct"]), f(k3["reg_area_pct"]), f(kb["reg_area_pct"])))
    if len({r["area_cmp_um2"] for r in main}) == 1:
        obs.append("**比較邏輯面積四種切法都是 %s µm²,這是流程造成的,不是量到的結果。** 比較器模組 `cmp_gt` 在合成時保留階層,"
                   "每種位元寬度只對映一次(W = %d 時每個 %s µm²),再例化 %d 次;它不會因為周圍的電路不同而被對映成不同的樣子。"
                   % (f(k1["area_cmp_um2"]), fl.MAIN_W, f(k1["area_cmp_um2"] / ncae, 3), ncae))
    else:
        obs.append("**比較邏輯面積** 在四種切法是 %s µm²。" % "、".join(f(r["area_cmp_um2"]) for r in main))
    obs.append("**總面積。** k = 2 比 k = 1 少 %s%%,k = 3 少 %s%%,不切少 %s%%。"
               "相對於 k = 1,暫存器面積少了 %s、%s、%s µm²,總面積少了 %s、%s、%s µm²;兩者不相等,"
               "因為「MUX 與控制」這一項在四種切法是 %s、%s、%s、%s µm²,並不固定(每個組態的頂層邏輯是各自對映的;本流程沒有進一步分析這一項變動的原因)。"
               % (f(100 * (1 - k2["area_vs_k1"])), f(100 * (1 - k3["area_vs_k1"])), f(100 * (1 - kb["area_vs_k1"])),
                  *[f(k1["area_reg_um2"] - r["area_reg_um2"]) for r in others],
                  *[f(k1["area_um2"] - r["area_um2"]) for r in others],
                  f(k1["area_mux_ctrl_um2"]), f(k2["area_mux_ctrl_um2"]), f(k3["area_mux_ctrl_um2"]), f(kb["area_mux_ctrl_um2"])))
    dev = [100 * (r["delay_vs_k1"] / r["cut_every_stages"] - 1) for r in others]
    obs.append("**關鍵路徑延遲(正式結果;換一種合成方式的對照見後面)。** k = 2、3、%d 的延遲是 k = 1 的 %s、%s、%s 倍,和「與 k 成正比」相差 %s 到 %s;"
               "換算成每級延遲是 %s、%s、%s、%s ns。合成後網表中暫存器之間最多串接的 CAE 級數與 k 相同(見各架構的 `theory_check.md`)。"
               % (stages, f(k2["delay_vs_k1"], 3), f(k3["delay_vs_k1"], 3), f(kb["delay_vs_k1"], 3), sg(min(dev)), sg(max(dev)),
                  f(k1["delay_per_stage_ns"], 4), f(k2["delay_per_stage_ns"], 4),
                  f(k3["delay_per_stage_ns"], 4), f(kb["delay_per_stage_ns"], 4)))
    obs.append("**吞吐量。** 每種切法每個週期都接受一組輸入(每組週期數 = 1,模擬實測),所以吞吐量只由關鍵路徑延遲決定:"
               "%s、%s、%s、%s 筆/ns。" % (f(k1["throughput_per_ns"], 3), f(k2["throughput_per_ns"], 3),
                                          f(k3["throughput_per_ns"], 3), f(kb["throughput_per_ns"], 3)))
    lat_trend = strictly([r["latency_ns"] for r in main])
    obs.append("**延遲週期數與時間。** 延遲週期數是 %d、%d、%d、%d(模擬實測)。"
               "若時脈週期取關鍵路徑延遲,輸入到輸出的時間是 %s、%s、%s、%s ns%s"
               % (k1["latency_cycles"], k2["latency_cycles"], k3["latency_cycles"], kb["latency_cycles"],
                  f(k1["latency_ns"], 4), f(k2["latency_ns"], 4), f(k3["latency_ns"], 4), f(kb["latency_ns"], 4),
                  ":在這個延遲模型下,切得越細,以時間計的延遲越短。每個組態都固定多一排輸入暫存器,時脈週期越長,這一排占掉的時間越多。"
                  if lat_trend == "up" else "。"))
    order = sorted(main, key=lambda r: r["area_time_um2_ns"])
    obs.append("**面積時間乘積。** 由小到大是 %s;k = 2、3、%d 分別是 k = 1 的 %s、%s、%s 倍。"
               % ("、".join("%s(%s)" % (kzh(r["cut_every_stages"], stages), f(r["area_time_um2_ns"], 0)) for r in order),
                  stages, f(k2["area_time_vs_k1"], 3), f(k3["area_time_vs_k1"], 3), f(kb["area_time_vs_k1"], 3)))
    L += ["%d. %s" % (i + 1, o) for i, o in enumerate(obs)]

    # ---- all widths ---------------------------------------------------------
    L += ["", "## 所有位元寬度", ""]
    body = []
    for r in rows:
        body.append([r["w"], kzh(r["cut_every_stages"], stages), r["ff_bits"], f(r["area_um2"]), f(r["ge"], 0), f(r["reg_area_pct"]) + "%",
                     f(r["crit_delay_ns"], 4), f(r["delay_per_stage_ns"], 4), r["latency_cycles"], f(r["latency_ns"], 4),
                     f(r["throughput_per_ns"], 3), f(r["area_time_um2_ns"], 0),
                     f(r["area_vs_k1"], 3), f(r["delay_vs_k1"], 3), f(r["area_time_vs_k1"], 3)])
    L += [table(["W", "切法", "暫存器位元數", "面積 (µm²)", "GE", "暫存器面積占比", "關鍵路徑延遲 (ns)", "每級延遲 (ns)",
                 "延遲週期數", "延遲週期數 × 關鍵路徑 (ns)", "吞吐量 (筆/ns)", "面積時間乘積 (µm²·ns)",
                 "面積 / k=1", "延遲 / k=1", "面積時間乘積 / k=1"], body), ""]

    # ---- robustness: the flattened reference synthesis ------------------------------
    def trend(src, key):
        return {w: strictly([src[(w, k)][key] for k in ks]) for w in fl.WIDTHS}
    word = {"up": "隨 k 增加而上升", "down": "隨 k 增加而下降", "mixed": "沒有單一走向"}

    def per_w(t):
        return ";".join("W = %d %s" % (w, word[t[w]]) for w in fl.WIDTHS)

    def same_all(t, want):
        return all(v == want for v in t.values())
    t_atp, t_atp_f = trend(by, "area_time_um2_ns"), trend(flat, "area_time_um2_ns")
    t_area, t_area_f = trend(by, "area_um2"), trend(flat, "area_um2")
    t_ps, t_ps_f = trend(by, "delay_per_stage_ns"), trend(flat, "delay_per_stage_ns")
    slower = sum(1 for v in flat.values() if v["delay_pct"] > 0)
    slower_p = sum(1 for v in flat.values() if v["delay_pct"] > 0 and v["arch"] == "pipelined")
    n_p = sum(1 for v in flat.values() if v["arch"] == "pipelined")
    L += ["## 換成完全攤平的合成結果,結論還成立嗎", "",
          "正式結果在合成時保留比較器模組的邊界(理由見 [metrics.md](metrics.md))。流程另外對每個組態做一次完全攤平的對照合成"
          "(`arch/*/results/flow_check.csv`):暫存器位元數與兩種週期數不受影響,面積與延遲會變。"
          "攤平後相對於正式結果,面積相差 %s 到 %s,延遲相差 %s 到 %s(正值表示攤平後較大);"
          "%d 個組態中有 %d 個攤平後延遲較大(管線化的 %d 個組態中占 %d 個)。下表用攤平的數字重算同樣的指標。"
          % (sg(min(v["area_pct"] for v in flat.values())), sg(max(v["area_pct"] for v in flat.values())),
             sg(min(v["delay_pct"] for v in flat.values())), sg(max(v["delay_pct"] for v in flat.values())),
             len(flat), slower, n_p, slower_p), ""]
    body = []
    for w in fl.WIDTHS:
        for k in ks:
            v, o, v1 = flat[(w, k)], by[(w, k)], flat[(w, 1)]
            body.append([w, kzh(k, stages), f(v["area_um2"]), f(v["crit_delay_ns"], 4), f(v["delay_per_stage_ns"], 4),
                         f(v["area_time_um2_ns"], 0),
                         f(v["area_um2"] / v1["area_um2"], 3), f(v["crit_delay_ns"] / v1["crit_delay_ns"], 3),
                         f(v["area_time_um2_ns"] / v1["area_time_um2_ns"], 3),
                         f(o["area_time_vs_k1"], 3)])
    L += [table(["W", "切法", "面積(攤平,µm²)", "關鍵路徑延遲(攤平,ns)", "每級延遲(攤平,ns)", "面積時間乘積(攤平,µm²·ns)",
                 "面積 / k=1(攤平)", "延遲 / k=1(攤平)", "面積時間乘積 / k=1(攤平)", "面積時間乘積 / k=1(正式)"], body), "",
          "兩種合成方式下各項結論的對照(由腳本依數據判斷):", "",
          table(["結論", "正式結果(保留比較器邊界)", "完全攤平"],
                [["面積時間乘積隨 k 的走向", per_w(t_atp), per_w(t_atp_f)],
                 ["面積隨 k 的走向", per_w(t_area), per_w(t_area_f)],
                 ["每級延遲隨 k 的走向", per_w(t_ps), per_w(t_ps_f)],
                 ["W = %d 時延遲相對於 k = 1 的倍數(k = 2、3、%d)" % (fl.MAIN_W, stages),
                  "、".join(f(by[(fl.MAIN_W, k)]["delay_vs_k1"], 3) for k in ks[1:]),
                  "、".join(f(flat[(fl.MAIN_W, k)]["crit_delay_ns"] / flat[(fl.MAIN_W, 1)]["crit_delay_ns"], 3) for k in ks[1:])]]), ""]
    concl = []
    if same_all(t_atp, "up") and same_all(t_atp_f, "up"):
        concl.append("面積時間乘積在三種位元寬度、兩種合成方式下都隨 k 增加而上升:k = 1 最小,不切最大。")
    else:
        concl.append("面積時間乘積的排序在兩種合成方式下並不一致,見上表。")
    if same_all(t_area, "down") and same_all(t_area_f, "down"):
        concl.append("面積在兩種合成方式下都隨 k 增加而單調下降。")
    else:
        concl.append("「面積隨 k 增加而單調下降」不是在每種位元寬度、兩種合成方式下都成立,見上表。")
    if t_ps == t_ps_f:
        concl.append("每級延遲隨 k 的走向在兩種合成方式下相同。")
    else:
        concl.append("**每級延遲隨 k 的走向在兩種合成方式下不同**,所以「切得越細每級越快/越慢」這類說法不能從這組數據得出;"
                     "延遲相對於 k = 1 的倍數也隨合成方式改變。")
    L += ["- " + c for c in concl]

    # ---- sensitivity to the register overhead ----------------------------------------
    L += ["", "## 結論對暫存器時序開銷有多敏感", "",
          "ABC 的延遲不含正反器的 clk→Q 與 setup 時間。實際時脈週期是「關鍵路徑延遲 + 每週期固定開銷 t」,"
          "t 對切得細的組態比較不利。下表列出 t 要多大,k = 1 的面積時間乘積才會被另一種切法追平"
          "(由 A₁·(d₁ + t) = A₂·(d₂ + t) 解出;括號內是 t 相對於 k = 1 關鍵路徑延遲的倍數;本流程沒有量測 t)。", ""]
    body = []
    for label, src in (("正式", by), ("攤平", flat)):
        for w in fl.WIDTHS:
            a = src[(w, 1)]
            cells = ["W = %d(%s)" % (w, label)]
            for k in ks[1:]:
                kind, t = breakeven(a, src[(w, k)])
                cells.append({"never": "不會追平", "already": "t = 0 時已不如它"}.get(kind)
                             or "%s ns(%s 倍)" % (f(t, 2), f(t / a["crit_delay_ns"], 1)))
            body.append(cells)
    L += [table(["", "對 k = 2", "對 k = 3", "對不切(k = %d)" % stages], body), "",
          "## 解讀這些數字時要保留的地方", "",
          "- 延遲是 ABC 以元件庫查表算出的最長組合路徑,不含 clk→Q、setup、繞線與時脈偏移;上一節的敏感度表就是為此而列。",
          "- 暫存器邊界的驅動與負載是固定的假設值(每個暫存器輸出視為由 `BUF_X1` 驅動,每個暫存器輸入視為 3.898 fF 的負載),不是 `DFF_X1` 的實際特性;見 [metrics.md](metrics.md)。",
          "- 面積是標準元件面積總和,不含繞線與時脈樹。",
          "- 面積與延遲的絕對值、以及延遲的相對倍數,都隨合成方式改變(見上面攤平的對照)。",
          "- 只做了 N = 8;k 只有 1、2、3 與不切四個點;沒有做 retiming。",
          "", "資料:`results/granularity.csv`(正式結果)、`arch/*/results/flow_check.csv`(攤平對照)。", ""]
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
