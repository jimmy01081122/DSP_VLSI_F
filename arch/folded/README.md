# 摺疊架構（`folded`：A2 級摺疊、A3 全循序）

類別二（Folding）的兩個架構，兩者共用同一份可合成 RTL 模組 `arch/folded/rtl/bitonic_fold_top.v` 與共用元件 `common/rtl/cmp_gt.v`、`common/rtl/cae_dir.v`，僅以硬體 CAE 個數參數 `CAES` 區分：

| 組態 | 代號 | `CAES` | 每級步數 T | 摺疊因子 F = S·T | 說明 |
| --- | --- | --- | --- | --- | --- |
| `stage_folded` | **A2** | 4 (= N/2) | 1 | 6 | 每個週期執行一級的全部 4 對（級摺疊） |
| `half_folded` | **A2h** | 2 (= N/4) | 2 | 12 | 每個週期執行一級的 2 對（A2 與 A3 之間的中間點，只改 `CAES` 參數） |
| `sequential` | **A3** | 1 | 4 | 24 | 每個週期僅執行 1 對（全循序，單一 CAE） |

## 設計原理與 DFG

### 1. Folding Set 與 Folding Equation

- **Folding set**：N = 8 的 bitonic 網路共有 6 級 × 4 對 = 24 個比較交換運算，依「先 S1 後 S6、同級內依較小線號」排序。第 s 級第 t 步，第 m 個硬體 CAE 處理該級的第 `k = t·CAES + m` 對：
  - **A2**：每個硬體 CAE `m ∈ {0,1,2,3}` 的 folding set 為 `{S1 第 m 對, S2 第 m 對, …, S6 第 m 對}`（F = 6）。
  - **A3**：唯一硬體 CAE 的 folding set 為全部 24 對（F = 24）。
- **Folding equation**：原 DFG 每條邊的延遲 w = 0，摺疊後 $D_F = F\cdot w - P_U + v - u$。因 CAE 輸出直接寫回共用工作暫存器 `r`，8 條線共用 8 筆工作暫存器，沒有任何負延遲邊，不需額外 retiming。
- **同級無相依性**：同一級的 4 對互不重疊，因此 A3 在同級內分 4 拍執行時，未輪到的線只需保持原暫存器值，不需額外緩衝暫存器。
- **可切換方向**：各級比較方向由較小線號的第 p 位元決定，故使用 `common/rtl/cae_dir.v`（內含 `common/rtl/cmp_gt.v`）。控制邏輯僅使用等號比較，確保合成後網表中的 `cmp_gt` 實例數精確等於 `CAES`。

### 2. DFG 與資料路徑

- `in_q`（N·W 位元）：輸入暫存器，使每條時序路徑皆由暫存器出發。
- `r`（N·W 位元）：工作暫存器兼輸出暫存器。每組第 0 拍讀 `in_q`，其餘拍讀 `r`，每拍寫回 `r`；最後一拍寫完即為遞增排序結果。
- 讀出多工器：依「距離 × 步」one-hot 選擇（A2 每輸入最多 3 選 1；A3 為 7 選 1）。
- 寫回多工器：A2 每拍全部 8 筆均更新；A3 每拍更新 2 筆、保持 6 筆。
- 介面與時序：`in_valid` / `in_ready` 握手，延遲固定為 `1 + F` 週期（A2 = 7、A3 = 25），連續輸入每 `F` 週期接受一組（A2 = 6、A3 = 24）。`rst` 同步高態有效，只清除控制暫存器（`in_q_v`、`busy`、`out_v`、`s_cnt` 與 `t_cnt`）。

A2 DFG：

![A2 級摺疊 DFG](docs/dfg_A2.png)

A3 DFG：

![A3 全循序 DFG](docs/dfg_A3.png)

向量檔：[dfg_A2.svg](docs/dfg_A2.svg)、[dfg_A3.svg](docs/dfg_A3.svg)。

## 排程圖（N = 8）

A2 級摺疊排程（6 週期完成 6 級）：

![A2 排程圖](docs/schedule_A2_N8.png)

A3 全循序排程（24 週期完成 24 對）：

![A3 排程圖](docs/schedule_A3_N8.png)

向量檔：[schedule_A2_N8.svg](docs/schedule_A2_N8.svg)、[schedule_A3_N8.svg](docs/schedule_A3_N8.svg)。

## RTL 方塊圖（N = 8, W = 16）

由 `common/flow/diagram.py` 直接從 RTL 展開產生：

A2（`stage_folded`）：

![A2 RTL 方塊圖](docs/block_stage_folded_N8_W16.png)

A3（`sequential`）：

![A3 RTL 方塊圖](docs/block_sequential_N8_W16.png)

向量檔：[block_stage_folded_N8_W16.svg](docs/block_stage_folded_N8_W16.svg)、[block_sequential_N8_W16.svg](docs/block_sequential_N8_W16.svg)。

## 理論值

| 項目 | A2 公式 | A2（N = 8, W = 16） | A3 公式 | A3（N = 8, W = 16） |
| --- | --- | --- | --- | --- |
| CAE 數 | N/2 | 4 | 1 | 1 |
| 暫存器位元數 | 2·N·W + 6 | 262 | 2·N·W + 8 | 264 |
| 延遲週期數 | 1 + F | 7 | 1 + F | 25 |
| 每組週期數 | F = S | 6 | F = S·N/2 | 24 |
| 關鍵路徑串接的 CAE 級數 | 1 | 1 | 1 | 1 |

理論值與實際值的逐項核對（6 個組態）見 [results/theory_check.md](results/theory_check.md)：全部一致。

## 模擬與合成結果（Yosys + ABC，Nangate 45 nm typical）

- **Lint**：6 個組態於 Verilator `-Wall` 與 Icarus Verilog `-g2005 -Wall` 均為 0 警告通過（[results/lint.csv](results/lint.csv)）。
- **模擬**：6 個組態於 Icarus Verilog 與 Verilator 全部通過且結果行逐字相同（[results/sim.csv](results/sim.csv)）。每組態送入 43,765 組（含 1..8 全部 40,320 種排列、0-1 原理 256 組、隨機、邊界、間隔與 3 次重置測試，每次重置正確丟棄 1 組），黃金範例 6 級中間值全數一致。

| 組態 | W | 面積 (µm²) | GE | 暫存器 / 比較邏輯 / MUX 與控制 (µm²) | CAE 數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `stage_folded` (A2) | 8 | 1568.336 | 1965.3 | 605.948 / 167.048 / 795.34 | 4 | 134 | 0.7171 | 7 | 6 | 1.8593 | 6747.92 |
| `stage_folded` (A2) | 16 | 3053.414 | 3826.3 | 1184.764 / 280.896 / 1587.754 | 4 | 262 | 0.8517 | 7 | 6 | 1.5655 | 15603.56 |
| `stage_folded` (A2) | 32 | 5858.916 | 7342 | 2342.396 / 597.968 / 2918.552 | 4 | 518 | 0.9036 | 7 | 6 | 1.4756 | 31764.7 |
| `sequential` (A3) | 8 | 1478.96 | 1853.3 | 614.992 / 41.762 / 822.206 | 1 | 136 | 0.8013 | 25 | 24 | 0.416 | 28442.18 |
| `sequential` (A3) | 16 | 2770.656 | 3472 | 1193.808 / 70.224 / 1506.624 | 1 | 264 | 0.9365 | 25 | 24 | 0.3559 | 62273.26 |
| `sequential` (A3) | 32 | 5435.178 | 6811 | 2351.44 / 149.492 / 2934.246 | 1 | 520 | 0.9948 | 25 | 24 | 0.3351 | 129765.96 |

![摺疊架構面積、延遲與面積時間乘積圖](docs/metrics_folded.png)

向量檔：[docs/metrics_folded.svg](docs/metrics_folded.svg)；完整數據見 [results/metrics.csv](results/metrics.csv)、[results/synth.csv](results/synth.csv)、[results/flow_check.csv](results/flow_check.csv)。

**觀察**：將硬體 CAE 從 A2 的 4 個再進一步摺疊到 A3 的 1 個（W = 16）時，比較邏輯面積由 280.9 µm² 降至 70.2 µm²，但暫存器（1193.8 µm²）與 7:1 讀寫多工器／控制邏輯（1506.6 µm²）佔去總面積的 97.5%，總面積只減少 9.3%，而每組週期數增加 4 倍（6 → 24），導致面積時間乘積增加為 3.99 倍（15,603.56 → 62,273.26 µm²·ns）。

## 參考文獻與討論

- **Folding 理論**：Parhi、Wang 與 Brown (1992) 提出由 DFG 與給定 folding set 系統化推導摺疊硬體與控制電路的方法；Parhi (1999) 為課堂教材來源。本目錄的 F = 6（A2）與 F = 24（A3）為本專案套用 folding 理論的設計。
- **重複使用單一級比較器的 bitonic 網路**：Layer 與 Pfleiderer (2004) 提出 recurrent bitonic sorting network，以重複使用比較器級降低面積並維持 bitonic 時間複雜度。
- **Perfect Shuffle**：Stone (1971) 是「一排暫存器加一排 N/2 個比較交換單元」排序器的經典出處，需 $(\log_2 N)^2 - \log_2 N + 1$ 步（N = 8 為 7 步，因含純 shuffle 步驟）；A2 改以多工器直接切換距離 $d \in \{1,2,4\}$，縮減為 6 步。
- **專案提案核心文獻（摺疊排序架構）**：Basiri (2025) 提出三種摺疊排序架構（Architectures I、II、III，透過重複使用比較器降低閘數、面積與功耗）以及高吞吐量平行排序架構；本目錄量測直觀驗證了過度摺疊（A3）在 N = 8 下會受限於多工器與暫存器開銷。
- **分解式 bitonic 網路**：Ricco 等人 (2018) 比較全管線化、部分分解與完全分解三種 bitonic 排序網路做法，分解方向與 A2 相呼應。

### 書目（均已查證書目與 DOI）

1. K. K. Parhi, C.-Y. Wang, A. P. Brown, "Synthesis of control circuits in folded pipelined DSP architectures," *IEEE Journal of Solid-State Circuits*, vol. 27, no. 1, pp. 29–43, 1992. `doi:10.1109/4.109555`（書目與摘要）
2. K. K. Parhi, *VLSI Digital Signal Processing Systems: Design and Implementation*, Wiley, 1999. ISBN 978-0-471-24186-7（出版社書目）
3. C. Layer, H.-J. Pfleiderer, "A Reconfigurable Recurrent Bitonic Sorting Network for Concurrently Accessible Data," *FPL 2004*, LNCS vol. 3203, pp. 648–657. `doi:10.1007/978-3-540-30117-2_66`（書目與摘要）
4. H. S. Stone, "Parallel Processing with the Perfect Shuffle," *IEEE Transactions on Computers*, vol. C-20, no. 2, pp. 153–161, 1971. `doi:10.1109/T-C.1971.223205`（書目）
5. M. Mohamed Asan Basiri, "Low Cost and High Throughput VLSI Architectures of Folded and Parallel Sorters," *Circuits, Systems, and Signal Processing*, vol. 44, pp. 3347–3369, 2025. `doi:10.1007/s00034-024-02965-y`（書目與摘要）
6. M. Ricco, L. Mathe, E. Monmasson, R. Teodorescu, "FPGA-Based Implementation of MMC Control Based on Sorting Networks," *Energies*, vol. 11, no. 9, art. 2394, 2018. `doi:10.3390/en11092394`（論文頁面敘述）

## 重跑

```bash
env/run.sh python3 common/flow/run_all.py --arch folded
```
