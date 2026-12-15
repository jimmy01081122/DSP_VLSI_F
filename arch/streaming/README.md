# 串流架構（`streaming`：A4，每週期 2 筆）

類別三（Streaming / Folding + Lifetime Analysis + Register Minimization）的串流 bitonic 排序器（**A4**，`LANES = 2`）。RTL（`arch/streaming/rtl/bitonic_stream_N8_L2.v`）、testbench 轉接層（`arch/streaming/tb/dut_adapter.sv`）與排程配置檔（`arch/streaming/results/stream_schedule_N8_L2.json`）均由 `arch/streaming/model/gen_stream.py` 自動產生，並可直接以 `--check` 驗證一致性。

| 組態 | 代號 | 每週期輸入筆數 `LANES` | 每組拍數 T = N/LANES | 每級 CAE 數 | 總 CAE 數 | 緩衝暫存器數 |
| --- | --- | --- | --- | --- | --- | --- |
| `l2` | **A4** | 2 | 4 | 1 | 6 | 14（達到 lifetime 下界） |

## 設計原理與 DFG

### 1. 產生程式的四個課堂設計步驟（`model/gen_stream.py`）

1. **Folding set 與順序搜尋**：每一級僅保留 1 個硬體 CAE（摺疊因子 T = 4），將該級 4 對比較交換依序排進 4 個時槽。同級各對互不重疊，N = 8 時每級有 $4! = 24$ 種順序；產生程式對 S1–S5 窮舉搜尋使緩衝暫存器總數最少的順序（S6 維持自然順序以保證輸出依串流順序離開）。搜尋結果將緩衝暫存器總數由自然順序的 18 個降為 **14 個**（各級前依序為 `[0, 2, 2, 4, 4, 2]`）。
2. **排程（Scheduling）**：第 j 級 CAE 在週期 `A_j + u` 執行時槽 u，結果於拍尾寫入輸出暫存器列 `row<j>`（2W 位元）。`A_{j+1}` 取所有運算元皆已就緒的最早週期。
3. **Lifetime Analysis（生存期分析）**：下一拍立即被讀取的值直接從 `row<j>` 讀出（不進緩衝）；其餘等待配對的值從離開 `row<j>` 的下一拍起到被下一級讀取為止處於存活狀態。因排程每 T = 4 拍重複一次，將存活區間對 T 取餘數疊加，各拍最大同時存活數即為該級重排緩衝的暫存器數下界。
4. **Register Minimization（環狀區間著色）**：將生存期互不重疊的等待值分配至同一個緩衝暫存器，本設計在所有 6 級皆精確達到 lifetime 下界（總計 14 個 W-bit 緩衝暫存器）。

### 2. DFG 與電路結構

- 相位計數器 `ph`（2 位元，0..3 自由計數）與 valid 移位暫存器 `v`（14 位元，追蹤每拍有效性）。
- 7 排資料暫存器列 `row0`…`row6`（各 2W 位元，共 14 個 W-bit 暫存器）加上 14 個緩衝暫存器 `buf<j>_<k>`，合計 28 個 W-bit 資料暫存器與 16 個控制正反器（總計 `28·W + 16` 位元）。
- 方向會隨相位改變的 S1–S3 使用 `common/rtl/cae_dir.v`，方向恆為遞增的 S4–S6 使用 `common/rtl/cae.v`（兩者皆例化 `common/rtl/cmp_gt.v`）。
- 介面與時序：`in_ready = (ph == 2'd0)`，一組 8 筆資料分 4 拍連續送入；首拍進到首拍出為 14 週期，組級延遲（首拍進到末拍出）為 **17 週期**，每 **4 週期** 可接受一組新資料。`rst` 同步高態有效，只清除 `ph` 與 `v`。

![A4 串流架構 DFG](docs/dfg_A4.png)

向量檔：[docs/dfg_A4.svg](docs/dfg_A4.svg)。

## 排程圖與 Lifetime Chart（N = 8）

A4 各級排程圖：

![A4 排程圖](docs/schedule_A4_N8.png)

A4 重排緩衝 Lifetime Analysis 與暫存器配置圖（共 14 個緩衝暫存器，各級皆達下界）：

![A4 Lifetime Analysis 圖](docs/lifetime_A4_N8.png)

向量檔：[schedule_A4_N8.svg](docs/schedule_A4_N8.svg)、[lifetime_A4_N8.svg](docs/lifetime_A4_N8.svg)。

## RTL 方塊圖（N = 8, W = 16）

![A4 RTL 方塊圖](docs/block_l2_N8_W16.png)

向量檔：[docs/block_l2_N8_W16.svg](docs/block_l2_N8_W16.svg)（由 `common/flow/diagram.py` 從 RTL 自動展開）。

## 理論值

| 項目 | 公式 | N = 8, W = 16 |
| --- | --- | --- |
| CAE 數 | S·(L/2) = 6 | 6 |
| 暫存器位元數 | (14 + 14)·W + 16 | 464 |
| 延遲週期數（組級） | 14 + T − 1 | 17 |
| 每組週期數 | T = N / L | 4 |
| 關鍵路徑串接的 CAE 級數 | 1 | 1 |

理論值與實際值的逐項核對（3 個組態）見 [results/theory_check.md](results/theory_check.md)：全部一致。

## 模擬與合成結果（Yosys + ABC，Nangate 45 nm typical）

- **Lint**：3 個組態於 Verilator `-Wall` 與 Icarus Verilog `-g2005 -Wall` 均為 0 警告通過（[results/lint.csv](results/lint.csv)）。
- **模擬**：3 個組態於 Icarus Verilog 與 Verilator 全部通過且結果行逐字相同（[results/sim.csv](results/sim.csv)）。每組態通過全部 40,320 種 1..8 排列、0-1 原理、隨機、邊界、間隔與重置測試，黃金範例 6 級中間值全數一致。

| 組態 | W | 面積 (µm²) | GE | 暫存器 / 比較邏輯 / MUX 與控制 (µm²) | CAE 數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `l2` (A4) | 8 | 2137.044 | 2678 | 1085.28 / 250.572 / 801.192 | 6 | 240 | 0.5787 | 17 | 4 | 3.456 | 4946.83 |
| `l2` (A4) | 16 | 4023.782 | 5042.3 | 2098.208 / 421.344 / 1504.23 | 6 | 464 | 0.6811 | 17 | 4 | 2.9364 | 10962.39 |
| `l2` (A4) | 32 | 8001.812 | 10027.3 | 4124.064 / 896.952 / 2980.796 | 6 | 912 | 0.7414 | 17 | 4 | 2.6976 | 23730.17 |

![串流架構面積、延遲與面積時間乘積圖](docs/metrics_streaming.png)

向量檔：[docs/metrics_streaming.svg](docs/metrics_streaming.svg)；完整數據見 [results/metrics.csv](results/metrics.csv)、[results/synth.csv](results/synth.csv)、[results/flow_check.csv](results/flow_check.csv)。

## 參考文獻與討論

- **專案提案核心文獻（Streaming Sorting Networks）**：Zuluaga、Milder 與 Püschel (2016；會議版 2012 DAC) 提出以串流寬度 $w \le n$ 參數化的 streaming sorting network 與自動產生器，探索介於 $O(n\log^2 n)$ 全平行網路與 $O(n)$ 線性排序器之間的設計空間（原文以雙埠 RAM 加互連網路實現重排；本目錄則依課堂 folding + lifetime analysis + register minimization 以相位控制暫存器緩衝實作）。
- **串流固定排列與記憶體下界**：Milder、Hoe 與 Püschel (2009) 解決每週期進 $w$ 筆資料之固定排列資料路徑自動產生；Püschel、Milder 與 Hoe (2009) 分析 RAM 重排之記憶體成本下界。
- **與管線化 FFT 的結構對照**：Garrido (2022) 綜述平行管線化 FFT（如 radix-2 MDC 每週期處理 $P$ 筆時記憶體為 $N - P$）；bitonic 排序網路除最後一輪合併（$d = 4, 2, 1$）外，前段 S1–S3 亦須重排，因此採用逐級 lifetime analysis 求最小暫存器數。
- **Folding 與 Lifetime Analysis 教材**：Parhi (1999) 教科書第 6 章（Folding 與暫存器最小化）。

### 書目（均已查證書目與 DOI）

1. M. Zuluaga, P. A. Milder, M. Püschel, "Streaming Sorting Networks," *ACM Transactions on Design Automation of Electronic Systems*, vol. 21, no. 4, art. 55, May 2016. `doi:10.1145/2854150`（書目、摘要與架構概要）
2. M. Zuluaga, P. A. Milder, M. Püschel, "Computer Generation of Streaming Sorting Networks," *Proc. 49th Design Automation Conference (DAC)*, pp. 1245–1253, 2012. `doi:10.1145/2228360.2228588`（書目與摘要）
3. P. A. Milder, J. C. Hoe, M. Püschel, "Automatic Generation of Streaming Datapaths for Arbitrary Fixed Permutations," *Proc. DATE*, pp. 1118–1123, 2009. `doi:10.1109/DATE.2009.5090831`（書目與摘要）
4. M. Püschel, P. A. Milder, J. C. Hoe, "Permuting Streaming Data Using RAMs," *Journal of the ACM*, vol. 56, no. 2, art. 10, 2009. `doi:10.1145/1502793.1502799`（書目與摘要）
5. M. Garrido, "A Survey on Pipelined FFT Hardware Architectures," *Journal of Signal Processing Systems*, vol. 94, pp. 1345–1364, 2022. `doi:10.1007/s11265-021-01655-1`（內文對照）
6. K. K. Parhi, *VLSI Digital Signal Processing Systems: Design and Implementation*, Wiley, 1999. ISBN 978-0-471-24186-7（出版社書目）

## 重跑

```bash
python3 arch/streaming/model/gen_stream.py --check
env/run.sh python3 common/flow/run_all.py --arch streaming
```
