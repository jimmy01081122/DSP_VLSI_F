#!/usr/bin/env python3
"""Test-vector generator for the shared testbench common/tb/tb_sorter.sv.

Every expected value comes from the stage-by-stage reference model
(bitonic_ref.py), which is cross-checked against sorted() and against the
hand-written golden table before any file is written.

The vectors depend only on N and W, not on the architecture: every
architecture is driven with the same files.

Files written to <outdir>:

  stim.txt    one line per testbench action
                <op> <cat> <arg> <in_data hex> <expected out_data hex>
              op 0  offer a set after <arg> idle cycles (in_valid = 0)
              op 1  golden set: wait until the design is empty, offer the
                    set, compare every stage, wait until it has come out
              op 2  rst = 1 for <arg> cycles, with in_valid = 1 and <in_data>
                    on the bus (must be ignored by the design)
              op 3  wait until every accepted set has come out
  golden.txt  stage-by-stage values of the golden set
                line 1 : S
                then S+1 lines: input bus, bus after S1, ..., bus after S_S
  meta.json   number of sets per test category (the flow compares these with
              the counts printed by the testbench)

Bus packing: element i occupies bits [i*W +: W].

    python3 common/model/gen_vectors.py --w 16 --out build/vec/N8_W16
"""
import argparse
import itertools
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bitonic_ref as ref  # noqa: E402

N = 8   # the project simulates N = 8 only

# category ids -- keep in sync with common/tb/tb_sorter.sv (NCAT) and
# common/flow/sim.py
CATS = ["golden", "perm", "zero_one", "random", "edge", "gap", "reset"]
CAT = {name: i for i, name in enumerate(CATS)}

OP_SET, OP_GOLDEN, OP_RESET, OP_DRAIN = 0, 1, 2, 3


def pack(vals, w):
    x = 0
    for i, v in enumerate(vals):
        assert 0 <= v < (1 << w), (v, w)
        x |= v << (i * w)
    return x


def hexbus(vals, w):
    return "%0*x" % ((len(vals) * w + 3) // 4, pack(vals, w))


class Stim:
    def __init__(self, w, seed):
        self.n, self.w = N, w
        self.mask = (1 << w) - 1
        self.rng = random.Random(seed)
        self.lines = []
        self.sent = {c: 0 for c in CATS}       # sets offered with in_valid = 1
        self.resets = 0

    # ---- primitive actions ------------------------------------------------
    def rand_vec(self):
        return [self.rng.randint(0, self.mask) for _ in range(self.n)]

    def _line(self, op, cat, arg, vals, exp):
        self.lines.append("%d %d %d %s %s" % (op, CAT[cat], arg,
                                              hexbus(vals, self.w),
                                              hexbus(exp, self.w)))

    def send(self, cat, vals, gap=0, op=OP_SET):
        vals = [v & self.mask for v in vals]
        exp = ref.bitonic_sort(vals)
        assert exp == sorted(vals)
        self._line(op, cat, gap, vals, exp)
        self.sent[cat] += 1

    def drain(self, cat):
        self._line(OP_DRAIN, cat, 0, [0] * self.n, [0] * self.n)

    def rst(self, cat, cycles):
        self._line(OP_RESET, cat, cycles, self.rand_vec(), [0] * self.n)
        self.resets += 1

    # ---- test categories --------------------------------------------------
    def golden(self):
        """Mandatory test 1: 3 7 4 8 6 2 1 5, every stage compared."""
        self.send("golden", ref.GOLDEN_N8[0], op=OP_GOLDEN)
        self.drain("golden")

    def perm(self):
        """Mandatory test 2: all 40,320 permutations of 1..8, back to back."""
        for p in itertools.permutations(range(1, self.n + 1)):
            self.send("perm", list(p))
        self.drain("perm")

    def zero_one(self):
        """All 2^8 vectors of 0/1 (0-1 principle)."""
        for bits in itertools.product((0, 1), repeat=self.n):
            self.send("zero_one", list(bits))
        self.drain("zero_one")

    def random(self, count):
        """Full-width random data: the permutations of 1..8 only use the low
        four bits, these sets exercise all W bits of the comparators."""
        for _ in range(count):
            self.send("random", self.rand_vec())
        self.drain("random")

    def edge(self):
        n, m, rng = self.n, self.mask, self.rng
        msb = 1 << (self.w - 1)
        vecs = []
        vecs.append([0] * n)                                   # all zero
        vecs.append([m] * n)                                   # all max
        for v in (1, m - 1, msb, msb - 1) + tuple(rng.randint(0, m)
                                                  for _ in range(4)):
            vecs.append([v] * n)                               # all equal
        vecs.append([i & m for i in range(n)])                 # sorted
        vecs.append(sorted((m - n + 1 + i) & m for i in range(n)))  # sorted, top
        vecs.append([(n - 1 - i) & m for i in range(n)])       # reversed
        vecs.append(sorted(((m - i) & m for i in range(n)),
                           reverse=True))                      # reversed, top
        for _ in range(8):
            s = sorted(self.rand_vec())
            vecs.append(s)                                     # sorted
            vecs.append(s[::-1])                               # reversed
            k = rng.randrange(n)
            vecs.append(s[k:] + s[:k])                         # rotated
            vecs.append(s[0::2] + s[1::2][::-1])               # bitonic
        for _ in range(24):                                    # duplicates
            pool = [rng.randint(0, m) for _ in range(rng.choice((2, 2, 3)))]
            vecs.append([rng.choice(pool) for _ in range(n)])
        for _ in range(8):                                     # one outlier
            v = [rng.randint(0, m)] * n
            v[rng.randrange(n)] = rng.randint(0, m)
            vecs.append(v)
        vecs.append([0 if i % 2 else m for i in range(n)])     # alternating
        vecs.append([m if i % 2 else 0 for i in range(n)])
        vecs.append([m] * (n // 2) + [0] * (n // 2))
        vecs.append([0] * (n // 2) + [m] * (n // 2))
        # unsigned compare: values that differ only around the MSB
        vecs.append([msb if i % 2 else msb - 1 for i in range(n)])
        vecs.append([msb - 1 if i % 2 else msb for i in range(n)])
        for _ in range(8):
            vecs.append([rng.choice((0, 1, msb - 1, msb, (msb + 1) & m,
                                     m - 1, m))
                         for _ in range(n)])
        for v in vecs:
            self.send("edge", v)
        self.drain("edge")

    def gap(self, count):
        """Sets separated by random runs of in_valid = 0."""
        rng = self.rng
        sent = 0
        while sent < count:
            idle = rng.choice((1, 1, 1, 2, 3, 5, 9, 17)) \
                if rng.random() < 0.7 else 0
            self.send("gap", self.rand_vec(), gap=idle)
            sent += 1
        self.drain("gap")

    def reset(self):
        """rst while sets are inside the design: they must be dropped, and
        the sets that follow must still come out correctly."""
        for rst_cycles in (1, 3, 2):
            for _ in range(12):
                self.send("reset", self.rand_vec())
            self.rst("reset", rst_cycles)
            for _ in range(20):
                self.send("reset", self.rand_vec())
            self.drain("reset")

    def build(self, n_random, n_gap):
        self.golden()
        self.perm()
        self.zero_one()
        self.random(n_random)
        self.edge()
        self.gap(n_gap)
        self.reset()

    def write(self, outdir):
        os.makedirs(outdir, exist_ok=True)
        with open(os.path.join(outdir, "stim.txt"), "w") as f:
            f.write("\n".join(self.lines) + "\n")
        meta = {"n": self.n, "w": self.w, "stages": ref.num_stages(self.n),
                "lines": len(self.lines), "categories": CATS,
                "sent": self.sent, "resets": self.resets}
        with open(os.path.join(outdir, "meta.json"), "w") as f:
            json.dump(meta, f, indent=1)
        return meta


def write_golden(outdir, w):
    """golden.txt: the hand-written table of bitonic_ref.GOLDEN_N8."""
    trace = [list(r) for r in ref.GOLDEN_N8]
    assert trace == ref.sort_trace(trace[0])
    assert trace[-1] == sorted(trace[0])
    assert w >= 4, "the golden values go up to 8"
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "golden.txt"), "w") as f:
        f.write("%d\n" % (len(trace) - 1))
        for row in trace:
            f.write(hexbus(row, w) + "\n")
    return trace


def generate(w, outdir, seed=None, n_random=2000, n_gap=1000):
    if seed is None:
        seed = 20261214 + w
    st = Stim(w, seed)
    st.build(n_random, n_gap)
    meta = st.write(outdir)
    write_golden(outdir, w)
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--w", type=int, default=16)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--random", type=int, default=2000)
    ap.add_argument("--gap", type=int, default=1000)
    args = ap.parse_args()
    ref.self_check(verbose=False)
    meta = generate(args.w, args.out, args.seed, args.random, args.gap)
    print("wrote %s: %d lines, sets per category: %s"
          % (args.out, meta["lines"],
             ", ".join("%s %d" % (c, meta["sent"][c]) for c in CATS)))


if __name__ == "__main__":
    main()
