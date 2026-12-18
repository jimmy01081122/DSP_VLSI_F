// -----------------------------------------------------------------------------
// cae_en -- compare-and-exchange element with a run-time direction and an
//           enable.  With en = 0 the two inputs pass through unchanged.
//
//   Same structure as common/rtl/cae_dir.v (one comparator cmp_gt, two
//   swap multiplexers); the only addition is the AND of the swap signal with
//   en, so that a step of the shuffle schedule that compares nothing can use
//   the same hardware.  The comparator stays the shared module cmp_gt, so
//   the flow counts it as one CAE and books its area as compare logic.
// -----------------------------------------------------------------------------
module cae_en #(
    parameter W = 16
) (
    input  wire         en,       // 0: pass a and b through
    input  wire         ascend,   // 1: smaller value to out_a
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

    assign swap  = en & (ascend ? a_gt_b : ~a_gt_b);

    assign out_a = swap ? in_b : in_a;
    assign out_b = swap ? in_a : in_b;

endmodule
