// -----------------------------------------------------------------------------
// bitonic_shuffle_fold_top -- stage-folded bitonic sorter on a perfect-shuffle
//                             network (H. S. Stone, 1971)
//
//   Like the stage-folded design A2 (arch/folded), N/2 physical CAE work on
//   one register row r that is reused in every step.  The difference is the
//   wiring between r and the CAE:
//
//     A2:  every CAE input has a multiplexer that picks, per stage, which wire
//          it reads (the pairs are 1, 2 or 4 wires apart), and every wire has
//          a multiplexer that picks which CAE output it takes back.
//     here: the wiring is the same in every step -- a fixed perfect shuffle
//          (the value at address a moves to rotl(a), a rotate left of the
//          log2 N address bits) followed by the CAE on neighbouring pairs
//          (2k, 2k+1).  No operand or write-back multiplexers.
//
//   One shuffle brings the address bit n-1-t ... into position 0, so after t
//   shuffles the pair (2k, 2k+1) holds two values whose original addresses
//   differ only in bit q = (n - t) mod n, n = log2 N.  Merge round p of the
//   bitonic network needs q = p-1, ..., 0; a round therefore takes n shuffle
//   steps, of which the first n - p only move data (CAE disabled) and the last
//   p compare.  In total n*n steps (N = 8: 9) for the n(n+1)/2 stages (6).
//   After n*n shuffles every value is back at its own address, so r holds the
//   sorted set in wire order 0 .. N-1.
//
//   Direction of CAE k in step (p, t): ascending when p = n, otherwise when bit
//   ((p + t) mod n) of the current address 2k is 0 -- the same rule as the
//   network (bit p of the original address of the lower wire).
//
//   Interface and control are those of arch/folded/rtl/bitonic_fold_top.v:
//   in_q input row, in_valid/in_ready, a new set every F = n*n cycles,
//   latency 1 + F.  rst clears the control registers only.
// -----------------------------------------------------------------------------
module bitonic_shuffle_fold_top #(
    parameter N = 8,
    parameter W = 16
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

    // address after one perfect shuffle (rotate left by one of LOGN bits)
    function integer rotl1;
        input integer a;
        input integer n;
        begin
            rotl1 = ((a << 1) | (a >> (n - 1))) & ((1 << n) - 1);
        end
    endfunction

    // step j = 0 .. F-1: merge round p = j/n + 1, shuffle count t = j%n + 1
    function integer step_cmp;          // 1 when the CAE compare in step j
        input integer j;
        input integer n;
        integer p, t, q;
        begin
            p = j / n + 1;
            t = j % n + 1;
            q = (n - t) % n;
            step_cmp = (q <= p - 1) ? 1 : 0;
        end
    endfunction

    function integer step_asc;          // direction of CAE k in step j
        input integer j;
        input integer k;
        input integer n;
        integer p, t;
        begin
            p = j / n + 1;
            t = j % n + 1;
            if (p == n)
                step_asc = 1;
            else
                step_asc = ((((2 * k) >> ((p + t) % n)) & 1) == 0) ? 1 : 0;
        end
    endfunction

    localparam LOGN = clog2(N);
    localparam F    = LOGN * LOGN;                     // steps per set
    localparam NW   = N * W;
    localparam CB   = clog2(F);                        // step counter bits

    // ---- parameter check ------------------------------------------------------
    generate
        if ((N < 4) || ((N & (N - 1)) != 0) || (W < 1)) begin : g_bad_param
            illegal_bitonic_shuffle_fold_parameters u_illegal_parameters ();
        end
    endgenerate

    // ---- control (same as bitonic_fold_top with one step counter) -------------
    reg           in_q_v;      // a set is waiting in in_q
    reg           busy;        // a set is being sorted in r
    reg  [CB-1:0] j_cnt;       // step of the operation of this cycle, 0 .. F-1
    reg           out_v;

    wire [F-1:0]  j_oh;        // one-hot step
    wire          start;       // first operation of a set (reads in_q)
    wire          op;          // an operation is executed in this cycle
    wire          last;        // ... and it is the last one of the set

    assign start    = in_q_v & ~busy;
    assign op       = start | busy;
    assign last     = j_oh[F-1];
    assign in_ready = ~in_q_v & (~busy | last);

    genvar ji, k, a;
    generate
        for (ji = 0; ji < F; ji = ji + 1) begin : g_joh
            assign j_oh[ji] = (j_cnt == ji);
        end
    endgenerate

    always @(posedge clk) begin
        if (rst) begin
            in_q_v <= 1'b0;
            busy   <= 1'b0;
            j_cnt  <= {CB{1'b0}};
            out_v  <= 1'b0;
        end else begin
            if (in_valid & in_ready)
                in_q_v <= 1'b1;
            else if (start)
                in_q_v <= 1'b0;
            if (op) begin
                busy  <= ~last;
                j_cnt <= last ? {CB{1'b0}} : (j_cnt + 1'b1);
            end
            out_v <= op & last;
        end
    end

    // ---- data -----------------------------------------------------------------
    reg  [NW-1:0] in_q;        // input register row (not reset)
    reg  [NW-1:0] r;           // work / output register row (not reset)
    wire [NW-1:0] src;         // operands of this cycle come from here
    wire [NW-1:0] shf;         // src after one perfect shuffle (wires only)
    wire [NW-1:0] nxt;         // next value of r

    assign src = start ? in_q : r;

    always @(posedge clk)
        if (in_valid & in_ready)
            in_q <= in_data;

    always @(posedge clk)
        if (op)
            r <= nxt;

    // fixed perfect-shuffle wiring
    generate
        for (a = 0; a < N; a = a + 1) begin : g_shf
            assign shf[rotl1(a, LOGN)*W +: W] = src[a*W +: W];
        end
    endgenerate

    // N/2 CAE on neighbouring pairs; enable and direction decoded from the step
    wire [F-1:0] cmp_term;
    generate
        for (ji = 0; ji < F; ji = ji + 1) begin : g_cmp
            assign cmp_term[ji] = (step_cmp(ji, LOGN) != 0) ? j_oh[ji] : 1'b0;
        end
    endgenerate
    wire en = |cmp_term;

    generate
        for (k = 0; k < N/2; k = k + 1) begin : g_cae
            wire [F-1:0] asc_term;
            for (ji = 0; ji < F; ji = ji + 1) begin : g_asc
                assign asc_term[ji] = (step_asc(ji, k, LOGN) != 0) ? j_oh[ji] : 1'b0;
            end

            cae_en #(.W(W)) u_cae (
                .en     (en),
                .ascend (|asc_term),
                .in_a   (shf[(2*k)  *W +: W]),
                .in_b   (shf[(2*k+1)*W +: W]),
                .out_a  (nxt[(2*k)  *W +: W]),
                .out_b  (nxt[(2*k+1)*W +: W])
            );
        end
    endgenerate

    assign out_valid = out_v;
    assign out_data  = r;

endmodule
