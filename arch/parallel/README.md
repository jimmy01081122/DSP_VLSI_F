# 全平行基準(`parallel`)

類別一的基準架構:整個 bitonic 排序網路是一塊組合電路,每個週期接受一組、輸出一組。

## 架構

- N = 8 時網路有 S = 6 級,每級 4 個 CAE,共 24 個 CAE,全部同時存在於硬體中。
- 頂層 `bitonic_sorter_top`(`PIPE_EVERY = 0`)在網路前後各放一排暫存器:輸入暫存器 → 6 級組合網路 → 輸出暫存器。關鍵路徑是從輸入暫存器穿過 6 級 CAE 到輸出暫存器。
- `in_valid` 跟著資料經過兩個正反器成為 `out_valid`;`rst` 只清 valid。
- `in_ready` 固定為 1。

RTL 全部來自 `common/rtl/`:`cmp_gt.v`、`cae.v`、`bitonic_stage.v`、`bitonic_net.v`、`bitonic_sorter_top.v`。本目錄只有架構描述 `arch.py` 與 testbench 轉接層 `tb/dut_adapter.sv`。

## 方塊圖(N = 8,W = 16)

![全平行基準方塊圖](docs/block_base_N8_W16.png)

向量檔:[docs/block_base_N8_W16.svg](docs/block_base_N8_W16.svg)。圖由 `common/flow/diagram.py` 從 RTL 產生:藍色方塊是暫存器(標位元數),白色方塊是一級網路,邊上的數字是匯流排寬度。

## 理論值

| 項目 | 公式 | N = 8、W = 16 |
| --- | --- | --- |
| CAE 數 | S·N/2 | 24 |
| 暫存器位元數 | 2·(N·W + 1) | 258 |
| 延遲週期數 | 2 | 2 |
| 每組週期數 | 1 | 1 |
| 關鍵路徑串接的 CAE 級數 | S | 6 |

理論值與實際值的逐項核對(三種位元寬度)在 [results/theory_check.md](results/theory_check.md):全部一致。

## 結果

模擬:三種位元寬度在 Icarus Verilog 與 Verilator 上都通過,兩個模擬器的結果行逐字相同。每個組態送入 43,765 組資料,其中 40,320 種排列全部正確,黃金範例的 6 級中間值全部正確;重置測試中被丟掉的 3 組(每次重置時設計內的 1 組 × 3 次)不計入比對。

合成(Yosys + ABC,Nangate 45 nm typical):

| 組態 | W | 面積 (µm²) | GE | 暫存器 / 比較邏輯 / MUX 與控制 (µm²) | CAE 數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| base | 8 | 2512.37 | 3148.3 | 587.86 / 1002.288 / 922.222 | 24 | 130 | 2.2598 | 2 | 1 | 3.5401 | 5677.45 |
| base | 16 | 4735.864 | 5934.7 | 1166.676 / 1685.376 / 1883.812 | 24 | 258 | 2.7142 | 2 | 1 | 2.9475 | 12854.08 |
| base | 32 | 9764.594 | 12236.3 | 2324.308 / 3587.808 / 3852.478 | 24 | 514 | 2.9072 | 2 | 1 | 2.7518 | 28387.63 |

數字以 [results/metrics.csv](results/metrics.csv) 為準;欄位定義與量測方法見 [docs/metrics.md](../../docs/metrics.md),解讀時的限制見 [docs/known_limitations.md](../../docs/known_limitations.md)。延遲是 ABC 估計的最長組合路徑,不含 clk→Q、setup 與繞線。

## 重跑

```bash
env/run.sh python3 common/flow/run_all.py --arch parallel
```

結果檔在 `arch/parallel/results/`,每一次工具執行的 log 在 `arch/parallel/results/logs/`。這個指令不會更新 `docs/granularity.md`;要連分析一起更新,不加 `--arch` 執行。
