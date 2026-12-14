// -----------------------------------------------------------------------------
// cmp_gt -- unsigned magnitude comparator, gt = (a > b)
//
//   The only comparator of the project.  Every compare-and-exchange element
//   (cae, cae_dir) of every architecture instantiates this module, and the
//   synthesis flow (common/flow/synth.py) relies on it:
//
//     * keep_hierarchy stops Yosys from flattening it, so the number of
//       cmp_gt instances in the mapped netlist IS the number of comparators
//       in the hardware ("CAE count, actual");
//     * the area of the cells inside the cmp_gt instances is reported as
//       "compare logic"; everything else that is not a flip-flop is reported
//       as "MUX and control".
//
//   Do not write (a > b) anywhere else in synthesizable code -- instantiate
//   this module, otherwise the comparator is counted as MUX / control.
// -----------------------------------------------------------------------------
(* keep_hierarchy *)
module cmp_gt #(
    parameter W = 16
) (
    input  wire [W-1:0] a,
    input  wire [W-1:0] b,
    output wire         gt
);

    assign gt = (a > b);

endmodule
