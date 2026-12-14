"""Architecture description read by the flow scripts (common/flow/*.py).

How to use this template: see arch/_template/README.md.
Copy the directory to arch/<name>/ and edit every line marked TODO.
"""
NAME = "_template"             # TODO: must be the directory name
TITLE = "TODO: one-line English title (used in the diagrams)"
TITLE_ZH = "TODO:中文名稱(用在報告的標題)"
CATEGORY = 0                   # TODO: category number of the work plan (1-4)

# Synthesizable sources, in compile order, relative to the repository root.
# Reuse the shared modules of common/rtl/ where they fit; put new RTL in
# arch/<name>/rtl/.  Every compare-and-exchange element must instantiate
# cmp_gt (directly, or through cae / cae_dir): the flow counts the cmp_gt
# instances of the synthesised netlist to get the CAE count, and uses them
# to split the area.
TOP = "TODO_top_module"
RTL = [
    "common/rtl/cmp_gt.v",
    "common/rtl/cae_dir.v",
    # "arch/<name>/rtl/<file>.v",
]

# Testbench adapter (module dut_adapter), simulation only.
ADAPTER = "arch/_template/tb/dut_adapter.sv"   # TODO: arch/<name>/tb/dut_adapter.sv

# One entry per configuration that is simulated and synthesised (every entry
# is run for W = 8, 16 and 32).
#   id         : short name, used in file names and in the result files
#   title      : English, for the diagram;  title_zh: for the reports
#   top_params : parameters of TOP in addition to N and W (synthesis, lint)
#   tb_p       : value of the testbench parameter P handed to dut_adapter
VARIANTS = [
    {"id": "base", "title": "TODO", "title_zh": "TODO", "top_params": {}, "tb_p": 0},
]

# Modules drawn as one block in the block diagram (everything else is
# flattened; registers are always drawn).
DIAGRAM_BLOCKS = []
# Optional: {"module name": function(instance_name, parameters) -> label}
# DIAGRAM_LABELS = {}
# Optional: set to False if aligning the register rows does not suit a
# design with feedback.
# DIAGRAM_ALIGN_REGISTERS = True

# Lint messages that are expected: (regular expression, reason).
LINT_WAIVERS = []

# Optional: explanation that is printed when a measured value differs from
# the theory (keys: cae, ff_bits, latency_cycles, cycles_per_set).
# NOTES = {"ff_bits": "why the netlist has more flip-flops than the formula"}


def theory(n, w, variant):
    """Expected values, derived from the structure of the architecture.

    The flow compares each of them with the measured value and reports a
    difference -- it never copies a measured value into this table.
    """
    logn = n.bit_length() - 1
    s = logn * (logn + 1) // 2             # stages of the network
    return {
        "cae": 0,                  # TODO: comparators in the hardware
        "ff_bits": 0,              # TODO: flip-flops (data, valid, control)
        "latency_cycles": 0,       # TODO: accepted -> out_valid, rising edges
        "cycles_per_set": 0,       # TODO: between two accepted sets
        # Sets inside the design that a reset removes, when the design is
        # full.  None = do not check the exact number.
        "flushed_per_reset": None,
        # Largest number of comparators in series between two registers.
        "path_stages": 0,          # TODO
        # The same values as text, for the theory table of the report.
        "formula": {
            "cae": "TODO", "ff_bits": "TODO", "latency_cycles": "TODO",
            "cycles_per_set": "TODO", "path_stages": "TODO",
        },
    }
