// -----------------------------------------------------------------------------
// bitonic_stage -- one stage of the bitonic sorting network (combinational)
//
//   Stage (P, Q) holds N/2 compare-and-exchange elements (cae, fixed
//   direction) with distance D = 2^Q.  For every wire index i (0 <= i < N) whose bit Q is 0:
//
//       cae connects wire i and wire i + D
//       ascending  if bit 0 of (i >> P) is 0
//       descending otherwise
//
//   The generate loop runs over k = 0 .. N/2-1.  The k-th element sits on
//   wire i = k with a 0 inserted at bit position Q, which enumerates exactly
//   the indices whose bit Q is 0, in increasing order.
//
//   Data packing: element i occupies bits [i*W +: W] of the bus.
// -----------------------------------------------------------------------------
module bitonic_stage #(
    parameter N = 8,    // number of elements, power of two
    parameter W = 16,   // bits per element
    parameter P = 1,    // merge round, 1 .. log2(N)
    parameter Q = 0     // distance exponent, 0 .. P-1
) (
    input  wire [N*W-1:0] in_data,
    output wire [N*W-1:0] out_data
);

    localparam D = (1 << Q);   // compare distance

    // Lower wire index of the k-th element: k with a 0 inserted at bit Q.
    // (Constant function: Verilog-2001 does not allow localparam inside a
    // generate block.)
    function integer lower_wire;
        input integer k;
        begin
            lower_wire = ((k >> Q) << (Q + 1)) | (k & (D - 1));
        end
    endfunction

    genvar k;
    generate
        for (k = 0; k < N/2; k = k + 1) begin : g_cae
            cae #(
                .W      (W),
                .ASCEND ((((lower_wire(k) >> P) & 1) == 0) ? 1 : 0)
            ) u_cae (
                .in_a  (in_data [ lower_wire(k)      * W +: W]),
                .in_b  (in_data [(lower_wire(k) + D) * W +: W]),
                .out_a (out_data[ lower_wire(k)      * W +: W]),
                .out_b (out_data[(lower_wire(k) + D) * W +: W])
            );
        end
    endgenerate

endmodule
