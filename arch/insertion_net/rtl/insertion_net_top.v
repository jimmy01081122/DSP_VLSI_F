// -----------------------------------------------------------------------------
// insertion_net_top -- parallel / pipelined insertion sorting network
//                      (Knuth TAOCP Vol. 3, Sec. 5.3.4; Verilog-2001)
//
//   For N elements:
//     * S = 2*N - 3 stages (for N = 8: S = 13 stages)
//     * N*(N-1)/2 ascending compare-and-exchange units (for N = 8: 28 CAEs,
//       instantiating common/rtl/cae.v -> common/rtl/cmp_gt.v)
//     * Stage s (1 .. S) compares adjacent pairs (i, i+1) where:
//         0 <= i <= min(s - 1, 2*N - 3 - s)  and  ((i + s) & 1) == 1
//
//   PIPE_EVERY = 0 : I0, fully parallel combinational network
//                    in_reg -> 13 comb stages -> out_reg   (latency 2, 2*N*W + 2 FF)
//   PIPE_EVERY = 1 : I1, one register row after every stage
//                    in_reg -> (stage -> reg) x 13         (latency 14, 14*N*W + 14 FF)
//
//   Interface matches docs/interface.md (in_ready fixed at 1).
//   Data packing: element i occupies bits [i*W +: W].
//   out_data is ascending: element 0 (bits [W-1:0]) is the smallest.
//   rst (synchronous, active high) clears only the valid flip-flops.
// -----------------------------------------------------------------------------
module insertion_net_top #(
    parameter N          = 8,
    parameter W          = 16,
    parameter PIPE_EVERY = 0
) (
    input  wire           clk,
    input  wire           rst,
    input  wire           in_valid,
    output wire           in_ready,
    input  wire [N*W-1:0] in_data,
    output wire           out_valid,
    output wire [N*W-1:0] out_data
);

    localparam NW = N * W;
    localparam S  = 2 * N - 3;
    localparam K  = (PIPE_EVERY == 0) ? 1 : PIPE_EVERY;

    assign in_ready = 1'b1;

    function is_pair_lo;
        input integer s;
        input integer i;
        integer hi_lim;
        begin
            hi_lim = ((s - 1) < (2 * N - 3 - s)) ? (s - 1) : (2 * N - 3 - s);
            is_pair_lo = (i >= 0) && (i <= hi_lim) && (((i + s) & 1) == 1);
        end
    endfunction

    // ---- input register row ------------------------------------------------
    reg [NW-1:0] in_data_q;
    reg          in_valid_q;

    always @(posedge clk)
        in_data_q <= in_data;

    always @(posedge clk)
        if (rst) in_valid_q <= 1'b0;
        else     in_valid_q <= in_valid;

    // ---- S = 2N - 3 insertion network stages -------------------------------
    genvar s, i;
    generate
        for (s = 1; s <= S; s = s + 1) begin : g_stg
            wire [NW-1:0] d_in;
            wire [NW-1:0] d_cmb;
            wire [NW-1:0] d_out;
            wire          v_in;
            wire          v_out;

            if (s == 1) begin : g_first
                assign d_in = in_data_q;
                assign v_in = in_valid_q;
            end else begin : g_chain
                assign d_in = g_stg[s-1].d_out;
                assign v_in = g_stg[s-1].v_out;
            end

            for (i = 0; i < N; i = i + 1) begin : g_wire
                if (is_pair_lo(s, i)) begin : g_cae
                    cae #(
                        .W      (W),
                        .ASCEND (1)
                    ) u_cae (
                        .in_a  (d_in[i*W +: W]),
                        .in_b  (d_in[(i+1)*W +: W]),
                        .out_a (d_cmb[i*W +: W]),
                        .out_b (d_cmb[(i+1)*W +: W])
                    );
                end else if (i == 0 || !is_pair_lo(s, i - 1)) begin : g_pass
                    assign d_cmb[i*W +: W] = d_in[i*W +: W];
                end
            end

            if ((PIPE_EVERY != 0) && (((s % K) == 0) || (s == S))) begin : g_reg
                reg [NW-1:0] d_q;
                reg          v_q;

                always @(posedge clk)
                    d_q <= d_cmb;

                always @(posedge clk)
                    if (rst) v_q <= 1'b0;
                    else     v_q <= v_in;

                assign d_out = d_q;
                assign v_out = v_q;
            end else begin : g_comb
                assign d_out = d_cmb;
                assign v_out = v_in;
            end
        end
    endgenerate

    // ---- output register row (I0 only) -------------------------------------
    generate
        if (PIPE_EVERY == 0) begin : g_out_reg
            reg [NW-1:0] out_data_q;
            reg          out_valid_q;

            always @(posedge clk)
                out_data_q <= g_stg[S].d_out;

            always @(posedge clk)
                if (rst) out_valid_q <= 1'b0;
                else     out_valid_q <= g_stg[S].v_out;

            assign out_data  = out_data_q;
            assign out_valid = out_valid_q;
        end else begin : g_out_wire
            assign out_data  = g_stg[S].d_out;
            assign out_valid = g_stg[S].v_out;
        end
    endgenerate

endmodule
