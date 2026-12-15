"""Architecture description read by the flow scripts (common/flow/*.py).

Streaming bitonic sorting network (Category 3):
  - l2 (A4): 2 elements/cycle, 1 CAE per stage (6 CAEs total), T = 4 beats/set,
             lifetime-minimized reorder buffers (14 W-bit buffer registers).
"""
NAME = "streaming"
TITLE = "Streaming bitonic sorter (A4, 2 elements/cycle)"
TITLE_ZH = "串流架構（A4，每週期 2 筆）"
CATEGORY = 3

TOP = "bitonic_stream_N8_L2"
RTL = [
    "common/rtl/cmp_gt.v",
    "common/rtl/cae.v",
    "common/rtl/cae_dir.v",
    "arch/streaming/rtl/bitonic_stream_N8_L2.v",
]

ADAPTER = "arch/streaming/tb/dut_adapter.sv"

VARIANTS = [
    {"id": "l2", "title": "A4: streaming 2 elem/cyc (6 CAEs, T = 4)",
     "title_zh": "A4 串流（每週期 2 筆，6 CAE，T = 4）",
     "top_params": {}, "tb_p": 2},
]

DIAGRAM_BLOCKS = ["cae", "cae_dir"]
DIAGRAM_ALIGN_REGISTERS = False

LINT_WAIVERS = []


def theory(n, w, variant):
    """Expected values from arch/streaming/model/gen_stream.py (N = 8, LANES = 2)."""
    # 7 register rows * 2 lanes = 14 W-bit regs + 14 buffer regs = 28 W-bit data regs
    # plus ph (2 bits) + valid shift register v (14 bits) = 16 control FFs
    return {
        "cae": 6,
        "ff_bits": 28 * w + 16,
        "latency_cycles": 17,       # 14 beat latency + (4 - 1) serialization beats
        "cycles_per_set": 4,
        "flushed_per_reset": None,  # depends on phase alignment at rst
        "path_stages": 1,
        "formula": {
            "cae": "S·(L/2) = 6",
            "ff_bits": "(14 + 14)·W + 16",
            "latency_cycles": "14 + T − 1 = 17",
            "cycles_per_set": "T = N/L = 4",
            "path_stages": "1",
        },
    }
