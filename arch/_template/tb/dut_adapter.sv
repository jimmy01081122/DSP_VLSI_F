// -----------------------------------------------------------------------------
// dut_adapter (template) -- connects one architecture to the shared testbench
// common/tb/tb_sorter.sv.  Copy to arch/<name>/tb/dut_adapter.sv and fill in
// the places marked TODO.  The module name, the parameters and the ports must
// stay as they are.  Simulation only: hierarchical references are allowed.
//
//   Set-level interface (docs/interface.md):
//     a set is accepted at a rising edge with in_valid = in_ready = 1, rst = 0
//     out_valid = 1 for one cycle per set, out_data ascending (element 0 =
//     smallest, element i in bits [i*W +: W]), sets leave in the order in
//     which they were accepted
//
//   Stage probes (used for the golden example only):
//     stg_valid[s-1] = 1 in exactly one cycle per set: the cycle in which
//                      stg_data[(s-1)*N*W +: N*W] holds the N wires of that
//                      set after network stage s (s = 1 .. S), in network
//                      order (wire i in bits [i*W +: W]).
//     A folded design computes several stages on the same hardware in
//     different cycles: strobe each stage in the cycle in which its result is
//     on the wires (or in the register that captured it), and put the wires
//     back into network order here if the design stores them permuted.
//
//   P is the testbench parameter of the variant (tb_p in arch.py).
// -----------------------------------------------------------------------------
module dut_adapter #(
    parameter integer N = 8,
    parameter integer W = 16,
    parameter integer P = 0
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

    // TODO: instantiate the top module of the architecture, for example
    //
    //   my_sorter_top #(.N(N), .W(W)) u_top (
    //       .clk(clk), .rst(rst),
    //       .in_valid(in_valid), .in_ready(in_ready), .in_data(in_data),
    //       .out_valid(out_valid), .out_data(out_data)
    //   );

    // TODO: one probe per network stage, for example
    //
    //   assign stg_valid[s-1]             = u_top.<strobe of stage s>;
    //   assign stg_data[(s-1)*NW +: NW]   = u_top.<wires after stage s>;

endmodule
