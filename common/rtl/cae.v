// -----------------------------------------------------------------------------
// cae -- compare-and-exchange element, fixed direction (purely combinational)
//
//   One unsigned comparator (cmp_gt) and two W-bit 2:1 multiplexers.
//
//   in_a  : value on wire i
//   in_b  : value on wire i+d
//   out_a : value driven back to wire i
//   out_b : value driven back to wire i+d
//
//   ASCEND = 1 : out_a = min(in_a, in_b), out_b = max(in_a, in_b)
//   ASCEND = 0 : out_a = max(in_a, in_b), out_b = min(in_a, in_b)
//
//   The same comparator (in_a > in_b) serves both directions; ASCEND is a
//   parameter and only selects the polarity of the multiplexer select.
//   For a direction that changes at run time use cae_dir.
// -----------------------------------------------------------------------------
module cae #(
    parameter W      = 16,
    parameter ASCEND = 1
) (
    input  wire [W-1:0] in_a,
    input  wire [W-1:0] in_b,
    output wire [W-1:0] out_a,
    output wire [W-1:0] out_b
);

    wire a_gt_b;   // comparator
    wire swap;     // multiplexer select

    cmp_gt #(.W(W)) u_cmp (
        .a  (in_a),
        .b  (in_b),
        .gt (a_gt_b)
    );

    assign swap  = (ASCEND != 0) ? a_gt_b : ~a_gt_b;

    assign out_a = swap ? in_b : in_a;
    assign out_b = swap ? in_a : in_b;

endmodule
