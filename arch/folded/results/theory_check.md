# 理論值核對:摺疊架構（A2 級摺疊、A3 全循序）

本檔由 `common/flow/metrics.py` 產生,請勿手改。每一格是「理論值 / 實際值」;兩者不同時標 ✗,並在表後說明。

- 理論值:`arch/folded/arch.py` 的 `theory()`,由架構的結構推得。
- CAE 數(實際):合成後網表中比較器模組 `cmp_gt` 的個數。
- 暫存器位元數(實際):合成後網表中正反器元件的個數。
- 延遲週期數、每組週期數(實際):Icarus Verilog 模擬中由 testbench 量到的值。
- 關鍵路徑串接的 CAE 級數(實際):合成後網表中,任兩個暫存器(或埠)之間的組合路徑最多經過幾個比較器;純結構量,與延遲模型無關。
- 關鍵路徑延遲:ABC `stime` 回報的最長組合路徑延遲。延遲沒有理論值(理論上只知道串接的級數),所以只列實際值。
- 「組態」指一種變體(variant)在一種位元寬度下的設計;本架構有 3 種變體 × 3 種位元寬度。

## 主要比較點:N = 8,W = 16

| 組態 | W | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 | 關鍵路徑延遲 (ns) | 模擬 | 合成 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| stage_folded | 16 | 4 / 4 | 262 / 262 | 7 / 7 | 6 / 6 | 1 / 1 | 0.8517 | PASS | PASS |
| half_folded | 16 | 2 / 2 | 263 / 263 | 13 / 13 | 12 / 12 | 1 / 1 | 0.974 | PASS | PASS |
| sequential | 16 | 1 / 1 | 264 / 264 | 25 / 25 | 24 / 24 | 1 / 1 | 0.9365 | PASS | PASS |

## 其他位元寬度

| 組態 | W | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 | 關鍵路徑延遲 (ns) | 模擬 | 合成 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| stage_folded | 8 | 4 / 4 | 134 / 134 | 7 / 7 | 6 / 6 | 1 / 1 | 0.7171 | PASS | PASS |
| stage_folded | 32 | 4 / 4 | 518 / 518 | 7 / 7 | 6 / 6 | 1 / 1 | 0.9036 | PASS | PASS |
| half_folded | 8 | 2 / 2 | 135 / 135 | 13 / 13 | 12 / 12 | 1 / 1 | 0.8093 | PASS | PASS |
| half_folded | 32 | 2 / 2 | 519 / 519 | 13 / 13 | 12 / 12 | 1 / 1 | 1.0475 | PASS | PASS |
| sequential | 8 | 1 / 1 | 136 / 136 | 25 / 25 | 24 / 24 | 1 / 1 | 0.8013 | PASS | PASS |
| sequential | 32 | 1 / 1 | 520 / 520 | 25 / 25 | 24 / 24 | 1 / 1 | 0.9948 | PASS | PASS |

## 理論值的公式

N = 8 時 n = log2 N = 3,級數 S = n(n+1)/2 = 6。

| 組態 | 說明 | CAE 數 | 暫存器位元數 | 延遲週期數 | 每組週期數 | 關鍵路徑串接的 CAE 級數 |
| --- | --- | --- | --- | --- | --- | --- |
| stage_folded | A2 級摺疊（4 CAE，F = 6） | N/2 | 2·N·W + 6 | 1 + F (= 7) | F (= 6) | 1 |
| half_folded | A2h 半級摺疊（2 CAE，F = 12） | N/4 | 2·N·W + 7 | 1 + F (= 13) | F (= 12) | 1 |
| sequential | A3 全循序（1 CAE，F = 24） | 1 | 2·N·W + 8 | 1 + F (= 25) | F (= 24) | 1 |

## 關鍵路徑的終點

終點取自 ABC `stime -p`(延遲最大的那個暫存器輸入或輸出埠)。「終點之前最多串接的 CAE 級數」是在同一份網表上算出的結構量:所有通到這個終點的路徑中,經過最多比較器的那一條。ABC 印出的路徑清單沒有採用:它在某些閘會走到不是最晚到達的那個輸入(例如 MUX 的資料輸入,而真正最晚到的是來自比較器的選擇訊號),所以清單上的元件與起點不可靠;`synth.csv` 的 `abc_trace_start` 欄只供除錯。

| 組態 | W | 延遲 (ns) | 終點 | 終點之前最多串接的 CAE 級數(理論 / 實際) |
| --- | --- | --- | --- | --- |
| stage_folded | 8 | 0.7171 | `$abc$4457$auto$rtlil.cc:3025:MuxGate$4083 (register input)` | 1 / 1 |
| stage_folded | 16 | 0.8517 | `$abc$6483$auto$rtlil.cc:3025:MuxGate$5732 (register input)` | 1 / 1 |
| stage_folded | 32 | 0.9036 | `$abc$10549$auto$rtlil.cc:3025:MuxGate$9039 (register input)` | 1 / 1 |
| half_folded | 8 | 0.8093 | `$abc$4383$auto$rtlil.cc:3025:MuxGate$4083 (register input)` | 1 / 1 |
| half_folded | 16 | 0.974 | `$abc$6525$auto$rtlil.cc:3025:MuxGate$5909 (register input)` | 1 / 1 |
| half_folded | 32 | 1.0475 | `$abc$10835$auto$rtlil.cc:3025:MuxGate$9427 (register input)` | 1 / 1 |
| sequential | 8 | 0.8013 | `$abc$4114$auto$rtlil.cc:3025:MuxGate$3812 (register input)` | 1 / 1 |
| sequential | 16 | 0.9365 | `$abc$6008$auto$rtlil.cc:3025:MuxGate$5552 (register input)` | 1 / 1 |
| sequential | 32 | 0.9948 | `$abc$9817$auto$rtlil.cc:3025:MuxGate$8959 (register input)` | 1 / 1 |

## 理論值與實際值不一致之處

沒有:9 個組態的 CAE 數、暫存器位元數、延遲週期數、每組週期數與關鍵路徑串接級數,理論值與實際值全部相同。

## 沒有通過或沒有跑的組態

沒有:9 個組態的模擬(Icarus Verilog 與 Verilator)與合成都通過。

資料來源:`arch/folded/results/sim.csv`、`synth.csv`;log 在 `arch/folded/results/logs/`。
