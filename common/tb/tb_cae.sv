// -----------------------------------------------------------------------------
// tb_cae -- unit test of the shared compare-and-exchange elements
//
//   cae #(.ASCEND(1)), cae #(.ASCEND(0)) and cae_dir (both values of ascend)
//   are driven with the same operands and compared against min / max computed
//   here with the "<" operator (the elements themselves use ">").
//
//   W <= 5 : every pair of operands (exhaustive).
//   W >  5 : corner values around 0, the MSB and the maximum, all pairs of
//            them, plus NRAND pairs from a 64-bit xorshift generator (the
//            generator is part of this file, so both simulators see the same
//            operands).
//
//   Accepted by Icarus Verilog (-g2012) and Verilator (--binary --timing).
// -----------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_cae #(
    parameter integer W     = 16,
    parameter integer NRAND = 20000
);

    reg  [W-1:0] a, b;
    reg          ascend;
    wire [W-1:0] asc_a, asc_b;     // cae, ASCEND = 1
    wire [W-1:0] dsc_a, dsc_b;     // cae, ASCEND = 0
    wire [W-1:0] dir_a, dir_b;     // cae_dir

    cae #(.W(W), .ASCEND(1)) u_asc (.in_a(a), .in_b(b), .out_a(asc_a), .out_b(asc_b));
    cae #(.W(W), .ASCEND(0)) u_dsc (.in_a(a), .in_b(b), .out_a(dsc_a), .out_b(dsc_b));
    cae_dir #(.W(W)) u_dir (.ascend(ascend), .in_a(a), .in_b(b), .out_a(dir_a), .out_b(dir_b));

    integer      n_pairs = 0, n_checks = 0, n_fail = 0, n_printed = 0;
    reg  [W-1:0] mn, mx;
    reg  [63:0]  rnd = 64'h9E3779B97F4A7C15;

    task automatic check_pair(input reg [W-1:0] va, input reg [W-1:0] vb);
        integer d;
        begin
            a  = va;
            b  = vb;
            mn = (va < vb) ? va : vb;
            mx = (va < vb) ? vb : va;
            n_pairs = n_pairs + 1;
            for (d = 0; d < 2; d = d + 1) begin
                ascend = (d == 1);
                #1;
                n_checks = n_checks + 1;
                if (asc_a !== mn || asc_b !== mx ||
                    dsc_a !== mx || dsc_b !== mn ||
                    dir_a !== (ascend ? mn : mx) ||
                    dir_b !== (ascend ? mx : mn)) begin
                    n_fail = n_fail + 1;
                    if (n_printed < 10) begin
                        n_printed = n_printed + 1;
                        $display("TB_ERR a=%h b=%h ascend=%b asc=%h,%h dsc=%h,%h dir=%h,%h",
                                 va, vb, ascend, asc_a, asc_b, dsc_a, dsc_b, dir_a, dir_b);
                    end
                end
            end
        end
    endtask

    localparam integer NCORNER = 10;
    reg [W-1:0] corner [0:NCORNER-1];
    integer     i, j;
    reg [W:0]   xa, xb;

    initial begin
        $display("TB_CONFIG W=%0d NRAND=%0d", W, NRAND);
        if (W <= 5) begin
            for (xa = 0; xa < (1 << W); xa = xa + 1)
                for (xb = 0; xb < (1 << W); xb = xb + 1)
                    check_pair(xa[W-1:0], xb[W-1:0]);
        end else begin
            corner[0] = {W{1'b0}};
            corner[1] = {{(W-1){1'b0}}, 1'b1};
            corner[2] = {{(W-2){1'b0}}, 2'b10};
            corner[3] = {1'b0, {(W-1){1'b1}}};          // MSB - 1
            corner[4] = {1'b1, {(W-1){1'b0}}};          // MSB
            corner[5] = {1'b1, {(W-2){1'b0}}, 1'b1};    // MSB + 1
            corner[6] = {{(W-1){1'b1}}, 1'b0};          // max - 1
            corner[7] = {W{1'b1}};                      // max
            corner[8] = {(W/2){2'b01}};
            corner[9] = {(W/2){2'b10}};
            for (i = 0; i < NCORNER; i = i + 1)
                for (j = 0; j < NCORNER; j = j + 1)
                    check_pair(corner[i], corner[j]);
            for (i = 0; i < NRAND; i = i + 1) begin
                rnd = rnd ^ (rnd << 13);
                rnd = rnd ^ (rnd >> 7);
                rnd = rnd ^ (rnd << 17);
                // every fourth pair: equal operands, or operands that differ
                // in one bit only
                case (i % 8)
                    3:       check_pair(rnd[W-1:0], rnd[W-1:0]);
                    7:       check_pair(rnd[W-1:0], rnd[W-1:0] ^ ({{(W-1){1'b0}}, 1'b1} << (rnd[40:32] % W)));
                    default: check_pair(rnd[W-1:0], rnd[32+W-1:32]);
                endcase
            end
        end
        $display("TB_COUNTS pairs=%0d checks=%0d fail=%0d", n_pairs, n_checks, n_fail);
        if (n_fail == 0 && n_checks == 2 * n_pairs && n_pairs > 0)
            $display("TB_RESULT PASS pass=%0d fail=%0d", n_checks, n_fail);
        else
            $display("TB_RESULT FAIL pass=%0d fail=%0d", n_checks - n_fail, n_fail);
        $finish;
    end

endmodule
