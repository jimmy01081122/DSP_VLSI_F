// -----------------------------------------------------------------------------
// dut_adapter (insertion sorting network I0 / I1)
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 0,     // PIPE_EVERY: 0 = I0, 1 = I1
    parameter integer S = 13
) (
    input  wire              clk,
    input  wire              rst,
    input  wire              in_valid,
    output wire              in_ready,
    input  wire [N*W-1:0]    in_data,
    output wire              out_valid,
    output wire [N*W-1:0]    out_data,
    output wire [S-1:0]      stg_valid,
    output wire [S*N*W-1:0]  stg_data
);

    localparam integer NW = N * W;

    insertion_net_top #(
        .N          (N),
        .W          (W),
        .PIPE_EVERY (P)
    ) u_top (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_ready  (in_ready),
        .in_data   (in_data),
        .out_valid (out_valid),
        .out_data  (out_data)
    );

    genvar gs;
    generate
        for (gs = 1; gs <= S; gs = gs + 1) begin : g_probe
            assign stg_valid[gs-1]           = u_top.g_stg[gs].v_in;
            assign stg_data[(gs-1)*NW +: NW] = u_top.g_stg[gs].d_cmb;
        end
    endgenerate

endmodule
