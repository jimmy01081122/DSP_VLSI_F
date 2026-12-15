# 插入排序網路對照組（`insertion_net`：I0 全平行、I1 逐級管線）

類別一附錄（Insertion Sorter 對照組）的 $O(N^2)$ 插入排序網路（Knuth TAOCP Vol. 3, Sec. 5.3.4）。兩組態共用 `arch/insertion_net/rtl/insertion_net_top.v` 與共用元件 `common/rtl/cmp_gt.v`、`common/rtl/cae.v`，僅以參數 `PIPE_EVERY` 區分：

| 組態 | 代號 | `PIPE_EVERY` | CAE 數 | 網路級數 S | 暫存器排數 | 說明 |
| --- | --- | --- | --- | --- | --- | --- |
| `comb` | **I0** | 0 | 28 | 13 | 2 | 全平行組合插入排序網路（輸入暫存器 → 13 級組合 → 輸出暫存器） |
| `pipe` | **I1** | 1 | 28 | 13 | 14 | 逐級管線插入排序網路（每級後插一排 cutset 管線暫存器） |

## 設計原理與 DFG

- **網路結構**：對 N 筆輸入，插入排序網路共有 $S = 2N - 3$ 級（N = 8 為 13 級）、$N(N-1)/2 = 28$ 個全部為**遞增方向**的相鄰比較交換單元（`cae #(.ASCEND(1))`）。第 s 級比較滿足 $0 \le i \le \min(s-1, 2N-3-s)$ 且 $(i+s)\bmod 2 = 1$ 的相鄰線對 `(i, i+1)`。
- **I0（全平行組合）**：輸入與輸出各放一排暫存器（共 `2·(N·W + 1)` 位元），關鍵路徑串接 13 級 CAE，延遲為 2 週期，每週期可接受一組。
- **I1（逐級管線）**：以 13 道前饋 cutset 在每一級後插入一排暫存器（共 14 排、`14·(N·W + 1)` 位元），將關鍵路徑縮短為單一 CAE，但延遲拉長至 14 週期，且暫存器面積大幅膨脹。
- **介面**：符合 `docs/interface.md`（`in_ready` 固定為 1，`rst` 同步高態有效且只清除 valid 暫存器）。

![I0 / I1 插入排序網路 DFG](docs/dfg_I0_I1.png)

向量檔：[docs/dfg_I0_I1.svg](docs/dfg_I0_I1.svg)。

## RTL 方塊圖（N = 8, W = 16）

I0（`comb`）：

![I0 RTL 方塊圖](docs/block_comb_N8_W16.png)

I1（`pipe`）：

![I1 RTL 方塊圖](docs/block_pipe_N8_W16.png)

向量檔：[block_comb_N8_W16.svg](docs/block_comb_N8_W16.svg)、[block_pipe_N8_W16.svg](docs/block_pipe_N8_W16.svg)。

## 理論值

| 項目 | I0 公式 | I0（N = 8, W = 16） | I1 公式 | I1（N = 8, W = 16） |
| --- | --- | --- | --- | --- |
| CAE 數 | N(N−1)/2 | 28 | N(N−1)/2 | 28 |
| 暫存器位元數 | 2·(N·W + 1) | 258 | (2N − 2)·(N·W + 1) | 1806 |
| 延遲週期數 | 2 | 2 | 2N − 2 | 14 |
| 每組週期數 | 1 | 1 | 1 | 1 |
| 關鍵路徑串接的 CAE 級數 | 2N − 3 | 13 | 1 | 1 |

理論值與實際值的逐項核對（6 個組態）見 [results/theory_check.md](results/theory_check.md)：全部一致。

## 模擬與合成結果（Yosys + ABC，Nangate 45 nm typical）

- **Lint**：6 個組態於 Verilator `-Wall` 與 Icarus Verilog `-g2005 -Wall` 均為 0 警告通過（[results/lint.csv](results/lint.csv)）。
- **模擬**：6 個組態於 Icarus Verilog 與 Verilator 全部通過且結果行逐字相同（[results/sim.csv](results/sim.csv)），包含 1..8 全部 40,320 種排列與黃金範例 13 級逐級中間值比對（由 `arch/insertion_net/model/insertion_ref.py` 提供）。

| 組態 | W | 面積 (µm²) | GE | 暫存器 / 比較邏輯 / MUX 與控制 (µm²) | CAE 數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `comb` (I0) | 8 | 2824.388 | 3539.3 | 587.86 / 1169.336 / 1067.192 | 28 | 130 | 4.5438 | 2 | 1 | 1.7606 | 12833.45 |
| `comb` (I0) | 16 | 5243.392 | 6570.7 | 1166.676 / 1966.272 / 2110.444 | 28 | 258 | 5.9639 | 2 | 1 | 1.3414 | 31271.07 |
| `comb` (I0) | 32 | 10728.844 | 13444.7 | 2324.308 / 4185.776 / 4218.76 | 28 | 514 | 6.239 | 2 | 1 | 1.2823 | 66937.26 |
| `pipe` (I1) | 8 | 6287.974 | 7879.7 | 4115.02 / 1169.336 / 1003.618 | 28 | 910 | 0.3041 | 14 | 1 | 26.3071 | 1912.17 |
| `pipe` (I1) | 16 | 12030.382 | 15075.7 | 8166.732 / 1966.272 / 1897.378 | 28 | 1806 | 0.4205 | 14 | 1 | 19.025 | 5058.78 |
| `pipe` (I1) | 32 | 24490.886 | 30690.3 | 16270.156 / 4185.776 / 4034.954 | 28 | 3598 | 0.4653 | 14 | 1 | 17.1932 | 11395.61 |

![插入排序網路面積、延遲與面積時間乘積圖](docs/metrics_insertion_net.png)

向量檔：[docs/metrics_insertion_net.svg](docs/metrics_insertion_net.svg)；完整數據見 [results/metrics.csv](results/metrics.csv)、[results/synth.csv](results/synth.csv)、[results/flow_check.csv](results/flow_check.csv)。

**觀察**：$O(N)$ 的網路深度（13 級）使 I0 關鍵路徑高達 5.9639 ns（W = 16）；改為逐級管線（I1）雖可把關鍵路徑壓低至 0.4205 ns，但需要 14 排共 1,806 個正反器，僅暫存器即佔總面積 67.9%（8,166.7 µm²），直觀呈現純 $O(N^2)$ 插入排序網路在深度與管線暫存器成本上的先天劣勢。

## 參考文獻與討論

- **插入排序網路**：Knuth (1998, TAOCP Vol. 3, Sec. 5.3.4) 系統整理排序網路理論，指出 N 筆插入排序網路具 $2N - 3$ 級深度與 $N(N-1)/2$ 個比較器。
- **與 Bitonic 排序網路的漸近複雜度對照**：Batcher (1968) 提出 $O(\log^2 N)$ 深度、$O(N\log^2 N)$ 比較器的 bitonic sorting network，在 N = 8 即將深度從 13 級降為 6 級。
- **專案提案核心文獻（混合排序架構）**：Chen、Ho、Chen 與 Chen (2024) 提出結合前端 bitonic 網路與後端雙向插入排序單元（BISU）的混合管線排序架構，避免純插入網路在 N 擴大時的 $O(N^2)$ 成本膨脹。

### 書目（均已查證書目與 DOI）

1. D. E. Knuth, *The Art of Computer Programming, Volume 3: Sorting and Searching*, 2nd ed., Addison-Wesley, 1998. ISBN 0-201-89685-0（作者網頁書目）
2. K. E. Batcher, "Sorting networks and their applications," *Proc. AFIPS Spring Joint Computer Conference*, vol. 32, pp. 307–314, 1968. `doi:10.1145/1468075.1468121`（書目）
3. Y.-R. Chen, C.-C. Ho, W.-T. Chen, P.-Y. Chen, "A Low-Cost Pipelined Architecture Based on a Hybrid Sorting Algorithm," *IEEE Transactions on Circuits and Systems I: Regular Papers*, vol. 71, no. 2, pp. 717–730, Feb. 2024. `doi:10.1109/TCSI.2023.3342929`（書目、摘要、方法與實驗摘要）

## 重跑

```bash
env/run.sh python3 common/flow/run_all.py --arch insertion_net
```
