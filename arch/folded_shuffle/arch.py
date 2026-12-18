"""Architecture description read by the flow scripts (common/flow/*.py).

Shuffle-folded bitonic sorter (category 2, extension of arch/folded):
  - ps (A2s): N/2 physical CAE like A2, but connected to the work register
    through a fixed perfect shuffle (H. S. Stone, 1971) instead of the per-stage
    operand and write-back multiplexers of A2.  log2(N)^2 steps per set (N = 8:
    9) instead of S = log2(N)(log2(N)+1)/2 (6): the steps that only rotate the
    addresses run with the CAE disabled.
"""
NAME = "folded_shuffle"
TITLE = "Shuffle-folded bitonic sorter (A2s, perfect-shuffle wiring)"
TITLE_ZH = "Perfect shuffle 摺疊架構（A2s，固定洗牌接線）"
CATEGORY = 2

TOP = "bitonic_shuffle_fold_top"
RTL = [
    "common/rtl/cmp_gt.v",
    "arch/folded_shuffle/rtl/cae_en.v",
    "arch/folded_shuffle/rtl/bitonic_shuffle_fold_top.v",
]

ADAPTER = "arch/folded_shuffle/tb/dut_adapter.sv"

VARIANTS = [
    {"id": "ps", "title": "A2s: N/2 CAEs on a perfect shuffle (F = log2(N)^2)",
     "title_zh": "A2s 洗牌摺疊（4 CAE，F = 9）",
     "top_params": {}, "tb_p": 0},
]

DIAGRAM_BLOCKS = ["cae_en"]
DIAGRAM_ALIGN_REGISTERS = False

LINT_WAIVERS = []


def theory(n, w, variant):
    """Expected values, derived from the structure of bitonic_shuffle_fold_top."""
    logn = n.bit_length() - 1
    f = logn * logn                         # shuffle steps per set
    cb = (f - 1).bit_length()               # step counter bits
    ctrl_ff = 3 + cb                        # in_q_v, busy, out_v, j_cnt
    return {
        "cae": n // 2,
        "ff_bits": 2 * n * w + ctrl_ff,     # in_q and r rows + control
        "latency_cycles": 1 + f,
        "cycles_per_set": f,
        "flushed_per_reset": 1,
        "path_stages": 1,
        "formula": {
            "cae": "N/2",
            "ff_bits": "2·N·W + %d" % ctrl_ff,
            "latency_cycles": "1 + (log2 N)² (= %d)" % (1 + f),
            "cycles_per_set": "(log2 N)² (= %d)" % f,
            "path_stages": "1",
        },
    }
