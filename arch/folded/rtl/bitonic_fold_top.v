// -----------------------------------------------------------------------------
// bitonic_fold_top -- folded bitonic sorter with CAES physical CAEs
//
//   The (N/2)*S compare-and-exchange operations of the bitonic network are
//   executed CAES at a time on CAES physical CAEs (common/rtl/cae_dir.v), in
//   the order of the network: stage 1 first; inside a stage the pairs in the
//   order of their lower wire.  One set therefore takes
//
//       F = S * T   clock cycles,   T = (N/2) / CAES  steps per stage
//
//   (F is the folding factor).  Two settings are architectures of their own:
//
//       CAES = N/2 : stage-folded sorter     (A2)  one stage per cycle, F = S
//       CAES = 1   : fully sequential sorter (A3)  one CAE,  F = (N/2)*S
//
//   Folding sets: physical CAE m executes, in step t of stage s, the pair
//   number k = t*CAES + m of that stage (pairs counted by lower wire).
//
//   Storage: an input register row in_q (a set waits here for one cycle, so
//   that every timing path starts at a register, as in parallel / pipelined)
//   and one work register row r.  The first operation of a set reads in_q, all
//   later ones read r, and every operation writes r; after the last operation
//   r holds the sorted set and is the output register.
//
//   Interface (set level, ready / valid on the input side, docs/interface.md):
//     a set is accepted at a rising edge with in_valid = in_ready = 1, rst = 0
//     in_ready is 1 only when the set can start in the very next cycle, so
//     the latency is fixed:
//         latency        = 1 + F cycles (accepting edge -> out_valid sampled)
//         cycles per set = F            (back-to-back sets)
//     out_valid is a one-cycle pulse; out_data is ascending, element i at
//     [i*W +: W].  rst (synchronous, active high) clears the control state
//     only; a set that is inside the sorter at that moment is dropped.
//
//   Verilog-2001.  Parameters: N a power of two >= 2, W >= 1, CAES a power of
//   two that divides N/2.
// -----------------------------------------------------------------------------
module bitonic_fold_top #(
    parameter N    = 8,
    parameter W    = 16,
    parameter CAES = 4      // N/2: stage-folded (A2); 1: fully sequential (A3)
) (
    input  wire           clk,
    input  wire           rst,
    input  wire           in_valid,
    output wire           in_ready,
    input  wire [N*W-1:0] in_data,
    output wire           out_valid,
    output wire [N*W-1:0] out_data
);

    // ---- constant functions ---------------------------------------------------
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

    // (p, q) of stage s (s = 1 .. S), same definition as common/rtl/bitonic_net.v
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

    // lower wire of pair k in a stage with distance 2^q (same as bitonic_stage.v)
    function integer pair_lo;
        input integer q;
        input integer k;
        begin
            pair_lo = ((k >> q) << (q + 1)) | (k & ((1 << q) - 1));
        end
    endfunction

    // number of the pair that wire i belongs to in a stage with distance 2^q
    function integer pair_of;
        input integer q;
        input integer i;
        begin
            pair_of = ((i >> (q + 1)) << q) | (i & ((1 << q) - 1));
        end
    endfunction

    localparam LOGN = clog2(N);
    localparam S    = (LOGN * (LOGN + 1)) / 2;        // network stages
    localparam NW   = N * W;
    localparam T    = (N / 2) / ((CAES < 1) ? 1 : CAES);   // steps per stage
    localparam SB   = (S > 1) ? clog2(S) : 1;         // stage counter bits
    localparam TB   = (T > 1) ? clog2(T) : 1;         // step counter bits

    // ---- parameter check ------------------------------------------------------
    generate
        if ((N < 2) || ((N & (N - 1)) != 0) || (W < 1) || (CAES < 1) ||
            ((CAES & (CAES - 1)) != 0) || (CAES * 2 > N)) begin : g_bad_param
            // N a power of two >= 2, W >= 1, CAES a power of two <= N/2
            illegal_bitonic_fold_parameters u_illegal_parameters ();
        end
    endgenerate

    // ---- control --------------------------------------------------------------
    reg           in_q_v;      // a set is waiting in in_q
    reg           busy;        // a set is being sorted in r
    reg  [SB-1:0] s_cnt;       // stage of the operation of this cycle, 0 .. S-1
    reg           out_v;

    wire [S-1:0]  s_oh;        // one-hot stage
    wire [T-1:0]  t_oh;        // one-hot step
    wire          t_last;      // last step of the stage
    wire          s_last;
    wire          start;       // first operation of a set (reads in_q)
    wire          op;          // an operation is executed in this cycle
    wire          last;        // ... and it is the last one of the set

    assign start    = in_q_v & ~busy;
    assign op       = start | busy;
    assign s_last   = s_oh[S-1];
    assign last     = s_last & t_last;
    assign in_ready = ~in_q_v & (~busy | last);

    genvar si, ti, qi, m, i;

    generate
        for (si = 0; si < S; si = si + 1) begin : g_soh
            assign s_oh[si] = (s_cnt == si);
        end

        if (T > 1) begin : g_step
            reg [TB-1:0] t_cnt;                // step inside the stage, 0 .. T-1
            always @(posedge clk) begin
                if (rst)
                    t_cnt <= {TB{1'b0}};
                else if (op)
                    t_cnt <= t_last ? {TB{1'b0}} : (t_cnt + 1'b1);
            end
            for (ti = 0; ti < T; ti = ti + 1) begin : g_toh
                assign t_oh[ti] = (t_cnt == ti);
            end
            assign t_last = t_oh[T-1];
        end else begin : g_nostep
            assign t_oh   = 1'b1;
            assign t_last = 1'b1;
        end
    endgenerate

    always @(posedge clk) begin
        if (rst) begin
            in_q_v <= 1'b0;
            busy   <= 1'b0;
            s_cnt  <= {SB{1'b0}};
            out_v  <= 1'b0;
        end else begin
            if (in_valid & in_ready)
                in_q_v <= 1'b1;
            else if (start)
                in_q_v <= 1'b0;

            if (op) begin
                busy <= ~last;
                if (last)
                    s_cnt <= {SB{1'b0}};
                else if (t_last)
                    s_cnt <= s_cnt + 1'b1;
            end

            out_v <= op & last;
        end
    end

    // ---- data -----------------------------------------------------------------
    reg  [NW-1:0] in_q;        // input register row (not reset)
    reg  [NW-1:0] r;           // work / output register row (not reset)
    wire [NW-1:0] src;         // operands of this cycle come from here
    wire [NW-1:0] nxt;         // next value of r

    wire [CAES*W-1:0] cae_lo;  // out_a of every physical CAE
    wire [CAES*W-1:0] cae_hi;  // out_b of every physical CAE

    assign src = start ? in_q : r;

    always @(posedge clk)
        if (in_valid & in_ready)
            in_q <= in_data;

    always @(posedge clk)
        if (op)
            r <= nxt;

    // distance of this cycle, one-hot: q_oh[q] = 1 when the stage compares
    // wires that are 2^q apart (the wiring depends only on q, not on p)
    wire [LOGN-1:0] q_oh;
    generate
        for (qi = 0; qi < LOGN; qi = qi + 1) begin : g_qoh
            wire [S-1:0] is_q;
            for (si = 0; si < S; si = si + 1) begin : g_s
                assign is_q[si] = (stage_q(si + 1) == qi) ? s_oh[si] : 1'b0;
            end
            assign q_oh[qi] = |is_q;
        end
    endgenerate

    // operand multiplexers and the physical CAEs
    generate
        for (m = 0; m < CAES; m = m + 1) begin : g_cae
            // AND-OR multiplexers over the N wires.  Wire i is operand a (b)
            // of this CAE in every (distance, step) in which it is the lower
            // (upper) wire of the CAE's pair; a wire that never is has the
            // constant select 0 and disappears in synthesis.
            wire [N-1:0]    a_sel;
            wire [N-1:0]    b_sel;
            wire [N*W-1:0]  a_term;
            wire [N*W-1:0]  b_term;
            wire [S*T-1:0]  asc_term;
            reg  [W-1:0]    op_a;
            reg  [W-1:0]    op_b;
            wire [W-1:0]    out_a;
            wire [W-1:0]    out_b;
            integer         x;

            for (i = 0; i < N; i = i + 1) begin : g_w
                wire [LOGN*T-1:0] a_from;
                wire [LOGN*T-1:0] b_from;
                for (qi = 0; qi < LOGN; qi = qi + 1) begin : g_q
                    for (ti = 0; ti < T; ti = ti + 1) begin : g_t
                        // pair ti*CAES + m of a stage with distance 2^qi
                        assign a_from[qi*T+ti] =
                            (pair_lo(qi, ti*CAES+m) == i)
                                ? (q_oh[qi] & t_oh[ti]) : 1'b0;
                        assign b_from[qi*T+ti] =
                            (pair_lo(qi, ti*CAES+m) + (1 << qi) == i)
                                ? (q_oh[qi] & t_oh[ti]) : 1'b0;
                    end
                end
                assign a_sel[i] = |a_from;
                assign b_sel[i] = |b_from;
                assign a_term[i*W +: W] = {W{a_sel[i]}} & src[i*W +: W];
                assign b_term[i*W +: W] = {W{b_sel[i]}} & src[i*W +: W];
            end

            // direction: ascending when bit p of the lower wire is 0
            for (si = 0; si < S; si = si + 1) begin : g_s
                for (ti = 0; ti < T; ti = ti + 1) begin : g_t
                    assign asc_term[si*T+ti] =
                        (((pair_lo(stage_q(si + 1), ti*CAES+m) >> stage_p(si + 1)) & 1) == 0)
                            ? (s_oh[si] & t_oh[ti]) : 1'b0;
                end
            end

            always @* begin
                op_a = {W{1'b0}};
                op_b = {W{1'b0}};
                for (x = 0; x < N; x = x + 1) begin
                    op_a = op_a | a_term[x*W +: W];
                    op_b = op_b | b_term[x*W +: W];
                end
            end

            cae_dir #(
                .W (W)
            ) u_cae (
                .ascend (|asc_term),
                .in_a   (op_a),
                .in_b   (op_b),
                .out_a  (out_a),
                .out_b  (out_b)
            );

            assign cae_lo[m*W +: W] = out_a;
            assign cae_hi[m*W +: W] = out_b;
        end
    endgenerate

    // write-back: wire i takes the output of the CAE that handles its pair in
    // this step: out_a if i is the lower wire of the pair, out_b if it is the
    // upper one.  With one step per stage (T = 1) every wire is written in
    // every operation; otherwise a wire that is not handled in this step keeps
    // its value.
    generate
        for (i = 0; i < N; i = i + 1) begin : g_wr
            wire [LOGN-1:0]      hit;      // by distance
            wire [2*CAES-1:0]    sel;      // [2m]: out_a of CAE m, [2m+1]: out_b
            wire [2*CAES*W-1:0]  w_term;
            reg  [W-1:0]         w_sel;
            integer              x;

            for (qi = 0; qi < LOGN; qi = qi + 1) begin : g_q
                assign hit[qi] = q_oh[qi] & t_oh[pair_of(qi, i) / CAES];
            end

            for (m = 0; m < 2*CAES; m = m + 1) begin : g_src
                wire [LOGN-1:0] from;
                for (qi = 0; qi < LOGN; qi = qi + 1) begin : g_q
                    assign from[qi] =
                        (((pair_of(qi, i) % CAES) == (m / 2)) &&
                         (((i >> qi) & 1) == (m % 2))) ? hit[qi] : 1'b0;
                end
                assign sel[m] = |from;
                assign w_term[m*W +: W] = {W{sel[m]}} &
                    (((m % 2) != 0) ? cae_hi[(m/2)*W +: W] : cae_lo[(m/2)*W +: W]);
            end

            always @* begin
                w_sel = {W{1'b0}};
                for (x = 0; x < 2*CAES; x = x + 1)
                    w_sel = w_sel | w_term[x*W +: W];
            end

            if (T == 1) begin : g_all
                assign nxt[i*W +: W] = w_sel;
            end else begin : g_hold
                assign nxt[i*W +: W] = (|hit) ? w_sel : src[i*W +: W];
            end
        end
    endgenerate

    assign out_valid = out_v;
    assign out_data  = r;

endmodule
