#!/usr/bin/env python3
"""Data-flow graphs (DFG) of the N = 8 bitonic sorting network,
a cross-architecture overview of the transformations used in the repository.

One node per compare-and-exchange (CAE) operation, one edge per wire segment
between two operations, and the number of delays w(e) drawn on every edge
(a box marked D).  This is the algorithm-level graph of the course; the
per-architecture figures arch/*/docs/dfg_*.png and block_*.png show the
hardware blocks instead.  Three figures, written to docs/dfg/ as PNG and SVG:

  dfg_base_N8        fully parallel baseline (arch/parallel): w = 1 on the
                     input and output edges, w = 0 inside the network
  dfg_pipelined_N8   the cutsets used by cutset pipelining (arch/pipelined)
  dfg_folded_A2_N8   the folding sets of the stage-folded design (arch/folded
                     A2): the CAE drawn in one colour share one hardware unit

The figures are derived from the network definition below (the same
numbering as common/rtl/bitonic_net.v and common/model/bitonic_ref.py), not
drawn by hand.

    python3 analysis/dfg.py            (or env/run.sh python3 analysis/dfg.py)
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "docs", "dfg")

N = 8
LOGN = 3
STAGES = [(p, q) for p in range(1, LOGN + 1) for q in range(p - 1, -1, -1)]
S = len(STAGES)                       # 6 stages
HALF = N // 2                         # 4 CAE per stage

# drawing geometry
XS = 2.2                              # horizontal distance between stages
X_IN, X_OUT = 0.0, XS * (S + 1)
R_NODE = 0.40

# colours of the repository's figures: common/flow/diagram.py (blocks,
# registers) and analysis/granularity.py (ink, accents)
INK = "#191919"
INK2 = "#666666"
C_EDGE = "#333333"                 # diagram.py C_EDGE
C_ASC = "#ffffff"                  # diagram.py C_BLOCK
C_DESC = "#eeeeee"                 # diagram.py C_CTRL
C_REG = "#d9e8f7"                  # diagram.py C_REG
C_REG_EDGE = "#2f5d8a"             # diagram.py C_REG_EDGE
C_ACCENT = "#f47230"               # granularity.py: compare logic
C_CUT = "#257de0"                  # granularity.py: W = 16 / registers
FOLD_COLORS = ["#cfe3fb", "#fde0cf", "#c8f0e6", "#fdf1cf"]   # light tints of the same hues


def pair(stage, k):
    """Wires (lo, hi) of the k-th CAE of a stage (1-based), and its direction."""
    p, q = STAGES[stage - 1]
    d = 1 << q
    lo = ((k >> q) << (q + 1)) | (k & (d - 1))
    ascend = ((lo >> p) & 1) == 0
    return lo, lo + d, ascend


def node_xy(stage, k):
    lo, hi, _ = pair(stage, k)
    return XS * stage, -(lo + hi) / 2.0


def consumer(stage, wire):
    """CAE index of the given stage that reads the wire."""
    for k in range(HALF):
        lo, hi, _ = pair(stage, k)
        if wire in (lo, hi):
            return k
    raise ValueError(wire)


def edges():
    """All DFG edges as (src, dst, wire); src/dst are ('in', i), ('out', i)
    or (stage, k)."""
    out = []
    for i in range(N):
        out.append((("in", i), (1, consumer(1, i)), i))
    for s in range(1, S):
        for k in range(HALF):
            lo, hi, _ = pair(s, k)
            for w in (lo, hi):
                out.append(((s, k), (s + 1, consumer(s + 1, w)), w))
    for k in range(HALF):
        lo, hi, _ = pair(S, k)
        for w in (lo, hi):
            out.append(((S, k), ("out", w), w))
    return out


def xy(v):
    if v[0] == "in":
        return X_IN, -float(v[1])
    if v[0] == "out":
        return X_OUT, -float(v[1])
    return node_xy(*v)


def stage_of(v):
    if v[0] == "in":
        return 0
    if v[0] == "out":
        return S + 1
    return v[0]


def draw(ax, title, subtitle, delay_after, node_fill=None, node_note=None,
         cut_lines=(), notes=(), critical=()):
    """delay_after: set of boundary indices b (0 = between the inputs and
    stage 1, S = between stage 6 and the outputs) whose edges carry w = 1."""
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=24)
    ax.text(0.0, 1.015, subtitle, transform=ax.transAxes, fontsize=9.5,
            color=INK2, va="bottom")

    # edges with their delays
    for src, dst, wire in edges():
        (x0, y0), (x1, y1) = xy(src), xy(dst)
        b = stage_of(src)
        hot = b in critical
        ax.annotate("", xy=(x1 - (R_NODE if dst[0] != "out" else 0.05), y1),
                    xytext=(x0 + (R_NODE if src[0] != "in" else 0.05), y0),
                    arrowprops=dict(arrowstyle="-|>", lw=1.5 if hot else 0.8,
                                    color=C_ACCENT if hot else C_EDGE,
                                    shrinkA=0, shrinkB=0, mutation_scale=8))
        if b in delay_after:
            t = 0.5
            mx, my = x0 + t * (x1 - x0), y0 + t * (y1 - y0)
            ax.add_patch(FancyBboxPatch((mx - 0.17, my - 0.15), 0.34, 0.30,
                                        boxstyle="square,pad=0", fc=C_REG,
                                        ec=C_REG_EDGE, lw=1.2, zorder=4))
            ax.text(mx, my, "D", ha="center", va="center", color=C_REG_EDGE,
                    fontsize=7, fontweight="bold", zorder=5)

    # cutset lines
    for b, label in cut_lines:
        x = XS * b + XS / 2.0
        ax.plot([x, x], [0.75, -N + 0.25], ls="--", lw=1.2, color=C_CUT, zorder=1)
        ax.text(x, 0.95, label, ha="center", va="bottom", fontsize=8.5,
                color=C_CUT)

    # input and output terminals
    for i in range(N):
        ax.text(X_IN - 0.15, -i, "x%d" % i, ha="right", va="center", fontsize=9, color=INK)
        ax.text(X_OUT + 0.15, -i, "y%d" % i, ha="left", va="center", fontsize=9, color=INK)

    # CAE nodes
    for s in range(1, S + 1):
        for k in range(HALF):
            x, y = node_xy(s, k)
            _, _, asc = pair(s, k)
            fc = node_fill(s, k) if node_fill else (C_ASC if asc else C_DESC)
            ax.add_patch(Circle((x, y), R_NODE, fc=fc, ec=C_EDGE, lw=1.2,
                                zorder=6))
            txt = node_note(s, k) if node_note else None
            ax.text(x, y + (0.13 if txt else 0.02), "↑" if asc else "↓",
                    ha="center", va="center", fontsize=10 if txt else 11, color=INK, zorder=7)
            if txt:
                ax.text(x, y - 0.15, txt, ha="center", va="center",
                        fontsize=6.5, color=INK, zorder=7)
        p, q = STAGES[s - 1]
        ax.text(XS * s, -N + 0.05, "S%d\n(p=%d, q=%d)" % (s, p, q),
                ha="center", va="top", fontsize=8.5, color=INK2)

    for i, line in enumerate(notes):
        ax.text(0.0, -0.06 - 0.055 * i, line, transform=ax.transAxes,
                fontsize=8.5, va="top", color=INK2)

    ax.set_xlim(X_IN - 0.9, X_OUT + 0.9)
    ax.set_ylim(-N - 0.9, 1.6)
    ax.set_aspect("equal")
    ax.axis("off")


LEGEND = ("Node = one CAE operation (↑ smaller value to the lower wire "
          "number, ↓ the reverse); D = one delay (register) on that edge, "
          "w(e) = number of D.")


def save(fig, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    for ext in ("png", "svg"):
        path = os.path.join(OUT_DIR, "%s.%s" % (name, ext))
        fig.savefig(path, dpi=160 if ext == "png" else None, facecolor="white",
                    bbox_inches="tight", metadata={"Date": None} if ext == "svg" else None)
    plt.close(fig)
    print("wrote docs/dfg/%s.png, .svg" % name)


def figure():
    return plt.subplots(figsize=(12.5, 7.6))


def main():
    matplotlib.rcParams["svg.hashsalt"] = "bitonic"     # same file on every run
    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["font.family"] = "DejaVu Sans"

    # 1. baseline
    fig, ax = figure()
    draw(ax, "DFG of the fully parallel baseline (N = 8, arch/parallel)",
         "24 CAE nodes in S = 6 stages; w = 1 on the input edges and on the "
         "output edges, w = 0 inside the network",
         delay_after={0, S}, critical=set(range(1, S)),
         notes=[LEGEND,
                "Critical path (red): from the input row through all 6 stages to "
                "the output row = 6 CAE.  No loop, so the iteration bound "
                "T∞ = 0: any cutset may be pipelined."])
    save(fig, "dfg_base_N8")

    # 2. pipelining cutsets
    fig, ax = figure()
    cuts = [(1, "k=1"), (2, "k=1, 2"), (3, "k=1, 3"), (4, "k=1, 2"), (5, "k=1")]
    draw(ax, "Cutset pipelining of the bitonic DFG (arch/pipelined)",
         "Every dashed line cuts all N edges in the same direction (a feed-forward "
         "cutset); pipelining with interval k adds one D on each edge of the "
         "cutsets marked k",
         delay_after={0, S}, cut_lines=cuts,
         notes=[LEGEND,
                "k = 1: 5 extra rows, 1 CAE between registers;  k = 2: 2 extra "
                "rows, 2 CAE;  k = 3: 1 extra row, 3 CAE.  The input and output "
                "rows (D) are present in every variant."])
    save(fig, "dfg_pipelined_N8")

    # 3. folding sets of A2
    fig, ax = figure()
    draw(ax, "Folding sets of the stage-folded design (arch/folded A2, N_fold = 6)",
         "Colour = hardware CAE m that executes the node (folding set "
         "{S1 pair m, …, S6 pair m}); node of stage s runs at time unit "
         "u = s − 1",
         delay_after={0, S}, node_fill=lambda s, k: FOLD_COLORS[k],
         node_note=lambda s, k: "m%d|%d" % (k, s - 1),
         notes=[LEGEND,
                "Folding equation for every edge S_s → S_s+1:  "
                "D_F = N·w(e) − P_U + v − u = 6·0 − 0 + s "
                "− (s − 1) = 1 ≥ 0, so no retiming is needed and one "
                "row of N registers holds every value."])
    save(fig, "dfg_folded_A2_N8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
