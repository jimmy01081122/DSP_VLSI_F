// -----------------------------------------------------------------------------
// insertion_linear_top -- linear shift-register insertion sorter (I2)
//                         (N = 8, 1 element per cycle, Verilog-2001)
//
//   Classic O(N) linear insertion sorter (cf. Lee & Tsai 1995; Perez-Andrade
//   et al. 2009):
//     * One input register in_q (W bits) + N sorted array registers r[0..N-1]
//       (N*W bits) + 5 control flip-flops (in_q_v, out_v, cnt[2:0]).
//     * N - 1 = 7 unsigned comparators (common/rtl/cmp_gt.v) compare in_q in
//       parallel against r[0..N-2]; control decoding uses bitwise logic only.
//     * Accepts one element every clock cycle (in_ready = 1); a set is N
//       consecutive beats.  Back-to-back sets run at N cycles per set with zero
//       idle cycles.
//     * Set-level latency (first beat accepted -> out_valid): N + 1 = 9 cycles.
//     * rst (synchronous, active high) clears control state (in_q_v, out_v,
//       cnt); data registers are not reset.
// -----------------------------------------------------------------------------
module insertion_linear_top #(
    parameter N = 8,
    parameter W = 16
) (
    input  wire           clk,
    input  wire           rst,
    input  wire           in_valid,
    output wire           in_ready,
    input  wire [W-1:0]   in_data,
    output wire           out_valid,
    output wire [N*W-1:0] out_data
);

    localparam NW = N * W;

    generate
        if ((N != 8) || (W < 1)) begin : g_bad_param
            illegal_insertion_linear_parameters u_illegal_parameters ();
        end
    endgenerate

    assign in_ready = 1'b1;

    // ---- input register and control state ----------------------------------
    reg [W-1:0]  in_q;
    reg          in_q_v;
    reg          out_v;
    reg [2:0]    cnt;
    reg [NW-1:0] r;

    // 3-bit cnt (0..7) -> 7-bit unary mask: occ[i] = 1 iff i < cnt
    // Pure bitwise logic so cmp_gt count equals the N - 1 data comparators.
    wire [N-2:0] occ;
    assign occ[0] = (cnt != 3'd0);
    assign occ[1] = cnt[2] | cnt[1];
    assign occ[2] = cnt[2] | (cnt[1] & cnt[0]);
    assign occ[3] = cnt[2];
    assign occ[4] = cnt[2] & (cnt[1] | cnt[0]);
    assign occ[5] = cnt[2] & cnt[1];
    assign occ[6] = cnt[2] & cnt[1] & cnt[0];

    // ---- N - 1 parallel comparators: cmp[j] = (r[j] > in_q) ----------------
    wire [N-2:0] cmp;
    wire [N-2:0] shift;

    genvar j;
    generate
        for (j = 0; j < N - 1; j = j + 1) begin : g_cmp
            cmp_gt #(.W(W)) u_cmp (
                .a  (r[j*W +: W]),
                .b  (in_q),
                .gt (cmp[j])
            );
            assign shift[j] = occ[j] & cmp[j];
        end
    endgenerate

    // ---- next-state insertion muxes ----------------------------------------
    wire [NW-1:0] r_next;

    // slot 0: keep r[0] if occupied and r[0] <= in_q, else insert in_q
    assign r_next[0 +: W] = (occ[0] & ~cmp[0]) ? r[0 +: W] : in_q;

    // slots 1 .. N-2: shift right if previous slot shifted, else keep if
    // occupied and r[i] <= in_q, else insert in_q
    genvar i;
    generate
        for (i = 1; i < N - 1; i = i + 1) begin : g_slot
            assign r_next[i*W +: W] = shift[i-1]         ? r[(i-1)*W +: W] :
                                      (occ[i] & ~cmp[i]) ? r[i*W +: W]     :
                                                           in_q;
        end
    endgenerate

    // slot N-1: shift right if slot N-2 shifted, else insert in_q
    assign r_next[(N-1)*W +: W] = shift[N-2] ? r[(N-2)*W +: W] : in_q;

    // ---- sequential updates ------------------------------------------------
    wire cnt_last = (cnt == 3'd7);

    always @(posedge clk) begin
        in_q <= in_data;
        if (in_q_v)
            r <= r_next;
    end

    always @(posedge clk) begin
        if (rst) begin
            in_q_v <= 1'b0;
            out_v  <= 1'b0;
            cnt    <= 3'd0;
        end else begin
            in_q_v <= in_valid;
            out_v  <= in_q_v & cnt_last;
            if (in_q_v)
                cnt <= cnt_last ? 3'd0 : (cnt + 3'd1);
        end
    end

    assign out_valid = out_v;
    assign out_data  = r;

endmodule
