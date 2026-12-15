#!/usr/bin/env python3
"""Generator of the streaming bitonic sorter (A4: N = 8, 2 elements per cycle).

    python3 arch/streaming/model/gen_stream.py
    python3 arch/streaming/model/gen_stream.py --check

A set of N elements enters LANES elements per clock cycle, so one set takes
T = N / LANES cycles ("beats"); beat b carries the elements LANES*b ..
LANES*b + LANES - 1.  Every network stage keeps LANES/2 physical CAEs:
the N/2 compare-exchange operations of a stage are folded onto them with
folding factor T.  The script performs:

  1. Folding sets & order search: exhaustive search over all (N/2)! pair orders
     per stage (N = 8: 24 per stage) for minimum reorder buffer registers; the
     last stage keeps the natural order so the output leaves in stream order.
  2. Schedule: earliest feasible start cycle A_j for every stage.
  3. Lifetime analysis: minimum circular occupancy over period T.
  4. Register allocation: exact circular interval colouring meeting the lower bound.
  5. Verilog generation: synthesizable Verilog-2001 using common/rtl/cae.v and
     common/rtl/cae_dir.v, plus the set-level testbench adapter and schedule JSON.
"""
import argparse
import itertools
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ARCH_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(os.path.dirname(ARCH_DIR))
sys.path.insert(0, os.path.join(REPO_ROOT, "common", "model"))

import bitonic_ref as ref  # noqa: E402


def pair_of(q, i):
    return ((i >> (q + 1)) << q) | (i & ((1 << q) - 1))


def pair_lo(q, k):
    return ((k >> q) << (q + 1)) | (k & ((1 << q) - 1))


def source(wire, waits, prod):
    for wv in waits:
        if wv["wire"] == wire:
            return {"kind": "buf", "wire": wire}
    return {"kind": "row", "lane": prod[wire]["lane"]}


def overlap(a, b, t):
    ca = set(c % t for c in range(a["first"], a["last"] + 1))
    cb = set(c % t for c in range(b["first"], b["last"] + 1))
    return bool(ca & cb)


def allocate(waits, t, need):
    if not waits:
        return []
    order = sorted(range(len(waits)),
                   key=lambda x: (waits[x]["first"], waits[x]["last"], waits[x]["wire"]))
    for regs in itertools.count(max(need, 1)):
        assign = {}

        def place(pos):
            if pos == len(order):
                return True
            x = order[pos]
            for r in range(regs):
                if r > 0 and r - 1 not in set(assign.values()) and r not in set(assign.values()):
                    break
                if all(not overlap(waits[x], waits[y], t)
                       for y, ry in assign.items() if ry == r):
                    assign[x] = r
                    if place(pos + 1):
                        return True
                    del assign[x]
            return False

        if place(0):
            return [assign[x] for x in range(len(waits))]
    return None


def stage_schedule(n, lanes, prod, p, q, perm):
    t, cps = n // lanes, lanes // 2
    pos_of = dict((k, pos) for pos, k in enumerate(perm))
    slot = [pos_of[pair_of(q, i)] // cps for i in range(n)]
    cae = [pos_of[pair_of(q, i)] % cps for i in range(n)]
    high = [(i >> q) & 1 for i in range(n)]
    a_j = max(prod[i]["time"] - slot[i] for i in range(n))
    waits = []
    for i in range(n):
        read = a_j + slot[i]
        if read > prod[i]["time"]:
            waits.append({"wire": i, "from_lane": prod[i]["lane"],
                          "produced": prod[i]["time"], "read": read,
                          "first": prod[i]["time"] + 1, "last": read})
    if any(wv["last"] - wv["first"] + 1 > t for wv in waits):
        return None
    occ = [0] * t
    for wv in waits:
        for c in range(wv["first"], wv["last"] + 1):
            occ[c % t] += 1
    need = max(occ) if waits else 0
    alloc = allocate(waits, t, need)
    for wv, reg in zip(waits, alloc):
        wv["reg"] = reg
    ops = []
    for pos, k in enumerate(perm):
        lo = pair_lo(q, k)
        hi = lo + (1 << q)
        ops.append({"slot": pos // cps, "cae": pos % cps, "lo": lo, "hi": hi,
                    "asc": ((lo >> p) & 1) == 0,
                    "src_lo": source(lo, waits, prod),
                    "src_hi": source(hi, waits, prod)})
    return {
        "start": a_j, "ops": ops, "order": list(perm),
        "buffer": {"registers": (max(alloc) + 1) if alloc else 0,
                   "lower_bound": need, "occupancy_by_phase": occ, "values": waits},
        "prod": [{"time": a_j + slot[i] + 1, "lane": 2 * cae[i] + high[i]}
                 for i in range(n)]}


def input_prod(n, lanes):
    return [{"time": i // lanes + 1, "lane": i % lanes} for i in range(n)]


def natural_orders(n):
    return [list(range(n // 2)) for _ in ref.stage_list(n)]


def search_orders(n, lanes):
    stages = ref.stage_list(n)
    half = n // 2
    if half > 6:
        return natural_orders(n), False
    perms = [list(x) for x in itertools.permutations(range(half))]
    nat = list(range(half))
    best = {None: (0, 0, [], input_prod(n, lanes))}
    for j, (p, q) in enumerate(stages):
        cand = perms if j < len(stages) - 1 else [nat]
        new = {}
        for regs, _, path, prod in best.values():
            for pm in cand:
                st = stage_schedule(n, lanes, prod, p, q, pm)
                if st is None:
                    continue
                val = (regs + st["buffer"]["registers"], st["start"], path + [pm], st["prod"])
                key = tuple(pm)
                if key not in new or val[:3] < new[key][:3]:
                    new[key] = val
        best = new
    return sorted(best.values(), key=lambda v: v[:3])[0][2], True


def build(n=8, lanes=2, orders=None):
    ref.log2_exact(n)
    if lanes < 2 or lanes & (lanes - 1) or lanes > n:
        raise ValueError("LANES must be a power of two, 2 <= LANES <= N")
    t = n // lanes
    cps = lanes // 2
    stages = ref.stage_list(n)
    s_cnt = len(stages)
    searched = False
    if orders is None:
        orders, searched = search_orders(n, lanes)
    desc = {"n": n, "lanes": lanes, "beats": t, "caes_per_stage": cps,
            "order_searched": searched,
            "order_is_natural": orders == natural_orders(n),
            "stages": [], "buffers": []}
    prod = input_prod(n, lanes)
    for j, ((p, q), perm) in enumerate(zip(stages, orders), start=1):
        st = stage_schedule(n, lanes, prod, p, q, perm)
        if st is None:
            raise NotImplementedError("a value waits longer than one frame")
        buf = st["buffer"]
        buf["before_stage"] = j
        desc["buffers"].append(buf)
        desc["stages"].append({"stage": j, "p": p, "q": q, "d": 1 << q,
                               "start": st["start"], "order": st["order"],
                               "ops": st["ops"]})
        prod = st["prod"]
    for i in range(n):
        if prod[i]["lane"] != i % lanes or \
                prod[i]["time"] != prod[0]["time"] + i // lanes:
            raise AssertionError("output is not in stream order")
    desc["latency_beats"] = prod[0]["time"]
    desc["latency_set"] = prod[0]["time"] + t - 1
    desc["cycles_per_set"] = t
    desc["cae_total"] = s_cnt * cps
    desc["buffer_registers"] = sum(b["registers"] for b in desc["buffers"])
    desc["buffer_lower_bound"] = sum(b["lower_bound"] for b in desc["buffers"])
    desc["row_registers"] = lanes * (s_cnt + 1)
    desc["data_registers"] = desc["row_registers"] + desc["buffer_registers"]
    desc["phase_bits"] = (t - 1).bit_length()
    desc["valid_bits"] = desc["latency_beats"]
    desc["dyn_dir_caes"] = sum(
        1 for st in desc["stages"] for c in range(cps)
        if len(set(o["asc"] for o in st["ops"] if o["cae"] == c)) > 1)
    if not desc["order_is_natural"]:
        nat = build(n, lanes, natural_orders(n))
        desc["natural_order"] = {
            "buffer_registers": nat["buffer_registers"],
            "buffer_lower_bound": nat["buffer_lower_bound"],
            "buffers": [b["registers"] for b in nat["buffers"]],
            "lower_bounds": [b["lower_bound"] for b in nat["buffers"]],
            "latency_beats": nat["latency_beats"]}
    return desc


def module_name(n, lanes):
    return "bitonic_stream_N%d_L%d" % (n, lanes)


def emit_rtl(d):
    n, lanes, t, cps = d["n"], d["lanes"], d["beats"], d["caes_per_stage"]
    pb = max(d["phase_bits"], 1)
    lat = d["latency_beats"]
    name = module_name(n, lanes)
    o = []
    w = o.append
    w("// -----------------------------------------------------------------------------")
    w("// %s -- streaming bitonic sorter (A4), N = %d, %d elements per cycle" % (name, n, lanes))
    w("//")
    w("//   GENERATED by arch/streaming/model/gen_stream.py -- do not edit directly.")
    w("//")
    w("//   A set enters in %d consecutive cycles (beats); beat b carries the elements" % t)
    w("//   %d*b .. %d*b+%d on in_data (element %d*b+l at [l*W +: W]).  The sorted set" % (lanes, lanes, lanes - 1, lanes))
    w("//   leaves in the same format, ascending.  Each of the %d network stages keeps" % len(d["stages"]))
    w("//   %d physical CAE (%d in total); between stages a reorder buffer holds" % (cps, d["cae_total"]))
    w("//   waiting operands (%d registers of W bits in total, meeting the lifetime" % d["buffer_registers"])
    w("//   lower bound).")
    w("//")
    w("//   Framing: free-running phase counter ph counts 0 .. %d; in_ready = (ph == 0)." % (t - 1))
    w("//       latency (beat) = %d cycles (first beat in -> first beat out)" % lat)
    w("//       latency (set)  = %d cycles (first beat in -> last beat out)" % d["latency_set"])
    w("//       cycles per set = %d" % t)
    w("//   rst (synchronous, active high) clears ph and v; data registers are not reset.")
    w("//   Verilog-2001.  N = %d, W >= 1." % n)
    w("// -----------------------------------------------------------------------------")
    w("module %s #(" % name)
    w("    parameter N = %d," % n)
    w("    parameter W = 16")
    w(") (")
    w("    input  wire             clk,")
    w("    input  wire             rst,")
    w("    input  wire             in_valid,")
    w("    output wire             in_ready,")
    w("    input  wire [%d*W-1:0]   in_data," % lanes)
    w("    output wire             out_valid,")
    w("    output wire             out_first,")
    w("    output wire [%d*W-1:0]   out_data" % lanes)
    w(");")
    w("")
    w("    // ---- parameter check ------------------------------------------------------")
    w("    generate")
    w("        if ((N != %d) || (W < 1)) begin : g_bad_param" % n)
    w("            illegal_bitonic_stream_parameters u_illegal_parameters ();")
    w("        end")
    w("    endgenerate")
    w("")
    w("    // ---- framing and valid ----------------------------------------------------")
    w("    reg  [%d:0] ph;            // phase inside the frame, 0 .. %d" % (pb - 1, t - 1))
    w("    reg  [%d:0] v;             // valid bit of every beat on its way through" % (lat - 1))
    w("")
    w("    always @(posedge clk) begin")
    w("        if (rst) begin")
    w("            ph <= %d'd0;" % pb)
    w("            v  <= %d'd0;" % lat)
    w("        end else begin")
    w("            ph <= ph + %d'd1;" % pb)
    w("            v  <= {v[%d:0], in_valid};" % (lat - 2))
    w("        end")
    w("    end")
    w("")
    w("    assign in_ready  = (ph == %d'd0);" % pb)
    w("    assign out_valid = v[%d];" % (lat - 1))
    w("    assign out_first = v[%d] & (ph == %d'd%d);" % (lat - 1, pb, lat % t))
    w("")
    w("    // ---- input register row -----------------------------------------------------")
    w("    reg  [%d*W-1:0] row0;" % lanes)
    w("    always @(posedge clk)")
    w("        row0 <= in_data;")
    w("")
    for st, buf in zip(d["stages"], d["buffers"]):
        j = st["stage"]
        prev = "row%d" % (j - 1)
        w("    // ---- stage %d: p = %d, distance %d, starts in cycle %d ----------------------" % (
            j, st["p"], st["d"], st["start"]))
        nreg = buf["registers"]
        if nreg:
            w("    // reorder buffer in front of it: %d register%s" % (nreg, "" if nreg == 1 else "s"))
            for r in range(nreg):
                vals = [x for x in buf["values"] if x["reg"] == r]
                w("    reg  [W-1:0] buf%d_%d;      // holds wire%s %s" % (
                    j, r, "" if len(vals) == 1 else "s",
                    ", ".join("%d (cycles %d..%d)" % (x["wire"], x["first"], x["last"]) for x in vals)))
            w("    always @(posedge clk) begin")
            for r in range(nreg):
                vals = [x for x in buf["values"] if x["reg"] == r]
                by_phase = {}
                for x in vals:
                    by_phase.setdefault(x["produced"] % t, []).append(x)
                w("        case (ph)")
                for phv in sorted(by_phase):
                    x = by_phase[phv][0]
                    w("            %d'd%d: buf%d_%d <= %s[%d*W +: W];   // wire %d" % (
                        pb, phv, j, r, prev, x["from_lane"], x["wire"]))
                w("            default: ;")
                w("        endcase")
            w("    end")
        else:
            w("    // no reorder buffer: every operand is read from %s directly" % prev)

        def src_expr(src):
            if src["kind"] == "row":
                return "%s[%d*W +: W]" % (prev, src["lane"])
            x = [v_ for v_ in buf["values"] if v_["wire"] == src["wire"]][0]
            return "buf%d_%d" % (j, x["reg"])

        for c in range(cps):
            ops = [op for op in st["ops"] if op["cae"] == c]
            dirs = set(op["asc"] for op in ops)
            for port, key in (("a", "src_lo"), ("b", "src_hi")):
                exprs = [(((st["start"] + op["slot"]) % t), src_expr(op[key]), op) for op in ops]
                if len(set(e for _, e, _ in exprs)) == 1:
                    w("    wire [W-1:0] s%d_c%d_%s = %s;" % (j, c, port, exprs[0][1]))
                else:
                    w("    reg  [W-1:0] s%d_c%d_%s;" % (j, c, port))
                    w("    always @* begin")
                    w("        case (ph)")
                    for phv, e, op in sorted(exprs, key=lambda z: z[0])[:-1]:
                        w("            %d'd%d: s%d_c%d_%s = %s;   // wire %d" % (
                            pb, phv, j, c, port, e, op["lo"] if port == "a" else op["hi"]))
                    phv, e, op = sorted(exprs, key=lambda z: z[0])[-1]
                    w("            default: s%d_c%d_%s = %s;   // ph = %d, wire %d" % (
                        j, c, port, e, phv, op["lo"] if port == "a" else op["hi"]))
                    w("        endcase")
                    w("    end")
            w("    wire [W-1:0] s%d_c%d_lo;" % (j, c))
            w("    wire [W-1:0] s%d_c%d_hi;" % (j, c))
            pairs = ", ".join("(%d,%d)%s" % (op["lo"], op["hi"], "" if op["asc"] else "desc") for op in ops)
            if len(dirs) == 1:
                w("    cae #(.W(W), .ASCEND(%d)) u_s%d_c%d (     // pairs %s" % (
                    1 if ops[0]["asc"] else 0, j, c, pairs))
                w("        .in_a(s%d_c%d_a), .in_b(s%d_c%d_b), .out_a(s%d_c%d_lo), .out_b(s%d_c%d_hi));" % ((j, c) * 4))
            else:
                asc_ph = sorted((st["start"] + op["slot"]) % t for op in ops if op["asc"])
                w("    wire s%d_c%d_asc = %s;" % (j, c, " | ".join("(ph == %d'd%d)" % (pb, x) for x in asc_ph)))
                w("    cae_dir #(.W(W)) u_s%d_c%d (              // pairs %s" % (j, c, pairs))
                w("        .ascend(s%d_c%d_asc), .in_a(s%d_c%d_a), .in_b(s%d_c%d_b)," % ((j, c) * 3))
                w("        .out_a(s%d_c%d_lo), .out_b(s%d_c%d_hi));" % ((j, c) * 2))
        w("    reg  [%d*W-1:0] row%d;        // output register row of stage %d" % (lanes, j, j))
        w("    always @(posedge clk)")
        w("        row%d <= {%s};" % (j, ", ".join(
            "s%d_c%d_hi, s%d_c%d_lo" % (j, c, j, c) for c in reversed(range(cps)))))
        w("")
    w("    assign out_data = row%d;" % len(d["stages"]))
    w("")
    w("endmodule")
    return "\n".join(o) + "\n"


def emit_adapter(d):
    n, lanes, t = d["n"], d["lanes"], d["beats"]
    s_cnt = len(d["stages"])
    name = module_name(n, lanes)
    o = []
    w = o.append
    w("// -----------------------------------------------------------------------------")
    w("// dut_adapter for %s (GENERATED by arch/streaming/model/gen_stream.py)" % name)
    w("//")
    w("//   Connects the streaming sorter (2 elements/cycle) to common/tb/tb_sorter.sv.")
    w("//   Set-level latency = %d + %d - 1 = %d cycles, cycles per set = %d." % (
        d["latency_beats"], t, d["latency_set"], t))
    w("// -----------------------------------------------------------------------------")
    w("module dut_adapter #(")
    w("    parameter integer N = %d," % n)
    w("    parameter integer W = 16,")
    w("    parameter integer P = %d       // LANES (fixed = %d for this module)" % (lanes, lanes))
    w(") (")
    w("    input  wire                                           clk,")
    w("    input  wire                                           rst,")
    w("    input  wire                                           in_valid,")
    w("    output wire                                           in_ready,")
    w("    input  wire [N*W-1:0]                                 in_data,")
    w("    output wire                                           out_valid,")
    w("    output wire [N*W-1:0]                                 out_data,")
    w("    output wire [$clog2(N)*($clog2(N)+1)/2-1:0]           stg_valid,")
    w("    output wire [$clog2(N)*($clog2(N)+1)/2*N*W-1:0]       stg_data")
    w(");")
    w("    localparam integer LANES = (P == %d) ? %d : %d;" % (lanes, lanes, lanes))
    w("    localparam integer T     = %d;" % t)
    w("")
    w("    wire               d_ready, d_valid_o, d_first_o;")
    w("    reg                d_valid_i;")
    w("    reg  [LANES*W-1:0] d_data_i;")
    w("    wire [LANES*W-1:0] d_data_o;")
    w("")
    w("    %s #(.N(N), .W(W)) u_top (" % name)
    w("        .clk(clk), .rst(rst), .in_valid(d_valid_i), .in_ready(d_ready), .in_data(d_data_i),")
    w("        .out_valid(d_valid_o), .out_first(d_first_o), .out_data(d_data_o));")
    w("")
    w("    // ---- serialiser -----------------------------------------------------------")
    w("    reg [N*W-1:0] hold;")
    w("    integer       left = 0;")
    w("    integer       beat = 0;")
    w("    assign in_ready = d_ready;")
    w("    always @* begin")
    w("        if (d_ready && in_valid && !rst) begin")
    w("            d_valid_i = 1'b1;")
    w("            d_data_i  = in_data[0 +: LANES*W];")
    w("        end else if (left != 0) begin")
    w("            d_valid_i = 1'b1;")
    w("            d_data_i  = hold[beat*LANES*W +: LANES*W];")
    w("        end else begin")
    w("            d_valid_i = 1'b0;")
    w("            d_data_i  = {LANES*W{1'b0}};")
    w("        end")
    w("    end")
    w("    always @(posedge clk) begin")
    w("        if (rst) begin")
    w("            left <= 0;")
    w("            beat <= 0;")
    w("        end else if (d_ready && in_valid) begin")
    w("            hold <= in_data;")
    w("            left <= T - 1;")
    w("            beat <= 1;")
    w("        end else if (left != 0) begin")
    w("            left <= left - 1;")
    w("            beat <= beat + 1;")
    w("        end")
    w("    end")
    w("")
    w("    // ---- output collector -----------------------------------------------------")
    w("    reg [N*W-1:0] got;")
    w("    integer       obeat = 0;")
    w("    reg           fopen = 1'b0;")
    w("    wire [31:0]   oidx   = d_first_o ? 0 : obeat;")
    w("    wire          o_good = d_valid_o && (d_first_o || fopen);")
    w("    wire          o_bad  = (d_valid_o && !d_first_o && !fopen) ||")
    w("                          (d_valid_o &&  d_first_o &&  fopen) ||")
    w("                          (!d_valid_o && fopen && !rst);")
    w("    always @(posedge clk) begin")
    w("        if (rst) begin")
    w("            obeat <= 0;")
    w("            fopen <= 1'b0;")
    w("        end else if (o_good) begin")
    w("            got[oidx*LANES*W +: LANES*W] <= d_data_o;")
    w("            obeat <= oidx + 1;")
    w("            fopen <= (oidx != T - 1);")
    w("        end else begin")
    w("            fopen <= 1'b0;")
    w("        end")
    w("    end")
    w("    wire o_done = o_good && (oidx == T - 1);")
    w("    assign out_valid = o_done || o_bad;")
    w("    genvar gb;")
    w("    generate")
    w("        for (gb = 0; gb < T; gb = gb + 1) begin : g_out")
    w("            assign out_data[gb*LANES*W +: LANES*W] = !o_done ? {LANES*W{1'bx}} :")
    w("                (gb == T - 1) ? d_data_o : got[gb*LANES*W +: LANES*W];")
    w("        end")
    w("    endgenerate")
    w("")
    w("    // ---- stage probes -----------------------------------------------------------")
    for st in d["stages"]:
        j = st["stage"]
        w("    reg  [N*W-1:0] sv%d;" % j)
        w("    wire [N*W-1:0] sn%d;" % j)
        last_ph = (st["start"] + t - 1 + 1) % t
        for i in range(n):
            op = [x for x in st["ops"] if i in (x["lo"], x["hi"])][0]
            lane = 2 * op["cae"] + (1 if i == op["hi"] else 0)
            phv = (st["start"] + op["slot"] + 1) % t
            w("    assign sn%d[%d*W +: W] = (u_top.ph == 2'd%d) ? u_top.row%d[%d*W +: W] : sv%d[%d*W +: W];" % (
                j, i, phv, j, lane, j, i))
        w("    always @(posedge clk) sv%d <= sn%d;" % (j, j))
        w("    assign stg_data[%d*N*W +: N*W] = sn%d;" % (j - 1, j))
        w("    assign stg_valid[%d] = u_top.v[%d] && (u_top.ph == 2'd%d);" % (j - 1, st["start"], last_ph))
    w("")
    w("endmodule")
    return "\n".join(o) + "\n"


def outputs(n=8, lanes=2):
    d = build(n, lanes)
    tagname = "N%d_L%d" % (n, lanes)
    return d, {
        os.path.join("rtl", "bitonic_stream_%s.v" % tagname): emit_rtl(d),
        os.path.join("tb", "dut_adapter.sv"): emit_adapter(d),
        os.path.join("results", "stream_schedule_%s.json" % tagname):
            json.dumps(d, indent=1, sort_keys=True) + "\n",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="do not write; fail if any generated file differs")
    args = ap.parse_args()
    d, files = outputs(8, 2)
    print("N = 8, LANES = 2: %d CAEs, %d + %d registers of W bits (rows + buffers %s), "
          "latency %d beats (%d set), %d cycles per set"
          % (d["cae_total"], d["row_registers"], d["buffer_registers"],
             [b["registers"] for b in d["buffers"]], d["latency_beats"],
             d["latency_set"], d["cycles_per_set"]))
    bad = 0
    for rel, text in sorted(files.items()):
        p = os.path.join(ARCH_DIR, rel)
        if args.check:
            try:
                with open(p) as f:
                    same = f.read() == text
            except OSError:
                same = False
            print("  %-44s %s" % (rel, "up to date" if same else "DIFFERS"))
            bad += 0 if same else 1
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
            print("  wrote %s" % rel)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
