// -----------------------------------------------------------------------------
// bitonic_sorter_top -- registered wrapper around bitonic_net
//
//   PIPE_EVERY = 0 : fully parallel (baseline), combinational network
//                    in reg -> S stages -> out reg         latency 2 cycles
//   PIPE_EVERY = 1 : stage-pipelined, one register row after every stage
//                    in reg -> (stage -> reg) x S          latency 1 + S
//   PIPE_EVERY = k : register row after every k-th stage and after stage S
//                                                 latency 1 + ceil(S/k)
//
//   Interface (the set-level interface shared by the architectures of this
//   project, see docs/interface.md):
//
//   * A set of N elements is accepted at a rising clock edge at which
//     in_valid = 1 and in_ready = 1 (and rst = 0).  This module can take a
//     new set every cycle, so in_ready is constant 1.
//   * The sorted set appears with out_valid = 1 for one cycle.  out_data is
//     ascending: element 0 (bits [W-1:0]) is the smallest.
//   * The input is always registered.  For PIPE_EVERY = 0 the output is
//     registered as well, so that the timing path of the baseline is register
//     to register.  For PIPE_EVERY >= 1 the last row of bitonic_net already is
//     the output register.
//   * in_valid is delayed by a shift register that follows the data.
//     rst (synchronous, active high) clears only the valid flip-flops: every
//     set that is inside the module is dropped.
//
//   Data packing: element i occupies bits [i*W +: W].
// -----------------------------------------------------------------------------
module bitonic_sorter_top #(
    parameter N          = 8,    // number of elements, power of two (>= 2)
    parameter W          = 16,   // bits per element (unsigned)
    parameter PIPE_EVERY = 0     // 0: fully parallel, k: register every k stages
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

    // ---- elaboration-time parameter check ----------------------------------
    generate
        if ((N < 2) || ((N & (N - 1)) != 0) || (W < 1) || (PIPE_EVERY < 0)) begin : g_bad_param
            // N must be a power of two >= 2, W >= 1, PIPE_EVERY >= 0
            illegal_bitonic_sorter_parameters u_illegal_parameters ();
        end
    endgenerate

    // ---- no backpressure: a new set may be applied every cycle -------------
    assign in_ready = 1'b1;

    // ---- input register row ------------------------------------------------
    reg [NW-1:0] in_data_q;
    reg          in_valid_q;

    always @(posedge clk)
        in_data_q <= in_data;

    always @(posedge clk)
        if (rst) in_valid_q <= 1'b0;
        else     in_valid_q <= in_valid;

    // ---- sorting network ---------------------------------------------------
    wire [NW-1:0] net_data;
    wire          net_valid;

    bitonic_net #(
        .N          (N),
        .W          (W),
        .PIPE_EVERY (PIPE_EVERY)
    ) u_net (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid_q),
        .in_data   (in_data_q),
        .out_valid (net_valid),
        .out_data  (net_data)
    );

    // ---- output register row (PIPE_EVERY = 0 only) -------------------------
    generate
        if (PIPE_EVERY == 0) begin : g_out_reg
            reg [NW-1:0] out_data_q;
            reg          out_valid_q;

            always @(posedge clk)
                out_data_q <= net_data;

            always @(posedge clk)
                if (rst) out_valid_q <= 1'b0;
                else     out_valid_q <= net_valid;

            assign out_data  = out_data_q;
            assign out_valid = out_valid_q;
        end else begin : g_out_wire
            assign out_data  = net_data;
            assign out_valid = net_valid;
        end
    endgenerate

endmodule
