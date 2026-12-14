"""Architecture description read by the flow scripts (common/flow/*.py).

Fully parallel bitonic sorting network -- the baseline of the project.
All S = n(n+1)/2 stages (n = log2 N) are combinational, between an input
register row and an output register row.
"""
NAME = "parallel"
TITLE = "Fully parallel (baseline)"
TITLE_ZH = "全平行組合電路(基準)"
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
ADAPTER = "arch/parallel/tb/dut_adapter.sv"

# One entry per configuration that is simulated and synthesised.
#   top_params : parameters of TOP in addition to N and W (synthesis, lint)
#   tb_p       : value of the testbench parameter P handed to dut_adapter
VARIANTS = [
    {"id": "base", "title": "combinational network", "title_zh": "組合電路",
     "top_params": {"PIPE_EVERY": 0}, "tb_p": 0},
]

# Modules drawn as one block in the block diagram.
DIAGRAM_BLOCKS = ["bitonic_stage"]

# Lint messages that are expected, with the reason (regular expressions).
LINT_WAIVERS = [
    (r"UNUSEDSIGNAL.*bitonic_net\.v.*Signal is not used: '(clk|rst)'",
     "PIPE_EVERY = 0 builds no register inside bitonic_net"),
]


def stages(n):
    logn = n.bit_length() - 1
    return logn * (logn + 1) // 2


def theory(n, w, variant):
    """Expected values, from the structure of the architecture."""
    s = stages(n)
    return {
        "cae": s * n // 2,                 # N/2 elements in each of S stages
        "ff_bits": 2 * (n * w + 1),        # input row + output row, data + valid
        "latency_cycles": 2,               # input register, output register
        "cycles_per_set": 1,               # a new set every cycle
        "flushed_per_reset": 1,            # sets inside the design: latency - 1
        "path_stages": s,                  # CAE stages between two registers
        "formula": {
            "cae": "S·N/2",
            "ff_bits": "2·(N·W + 1)",
            "latency_cycles": "2",
            "cycles_per_set": "1",
            "path_stages": "S",
        },
    }
