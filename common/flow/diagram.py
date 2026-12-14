#!/usr/bin/env python3
"""Block diagram of one architecture at module + register level.

    python3 common/flow/diagram.py --arch pipelined            # N = 8, W = 16
    python3 common/flow/diagram.py --arch pipelined --w 8

Nothing in the picture is typed by hand.  Yosys elaborates the RTL (`proc`,
no synthesis), everything is flattened except the modules listed in
DIAGRAM_BLOCKS of arch/<name>/arch.py, and this script turns the result into
a graph:

  box, blue      a register (flip-flop cell of the elaborated design), with
                 its width in bits
  box, white     an instance of a block module (for example one network stage)
  trapezium      a data multiplexer that is at least W bits wide
  ellipse        all remaining logic cells together ("control")
  constant       an output that is tied to a constant
  plain text     a port of the top module

An edge is a bus; its label is the number of bits.  One-bit edges are drawn
dashed.  Clock and reset are not drawn.  Graphviz (dot) does the layout with
the same style for every architecture; registers that a signal reaches
after the same number of registers are placed in one column (set
DIAGRAM_ALIGN_REGISTERS = False in arch.py if that does not suit a design
with feedback).

Output  : arch/<name>/docs/block_<variant>_N8_W<w>.svg and .png
Scratch : build/diagram/<tag>/  (Yosys script, log, JSON, dot file)
"""
import argparse
import os
import re
import sys

import flowlib as fl
import netlist as nl
import bitonic_ref as ref

FONT = "DejaVu Sans"
C_REG = "#d9e8f7"
C_REG_EDGE = "#2f5d8a"
C_BLOCK = "#ffffff"
C_MUX = "#fdf1cf"
C_CTRL = "#eeeeee"
C_EDGE = "#333333"
C_CTRL_EDGE = "#888888"

FF_PORTS_HIDDEN = {"CLK", "SRST", "ARST", "C", "R", "S"}
FF_RE = re.compile(r"^\$(a|s|al)?dff(e|ce|sr|sre)?$|^\$ff$|^\$dffsr(e)?$")
LATCH_RE = re.compile(r"^\$(a)?dlatch(sr)?$")


def base_name(mod_name):
    """`$paramod$...\\bitonic_stage` -> bitonic_stage."""
    return mod_name.split("\\")[1] if mod_name.startswith("$paramod") and "\\" in mod_name \
        else mod_name.lstrip("\\")


def param_values(module):
    out = {}
    for k, v in module.get("parameter_default_values", {}).items():
        try:
            out[k] = int(v, 2) if isinstance(v, str) else int(v)
        except ValueError:
            out[k] = v
    return out


def label_stage(inst, params):
    """Label of a bitonic_stage instance (shared RTL module)."""
    n, p, q = params.get("N", fl.N), params.get("P"), params.get("Q")
    m = re.search(r"g_stg\[(\d+)\]", inst)
    title = "Stage %s" % m.group(1) if m else inst
    if p is None or q is None:
        return title
    pairs = ref.stage_pairs(n, p, q)
    asc = sum(1 for _, _, a in pairs if a)
    return "%s\\np = %d, q = %d, d = %d\\n%d CAE (%d asc, %d desc)" % (
        title, p, q, 1 << q, len(pairs), asc, len(pairs) - asc)


BLOCK_LABELS = {"bitonic_stage": label_stage}


def yosys_script(arch, var, w, out):
    params = {"N": fl.N, "W": w}
    params.update(var["top_params"])
    keep = " ".join("*%s*" % b for b in getattr(arch, "DIAGRAM_BLOCKS", []))
    lines = [
        "read_verilog %s" % " ".join(arch.RTL),
        "chparam %s %s" % (" ".join("-set %s %d" % kv for kv in sorted(params.items())), arch.TOP),
        "hierarchy -check -top %s" % arch.TOP,
        "proc",
        "setattr -mod -unset keep_hierarchy *",
    ]
    if keep:
        lines.append("setattr -mod -set keep_hierarchy 1 %s" % keep)
    lines += ["flatten -noscopeinfo", "opt -nodffe -nosdff", "opt_dff -nodffe", "opt_clean",
              "write_json %s/elab.json" % out]
    return "\n".join(lines) + "\n"


def build_graph(design, arch, w):
    top = nl.find_top(design)
    mod = design["modules"][top]
    blocks = set(getattr(arch, "DIAGRAM_BLOCKS", []))
    labels = dict(BLOCK_LABELS)
    labels.update(getattr(arch, "DIAGRAM_LABELS", {}))

    # readable net names (public, fewest hierarchy levels first)
    bitname = {}
    for name, nn in mod["netnames"].items():
        key = ("$" in name, name.count("."), name)
        for b in nn["bits"]:
            if isinstance(b, int) and (b not in bitname or key < bitname[b][0]):
                bitname[b] = (key, name)

    nodes = {}                 # id -> dict(kind, label, order)
    driver = {}                # bit -> node id
    sinks = {}                 # bit -> [node id]
    ctrl_cells = []
    hidden_bits = set()        # clock / reset nets

    def add(nid, kind, label):
        nodes[nid] = {"kind": kind, "label": label, "order": len(nodes)}

    for pname, port in mod["ports"].items():
        nid = "port:" + pname
        bits = [b for b in port["bits"] if isinstance(b, int)]
        add(nid, "in" if port["direction"] == "input" else "out",
            pname if len(port["bits"]) == 1 else "%s [%d]" % (pname, len(port["bits"])))
        for b in bits:
            if port["direction"] == "input":
                driver[b] = nid
            else:
                sinks.setdefault(b, []).append(nid)
        nodes[nid]["const"] = [b for b in port["bits"] if not isinstance(b, int)]

    for cname, cell in mod["cells"].items():
        t = cell["type"]
        if t == "$scopeinfo":
            continue
        dirs = cell.get("port_directions", {})
        nid = "cell:" + cname
        if FF_RE.match(t) or LATCH_RE.match(t):
            width = int(cell["parameters"].get("WIDTH", "1"), 2)
            q = [b for b in cell["connections"].get("Q", []) if isinstance(b, int)]
            name = bitname[q[0]][1] if q and q[0] in bitname else cname
            kind = "reg" if FF_RE.match(t) else "latch"
            add(nid, kind, "%s\\n%d bit%s" % (name, width, "" if kind == "reg" else " LATCH"))
            for pin, bits in cell["connections"].items():
                for b in bits:
                    if not isinstance(b, int):
                        continue
                    if pin in FF_PORTS_HIDDEN:
                        hidden_bits.add(b)
                    elif dirs.get(pin) == "output":
                        driver[b] = nid
                    else:
                        sinks.setdefault(b, []).append(nid)
            continue
        if t in design["modules"] and base_name(t) in blocks:
            fn = labels.get(base_name(t))
            params = param_values(design["modules"][t])
            add(nid, "block", fn(cname, params) if fn else "%s\\n%s" % (cname, base_name(t)))
        elif t in ("$mux", "$pmux") and int(cell["parameters"].get("WIDTH", "1"), 2) >= w:
            width = int(cell["parameters"]["WIDTH"], 2)
            ways = 2 if t == "$mux" else int(cell["parameters"]["S_WIDTH"], 2) + 1
            add(nid, "mux", "MUX %d:1\\n%d bit" % (ways, width))
        else:
            nid = "ctrl"
            ctrl_cells.append(t)
            if nid not in nodes:
                add(nid, "ctrl", "")
        for pin, bits in cell["connections"].items():
            for b in bits:
                if not isinstance(b, int):
                    continue
                if dirs.get(pin) == "output":
                    driver[b] = nid
                else:
                    sinks.setdefault(b, []).append(nid)
    if "ctrl" in nodes:
        kinds = {}
        for t in ctrl_cells:
            kinds[t] = kinds.get(t, 0) + 1
        nodes["ctrl"]["label"] = "control logic\\n%d cells" % len(ctrl_cells)
        nodes["ctrl"]["detail"] = kinds

    edges = {}                 # (src, dst) -> [bits]
    for b, dsts in sinks.items():
        if b in hidden_bits and driver.get(b, "").startswith("port:"):
            continue
        src = driver.get(b)
        if src is None:
            continue
        for d in dsts:
            if d != src or src == "ctrl":
                if d == src:
                    continue
                edges.setdefault((src, d), []).append(b)
    # ports that only feed clock / reset pins are not drawn
    used = {s for s, _ in edges} | {d for _, d in edges}
    for nid in list(nodes):
        if nid.startswith("port:") and nid not in used and not nodes[nid].get("const"):
            del nodes[nid]
    # constant outputs
    for nid, nd in list(nodes.items()):
        if nd.get("const") and nd["kind"] == "out" and nid not in used:
            cid = "const:" + nid
            add(cid, "const", "constant %s" % "".join(reversed(nd["const"])))
            edges[(cid, nid)] = nd["const"]
    names = {}
    for (s, d), bits in edges.items():
        if len(bits) == 1 and isinstance(bits[0], int) and bits[0] in bitname:
            names[(s, d)] = bitname[bits[0]][1]
    return nodes, edges, names


def register_rows(nodes, edges):
    """Group the registers by how many registers a signal has passed on the
    shortest way from an input port (rows of a pipeline end up together)."""
    succ = {}
    for s, d in edges:
        succ.setdefault(s, []).append(d)
    dist = {n: 0 for n in nodes if nodes[n]["kind"] == "in"}
    queue = sorted(dist, key=lambda n: nodes[n]["order"])
    while queue:                                   # 0-1 breadth-first search
        nxt = []
        while queue:
            n = queue.pop()
            for d in succ.get(n, []):
                step = 1 if nodes[d]["kind"] in ("reg", "latch") else 0
                if d not in dist or dist[n] + step < dist[d]:
                    dist[d] = dist[n] + step
                    (nxt if step else queue).append(d)
        queue = nxt
    rows = {}
    for n, k in dist.items():
        if nodes[n]["kind"] in ("reg", "latch"):
            rows.setdefault(k, []).append(n)
    return [sorted(v, key=lambda n: nodes[n]["order"]) for _, v in sorted(rows.items())]


def to_dot(nodes, edges, names, title, align=True):
    ids = {nid: "n%d" % i for i, nid in enumerate(sorted(nodes, key=lambda k: nodes[k]["order"]))}
    out = [
        "digraph arch {",
        '  rankdir=LR; nodesep=0.35; ranksep=0.55; splines=spline; bgcolor="white";',
        '  labelloc="t"; labeljust="l"; fontname="%s"; fontsize=15;' % FONT,
        '  label="%s\\l";' % title,
        '  node [fontname="%s", fontsize=11, margin="0.12,0.07"];' % FONT,
        '  edge [fontname="%s", fontsize=10, color="%s", arrowsize=0.7];' % (FONT, C_EDGE),
    ]
    style = {
        "in": 'shape=plaintext, fontsize=12',
        "out": 'shape=plaintext, fontsize=12',
        "const": 'shape=plaintext, fontsize=10, fontcolor="#666666"',
        "reg": 'shape=box, style="filled", fillcolor="%s", color="%s", penwidth=1.6' % (C_REG, C_REG_EDGE),
        "latch": 'shape=box, style="filled,dashed", fillcolor="#f8d7da", color="#a12a36", penwidth=1.6',
        "block": 'shape=box, style="filled,rounded", fillcolor="%s", color="#333333", penwidth=1.2' % C_BLOCK,
        "mux": 'shape=trapezium, orientation=270, style="filled", fillcolor="%s", color="#8a6d1a"' % C_MUX,
        "ctrl": 'shape=ellipse, style="filled", fillcolor="%s", color="%s"' % (C_CTRL, C_CTRL_EDGE),
    }
    for nid in sorted(nodes, key=lambda k: nodes[k]["order"]):
        nd = nodes[nid]
        out.append('  %s [label="%s", %s];' % (ids[nid], nd["label"].replace('"', "'"), style[nd["kind"]]))
    for group in ("in", "out"):
        members = [ids[n] for n in nodes if nodes[n]["kind"] == group]
        if members:
            out.append("  { rank=%s; %s; }" % ("source" if group == "in" else "sink", "; ".join(members)))
    if align:
        for row in register_rows(nodes, edges):
            if len(row) > 1:
                out.append("  { rank=same; %s; }" % "; ".join(ids[n] for n in row))
    for (s, d), bits in sorted(edges.items(), key=lambda kv: (nodes[kv[0][0]]["order"], nodes[kv[0][1]]["order"])):
        n = len(bits)
        if n == 1:
            lab = names.get((s, d), "")
            lab = lab.split(".")[-1] if lab else ""
            out.append('  %s -> %s [label="%s", style=dashed, color="%s", fontcolor="%s", penwidth=1.0];'
                       % (ids[s], ids[d], lab, C_CTRL_EDGE, "#666666"))
        else:
            out.append('  %s -> %s [label="%d", penwidth=%s];'
                       % (ids[s], ids[d], n, "2.2" if n >= 8 else "1.4"))
    out.append("}")
    return "\n".join(out) + "\n"


def draw(arch, var, w):
    t = fl.tag(arch, var, w)
    out = os.path.join(fl.BUILD, "diagram", t)
    os.makedirs(out, exist_ok=True)
    ys = os.path.join(out, "elab.ys")
    with open(ys, "w") as f:
        f.write(yosys_script(arch, var, w, out))
    rc, _ = fl.run(["yosys", "-q", "-l", os.path.join(out, "yosys.log"), ys],
                   os.path.join(out, "yosys.console.log"))
    if rc != 0:
        return {"tag": t, "status": "FAIL", "problems": ["yosys exit status %d (%s/yosys.log)" % (rc, out)]}
    design = nl.load_json(os.path.join(out, "elab.json"))
    nodes, edges, names = build_graph(design, arch, w)
    counts = {}
    for nd in nodes.values():
        counts[nd["kind"]] = counts.get(nd["kind"], 0) + 1
    title = "%s  --  %s (%s)  --  N = %d, W = %d" % (
        arch.TITLE, var["id"], var["title"], fl.N, w)
    title += "\\lblue box: register (bits)   white box: block module   edge label: bus width in bits   dashed: 1-bit signal   clock and reset not drawn"
    dot = os.path.join(out, "block.dot")
    with open(dot, "w") as f:
        f.write(to_dot(nodes, edges, names, title, getattr(arch, "DIAGRAM_ALIGN_REGISTERS", True)))
    docs = os.path.join(arch.dir, "docs")
    os.makedirs(docs, exist_ok=True)
    stem = os.path.join(docs, "block_%s_N%d_W%d" % (var["id"], fl.N, w))
    problems = []
    rc, _ = fl.run(["dot", "-Tsvg", "-o", stem + ".svg", dot], os.path.join(out, "dot_svg.log"))
    if rc != 0:
        problems.append("dot -Tsvg exit status %d" % rc)
    rc, _ = fl.run(["rsvg-convert", "-z", "1.6", "-b", "white", "-o", stem + ".png", stem + ".svg"],
                   os.path.join(out, "rsvg.log"))
    if rc != 0:
        problems.append("rsvg-convert exit status %d" % rc)
    reg_bits = 0
    for nid, nd in nodes.items():
        if nd["kind"] == "reg":
            reg_bits += int(re.search(r"(\d+) bit", nd["label"]).group(1))
    th = arch.theory(fl.N, w, var)
    if reg_bits != th["ff_bits"]:
        problems.append("registers in the diagram hold %d bits, theory %d" % (reg_bits, th["ff_bits"]))
    if counts.get("latch"):
        problems.append("%d latch(es) in the elaborated design" % counts["latch"])
    return {"tag": t, "status": "PASS" if not problems else "FAIL", "problems": problems,
            "svg": stem + ".svg", "png": stem + ".png", "nodes": counts, "register_bits": reg_bits,
            "edges": len(edges), "control_cells": nodes.get("ctrl", {}).get("detail", {})}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arch", required=True, help="directory name under arch/")
    ap.add_argument("--variant", action="append", help="variant id (default: all)")
    ap.add_argument("--w", type=int, action="append", help="bit width (default: 16)")
    args = ap.parse_args()
    arch = fl.load_arch(args.arch)
    todo = fl.configs(arch, args.w or [fl.MAIN_W], args.variant)
    fl.banner("block diagrams: %s (%d)" % (arch.NAME, len(todo)))
    rows = [draw(arch, var, w) for var, w in todo]
    for r in rows:
        print("  %-26s %s  %s  registers %s bit, nodes %s%s"
              % (r["tag"], r["status"], r.get("svg", "-"), r.get("register_bits", "-"),
                 r.get("nodes", "-"), "" if not r["problems"] else "  <- " + "; ".join(r["problems"])))
    fl.write_json(os.path.join(fl.results_dir(arch), "diagram.json"), {"rows": rows})
    bad = [r for r in rows if r["status"] != "PASS"]
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
