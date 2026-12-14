// -----------------------------------------------------------------------------
// cae_dir -- compare-and-exchange element, direction selected at run time
//            (purely combinational)
//
//   Same datapath as cae (one cmp_gt, two W-bit 2:1 multiplexers) plus one
//   XNOR on the multiplexer select.  Meant for folded architectures, where
//   one physical element serves network positions of both directions.
//
//   ascend = 1 : out_a = min(in_a, in_b), out_b = max(in_a, in_b)
//   ascend = 0 : out_a = max(in_a, in_b), out_b = min(in_a, in_b)
//
//   For every value of ascend the outputs equal those of
//   cae #(.ASCEND(ascend)); common/tb/tb_cae.sv checks this.
// -----------------------------------------------------------------------------
module cae_dir #(
    parameter W = 16
) (
    input  wire         ascend,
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

    assign swap  = ascend ? a_gt_b : ~a_gt_b;

    assign out_a = swap ? in_b : in_a;
    assign out_b = swap ? in_a : in_b;

endmodule
