#!/usr/bin/env python3
"""Reference and theoretical models for the Insertion Sorter appendix (N = 8).

Three variants:
  I0  parallel combinational insertion sorting network (28 CAEs, 13 stages)
  I1  stage-pipelined insertion sorting network        (28 CAEs, 13 stages)
  I2  linear shift-register insertion sorter           (7 comparators, 1 elem/cyc)
"""
import itertools

GOLDEN_IN = [3, 7, 4, 8, 6, 2, 1, 5]


def net_stages(n=8):
    """List of S = 2n - 3 stages; each stage is a list of (i, i+1) pairs."""
    s_tot = 2 * n - 3
    out = []
    for s in range(1, s_tot + 1):
        hi_lim = min(s - 1, 2 * n - 3 - s)
        pairs = [(i, i + 1) for i in range(hi_lim + 1) if ((i + s) & 1) == 1]
        out.append(pairs)
    return out


def net_trace(vals):
    """[input, after_s1, ..., after_s13] for the insertion sorting network."""
    a = list(vals)
    trace = [list(a)]
    for pairs in net_stages(len(a)):
        for i, j in pairs:
            if a[i] > a[j]:
                a[i], a[j] = a[j], a[i]
        trace.append(list(a))
    return trace


def linear_trace(vals):
    """[input, after_step1, ..., after_stepN] for the linear insertion sorter.
    After step k (1..N), the first k slots hold the sorted prefix of vals[:k]
    and the remaining N - k slots are 0 (matching the adapter probe)."""
    n = len(vals)
    arr = []
    trace = [list(vals)]
    for x in vals:
        arr.append(x)
        arr.sort()
        trace.append(list(arr) + [0] * (n - len(arr)))
    return trace


def self_check(verbose=False):
    stages = net_stages(8)
    assert len(stages) == 13
    assert sum(len(st) for st in stages) == 28
    for bits in itertools.product((0, 1), repeat=8):
        got = net_trace(bits)[-1]
        assert got == sorted(bits), (bits, got)
    t_net = net_trace(GOLDEN_IN)
    assert t_net[-1] == sorted(GOLDEN_IN)
    t_lin = linear_trace(GOLDEN_IN)
    assert t_lin[-1] == sorted(GOLDEN_IN)
    if verbose:
        print("insertion_ref self-check OK: 13 stages, 28 CAEs (I0/I1), 7 cmp (I2)")


if __name__ == "__main__":
    self_check(verbose=True)
