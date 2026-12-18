"""Folding analysis (category 2): the fully parallel network, the folded
sorters with 4 (A2), 2 (A2h) and 1 (A3) physical CAE, and the shuffle-folded
sorter A2s (4 CAE on a fixed perfect-shuffle wiring), from the same flow and
the same N = 8.

    python3 analysis/folding.py

Reads   arch/parallel/results/metrics.csv, arch/folded/results/metrics.csv,
        arch/folded_shuffle/results/metrics.csv
        (written by common/flow/metrics.py -- nothing is measured here)
Writes  docs/fig/folding_tradeoff.svg/.png
        docs/fig/folding_area_W16.svg/.png

The figures use the style of analysis/granularity.py (same colours, axes and
fonts); its helpers are imported from there.  The discussion is in
docs/folding.md.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common", "flow"))
sys.path.insert(0, HERE)
import flowlib as fl          # noqa: E402  (also changes to the repository root)
import granularity as g       # noqa: E402  (style helpers and colours)

# (arch, variant, label), ordered by cycles per set (folding factor)
DESIGNS = [("parallel", "base", "parallel"),
           ("folded", "stage_folded", "A2"),
           ("folded_shuffle", "ps", "A2s"),
           ("folded", "half_folded", "A2h"),
           ("folded", "sequential", "A3")]


def load():
    out = []
    for name in ("parallel", "folded", "folded_shuffle"):
        arch = fl.load_arch(name)
        path = os.path.join(fl.results_dir(arch), "metrics.csv")
        if not os.path.isfile(path):
            sys.exit("ERROR: %s not found -- run common/flow/metrics.py first" % path)
        for r in csv.DictReader(open(path)):
            if r["sim_status"] != "PASS" or r["synth_status"] != "PASS":
                sys.exit("ERROR: %s %s W=%s is not PASS in %s" % (name, r["variant"], r["w"], path))
            out.append({
                "arch": name, "variant": r["variant"], "w": int(r["w"]),
                "cae": int(r["cae_actual"]), "cps": int(r["cycles_per_set_actual"]),
                "area_um2": g.num(r["area_um2"]),
                "area_reg_um2": g.num(r["area_reg_um2"]), "area_cmp_um2": g.num(r["area_cmp_um2"]),
                "area_mux_ctrl_um2": g.num(r["area_mux_ctrl_um2"]),
                "crit_delay_ns": g.num(r["crit_delay_ns"]),
                "area_time_um2_ns": g.num(r["area_time_um2_ns"]),
            })
    return out


def get(rows, arch, variant, w):
    return [r for r in rows if r["arch"] == arch and r["variant"] == variant and r["w"] == w][0]


def fig_tradeoff(rows, stem):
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
    xs = list(range(len(DESIGNS)))
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.2), dpi=110)
    for ax, (col, title) in zip(axes, panels):
        g.style(ax)
        ax.grid(axis="y", color=g.GRID, linewidth=0.8)
        top = max(get(rows, a, v, w)[col] for a, v, _ in DESIGNS for w in g.RAMP)
        ends = {}
        for w in sorted(g.RAMP):
            pts = [(x, get(rows, a, v, w)[col]) for x, (a, v, _) in zip(xs, DESIGNS)]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=g.RAMP[w], linewidth=2,
                    marker="o", markersize=8.5, markeredgecolor="white", markeredgewidth=2,
                    solid_capstyle="round", solid_joinstyle="round", zorder=3)
            ends[w] = pts[-1]
        # end labels, pushed apart where the lines end close together
        gap, last = 0.075 * top, None
        for w in sorted(ends, key=lambda k: ends[k][1]):
            x, y = ends[w]
            ly = y if last is None else max(y, last + gap)
            ax.annotate("W = %d" % w, (x, y), xytext=(x + 0.12, ly), textcoords="data",
                        va="center", ha="left", fontsize=9.5, color=g.INK)
            last = ly
        ax.set_xlim(-0.4, len(DESIGNS) - 1 + 1.0)
        ax.set_ylim(0, top * 1.08)
        ax.yaxis.set_major_formatter(FuncFormatter(g.ticks))
        ax.set_xticks(xs)
        w16 = [get(rows, a, v, 16) for a, v, _ in DESIGNS]
        ax.set_xticklabels(["%s\n%d CAE\nF = %d" % (lab, r["cae"], r["cps"])
                            for (_, _, lab), r in zip(DESIGNS, w16)], fontsize=8.5)
        ax.set_title(title, fontsize=10.5, color=g.INK, loc="left", pad=10)
        ax.set_xlabel("design: physical CAE, folding factor F (cycles per set)", fontsize=9.5, color=g.INK2)
    fig.suptitle("Folding, bitonic network N = %d: the perfect-shuffle wiring (A2s) is smaller than A3 "
                 "and 3.3× faster" % fl.N, fontsize=12, color=g.INK, x=0.012, ha="left")
    fig.text(0.012, 0.012, "Yosys + ABC, Nangate 45 nm typical. Delay: longest combinational path from ABC "
             "(no clk-to-Q, setup or wiring). F = 1 is the fully parallel network; A2s: A2 with a fixed perfect-shuffle wiring.",
             fontsize=8.5, color=g.INK2, ha="left")
    fig.tight_layout(rect=(0, 0.045, 1, 0.94), w_pad=2.2)
    fig.savefig(stem + ".svg", facecolor="white", metadata={"Date": None})
    fig.savefig(stem + ".png", facecolor="white", dpi=160)
    plt.close(fig)


def fig_area(rows, w, stem):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["svg.hashsalt"] = "bitonic"        # same file on every run
    sel = [(lab, get(rows, a, v, w)) for a, v, lab in DESIGNS]
    fig, ax = plt.subplots(figsize=(9.4, 3.7), dpi=110)
    g.style(ax)
    ax.grid(axis="x", color=g.GRID, linewidth=0.8)
    ys = list(range(len(sel)))[::-1]
    big = max(r["area_um2"] for _, r in sel)
    for y, (_, r) in zip(ys, sel):
        left = 0.0
        for col, _, colour in g.PARTS:
            v = r[col]
            ax.barh(y, v, left=left, height=0.42, color=colour, edgecolor="white", linewidth=2, zorder=3)
            if v > 0.07 * big:                                    # label only where it fits
                ax.text(left + v / 2, y, "%.0f" % v, ha="center", va="center", fontsize=8.5,
                        color="white" if colour == "#257de0" else g.INK, zorder=4)
            left += v
        ax.text(left + big * 0.012, y, "%.0f µm²" % r["area_um2"], ha="left", va="center",
                fontsize=9.5, color=g.INK)
    ax.set_yticks(ys)
    ax.set_yticklabels(["%s  (%d CAE)" % (lab, r["cae"]) for lab, r in sel], fontsize=9.5, color=g.INK)
    ax.set_xlim(0, big * 1.16)
    ax.xaxis.set_major_formatter(FuncFormatter(g.ticks))
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.6, len(sel) - 0.4)
    ax.set_xlabel("cell area (µm²)", fontsize=9.5, color=g.INK2)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in g.PARTS]
    ax.legend(handles, [n for _, n, _ in g.PARTS], loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3,
              frameon=False, fontsize=9.5, labelcolor=g.INK, handlelength=1.1, handleheight=1.0,
              columnspacing=2.2)
    fig.suptitle("Where the area goes, N = %d, W = %d: A2s keeps the CAE and registers of A2, "
                 "not its MUX" % (fl.N, w),
                 fontsize=12, color=g.INK, x=0.012, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(stem + ".svg", facecolor="white", metadata={"Date": None})
    fig.savefig(stem + ".png", facecolor="white", dpi=160)
    plt.close(fig)


def main():
    rows = load()
    os.makedirs(os.path.join("docs", "fig"), exist_ok=True)
    fig_tradeoff(rows, os.path.join("docs", "fig", "folding_tradeoff"))
    fig_area(rows, 16, os.path.join("docs", "fig", "folding_area_W16"))
    print("wrote docs/fig/folding_tradeoff.svg/.png, docs/fig/folding_area_W16.svg/.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
