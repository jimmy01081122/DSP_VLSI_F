"""Architecture description read by the flow scripts (common/flow/*.py).

Appendix (Category 1): Insertion sorting network (Knuth TAOCP Vol. 3, Sec. 5.3.4):
  - comb (I0): fully parallel combinational insertion network (28 CAEs, 13 stages)
  - pipe (I1): stage-pipelined insertion network (28 CAEs, 13 stages, 14 reg rows)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "model"))
import insertion_ref as iref  # noqa: E402

NAME = "insertion_net"
TITLE = "Insertion sorting network (I0 parallel, I1 pipelined)"
TITLE_ZH = "插入排序網路對照組（I0 全平行、I1 逐級管線）"
CATEGORY = 1

TOP = "insertion_net_top"
RTL = [
    "common/rtl/cmp_gt.v",
    "common/rtl/cae.v",
    "arch/insertion_net/rtl/insertion_net_top.v",
]

ADAPTER = "arch/insertion_net/tb/dut_adapter.sv"
TB = "arch/insertion_net/tb/tb_ins_sorter.sv"
TB_TOP = "tb_ins_sorter"
GOLDEN_TRACE = iref.net_trace(iref.GOLDEN_IN)

VARIANTS = [
    {"id": "comb", "title": "I0: combinational insertion network (28 CAEs, 13 stages)",
     "title_zh": "I0 全平行插入排序網路（28 CAE，13 級）",
     "top_params": {"PIPE_EVERY": 0}, "tb_p": 0},
    {"id": "pipe", "title": "I1: stage-pipelined insertion network (28 CAEs, 13 stages)",
     "title_zh": "I1 逐級管線插入排序網路（28 CAE，13 級）",
     "top_params": {"PIPE_EVERY": 1}, "tb_p": 1},
]

DIAGRAM_BLOCKS = ["cae"]

LINT_WAIVERS = []


def theory(n, w, variant):
    """Expected values for the 2N-3 stage insertion sorting network."""
    s = 2 * n - 3
    caes = n * (n - 1) // 2
    pipe = variant["top_params"]["PIPE_EVERY"]
    rows = 2 if pipe == 0 else (1 + s)
    return {
        "cae": caes,
        "ff_bits": rows * (n * w + 1),
        "latency_cycles": rows,
        "cycles_per_set": 1,
        "flushed_per_reset": 1 if pipe == 0 else min(12, s),
        "path_stages": s if pipe == 0 else 1,
        "formula": {
            "cae": "N(N−1)/2 (= 28)",
            "ff_bits": "2·(N·W + 1)" if pipe == 0 else "(2N − 2)·(N·W + 1)",
            "latency_cycles": "2" if pipe == 0 else "2N − 2 (= 14)",
            "cycles_per_set": "1",
            "path_stages": "2N − 3 (= 13)" if pipe == 0 else "1",
        },
    }
