# 新架構的目錄範本

把這個目錄複製成 `arch/<name>/`,就能用同一套流程腳本跑模擬、合成、量測與畫圖。`<name>` 用小寫英數與底線,不要以 `_` 開頭(以 `_` 開頭的目錄會被流程略過)。

## 步驟

1. 複製並改名:

   ```bash
   cp -r arch/_template arch/<name>
   ```

2. 把 RTL 放進 `arch/<name>/rtl/`。共用元件在 `common/rtl/`,可以直接列進 `arch.py` 的 `RTL` 使用:

   | 檔案 | 內容 |
   | --- | --- |
   | `cmp_gt.v` | 比較器 `a > b`(無號數)。**所有 CAE 都必須經由它比較**:流程用合成後網表裡 `cmp_gt` 的個數當作 CAE 數,並據此拆分面積 |
   | `cae.v` | 固定方向的 CAE(參數 `ASCEND`) |
   | `cae_dir.v` | 可切換方向的 CAE(輸入 `ascend`),給 folding 架構用 |
   | `bitonic_stage.v` | 一級網路(N/2 個固定方向的 CAE) |
   | `bitonic_net.v` | 整個網路,每 `PIPE_EVERY` 級放一排暫存器 |
   | `bitonic_sorter_top.v` | 類別一的頂層 |

3. 頂層模組的介面照 [docs/interface.md](../../docs/interface.md):`clk, rst, in_valid, in_ready, in_data, out_valid, out_data`,參數至少有 `N` 與 `W`。

4. 編輯 `arch/<name>/arch.py`:填 `NAME`(要和目錄同名)、`TOP`、`RTL`、`VARIANTS`,以及 `theory()` 的理論值。理論值要由架構的結構推導,不要把量到的數字抄回去;流程會逐項比對,不一致時在結果檔的 `notes` 欄與 `theory_check.md` 標出來。確定不一致是架構本身造成的,就在 `NOTES` 寫原因。

5. 編輯 `arch/<name>/tb/dut_adapter.sv`:例化頂層,接出每一級的探針 `stg_valid` 與 `stg_data`(黃金範例要逐級比對中間值)。說明在檔案開頭。

6. 跑流程(在 repo 根目錄):

   ```bash
   env/run.sh python3 common/flow/run_all.py --arch <name>
   ```

   或一步一步跑:

   ```bash
   env/run.sh python3 common/flow/lint.py    --arch <name>
   env/run.sh python3 common/flow/sim.py     --arch <name>
   env/run.sh python3 common/flow/synth.py   --arch <name>
   env/run.sh python3 common/flow/metrics.py --arch <name>
   env/run.sh python3 common/flow/diagram.py --arch <name>
   ```

   加上 `--arch` 時,共用基礎檢查與 `analysis/` 不會執行(最後一行會列出 not run 的步驟,這不算失敗);合併的 `results/metrics.csv` 仍會更新。

7. 結果出現在 `arch/<name>/results/`(CSV、JSON、log)與 `arch/<name>/docs/`(方塊圖)。要 commit 之前,不加選項再跑一次完整流程,確認沒有影響到其他架構:

   ```bash
   env/run.sh python3 common/flow/run_all.py
   ```

   然後把 `arch/<name>/` 連同 `results/` 的變動一起 commit;`build/` 是暫存,不會進版本庫。

8. 寫 `arch/<name>/README.md`:架構說明、方塊圖、理論值核對、已知限制。可以參考 `arch/pipelined/README.md`。

## 流程對架構的要求

- 可合成的 RTL 用 Verilog-2001/2005(Yosys 與兩個模擬器都要能讀)。
- 同步、高態有效的 `rst`;`rst = 1` 的週期不接受輸入,並清掉設計內所有尚未輸出的資料。
- 輸出順序和輸入被接受的順序相同;每組輸出 `out_valid` 只維持一個週期。
- 測試向量與 testbench 是共用的,不要為了某個架構去改 `common/tb/` 或 `common/model/`;需要調整時先和類別一的負責人討論,因為改動會影響所有架構的結果。
- 不合用的地方(例如 folding 之後某一級的中間值不再同時出現在線上)在 `dut_adapter.sv` 裡處理,不要改 testbench。
