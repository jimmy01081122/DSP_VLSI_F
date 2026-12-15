# 線性位移暫存器插入排序器對照組（`insertion_linear`：I2）

類別一附錄（Insertion Sorter 對照組）的經典 $O(N)$ 線性位移暫存器插入排序器（**I2**）。頂層模組為 `arch/insertion_linear/rtl/insertion_linear_top.v`，直接例化 N − 1 = 7 個 `common/rtl/cmp_gt.v` 進行平行比較與位移插入。

| 組態 | 代號 | 比較器數 | 每週期輸入筆數 | 每組週期數 | 組級延遲 | 暫存器位元數公式 |
| --- | --- | --- | --- | --- | --- | --- |
| `linear` | **I2** | 7 (= N − 1) | 1 | 8 (= N) | 9 (= N + 1) | (N + 1)·W + 5 |

## 設計原理與 DFG

- **資料路徑**：
  - 1 筆輸入暫存器 `in_q`（W 位元）與 8 槽已排序陣列 `r[0..7]`（8·W 位元），加上 5 位元控制正反器（`in_q_v`、`out_v`、`cnt[2:0]`）。
  - 7 個平行無號比較器 `cmp_gt` 同時計算 `cmp[j] = (r[j] > in_q)`（$j = 0 \dots 6$）。
  - 3-bit 計數器 `cnt` 經由純位元邏輯解碼為 7-bit 單熱佔用遮罩 `occ[0..6]`（`occ[i] = 1` 當且僅當 $i < \text{cnt}$），避免控制電路產生額外比較器。
  - 每個槽位依 `shift[i-1] = occ[i-1] & cmp[i-1]` 與 `occ[i] & ~cmp[i]` 決定「右移 `r[i-1]`」、「保持 `r[i]`」或「插入 `in_q`」，單拍完成一次插入。
- **介面與背對背連續輸入**：`in_ready` 固定為 1，每週期可收 1 筆；每組 8 筆無空轉氣泡（8 週期/組），第 8 筆完成插入的下一拍拉高 `out_valid` 並由 `out_data` 輸出已排好的 8 筆資料（組級延遲 9 週期）。`rst` 同步高態有效，只清除 `in_q_v`、`out_v`、`cnt`。

![I2 線性插入排序器 DFG](docs/dfg_I2.png)

向量檔：[docs/dfg_I2.svg](docs/dfg_I2.svg)。

## RTL 方塊圖（N = 8, W = 16）

![I2 RTL 方塊圖](docs/block_linear_N8_W16.png)

向量檔：[docs/block_linear_N8_W16.svg](docs/block_linear_N8_W16.svg)（由 `common/flow/diagram.py` 從 RTL 自動展開）。

## 理論值

| 項目 | 公式 | N = 8, W = 16 |
| --- | --- | --- |
| 比較器數（`cmp_gt`） | N − 1 | 7 |
| 暫存器位元數 | (N + 1)·W + 5 | 149 |
| 延遲週期數（組級） | N + 1 | 9 |
| 每組週期數 | N | 8 |
| 關鍵路徑串接的比較器級數 | 1 | 1 |

理論值與實際值的逐項核對（3 個組態）見 [results/theory_check.md](results/theory_check.md)：全部一致。

## 模擬與合成結果（Yosys + ABC，Nangate 45 nm typical）

- **Lint**：3 個組態於 Verilator `-Wall` 與 Icarus Verilog `-g2005 -Wall` 均為 0 警告通過（[results/lint.csv](results/lint.csv)）。
- **模擬**：3 個組態於 Icarus Verilog 與 Verilator 全部通過且結果行逐字相同（[results/sim.csv](results/sim.csv)），包含 1..8 全部 40,320 種排列與黃金範例 8 拍逐拍前綴排序狀態比對（`arch/insertion_net/model/insertion_ref.py`）。

| 組態 | W | 面積 (µm²) | GE | 暫存器 / 比較邏輯 / MUX 與控制 (µm²) | 比較器數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `linear` (I2) | 8 | 933.394 | 1169.7 | 348.194 / 292.334 / 292.866 | 7 | 77 | 0.5631 | 9 | 8 | 1.7759 | 4204.75 |
| `linear` (I2) | 16 | 1717.03 | 2151.7 | 673.778 / 502.74 / 540.512 | 7 | 149 | 0.5974 | 9 | 8 | 1.6739 | 8206.03 |
| `linear` (I2) | 32 | 3387.51 | 4245 | 1324.946 / 1046.444 / 1016.12 | 7 | 293 | 0.6679 | 9 | 8 | 1.4972 | 18100.14 |

![線性插入排序器面積、延遲與面積時間乘積圖](docs/metrics_insertion_linear.png)

向量檔：[docs/metrics_insertion_linear.svg](docs/metrics_insertion_linear.svg)；完整數據見 [results/metrics.csv](results/metrics.csv)、[results/synth.csv](results/synth.csv)、[results/flow_check.csv](results/flow_check.csv)。

**觀察**：在 N = 8、W = 16 下，I2 僅需 149 個正反器與 7 個比較器，總面積 1,717.03 µm²（2,151.7 GE），關鍵路徑 0.5974 ns；當 N 持續擴大時，輸入廣播 `in_q` 到 N − 1 個比較器的高扇出與每週期僅 1 筆的吞吐量上限將成為擴展瓶頸。

## 參考文獻與討論

- **線性位移暫存器插入排序器**：Lee 與 Tsai (1995) 提出基於位移暫存器的高速線性排序架構；Pérez-Andrade 等人 (2009) 提出基於 FIFO 的通用線性插入排序器。
- **與串流 Bitonic 網路之設計空間對照**：Zuluaga、Milder 與 Püschel (2016) 在論文摘要中以 $O(N)$ 線性排序器作為 $O(N\log^2 N)$ 排序網路的經典低面積端點對照，說明為何需要串流 bitonic 架構銜接兩端。
- **混合架構**：Chen 等人 (2024) 結合 bitonic 網路與多組雙向插入排序單元（BISU），兼顧大 N 下的高吞吐量與低硬體成本。

### 書目（均已查證書目與 DOI）

1. C.-Y. Lee, J.-M. Tsai, "A shift register architecture for high-speed data sorting," *Journal of VLSI Signal Processing Systems for Signal, Image and Video Technology*. `doi:10.1007/BF02107058`（書目）
2. R. Pérez-Andrade, R. Cumplido, C. Feregrino-Uribe, F. Martín del Campo, "A versatile linear insertion sorter based on an FIFO scheme," *Microelectronics Journal*, 2009. `doi:10.1016/j.mejo.2009.08.006`（書目）
3. M. Zuluaga, P. A. Milder, M. Püschel, "Streaming Sorting Networks," *ACM Transactions on Design Automation of Electronic Systems*, vol. 21, no. 4, art. 55, May 2016. `doi:10.1145/2854150`（書目、摘要與架構概要）
4. Y.-R. Chen, C.-C. Ho, W.-T. Chen, P.-Y. Chen, "A Low-Cost Pipelined Architecture Based on a Hybrid Sorting Algorithm," *IEEE Transactions on Circuits and Systems I: Regular Papers*, vol. 71, no. 2, pp. 717–730, Feb. 2024. `doi:10.1109/TCSI.2023.3342929`（書目、摘要、方法與實驗摘要）

## 重跑

```bash
env/run.sh python3 common/flow/run_all.py --arch insertion_linear
```
