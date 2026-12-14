#!/usr/bin/env python3
"""Bitonic sorting network -- stage-by-stage reference model.

The network is defined exactly as in the project plan:

    for p = 1 .. n:                 # merge blocks of length 2^p
      for q = p-1 downto 0:         # compare distance d = 2^q
        for every i (0 <= i < N) whose bit q is 0:
          CAE connects wire i and wire i+d
          ascending if bit 0 of (i >> p) is 0, else descending

    ascending  CAE: min -> wire i, max -> wire i+d
    descending CAE: max -> wire i, min -> wire i+d

The model never calls sorted() to *produce* a result; sorted() is used only by
self_check() to cross-check the model.

Run as a script to print the stage-by-stage trace of one vector and to run the
self check:

    python3 common/model/bitonic_ref.py                 # golden example, N = 8
    python3 common/model/bitonic_ref.py 5 1 4 2         # any power-of-two length
    python3 common/model/bitonic_ref.py --self-check
"""
import itertools
import random
import sys

# Golden example of the project plan (N = 8, input 3 7 4 8 6 2 1 5).  Row 0 is
# the input, row s is the value of wires 0..7 after stage s.  The rows are
# written out by hand on purpose: self_check() compares the model against them.
GOLDEN_N8 = [
    [3, 7, 4, 8, 6, 2, 1, 5],  # input
    [3, 7, 8, 4, 2, 6, 5, 1],  # after S1
    [3, 4, 8, 7, 5, 6, 2, 1],  # after S2
    [3, 4, 7, 8, 6, 5, 2, 1],  # after S3
    [3, 4, 2, 1, 6, 5, 7, 8],  # after S4
    [2, 1, 3, 4, 6, 5, 7, 8],  # after S5
    [1, 2, 3, 4, 5, 6, 7, 8],  # after S6
]
GOLDEN_N8_DISTANCES = [1, 2, 1, 4, 2, 1]


def log2_exact(n):
    """Return log2(n); n must be a power of two >= 2."""
    if n < 2 or n & (n - 1):
        raise ValueError("N must be a power of two >= 2, got %r" % (n,))
    return n.bit_length() - 1


def num_stages(n):
    """S = n(n+1)/2 with n = log2(N)."""
    k = log2_exact(n)
    return k * (k + 1) // 2


def stage_list(n):
    """List of (p, q) for stages 1..S, in network order."""
    k = log2_exact(n)
    return [(p, q) for p in range(1, k + 1) for q in range(p - 1, -1, -1)]


def stage_pairs(n, p, q):
    """CAEs of stage (p, q) as a list of (i, j, ascending)."""
    d = 1 << q
    return [(i, i + d, ((i >> p) & 1) == 0)
            for i in range(n) if ((i >> q) & 1) == 0]


def stage_info(n):
    """Per-stage summary used by the reports and the block diagrams."""
    info = []
    for s, (p, q) in enumerate(stage_list(n), start=1):
        pairs = stage_pairs(n, p, q)
        asc = sum(1 for _, _, a in pairs if a)
        info.append({"stage": s, "p": p, "q": q, "d": 1 << q,
                     "asc": asc, "desc": len(pairs) - asc})
    return info


def apply_stage(vals, p, q):
    """Apply one stage to a list of values, return the new list."""
    out = list(vals)
    for i, j, asc in stage_pairs(len(vals), p, q):
        a, b = vals[i], vals[j]
        lo, hi = (a, b) if a <= b else (b, a)
        out[i], out[j] = (lo, hi) if asc else (hi, lo)
    return out


def sort_trace(vals):
    """Return [input, after S1, ..., after S_S]."""
    trace = [list(vals)]
    for p, q in stage_list(len(vals)):
        trace.append(apply_stage(trace[-1], p, q))
    return trace


def bitonic_sort(vals):
    """Final output of the network (wire 0 = smallest)."""
    return sort_trace(vals)[-1]


def self_check(max_exhaustive_n=16, random_per_n=2000, seed=1, verbose=True):
    """Cross-check the model against the golden table and against sorted()."""
    # 1. golden table of the project plan, every stage
    trace = sort_trace(GOLDEN_N8[0])
    assert trace == GOLDEN_N8, "model does not reproduce the golden table"
    assert [1 << q for _, q in stage_list(8)] == GOLDEN_N8_DISTANCES
    # 2. structure: S stages, N/2 CAEs per stage, each wire used exactly once
    for n in (2, 4, 8, 16, 32, 64, 128):
        k = log2_exact(n)
        stages = stage_list(n)
        assert len(stages) == k * (k + 1) // 2 == num_stages(n)
        for p, q in stages:
            pairs = stage_pairs(n, p, q)
            assert len(pairs) == n // 2
            wires = sorted([i for i, _, _ in pairs] + [j for _, j, _ in pairs])
            assert wires == list(range(n))
            if p == k:
                assert all(a for _, _, a in pairs), "last merge must ascend"
    # 3. 0-1 principle, exhaustive
    n01 = 0
    for n in (2, 4, 8, 16):
        if n > max_exhaustive_n:
            continue
        for bits in itertools.product((0, 1), repeat=n):
            assert bitonic_sort(bits) == sorted(bits), (n, bits)
            n01 += 1
    # 4. random data against sorted()
    rng = random.Random(seed)
    nrand = 0
    for n in (2, 4, 8, 16, 32, 64, 128):
        for _ in range(random_per_n):
            hi = rng.choice((1, 3, 255, 65535, 2 ** 32 - 1))
            v = [rng.randint(0, hi) for _ in range(n)]
            assert bitonic_sort(v) == sorted(v), (n, v)
            nrand += 1
    if verbose:
        print("self-check OK: golden table (6 stages), structure N=2..128, "
              "%d exhaustive 0-1 vectors, %d random vectors vs sorted()"
              % (n01, nrand))
    return True


def _main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    if "--self-check" in argv:
        self_check()
        return 0
    vals = [int(a, 0) for a in argv] or GOLDEN_N8[0]
    trace = sort_trace(vals)
    info = stage_info(len(vals))
    print("input      : " + " ".join(str(v) for v in trace[0]))
    for st, row in zip(info, trace[1:]):
        print("after S%-2d  : %s    (p=%d q=%d d=%d, %d asc / %d desc)"
              % (st["stage"], " ".join(str(v) for v in row),
                 st["p"], st["q"], st["d"], st["asc"], st["desc"]))
    ok = trace[-1] == sorted(vals)
    print("sorted() cross-check: %s" % ("OK" if ok else "MISMATCH"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
