# 理論值核對:管線化(每 k 級一排暫存器)

本檔由 `common/flow/metrics.py` 產生,請勿手改。每一格是「理論值 / 實際值」;兩者不同時標 ✗,並在表後說明。

- 理論值:`arch/pipelined/arch.py` 的 `theory()`,由架構的結構推得。
- CAE 數(實際):合成後網表中比較器模組 `cmp_gt` 的個數。
- 暫存器位元數(實際):合成後網表中正反器元件的個數。
- 延遲週期數、每組週期數(實際):Icarus Verilog 模擬中由 testbench 量到的值。
- 關鍵路徑(實際):網表中暫存器到暫存器之間最多串接的比較器個數,以及 ABC `stime` 回報的最長組合路徑延遲。

## 主要比較點:N = 8,W = 16

| 組態 | W | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 | 關鍵路徑延遲 (ns) | 模擬 | 合成 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k1 | 16 | 24 / 24 | 903 / 903 | 7 / 7 | 1 / 1 | 1 / 1 | 0.4205 | PASS | PASS |
| k2 | 16 | 24 / 24 | 516 / 516 | 4 / 4 | 1 / 1 | 2 / 2 | 0.8629 | PASS | PASS |
| k3 | 16 | 24 / 24 | 387 / 387 | 3 / 3 | 1 / 1 | 3 / 3 | 1.3062 | PASS | PASS |

## 其他位元寬度

| 組態 | W | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 | 關鍵路徑延遲 (ns) | 模擬 | 合成 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k1 | 8 | 24 / 24 | 455 / 455 | 7 / 7 | 1 / 1 | 1 / 1 | 0.3041 | PASS | PASS |
| k1 | 32 | 24 / 24 | 1799 / 1799 | 7 / 7 | 1 / 1 | 1 / 1 | 0.4653 | PASS | PASS |
| k2 | 8 | 24 / 24 | 260 / 260 | 4 / 4 | 1 / 1 | 2 / 2 | 0.643 | PASS | PASS |
| k2 | 32 | 24 / 24 | 1028 / 1028 | 4 / 4 | 1 / 1 | 2 / 2 | 0.926 | PASS | PASS |
| k3 | 8 | 24 / 24 | 195 / 195 | 3 / 3 | 1 / 1 | 3 / 3 | 1.0586 | PASS | PASS |
| k3 | 32 | 24 / 24 | 771 / 771 | 3 / 3 | 1 / 1 | 3 / 3 | 1.4607 | PASS | PASS |

## 理論值的公式

N = 8 時 n = log2 N = 3,級數 S = n(n+1)/2 = 6。

| 組態 | 說明 | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 |
| --- | --- | --- | --- | --- | --- | --- |
| k1 | 逐級管線化 | S·N/2 | (1 + ⌈S/k⌉)·(N·W + 1) | 1 + ⌈S/k⌉ | 1 | k |
| k2 | 每 2 級管線化 | S·N/2 | (1 + ⌈S/k⌉)·(N·W + 1) | 1 + ⌈S/k⌉ | 1 | k |
| k3 | 每 3 級管線化 | S·N/2 | (1 + ⌈S/k⌉)·(N·W + 1) | 1 + ⌈S/k⌉ | 1 | k |

## ABC 回報的關鍵路徑起訖點

起點與終點取自 ABC `stime -p`;「兩點間最多串接的 CAE 級數」是在同一份網表上算出的結構量。

| 組態 | W | 延遲 (ns) | 起點 | 終點 | 兩點間最多串接的 CAE 級數 |
| --- | --- | --- | --- | --- | --- |
| k1 | 8 | 0.3041 | `in_data_q[31] (register output)` | `u_net.g_stg[1].d_cmb[16] (register input)` | 1 |
| k1 | 16 | 0.4205 | `in_data_q[14] (register output)` | `u_net.g_stg[1].d_cmb[0] (register input)` | 1 |
| k1 | 32 | 0.4653 | `in_data_q[23] (register output)` | `u_net.g_stg[1].d_cmb[0] (register input)` | 1 |
| k2 | 8 | 0.643 | `in_data_q[51] (register output)` | `u_net.g_stg[2].d_cmb[32] (register input)` | 2 |
| k2 | 16 | 0.8629 | `in_data_q[14] (register output)` | `u_net.g_stg[2].d_cmb[0] (register input)` | 2 |
| k2 | 32 | 0.926 | `u_net.g_stg[4].d_out[23] (register output)` | `u_net.g_stg[6].d_cmb[42] (register input)` | 2 |
| k3 | 8 | 1.0586 | `in_data_q[19] (register output)` | `u_net.g_stg[3].d_cmb[0] (register input)` | 3 |
| k3 | 16 | 1.3062 | `u_net.g_stg[3].d_out[14] (register output)` | `u_net.g_stg[6].d_cmb[0] (register input)` | 3 |
| k3 | 32 | 1.4607 | `u_net.g_stg[3].d_out[87] (register output)` | `u_net.g_stg[6].d_cmb[64] (register input)` | 3 |

## 理論值與實際值不一致之處

沒有:9 個組態的 CAE 數、暫存器位元數、延遲週期數、每組週期數與關鍵路徑串接級數,理論值與實際值全部相同。

## 沒有通過或沒有跑的組態

沒有:9 個組態的模擬(Icarus Verilog 與 Verilator)與合成都通過。

資料來源:`arch/pipelined/results/sim.csv`、`synth.csv`;log 在 `arch/pipelined/results/logs/`。
