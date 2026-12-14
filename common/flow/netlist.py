#!/usr/bin/env python3
"""Helpers for the mapped netlists written by Yosys (write_json).

  * Liberty: cell areas, which cells are sequential, which pins are clocks.
  * Netlist: cell statistics per class (register / compare logic / the rest).
  * Timing netlist: the flattened mapped netlist as a BLIF file for ABC, with
    every flip-flop cut open (its outputs become primary inputs, its data
    inputs become primary outputs), so that `stime` measures the longest
    combinational path between registers / ports on the final netlist.

Nothing here depends on the architecture.
"""
import json
import re

COMPARATOR_MODULE = "cmp_gt"     # common/rtl/cmp_gt.v, kept as a hierarchy level


# ----------------------------------------------------------------------------
# Liberty
# ----------------------------------------------------------------------------
class LibCell:
    def __init__(self, name):
        self.name = name
        self.area = None
        self.sequential = False
        self.clock_pins = set()
        self.pins = {}            # pin name -> "input" / "output" / ...

    def __repr__(self):
        return "LibCell(%s, area=%s, seq=%s)" % (self.name, self.area,
                                                 self.sequential)


def _block_end(text, start):
    """Index just past the '}' that closes the '{' at text[start]."""
    depth = 0
    i = start
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"':                       # skip strings (may hold braces)
            j = text.find('"', i + 1)
            while j > 0 and text[j - 1] == "\\":
                j = text.find('"', j + 1)
            i = j if j > 0 else n
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced braces in the liberty file")


def read_liberty(path):
    """Return {cell name: LibCell} for every cell of the library."""
    with open(path) as f:
        text = f.read()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)       # comments
    cells = {}
    for m in re.finditer(r"\bcell\s*\(\s*\"?([A-Za-z0-9_]+)\"?\s*\)\s*\{", text):
        end = _block_end(text, m.end() - 1)
        body = text[m.end():end - 1]
        cell = LibCell(m.group(1))
        # the area attribute of the cell itself comes before the first group
        am = re.search(r"\barea\s*:\s*([0-9.eE+-]+)\s*;", body)
        if am:
            cell.area = float(am.group(1))
        if re.search(r"\b(ff|latch|statetable)\s*\(", body):
            cell.sequential = True
        for pm in re.finditer(r"\bpin\s*\(\s*\"?([A-Za-z0-9_]+)\"?\s*\)\s*\{", body):
            pend = _block_end(body, pm.end() - 1)
            pbody = body[pm.end():pend - 1]
            dm = re.search(r"\bdirection\s*:\s*\"?(\w+)\"?\s*;", pbody)
            cell.pins[pm.group(1)] = dm.group(1) if dm else "?"
            if re.search(r"\bclock\s*:\s*\"?true\"?\s*;", pbody):
                cell.clock_pins.add(pm.group(1))
        cells[cell.name] = cell
    if not cells:
        raise ValueError("no cells found in %s" % path)
    return cells


# ----------------------------------------------------------------------------
# Yosys JSON netlists
# ----------------------------------------------------------------------------
def load_json(path):
    with open(path) as f:
        return json.load(f)


def module_names(design, base):
    """Names of the modules derived from `base` (parametrised copies are
    called $paramod...\\base\\W=...)."""
    out = []
    for name in design["modules"]:
        plain = name.lstrip("\\")
        if plain == base or re.search(r"(^|\\)%s(\\|$)" % re.escape(base), name):
            out.append(name)
    return out


def area_breakdown(design, top, lib):
    """Walk the (hierarchical) mapped netlist below `top`.

    Returns a dict with, for the whole design:
      cells            {cell type: count}
      area_total       um^2, all cells
      area_reg         um^2, sequential cells
      area_cmp         um^2, combinational cells inside comparator modules
      area_other       um^2, every other combinational cell (MUX, control)
      ff_bits          number of sequential cells
      comparators      number of comparator module instances
      unknown          cell types that are not in the library (should be [])
    """
    mods = design["modules"]
    cmp_mods = set(module_names(design, COMPARATOR_MODULE))
    res = {"cells": {}, "area_total": 0.0, "area_reg": 0.0, "area_cmp": 0.0,
           "area_other": 0.0, "ff_bits": 0, "comparators": 0, "unknown": [],
           "cells_reg": 0, "cells_cmp": 0, "cells_other": 0}

    def walk(mod_name, in_cmp, mult):
        for cell in mods[mod_name]["cells"].values():
            t = cell["type"]
            if t in mods and not mods[t].get("attributes", {}).get("blackbox") \
                    and mods[t]["cells"]:
                is_cmp = t in cmp_mods
                if is_cmp:
                    res["comparators"] += mult
                walk(t, in_cmp or is_cmp, mult)
                continue
            if t in mods and t in cmp_mods:       # empty comparator (W = 0)
                res["comparators"] += mult
                continue
            lc = lib.get(t.lstrip("\\"))
            if lc is None or lc.area is None:
                if t not in res["unknown"]:
                    res["unknown"].append(t)
                continue
            res["cells"][lc.name] = res["cells"].get(lc.name, 0) + mult
            res["area_total"] += lc.area * mult
            if lc.sequential:
                res["area_reg"] += lc.area * mult
                res["ff_bits"] += mult
                res["cells_reg"] += mult
            elif in_cmp:
                res["area_cmp"] += lc.area * mult
                res["cells_cmp"] += mult
            else:
                res["area_other"] += lc.area * mult
                res["cells_other"] += mult

    walk(top, False, 1)
    return res


def find_top(design):
    tops = [n for n, m in design["modules"].items()
            if m.get("attributes", {}).get("top")]
    if len(tops) != 1:
        raise ValueError("expected exactly one top module, found %r" % tops)
    return tops[0]


# ----------------------------------------------------------------------------
# Timing netlist for ABC
# ----------------------------------------------------------------------------
def write_sta_blif(design, top, lib, blif_path, tie0=("LOGIC0_X1", "Z"),
                   tie1=("LOGIC1_X1", "Z")):
    """Write the flattened mapped netlist of `top` as BLIF with the
    flip-flops cut open.

    Returns a dict:
      names      {blif net name: [readable descriptions]}   (start / end points)
      pi_nets    primary inputs in file order  (ABC calls them pi0, pi1, ...)
      po_nets    primary outputs in file order (po0, po1, ...)
      gates      number of combinational gates written
      ffs        number of sequential cells cut
      pis, pos   number of primary inputs / outputs
      drivers    {net: (cell name, [input nets])} for comparator_depth()
      kind       {net: "register output" / "input port" / "register input" /
                  "output port"} for the primary inputs and outputs
    """
    mod = design["modules"][top]

    def net(bit):
        return "n%d" % bit

    # readable names for nets
    bitname = {}
    for name, nn in mod["netnames"].items():
        bits = nn["bits"]
        for i, b in enumerate(bits):
            if isinstance(b, int):
                label = name if len(bits) == 1 else "%s[%d]" % (name, i)
                # several names can denote one net: prefer public names,
                # then the fewest hierarchy levels, then alphabetical order
                key = ("$" in name, name.count("."), label)
                if b not in bitname or key < bitname[b][0]:
                    bitname[b] = (key, label)
    bitname = {b: v[1] for b, v in bitname.items()}

    pis, pos = [], []                  # (bit, description)
    for pname, port in mod["ports"].items():
        for i, b in enumerate(port["bits"]):
            if not isinstance(b, int):
                continue
            label = pname if len(port["bits"]) == 1 else "%s[%d]" % (pname, i)
            if port["direction"] == "input":
                pis.append((b, "port %s" % label))
            elif port["direction"] == "output":
                pos.append((b, "port %s" % label))

    gates = []
    drivers = {}
    n_ff = 0
    need_tie = {"0": False, "1": False}
    for cname, cell in mod["cells"].items():
        t = cell["type"].lstrip("\\")
        lc = lib.get(t)
        if lc is None:
            raise ValueError("cell %s of type %s is not in the library "
                             "(is the netlist flattened and mapped?)"
                             % (cname, cell["type"]))
        dirs = cell.get("port_directions", {})
        if lc.sequential:
            n_ff += 1
            for pin, bits in cell["connections"].items():
                d = dirs.get(pin) or lc.pins.get(pin)
                for b in bits:
                    if not isinstance(b, int):
                        continue
                    if d == "output":
                        pis.append((b, "register %s.%s" % (cname, pin)))
                    elif pin not in lc.clock_pins:
                        pos.append((b, "register %s.%s" % (cname, pin)))
            continue
        conns = []
        ins, outs = [], []
        for pin, bits in cell["connections"].items():
            if len(bits) != 1:
                raise ValueError("pin %s of %s is not one bit wide" % (pin, cname))
            b = bits[0]
            if isinstance(b, int):
                conns.append("%s=%s" % (pin, net(b)))
                d = dirs.get(pin) or lc.pins.get(pin)
                (outs if d == "output" else ins).append(net(b))
            elif b in ("0", "1"):
                need_tie[b] = True
                conns.append("%s=$const%s" % (pin, b))
            else:
                # x / z on an input: treat as constant 0 for timing
                need_tie["0"] = True
                conns.append("%s=$const0" % pin)
        gates.append(".gate %s %s" % (t, " ".join(conns)))
        if len(outs) != 1:
            raise ValueError("cell %s (%s) has %d connected outputs"
                             % (cname, t, len(outs)))
        drivers[outs[0]] = (cname, ins)

    pi_bits, po_bits, names = [], [], {}
    pi_kind, po_kind = {}, {}
    seen = set()
    for b, desc in pis:
        if b not in seen:
            seen.add(b)
            pi_bits.append(b)
        pi_kind.setdefault(net(b), "input port" if desc.startswith("port ")
                           else "register output")
    seen = set()
    for b, desc in pos:
        if b not in seen:
            seen.add(b)
            po_bits.append(b)
        if desc.startswith("port "):
            po_kind[net(b)] = "output port"
        else:
            po_kind.setdefault(net(b), "register input")
    for b in set(pi_bits) | set(po_bits):
        names[net(b)] = bitname.get(b, net(b))

    def wrap(keyword, items):
        lines, cur = [], keyword
        for it in items:
            if len(cur) + len(it) + 1 > 78:
                lines.append(cur + " \\")
                cur = " " + it
            else:
                cur += " " + it
        lines.append(cur)
        return "\n".join(lines)

    with open(blif_path, "w") as f:
        f.write(".model sta\n")
        f.write(wrap(".inputs", [net(b) for b in pi_bits]) + "\n")
        f.write(wrap(".outputs", [net(b) for b in po_bits]) + "\n")
        if need_tie["0"]:
            f.write(".gate %s %s=$const0\n" % tie0)
        if need_tie["1"]:
            f.write(".gate %s %s=$const1\n" % tie1)
        f.write("\n".join(gates) + "\n")
        f.write(".end\n")
    return {"names": names, "gates": len(gates), "ffs": n_ff,
            "pis": len(pi_bits), "pos": len(po_bits),
            "pi_nets": [net(b) for b in pi_bits],
            "po_nets": [net(b) for b in po_bits],
            "pi_kind": pi_kind, "po_kind": po_kind,
            "drivers": drivers,
            "ties": [k for k, v in need_tie.items() if v]}


def comparator_instance(cell_name):
    """Hierarchical name of the comparator instance a flattened cell came
    from (cells of cmp_gt instances are called <path>.u_cmp.<cell>), or
    None."""
    m = re.match(r"^(.*?\bu_cmp)\.", cell_name.lstrip("\\"))
    return m.group(1) if m else None


def comparator_depth(info, start_net=None):
    """Largest number of comparator instances on a combinational path.

    For every net of the timing netlist: the maximum, over all paths from a
    primary input (a register output or an input port) to this net, of the
    number of comparator instances the path runs through.  With start_net
    only paths that begin at that primary input count; nets it cannot reach
    get None.

    This is a property of the netlist structure, independent of any delay
    model.  Returns {net: depth}.
    """
    drivers = info["drivers"]
    inst_of = {}
    depth = {}
    for pi in info["pi_nets"]:
        depth[pi] = 0 if (start_net is None or pi == start_net) else None
    # iterative post-order walk from every primary output
    for po in info["po_nets"]:
        stack = [po]
        while stack:
            n = stack[-1]
            if n in depth:
                stack.pop()
                continue
            if n not in drivers:               # undriven net / constant
                depth[n] = None if start_net is not None else 0
                stack.pop()
                continue
            cname, ins = drivers[n]
            todo = [i for i in ins if i not in depth]
            if todo:
                stack.extend(todo)
                continue
            inst = comparator_instance(cname)
            inst_of[n] = inst
            best = None
            for i in ins:
                d = depth[i]
                if d is None:
                    continue
                if inst is not None and inst_of.get(i) != inst:
                    d += 1
                if best is None or d > best:
                    best = d
            depth[n] = best
            stack.pop()
    return depth


# ----------------------------------------------------------------------------
# ABC `stime -p` output
# ----------------------------------------------------------------------------
def parse_stime(text):
    """Parse the report printed by ABC's `stime -p`.

    Returns {"delay_ps", "area", "gates", "path": [...], "start", "end"} or
    None if no timing summary is present.  `path` lists the gates of the
    critical path in order (cell type, delay contribution in ps, fanout).
    """
    text = re.sub(r"\x1b\[[0-9;]*m", "", text.replace("\r", ""))
    sm = None
    for sm in re.finditer(r"WireLoad\s*=\s*\"[^\"]*\"\s+Gates\s*=\s*(\d+).*?"
                          r"Area\s*=\s*([0-9.]+).*?Delay\s*=\s*([0-9.]+)\s*ps",
                          text):
        pass
    if sm is None:
        return None
    res = {"gates": int(sm.group(1)), "area": float(sm.group(2)),
           "delay_ps": float(sm.group(3)), "path": [], "start": None,
           "end": None, "start_pi": None, "end_po": None}
    tail = text[sm.end():]
    for line in tail.splitlines():
        pm = re.match(r"\s*Path\s+(\d+)\s+--\s+(\d+)\s*:\s*(\d+)\s+(\d+)\s+(\S+)"
                      r"\s+A\s*=\s*([0-9.]+)\s+Df\s*=\s*([0-9.]+)\s+(-?[0-9.]+)\s*ps"
                      r"(?:\s+S\s*=\s*([0-9.]+)\s*ps)?"
                      r"(?:\s+Cin\s*=\s*([0-9.]+)\s*ff)?"
                      r"(?:\s+Cout\s*=\s*([0-9.]+)\s*ff)?", line)
        if pm:
            res["path"].append({
                "index": int(pm.group(1)), "node": int(pm.group(2)),
                "fanin": int(pm.group(3)), "fanout": int(pm.group(4)),
                "cell": pm.group(5), "area": float(pm.group(6)),
                "arrival_ps": float(pm.group(7)),
                "slew_ps": float(pm.group(9)) if pm.group(9) else None,
                "cout_ff": float(pm.group(11)) if pm.group(11) else None})
            continue
        em = re.match(r"\s*Start-point\s*=\s*pi(\d+)\s*(?:\((.*?)\))?\.\s*"
                      r"End-point\s*=\s*po(\d+)\s*(?:\((.*?)\))?\.", line)
        if em:
            res["start_pi"] = int(em.group(1))
            res["end_po"] = int(em.group(3))
            res["start"] = (em.group(2) or "").strip() or None
            res["end"] = (em.group(4) or "").strip() or None
    return res
