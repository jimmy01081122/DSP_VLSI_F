# 統一量測指標

每個架構的結果檔 `arch/<name>/results/metrics.csv` 與合併後的 `results/metrics.csv` 欄位相同,一列是一個組態的結果。本專案的文件裡,「組態」指某個架構的一種變體(variant,例如 `pipelined` 的 `k2`)在一種位元寬度下的設計;類別一共有 12 個組態(全平行 1 種、管線化 3 種切法,各 3 種位元寬度)。模擬與合成只做 N = 8,W = 8、16、32;主要比較點是 N = 8、W = 16。

## 欄位

| 欄位 | 單位 | 定義 | 怎麼得到 |
| --- | --- | --- | --- |
| `category` | – | 計畫書的類別編號 | `arch.py` |
| `arch`, `variant`, `n`, `w` | – | 架構、組態、筆數、位元寬度 | `arch.py` |
| `area_um2` | µm² | 標準元件面積總和 | 合成後網表的每個元件乘上 Liberty 檔的面積,由流程腳本加總;並與 Yosys `stat -liberty` 的總面積核對 |
| `ge` | GE | 等效閘數 = 面積 ÷ `NAND2_X1` 面積(0.798 µm²) | 計算 |
| `area_reg_um2` | µm² | 面積組成:暫存器 | 網表中循序元件(正反器)的面積 |
| `area_cmp_um2` | µm² | 面積組成:比較邏輯 | 位於比較器模組 `cmp_gt` 各個實例之內的元件面積 |
| `area_mux_ctrl_um2` | µm² | 面積組成:MUX 與控制 | 其餘所有元件(CAE 的交換 MUX、選擇 MUX、計數器、緩衝器等) |
| `cae_theory`, `cae_actual` | 個 | 硬體中比較器的個數 | 理論值:`arch.py` 的 `theory()`;實際值:合成後網表中 `cmp_gt` 實例的個數 |
| `ff_bits_theory`, `ff_bits_actual` | 位元 | 暫存器位元數 | 理論值:`theory()`;實際值:合成後網表中正反器元件的個數 |
| `crit_delay_ns` | ns | 關鍵路徑延遲:最長組合路徑 | ABC `stime -p`,作用在最後寫出的網表上(見下) |
| `latency_cycles_theory`, `latency_cycles_actual` | 週期 | 延遲週期數:輸入被接受到輸出有效 | 理論值:`theory()`;實際值:Icarus Verilog 模擬中 testbench 量到的值(所有組的最小值與最大值必須相同) |
| `cycles_per_set_theory`, `cycles_per_set_actual` | 週期 | 每組週期數:相鄰兩組輸入被接受的間隔 | 理論值:`theory()`;實際值:模擬中連續送入時量到的間隔(至少 1,000 對) |
| `throughput_per_cycle` | 筆/週期 | N ÷ 每組週期數(實際值) | 計算 |
| `throughput_per_ns` | 筆/ns | N ÷ 每組週期數 ÷ 關鍵路徑延遲 | 計算 |
| `area_time_um2_ns` | µm²·ns | 面積 × 每組週期數 × 關鍵路徑延遲 | 計算 |
| `sim_status` | – | `PASS`:兩個模擬器都通過且結果相同;`CHECK`:Icarus 通過但 Verilator 不一致或失敗(以 Icarus 為準,列為待查);`FAIL`;`not run` | `sim.py` |
| `synth_status` | – | `PASS` / `FAIL` / `not run` | `synth.py` |
| `notes` | – | 理論值與實際值不一致之處及原因;沒有則空白 | `metrics.py` |

面積三項相加等於 `area_um2`。四組「理論值 / 實際值」任何一組不一致,`notes` 欄會寫出來,`arch/<name>/results/theory_check.md` 也會標 ✗。

## 面積是怎麼拆的

比較器獨立成一個模組 `common/rtl/cmp_gt.v`,並標上 `(* keep_hierarchy *)`。Yosys 把其餘階層全部攤平,但保留每一個 `cmp_gt` 實例,於是:

- `cmp_gt` 實例的個數就是硬體中比較器的個數(CAE 數的實際值);
- 落在這些實例之內的元件面積是「比較邏輯」;
- 正反器是「暫存器」;
- 剩下的全部歸「MUX 與控制」。

這個做法有兩個後果,解讀數字時要記得:

- 比較器模組每種位元寬度只對映一次,再例化多次,所以同一種 W 下每個比較器的面積都一樣(W = 8、16、32 分別是 41.762、70.224、149.492 µm²),「比較邏輯」面積必然等於這個數字乘上 CAE 數。它不反映比較器在不同架構中可能被對映成不同的樣子。
- ABC 看到的最佳化範圍和完全攤平時不同,面積與延遲都會不一樣,而且沒有固定的方向。流程另外跑一次完全攤平的對照合成,把兩者的差距寫在 `arch/<name>/results/flow_check.csv`(只作對照,不進結果檔;`*_flat_vs_official_pct` 是攤平結果相對於正式結果的百分比,正值表示攤平後較大)。

## 關鍵路徑延遲是怎麼量的

1. Yosys 以 `abc -liberty <Nangate lib> -constr common/flow/abc.constr` 做技術對映。限制檔指定輸入驅動元件 `BUF_X1` 與輸出負載 3.898 fF(數值取自 OpenROAD-flow-scripts nangate45 平台的 `ABC_DRIVER_CELL` 與 `ABC_LOAD_IN_FF`)。
2. 對映完成後,流程把最後的網表攤平,把每個正反器切開(Q 變成輸入、D 變成輸出),寫成 BLIF,再用獨立的 `yosys-abc` 執行 `read_lib; read_constr; read_blif; topo; stime -p`。回報的 `Delay` 就是 `crit_delay_ns`。
3. 這樣量到的是「整個設計裡最長的一段組合邏輯」:暫存器輸出(或輸入埠)到暫存器輸入(或輸出埠)。限制檔對切開後的每個端點一視同仁:每個暫存器輸出都當成由 `BUF_X1` 驅動(不是 `DFF_X1` 的輸出特性),每個暫存器輸入都當成 3.898 fF 的負載(`DFF_X1` 的 D 腳實際約 1.14 fF)。
4. 方法驗證:在完全攤平的對照合成中,ABC 在對映當下印出的延遲,與第 2 步對寫出的網表重算的延遲必須相同(`flow_check.csv` 的 `stime_method_check`)。
5. 流程同時在同一份網表上計算「暫存器之間最多串接幾個比較器」(純結構量,與延遲模型無關),和理論值比對:一個是整份網表的最大值(`netlist_cmp_depth`),一個是所有通到關鍵路徑終點的路徑中的最大值(`path_cmp_actual`)。關鍵路徑延遲本身沒有理論值,只有級數有。
6. ABC `stime -p` 印出的路徑清單沒有被採用:它在某些閘會走到不是最晚到達的那個輸入(例如 MUX 的資料輸入,而真正最晚到的是來自比較器的選擇訊號),所以清單上的元件與起點不可靠。可靠的是延遲值與終點。`synth.csv` 的 `abc_trace_start` 欄是清單的第一個點,只供除錯。

**這只是估計值。** 它不含正反器的 clk→Q 延遲與 setup 時間,不含繞線、時脈偏移,也不是完整的靜態時序分析。只適合在同一套流程下比較不同架構。

## 其他結果檔

| 檔案 | 內容 |
| --- | --- |
| `arch/<name>/results/sim.csv` | 每個組態、每個模擬器一列:被接受、比對、通過、被重置丟掉的組數,各類測試通過的組數,黃金範例逐級比對,兩種週期數,模擬週期數,兩個模擬器是否一致 |
| `arch/<name>/results/synth.csv` | 每個組態一列:面積、元件總數、CAE 數、正反器數、延遲、關鍵路徑終點、串接的比較器級數 |
| `arch/<name>/results/synth.json` | 同上,另含各類元件的個數(`cell_types`) |
| `arch/<name>/results/flow_check.csv` | 攤平對照合成與量測方法驗證 |
| `arch/<name>/results/lint.csv` | lint 結果與豁免的訊息 |
| `arch/<name>/results/theory_check.md` | 理論值對實際值,一張表 |
| `arch/<name>/results/logs/` | 每一次工具執行的 log |
| `results/unit.csv` | 共用基礎的檢查(參考模型自我檢查、CAE 單元測試、共用模組 lint) |
| `results/run_summary.csv`, `results/tools.json` | 最近一次完整執行的各步驟狀態與工具版本 |
