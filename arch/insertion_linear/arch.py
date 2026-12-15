"""Architecture description read by the flow scripts (common/flow/*.py).

Appendix (Category 1): Linear shift-register insertion sorter (I2):
  - linear (I2): O(N) linear insertion sorter, 7 parallel comparators,
                 1 element/cycle, 8 cycles/set, 9 cycles set-level latency.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "insertion_net", "model"))
import insertion_ref as iref  # noqa: E402

NAME = "insertion_linear"
TITLE = "Linear shift-register insertion sorter (I2, 1 elem/cycle)"
TITLE_ZH = "線性位移暫存器插入排序器對照組（I2，每週期 1 筆）"
CATEGORY = 1

TOP = "insertion_linear_top"
RTL = [
    "common/rtl/cmp_gt.v",
    "arch/insertion_linear/rtl/insertion_linear_top.v",
]

ADAPTER = "arch/insertion_linear/tb/dut_adapter.sv"
TB = "arch/insertion_net/tb/tb_ins_sorter.sv"
TB_TOP = "tb_ins_sorter"
GOLDEN_TRACE = iref.linear_trace(iref.GOLDEN_IN)

VARIANTS = [
    {"id": "linear", "title": "I2: linear insertion sorter (7 comparators, 1 elem/cyc)",
     "title_zh": "I2 線性插入排序器（7 比較器，每週期 1 筆）",
     "top_params": {}, "tb_p": 2},
]

DIAGRAM_BLOCKS = ["cmp_gt"]
DIAGRAM_ALIGN_REGISTERS = False

LINT_WAIVERS = []


def theory(n, w, variant):
    """Expected values for the O(N) linear shift-register insertion sorter."""
    return {
        "cae": n - 1,
        "ff_bits": (n + 1) * w + 5,   # in_q (W) + r (N*W) + in_q_v + out_v + cnt[2:0]
        "latency_cycles": n + 1,      # first beat accepted -> out_valid
        "cycles_per_set": n,
        "flushed_per_reset": 1,
        "path_stages": 1,
        "formula": {
            "cae": "N − 1 (= 7)",
            "ff_bits": "(N + 1)·W + 5",
            "latency_cycles": "N + 1 (= 9)",
            "cycles_per_set": "N (= 8)",
            "path_stages": "1",
        },
    }
