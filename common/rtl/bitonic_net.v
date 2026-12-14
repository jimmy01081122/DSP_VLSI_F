// -----------------------------------------------------------------------------
// bitonic_net -- the S = n(n+1)/2 stages of the bitonic sorting network,
//                n = log2(N), with optional pipeline registers between stages
//
//   Stage order (s = 1 .. S):
//       for p = 1 .. n
//         for q = p-1 downto 0        -> bitonic_stage #(.P(p), .Q(q))
//
//   PIPE_EVERY = 0      : no register between stages (fully parallel,
//                         combinational; clk and rst are unused)
//   PIPE_EVERY = k >= 1 : a row of N*W data flip-flops (plus one valid
//                         flip-flop) after stage s when s is a multiple of k
//                         or s = S.  k = 1 is the stage-pipelined network.
//
//   The valid bit travels with the data.  rst (synchronous, active high)
//   clears only the valid flip-flops; data flip-flops are not reset.
//
//   Per-stage signals live in the generate scope g_stg[s] (s = 1 .. S):
//       g_stg[s].d_in   bus entering stage s
//       g_stg[s].d_cmb  combinational output of stage s
//       g_stg[s].d_out  bus leaving stage s (registered or not)
// -----------------------------------------------------------------------------
module bitonic_net #(
    parameter N          = 8,    // number of elements, power of two
    parameter W          = 16,   // bits per element
    parameter PIPE_EVERY = 0     // 0: combinational, k: register every k stages
) (
    input  wire           clk,
    input  wire           rst,
    input  wire           in_valid,
    input  wire [N*W-1:0] in_data,
    output wire           out_valid,
    output wire [N*W-1:0] out_data
);

    // ---- constant functions (Verilog-2001 has no $clog2) -------------------
    function integer clog2;
        input integer value;
        integer v;
        begin
            v     = value - 1;
            clog2 = 0;
            while (v > 0) begin
                clog2 = clog2 + 1;
                v     = v >> 1;
            end
        end
    endfunction

    // merge round p of stage s (s counted from 1): smallest p with
    // s <= p(p+1)/2
    function integer stage_p;
        input integer s;
        integer p;
        begin
            stage_p = 0;
            for (p = 1; p <= 32; p = p + 1)
                if (stage_p == 0 && s <= (p * (p + 1)) / 2)
                    stage_p = p;
        end
    endfunction

    // distance exponent q of stage s: round p starts after p(p-1)/2 stages
    // and counts q = p-1 downto 0
    function integer stage_q;
        input integer s;
        integer p;
        integer pp;
        begin
            pp = 0;
            for (p = 1; p <= 32; p = p + 1)
                if (pp == 0 && s <= (p * (p + 1)) / 2)
                    pp = p;
            stage_q = (pp - 1) - (s - 1 - (pp * (pp - 1)) / 2);
        end
    endfunction

    localparam LOGN = clog2(N);
    localparam S    = (LOGN * (LOGN + 1)) / 2;          // number of stages
    localparam NW   = N * W;
    localparam K    = (PIPE_EVERY == 0) ? 1 : PIPE_EVERY; // safe modulus

    genvar s;
    generate
        for (s = 1; s <= S; s = s + 1) begin : g_stg
            wire [NW-1:0] d_in;
            wire [NW-1:0] d_cmb;
            wire [NW-1:0] d_out;
            wire          v_in;
            wire          v_out;

            // ---- input of this stage ---------------------------------------
            if (s == 1) begin : g_first
                assign d_in = in_data;
                assign v_in = in_valid;
            end else begin : g_chain
                assign d_in = g_stg[s-1].d_out;
                assign v_in = g_stg[s-1].v_out;
            end

            // ---- N/2 compare-and-exchange elements -------------------------
            bitonic_stage #(
                .N (N),
                .W (W),
                .P (stage_p(s)),
                .Q (stage_q(s))
            ) u_stage (
                .in_data  (d_in),
                .out_data (d_cmb)
            );

            // ---- optional pipeline register row ----------------------------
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
            end else begin : g_wire
                assign d_out = d_cmb;
                assign v_out = v_in;
            end
        end
    endgenerate

    assign out_data  = g_stg[S].d_out;
    assign out_valid = g_stg[S].v_out;

endmodule
