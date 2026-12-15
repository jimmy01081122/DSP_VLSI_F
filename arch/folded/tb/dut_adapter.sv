// -----------------------------------------------------------------------------
// dut_adapter (folded sorter) -- connects bitonic_fold_top with CAES = P
// (P = N/2: A2 stage-folded, P = 1: A3 fully sequential) to the shared
// testbench common/tb/tb_sorter.sv.  Simulation only.
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 4         // CAES, number of physical CAEs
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

    bitonic_fold_top #(
        .N    (N),
        .W    (W),
        .CAES (P)
    ) u_top (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_ready  (in_ready),
        .in_data   (in_data),
        .out_valid (out_valid),
        .out_data  (out_data)
    );

    // one-cycle pulse in the cycle after the last step of a stage
    reg [S-1:0] stg_q = {S{1'b0}};
    always @(posedge clk) begin
        if (rst)
            stg_q <= {S{1'b0}};
        else
            stg_q <= u_top.s_oh & {S{u_top.op & u_top.t_last}};
    end
    assign stg_valid = stg_q;

    genvar gs;
    generate
        for (gs = 1; gs <= S; gs = gs + 1) begin : g_probe
            assign stg_data[(gs-1)*NW +: NW] = u_top.r;
        end
    endgenerate

endmodule
