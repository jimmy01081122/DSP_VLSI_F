// -----------------------------------------------------------------------------
// dut_adapter (linear insertion sorter I2) -- serializes each N-element set
// into N consecutive 1-element beats for insertion_linear_top.
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 2,
    parameter integer S = 8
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
    localparam integer UNUSED_P = P;

    reg [NW-1:0] hold;
    integer      left = 0;
    integer      beat = 0;
    wire         d_ready;
    reg          d_valid_i;
    reg  [W-1:0] d_data_i;

    assign in_ready = d_ready && (left == 0);

    always @* begin
        if (in_ready && in_valid && !rst) begin
            d_valid_i = 1'b1;
            d_data_i  = in_data[0 +: W];
        end else if (left != 0 && !rst) begin
            d_valid_i = 1'b1;
            d_data_i  = hold[beat*W +: W];
        end else begin
            d_valid_i = 1'b0;
            d_data_i  = {W{1'b0}};
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            left <= 0;
            beat <= 0;
        end else if (in_ready && in_valid) begin
            hold <= in_data;
            left <= N - 1;
            beat <= 1;
        end else if (left != 0) begin
            left <= left - 1;
            beat <= beat + 1;
        end
    end

    insertion_linear_top #(
        .N (N),
        .W (W)
    ) u_top (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (d_valid_i),
        .in_ready  (d_ready),
        .in_data   (d_data_i),
        .out_valid (out_valid),
        .out_data  (out_data)
    );

    // Stage probes: pulse stg_valid[k] in the cycle after element k (0..N-1)
    // is inserted into u_top.r, masking unpopulated slots [k+1..N-1] to 0.
    reg [S-1:0] stg_q = {S{1'b0}};
    always @(posedge clk) begin
        if (rst) begin
            stg_q <= {S{1'b0}};
        end else begin
            stg_q <= {S{1'b0}};
            if (u_top.in_q_v)
                stg_q[u_top.cnt] <= 1'b1;
        end
    end
    assign stg_valid = stg_q;

    genvar gs, ge;
    generate
        for (gs = 1; gs <= S; gs = gs + 1) begin : g_probe
            for (ge = 0; ge < N; ge = ge + 1) begin : g_el
                if (ge < gs) begin : g_keep
                    assign stg_data[((gs-1)*N + ge)*W +: W] = u_top.r[ge*W +: W];
                end else begin : g_zero
                    assign stg_data[((gs-1)*N + ge)*W +: W] = {W{1'b0}};
                end
            end
        end
    endgenerate

endmodule
