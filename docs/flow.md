# 共用流程

所有架構用同一套腳本、同一個工具映像檔、同一份元件庫檔。腳本在 `common/flow/`,都在工具容器裡執行(見 [env/README.md](../env/README.md)),可以從任何目錄呼叫,輸出路徑一律相對於 repo 根目錄。

```bash
env/run.sh python3 common/flow/run_all.py                    # 全部架構、全部步驟
env/run.sh python3 common/flow/run_all.py --arch pipelined   # 單一架構
env/run.sh python3 common/flow/sim.py --arch pipelined       # 單一步驟
```

| 步驟 | 腳本 | 工具 | 產出 |
| --- | --- | --- | --- |
| 共用基礎檢查 | `unit.py` | Python、Icarus Verilog、Verilator | `results/unit.csv` |
| Lint | `lint.py` | Verilator `--lint-only -Wall`、Icarus `-g2005 -Wall` | `arch/<name>/results/lint.csv` |
| 模擬 | `sim.py` | Icarus Verilog(主要)、Verilator(交叉比對) | `sim.csv`、`sim.json` |
| 合成與延遲估計 | `synth.py` | Yosys + ABC、Nangate 45 nm | `synth.csv`、`synth.json`、`flow_check.csv` |
| 統一指標 | `metrics.py` | – | `metrics.csv`、`theory_check.md`、`results/metrics.csv` |
| 方塊圖 | `diagram.py` | Yosys、Graphviz、rsvg-convert | `arch/<name>/docs/block_*.svg`、`.png` |
| 分析 | `analysis/*.py` | matplotlib | `results/granularity.csv`、`docs/granularity.md`、`docs/fig/` |

每個步驟失敗時以非零狀態結束,並在輸出與結果檔的 `problems` 欄寫出原因;`run_all.py` 不會因為某一步失敗就停下,最後列出每一步是 PASS、FAIL 還是 NOT RUN。暫存檔都在 `build/`(不進版本庫)。

各架構由 `arch/<name>/arch.py` 描述:RTL 檔案清單、頂層模組、要跑的組態、理論值。新增架構的步驟見 [arch/_template/README.md](../arch/_template/README.md)。

## 參考模型

`common/model/bitonic_ref.py` 照網路定義逐級運算(不呼叫排序函式來產生答案),輸出每一級之後的值。執行 `python3 common/model/bitonic_ref.py --self-check` 會做四件事:

1. 重現手寫的黃金範例表(輸入 3 7 4 8 6 2 1 5 的六級中間值,表是獨立手寫在檔案裡的);
2. 檢查 N = 2 … 128 的網路結構(每一級每條線恰好出現一次、級數與比較器數);
3. 0-1 原理:N ≤ 16 的所有 0/1 輸入(65,812 組)都排對;
4. 14,000 組隨機資料與 `sorted()` 比對。

`common/model/gen_vectors.py` 用參考模型產生測試向量。向量只和 N、W 有關,和架構無關:每個架構吃同一份檔案。亂數種子固定(20261214 + W),每次產生的檔案相同。

## 模擬

共用 testbench `common/tb/tb_sorter.sv` 只透過 `dut_adapter` 和設計溝通。驅動端在時脈下降緣改變輸入,設計與監看端在上升緣取樣,兩個模擬器不會因為事件順序而結果不同。

每個組態、每種 W 送入 43,765 組資料:

| 類別 | 組數 | 內容 |
| --- | --- | --- |
| `golden` | 1 | 黃金範例 3 7 4 8 6 2 1 5:每一級的中間值都和參考模型比對,每一級必須恰好出現一次 |
| `perm` | 40,320 | 1 到 8 的全部排列,連續送入 |
| `zero_one` | 256 | 全部 0/1 輸入(0-1 原理) |
| `random` | 2,000 | 全位元寬度的隨機資料(排列只用到低 4 位元,這一類才會動到比較器的全部 W 位元) |
| `edge` | 92 | 全 0、全最大值、全相等、已排序、反序、旋轉、bitonic 序列、大量重複值、單一離群值、交錯、只在最高位元附近不同的值 |
| `gap` | 1,000 | 兩組之間隨機插入 0 到 17 個 `in_valid = 0` 的週期 |
| `reset` | 96 | 設計內有資料時拉 `rst`(共 3 次,長度 1、3、2 個週期,期間 `in_valid = 1`),之後再送資料 |

判定 PASS 的條件(`sim.py` 的 `judge()`):

- testbench 回報 PASS,且各類送出的組數等於向量檔的組數(防止「沒跑到卻算通過」);
- 除了 `reset` 類被重置丟掉的組以外,每一組的輸出都等於參考模型的答案;被丟掉的組數等於理論值(設計內的組數 × 重置次數);
- 黃金範例六級全部出現一次,而且 `sim.py` 另外把 log 裡印出的每一級數值解碼,和手寫的表再比一次;
- 量到的延遲週期數與每組週期數等於理論值,而且所有組都相同;
- 沒有多出來的輸出、沒有留在設計內沒出來的資料、輸出沒有 X、沒有逾時。

**交叉比對**:兩個模擬器印出的所有結果行(`TB_` 開頭)必須逐字相同。不一致時以 Icarus 為準,Verilator 那一列標成 `CHECK`,列為待查問題。

## 合成

`synth.py` 為每個組態產生一份 Yosys 腳本(留在 `build/synth/<tag>/synth.ys`,內容也在 log 開頭):

```
read_liberty -lib lib/nangate45/NangateOpenCellLibrary_typical.lib
read_verilog <RTL ...>
chparam -set N 8 -set W <w> ... <top>
hierarchy -check -top <top>
synth -flatten -top <top>          # cmp_gt 有 keep_hierarchy,不會被攤平
dfflibmap -liberty <lib>
abc -liberty <lib> -constr common/flow/abc.constr
opt_clean
check
stat -liberty <lib>
```

ABC 用 Yosys 內建的預設對映腳本(含 `buffer`、`upsize`、`dnsize`),沒有給目標延遲。面積、CAE 數、面積組成與延遲的取法見 [metrics.md](metrics.md)。

判定 PASS 的條件:Yosys 與 ABC 正常結束、沒有未豁免的警告、沒有 latch、所有元件都是元件庫裡的元件、腳本加總的面積等於 Yosys 回報的面積、CAE 數與正反器數等於理論值、暫存器之間最多串接的比較器個數等於理論值、量測方法驗證通過。

## 方塊圖

`diagram.py` 不手繪任何東西:Yosys 把 RTL 展開(只做 `proc`,不合成),除了 `arch.py` 的 `DIAGRAM_BLOCKS` 列出的模組以外全部攤平,腳本再把結果轉成 Graphviz 圖。藍色方塊是暫存器(標位元數),白色方塊是模組,梯形是寬度至少 W 的資料 MUX,其餘邏輯合成一個「control logic」節點;邊上的數字是匯流排寬度。所有架構用同一種版面與配色。腳本會核對圖上暫存器的位元數總和等於理論值。

## 可重現性

- 工具版本固定在映像檔裡(`env/versions.lock`),元件庫檔有 SHA-256。
- 同一份原始碼連跑兩次,所有 CSV、JSON、Markdown、SVG、PNG 結果檔逐位元組相同;只有 log 裡的執行時間與記憶體用量不同。
