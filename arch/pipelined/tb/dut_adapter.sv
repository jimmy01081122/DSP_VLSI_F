// -----------------------------------------------------------------------------
// dut_adapter (pipelined) -- connects bitonic_sorter_top with PIPE_EVERY = P
// (P = 1, 2, 3, ...) to the shared testbench common/tb/tb_sorter.sv.
//
//   stg_valid[s-1] : the set entering stage s is valid in this cycle (the
//                    valid bit of the register row in front of stage s), so
//                    the stages of one segment show a set in the same cycle.
//   stg_data slice : value of the N wires after stage s.
//
//   P is PIPE_EVERY: a register row after every P-th stage.
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 1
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

    bitonic_sorter_top #(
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
            assign stg_valid[gs-1]            = u_top.u_net.g_stg[gs].v_in;
            assign stg_data[(gs-1)*NW +: NW]  = u_top.u_net.g_stg[gs].d_cmb;
        end
    endgenerate

endmodule
