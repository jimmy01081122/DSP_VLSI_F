"""Architecture description read by the flow scripts (common/flow/*.py).

Pipelined bitonic sorting network: a register row after every k-th stage
(cutset pipelining).  k = 1 is the stage-pipelined network; k = 2 and k = 3
are the coarser cuts of the pipeline granularity analysis.
"""
NAME = "pipelined"
TITLE = "Pipelined (register row every k stages)"
TITLE_ZH = "管線化(每 k 級一排暫存器)"
CATEGORY = 1

# Synthesizable sources, in compile order, relative to the repository root.
TOP = "bitonic_sorter_top"
RTL = [
    "common/rtl/cmp_gt.v",
    "common/rtl/cae.v",
    "common/rtl/bitonic_stage.v",
    "common/rtl/bitonic_net.v",
    "common/rtl/bitonic_sorter_top.v",
]

# Testbench adapter (module dut_adapter), simulation only.
ADAPTER = "arch/pipelined/tb/dut_adapter.sv"

# One entry per configuration that is simulated and synthesised.
#   top_params : parameters of TOP in addition to N and W (synthesis, lint)
#   tb_p       : value of the testbench parameter P handed to dut_adapter
VARIANTS = [
    {"id": "k1", "title": "register row after every stage",
     "title_zh": "逐級管線化", "top_params": {"PIPE_EVERY": 1}, "tb_p": 1},
    {"id": "k2", "title": "register row after every 2nd stage",
     "title_zh": "每 2 級管線化", "top_params": {"PIPE_EVERY": 2}, "tb_p": 2},
    {"id": "k3", "title": "register row after every 3rd stage",
     "title_zh": "每 3 級管線化", "top_params": {"PIPE_EVERY": 3}, "tb_p": 3},
]

# Modules drawn as one block in the block diagram.
DIAGRAM_BLOCKS = ["bitonic_stage"]

# Lint messages that are expected, with the reason (regular expressions).
LINT_WAIVERS = []


def stages(n):
    logn = n.bit_length() - 1
    return logn * (logn + 1) // 2


def theory(n, w, variant):
    """Expected values, from the structure of the architecture."""
    s = stages(n)
    k = variant["top_params"]["PIPE_EVERY"]
    rows = -(-s // k)                      # register rows inside the network
    return {
        "cae": s * n // 2,                 # N/2 elements in each of S stages
        "ff_bits": (1 + rows) * (n * w + 1),   # input row + rows, data + valid
        "latency_cycles": 1 + rows,
        "cycles_per_set": 1,               # a new set every cycle
        "flushed_per_reset": rows,         # sets inside the design: latency - 1
        "path_stages": min(k, s),          # CAE stages between two registers
        "formula": {
            "cae": "S·N/2",
            "ff_bits": "(1 + ⌈S/k⌉)·(N·W + 1)",
            "latency_cycles": "1 + ⌈S/k⌉",
            "cycles_per_set": "1",
            "path_stages": "k",
        },
    }
