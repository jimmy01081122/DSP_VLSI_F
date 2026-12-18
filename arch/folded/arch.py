"""Architecture description read by the flow scripts (common/flow/*.py).

Folded bitonic sorting network (Category 2):
  - stage_folded (A2): CAES = N/2 = 4 physical CAEs, folding factor F = 6
  - half_folded  (A2h): CAES = N/4 = 2 physical CAEs, folding factor F = 12
    (intermediate point between A2 and A3; same RTL, only CAES differs)
  - sequential   (A3): CAES = 1 physical CAE,        folding factor F = 24
"""
NAME = "folded"
TITLE = "Folded bitonic sorter (A2 stage-folded, A3 fully sequential)"
TITLE_ZH = "摺疊架構（A2 級摺疊、A3 全循序）"
CATEGORY = 2

TOP = "bitonic_fold_top"
RTL = [
    "common/rtl/cmp_gt.v",
    "common/rtl/cae_dir.v",
    "arch/folded/rtl/bitonic_fold_top.v",
]

ADAPTER = "arch/folded/tb/dut_adapter.sv"

VARIANTS = [
    {"id": "stage_folded", "title": "A2: stage-folded (4 CAEs, F = 6)",
     "title_zh": "A2 級摺疊（4 CAE，F = 6）",
     "top_params": {"CAES": 4}, "tb_p": 4},
    {"id": "half_folded", "title": "A2h: half stage-folded (2 CAEs, F = 12)",
     "title_zh": "A2h 半級摺疊（2 CAE，F = 12）",
     "top_params": {"CAES": 2}, "tb_p": 2},
    {"id": "sequential", "title": "A3: fully sequential (1 CAE, F = 24)",
     "title_zh": "A3 全循序（1 CAE，F = 24）",
     "top_params": {"CAES": 1}, "tb_p": 1},
]

DIAGRAM_BLOCKS = ["cae_dir"]
DIAGRAM_ALIGN_REGISTERS = False

LINT_WAIVERS = []


def stages(n):
    logn = n.bit_length() - 1
    return logn * (logn + 1) // 2


def theory(n, w, variant):
    """Expected values, derived from the structure of bitonic_fold_top."""
    s = stages(n)
    caes = variant["top_params"]["CAES"]
    t = (n // 2) // caes
    f = s * t
    sb = (s - 1).bit_length() if s > 1 else 1
    tb = (t - 1).bit_length() if t > 1 else 0
    ctrl_ff = 3 + sb + tb          # in_q_v, busy, out_v, s_cnt, (optional t_cnt)
    return {
        "cae": caes,
        "ff_bits": 2 * n * w + ctrl_ff,
        "latency_cycles": 1 + f,
        "cycles_per_set": f,
        "flushed_per_reset": 1,
        "path_stages": 1,
        "formula": {
            "cae": {n // 2: "N/2", n // 4: "N/4", 1: "1"}.get(caes, "CAES"),
            "ff_bits": "2·N·W + %d" % ctrl_ff,
            "latency_cycles": "1 + F (= %d)" % (1 + f),
            "cycles_per_set": "F (= %d)" % f,
            "path_stages": "1",
        },
    }
