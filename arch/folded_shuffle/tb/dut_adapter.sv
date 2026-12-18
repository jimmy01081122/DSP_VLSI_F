// -----------------------------------------------------------------------------
// dut_adapter (shuffle-folded sorter) -- connects bitonic_shuffle_fold_top to
// the shared testbench common/tb/tb_sorter.sv.  Simulation only.
//
//   Stage probes: stage s of the network is the s-th step of the schedule in
//   which the CAE compare.  As in arch/folded/tb/dut_adapter.sv, the probe of
//   stage s strobes for one cycle in the cycle after that step, when r holds
//   its result.  r is then in shuffled order: after t shuffles the value of
//   original wire o sits at address rotl^t(o).  The probe therefore shows r
//   reordered back to the original wire order (wires only, no logic), with the
//   rotation t mod log2 N of that step.
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 0          // not used
) (
    input  wire                                           clk,
    input  wire                                           rst,
    input  wire                                           in_valid,
    output wire                                           in_ready,
    input  wire [N*W-1:0]                                 in_data,
    output wire                                           out_valid,
    output wire [N*W-1:0]                                 out_data,
    output wire [$clog2(N)*($clog2(N)+1)/2-1:0]           stg_valid,
    output wire [$clog2(N)*($clog2(N)+1)/2*N*W-1:0]       stg_data
);

    localparam integer NW   = N * W;
    localparam integer LOGN = $clog2(N);
    localparam integer S    = LOGN * (LOGN + 1) / 2;
    localparam integer F    = LOGN * LOGN;

    bitonic_shuffle_fold_top #(
        .N (N),
        .W (W)
    ) u_top (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_ready  (in_ready),
        .in_data   (in_data),
        .out_valid (out_valid),
        .out_data  (out_data)
    );

    // step (0 .. F-1) in which stage s (1 .. S) is computed
    function automatic integer stage_step(input integer s);
        integer j, p, t, q, c;
        begin
            stage_step = -1;
            c = 0;
            for (j = 0; j < F; j = j + 1) begin
                p = j / LOGN + 1;
                t = j % LOGN + 1;
                q = (LOGN - t) % LOGN;
                if (q <= p - 1) begin
                    c = c + 1;
                    if (c == s) stage_step = j;
                end
            end
        end
    endfunction

    // address of original wire o after r shuffles
    function automatic integer rotl_n(input integer o, input integer r);
        integer i, x;
        begin
            x = o;
            for (i = 0; i < r; i = i + 1)
                x = ((x << 1) | (x >> (LOGN - 1))) & ((1 << LOGN) - 1);
            rotl_n = x;
        end
    endfunction

    genvar gs, go;
    generate
        for (gs = 1; gs <= S; gs = gs + 1) begin : g_probe
            localparam integer J   = stage_step(gs);
            localparam integer ROT = (J % LOGN + 1) % LOGN;

            reg v_q = 1'b0;
            always @(posedge clk) begin
                if (rst) v_q <= 1'b0;
                else     v_q <= u_top.op & u_top.j_oh[J];
            end
            assign stg_valid[gs-1] = v_q;

            for (go = 0; go < N; go = go + 1) begin : g_wire
                assign stg_data[(gs-1)*NW + go*W +: W] = u_top.r[rotl_n(go, ROT)*W +: W];
            end
        end
    endgenerate

endmodule
