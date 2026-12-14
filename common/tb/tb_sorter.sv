// -----------------------------------------------------------------------------
// tb_sorter -- shared, self-checking testbench for every sorter architecture
//
//   The testbench talks to the design only through dut_adapter (one file per
//   architecture, arch/<name>/tb/dut_adapter.sv), which presents the set-level
//   interface of docs/interface.md plus one probe per network stage:
//
//     in_valid / in_ready / in_data     a set is accepted at a rising edge
//                                       with in_valid = in_ready = 1, rst = 0
//     out_valid / out_data              sorted set, ascending, same order as
//                                       the sets were accepted
//     stg_valid[s-1] / stg_data slice   value of the N wires after network
//                                       stage s, strobed once per set
//
//   Stimulus and expected values come from common/model/gen_vectors.py
//   (reference model), never from the design:
//
//     +STIM=<file>   one action per line: <op> <cat> <arg> <in hex> <exp hex>
//                      op 0  offer a set after <arg> idle cycles
//                      op 1  golden set, every stage compared
//                      op 2  rst for <arg> cycles, in_valid = 1 meanwhile
//                      op 3  wait until every accepted set has come out
//     +GOLD=<file>   S, then S+1 rows: input bus and the bus after each stage
//
//   Timing: the driver changes the inputs at the falling clock edge with
//   blocking assignments; the design and the monitor sample at the rising
//   edge.  Nothing is driven and sampled at the same instant, so the two
//   simulators cannot disagree about ordering.
//
//   Measured, not assumed:
//     latency   rising edges from the edge that accepts a set to the edge at
//               which out_valid = 1 is sampled for it
//     interval  rising edges between two accepted sets that were offered
//               back to back (cycles per set)
//
//   The file sticks to constructs that both simulators accept (Icarus Verilog
//   with -g2012, and the second simulator with --binary --timing): no queues,
//   classes or strings.  Note: never start a comment line with the name of
//   the second simulator -- it reads such a comment as a directive.
//   Result lines start with "TB_"; common/flow/sim.py parses them.
// -----------------------------------------------------------------------------
`timescale 1ns / 1ps

module tb_sorter #(
    parameter integer N       = 8,       // elements per set
    parameter integer W       = 16,      // bits per element
    parameter integer P       = 0,       // architecture-specific knob (dut_adapter)
    parameter integer TIMEOUT = 20000    // cycles without progress before giving up
);

    localparam integer NW        = N * W;
    localparam integer LOGN      = $clog2(N);
    localparam integer S         = LOGN * (LOGN + 1) / 2;
    localparam integer NCAT      = 7;      // golden perm zero_one random edge gap reset
    localparam integer QDEPTH    = 1024;   // sets inside the design at one time
    localparam integer MAX_PRINT = 10;

    // ---- design under test ---------------------------------------------------
    reg               clk      = 1'b0;
    reg               rst      = 1'b1;
    reg               in_valid = 1'b0;
    reg  [NW-1:0]     in_data  = {NW{1'b0}};
    wire              in_ready;
    wire              out_valid;
    wire [NW-1:0]     out_data;
    wire [S-1:0]      stg_valid;
    wire [S*NW-1:0]   stg_data;

    dut_adapter #(
        .N (N),
        .W (W),
        .P (P)
    ) u_dut (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_ready  (in_ready),
        .in_data   (in_data),
        .out_valid (out_valid),
        .out_data  (out_data),
        .stg_valid (stg_valid),
        .stg_data  (stg_data)
    );

    always #5 clk = ~clk;

    // ---- files ---------------------------------------------------------------
    reg [8*512-1:0] stim_file;
    reg [8*512-1:0] gold_file;
    integer         fd, code, i;
    integer         f_op, f_cat, f_arg, s_file;
    reg [NW-1:0]    f_din, f_exp;
    reg [NW-1:0]    gold [0:S];

    // ---- driver -> monitor (changes together with in_data) -------------------
    reg             drv_gold = 1'b0;   // the offered set is the golden set
    reg             drv_b2b  = 1'b0;   // offered directly after the previous set
    integer         drv_cat  = 0;
    reg [NW-1:0]    drv_exp  = {NW{1'b0}};

    // ---- monitor state ---------------------------------------------------------
    reg [NW-1:0]    q_exp  [0:QDEPTH-1];
    integer         q_cat  [0:QDEPTH-1];
    integer         q_cyc  [0:QDEPTH-1];
    reg             q_gold [0:QDEPTH-1];
    integer         q_head  = 0;
    integer         q_tail  = 0;
    integer         q_count = 0;
    reg             acc_seen = 1'b0;   // set by the monitor when a set is accepted

    integer         cyc = 0;
    integer         sent_cnt  [0:NCAT-1];
    integer         pass_cnt  [0:NCAT-1];
    integer         fail_cnt  [0:NCAT-1];
    integer         flush_cnt [0:NCAT-1];
    integer         n_accepted = 0, n_checked = 0, n_flushed = 0;
    integer         n_unexpected = 0, n_xerr = 0, n_overflow = 0, n_printed = 0;
    integer         lat, lat_min = 1 << 30, lat_max = -1;
    integer         ivl, ivl_min = 1 << 30, ivl_max = -1, ivl_cnt = 0;
    integer         last_acc_cyc = -1;
    integer         idle_cnt = 0;
    reg             mon_en    = 1'b0;
    reg             timed_out = 1'b0;
    reg             stim_done = 1'b0;

    reg             gold_active = 1'b0;   // the golden set is inside the design
    integer         stg_seen [1:S];
    integer         stg_ok = 0, stg_bad = 0;

    initial begin
        for (i = 0; i < NCAT; i = i + 1) begin
            sent_cnt[i]  = 0;
            pass_cnt[i]  = 0;
            fail_cnt[i]  = 0;
            flush_cnt[i] = 0;
        end
        for (i = 1; i <= S; i = i + 1)
            stg_seen[i] = 0;
    end

    // ---- driver (runs at falling edges) ---------------------------------------
    task automatic wait_empty;
        begin
            in_valid = 1'b0;
            drv_gold = 1'b0;
            drv_b2b  = 1'b0;
            in_data  = ~in_data;
            @(negedge clk);
            @(negedge clk);
            while (q_count != 0 && !timed_out) @(negedge clk);
            @(negedge clk);
        end
    endtask

    task automatic offer_set(input reg is_gold, input reg is_b2b);
        begin
            in_valid = 1'b1;
            in_data  = f_din;
            drv_cat  = f_cat;
            drv_exp  = f_exp;
            drv_gold = is_gold;
            drv_b2b  = is_b2b;
            acc_seen = 1'b0;
            @(negedge clk);
            while (!acc_seen && !timed_out) @(negedge clk);
        end
    endtask

    reg prev_set;   // the previous action was op 0

    initial begin
        if (!$value$plusargs("STIM=%s", stim_file)) stim_file = "stim.txt";
        if (!$value$plusargs("GOLD=%s", gold_file)) gold_file = "golden.txt";

        fd = $fopen(gold_file, "r");
        if (fd == 0) begin
            $display("TB_RESULT FAIL cannot open the golden file");
            $finish;
        end
        code = $fscanf(fd, "%d", s_file);
        if (code != 1 || s_file != S) begin
            $display("TB_RESULT FAIL golden file is for S=%0d, the design has S=%0d", s_file, S);
            $finish;
        end
        for (i = 0; i <= S; i = i + 1) begin
            code = $fscanf(fd, "%h", gold[i]);
            if (code != 1) begin
                $display("TB_RESULT FAIL golden file is too short");
                $finish;
            end
        end
        $fclose(fd);

        fd = $fopen(stim_file, "r");
        if (fd == 0) begin
            $display("TB_RESULT FAIL cannot open the stimulus file");
            $finish;
        end

        $display("TB_CONFIG N=%0d W=%0d P=%0d S=%0d", N, W, P, S);

        repeat (4) @(negedge clk);
        rst = 1'b0;
        @(negedge clk);
        mon_en = 1'b1;
        @(negedge clk);

        prev_set = 1'b0;
        code = $fscanf(fd, "%d %d %d %h %h", f_op, f_cat, f_arg, f_din, f_exp);
        while (code == 5 && !timed_out) begin
            case (f_op)
                0: begin                              // set after f_arg idle cycles
                    if (f_arg > 0) begin
                        in_valid = 1'b0;
                        in_data  = ~in_data;
                        repeat (f_arg) @(negedge clk);
                    end
                    offer_set(1'b0, prev_set && (f_arg == 0));
                    prev_set = 1'b1;
                end
                1: begin                              // golden set, alone
                    wait_empty;
                    offer_set(1'b1, 1'b0);
                    wait_empty;
                    prev_set = 1'b0;
                end
                2: begin                              // rst with in_valid = 1
                    rst      = 1'b1;
                    in_valid = 1'b1;
                    in_data  = f_din;
                    drv_gold = 1'b0;
                    drv_b2b  = 1'b0;
                    repeat (f_arg) @(negedge clk);
                    rst      = 1'b0;
                    in_valid = 1'b0;
                    prev_set = 1'b0;
                end
                3: begin                              // drain
                    wait_empty;
                    prev_set = 1'b0;
                end
                default: begin
                    $display("TB_ERR unknown op %0d in the stimulus file", f_op);
                    timed_out = 1'b1;
                end
            endcase
            code = $fscanf(fd, "%d %d %d %h %h", f_op, f_cat, f_arg, f_din, f_exp);
        end
        $fclose(fd);
        wait_empty;
        repeat (8) @(negedge clk);
        stim_done = 1'b1;
    end

    // ---- monitor (rising edge: sees the values of the cycle that ends here) ----
    //      order: stage probes of the golden set, outputs, then the input side
    integer         gs;
    reg [NW-1:0]    stg_bus;

    always @(posedge clk) begin
        cyc = cyc + 1;
        if (mon_en) begin
            if (gold_active) begin
                for (gs = 1; gs <= S; gs = gs + 1) begin
                    if (stg_valid[gs-1] === 1'b1) begin
                        stg_bus      = stg_data[(gs-1)*NW +: NW];
                        stg_seen[gs] = stg_seen[gs] + 1;
                        if (stg_bus === gold[gs]) begin
                            stg_ok = stg_ok + 1;
                            $display("TB_STAGE s=%0d cyc=%0d got=%h exp=%h OK",
                                     gs, cyc, stg_bus, gold[gs]);
                        end else begin
                            stg_bad = stg_bad + 1;
                            $display("TB_STAGE s=%0d cyc=%0d got=%h exp=%h MISMATCH",
                                     gs, cyc, stg_bus, gold[gs]);
                        end
                    end
                end
            end

            if (out_valid === 1'b1) begin
                idle_cnt = 0;
                if (q_count == 0) begin
                    n_unexpected = n_unexpected + 1;
                    if (n_printed < MAX_PRINT) begin
                        n_printed = n_printed + 1;
                        $display("TB_ERR cyc=%0d unexpected out_valid, out_data=%h", cyc, out_data);
                    end
                end else begin
                    lat = cyc - q_cyc[q_head];
                    n_checked = n_checked + 1;
                    if (lat < lat_min) lat_min = lat;
                    if (lat > lat_max) lat_max = lat;
                    if (out_data === q_exp[q_head]) begin
                        pass_cnt[q_cat[q_head]] = pass_cnt[q_cat[q_head]] + 1;
                    end else begin
                        fail_cnt[q_cat[q_head]] = fail_cnt[q_cat[q_head]] + 1;
                        if (n_printed < MAX_PRINT) begin
                            n_printed = n_printed + 1;
                            $display("TB_ERR cyc=%0d cat=%0d latency=%0d out=%h exp=%h",
                                     cyc, q_cat[q_head], lat, out_data, q_exp[q_head]);
                        end
                    end
                    if (q_gold[q_head]) gold_active = 1'b0;
                    q_head  = (q_head + 1) % QDEPTH;
                    q_count = q_count - 1;
                end
            end else if (out_valid !== 1'b0) begin
                n_xerr = n_xerr + 1;
            end

            if (rst === 1'b1) begin
                // every set still inside the design is dropped
                while (q_count != 0) begin
                    flush_cnt[q_cat[q_head]] = flush_cnt[q_cat[q_head]] + 1;
                    n_flushed = n_flushed + 1;
                    q_head    = (q_head + 1) % QDEPTH;
                    q_count   = q_count - 1;
                end
                gold_active  = 1'b0;
                last_acc_cyc = -1;
                idle_cnt     = 0;
            end else if (in_valid === 1'b1 && in_ready === 1'b1) begin
                idle_cnt = 0;
                if (q_count == QDEPTH) begin
                    n_overflow = n_overflow + 1;
                end else begin
                    q_exp[q_tail]  = drv_exp;
                    q_cat[q_tail]  = drv_cat;
                    q_cyc[q_tail]  = cyc;
                    q_gold[q_tail] = drv_gold;
                    q_tail  = (q_tail + 1) % QDEPTH;
                    q_count = q_count + 1;
                end
                n_accepted = n_accepted + 1;
                sent_cnt[drv_cat] = sent_cnt[drv_cat] + 1;
                if (drv_b2b && last_acc_cyc >= 0) begin
                    ivl = cyc - last_acc_cyc;
                    ivl_cnt = ivl_cnt + 1;
                    if (ivl < ivl_min) ivl_min = ivl;
                    if (ivl > ivl_max) ivl_max = ivl;
                end
                last_acc_cyc = cyc;
                acc_seen     = 1'b1;
                if (drv_gold) gold_active = 1'b1;
            end else begin
                if (in_valid === 1'b1 && in_ready !== 1'b0) n_xerr = n_xerr + 1;
                if (q_count != 0 || in_valid === 1'b1) idle_cnt = idle_cnt + 1;
                else                                   idle_cnt = 0;
            end

            if (idle_cnt > TIMEOUT && !timed_out) begin
                timed_out = 1'b1;
                $display("TB_ERR cyc=%0d no progress for %0d cycles, %0d set(s) still expected",
                         cyc, TIMEOUT, q_count);
            end
        end
    end

    // ---- summary ---------------------------------------------------------------
    integer tot_pass, tot_fail, stg_once;
    reg     ok;

    initial begin
        wait (stim_done || timed_out);
        if (timed_out) repeat (4) @(negedge clk);
        tot_pass = 0;
        tot_fail = 0;
        for (i = 0; i < NCAT; i = i + 1) begin
            $display("TB_CAT id=%0d sent=%0d pass=%0d fail=%0d flushed=%0d",
                     i, sent_cnt[i], pass_cnt[i], fail_cnt[i], flush_cnt[i]);
            tot_pass = tot_pass + pass_cnt[i];
            tot_fail = tot_fail + fail_cnt[i];
        end
        stg_once = 0;
        for (i = 1; i <= S; i = i + 1)
            if (stg_seen[i] == 1) stg_once = stg_once + 1;
        $display("TB_GOLDEN stages=%0d seen_once=%0d ok=%0d bad=%0d", S, stg_once, stg_ok, stg_bad);
        $display("TB_LATENCY min=%0d max=%0d", lat_min, lat_max);
        $display("TB_INTERVAL min=%0d max=%0d count=%0d", ivl_min, ivl_max, ivl_cnt);
        $display("TB_COUNTS accepted=%0d checked=%0d flushed=%0d unexpected=%0d leftover=%0d xerr=%0d overflow=%0d timeout=%0d cycles=%0d",
                 n_accepted, n_checked, n_flushed, n_unexpected, q_count, n_xerr,
                 n_overflow, timed_out, cyc);
        ok = (tot_fail == 0) && (tot_pass == n_checked) &&
             (n_accepted == n_checked + n_flushed) &&
             (n_unexpected == 0) && (q_count == 0) && (n_xerr == 0) &&
             (n_overflow == 0) && !timed_out &&
             (stg_once == S) && (stg_ok == S) && (stg_bad == 0) &&
             (lat_min == lat_max) && (ivl_min == ivl_max);
        if (ok) $display("TB_RESULT PASS pass=%0d fail=%0d", tot_pass, tot_fail);
        else    $display("TB_RESULT FAIL pass=%0d fail=%0d", tot_pass, tot_fail);
        $finish;
    end

endmodule
