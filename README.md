# Bitonic sorting network:架構比較

以 RTL 實作 bitonic 排序網路的多種硬體架構,用同一套開源流程做模擬、合成與量測,比較面積、延遲與吞吐量。全部使用開源工具(Icarus Verilog、Verilator、Yosys + ABC、Nangate 45 nm),不使用商用工具,也不上板。

## 目前進度

本 repo 依「Bitonic sorting network 專案分工計畫書」進行。目前完成項目：

| 項目 | 狀態 | 位置 |
| --- | --- | --- |
| (1) 共用基礎:RTL 元件、參考模型、testbench、流程腳本、元件庫檔、新架構的目錄範本、工具環境 | 完成 | `common/`、`lib/`、`env/`、`arch/_template/` |
| (2) 基準與 pipelining:全平行、逐級管線化的模擬與合成結果 | 完成 | `arch/parallel/`、`arch/pipelined/` |
| (3) Pipeline granularity analysis:每 1、2、3 級切一刀的面積與延遲比較 | 完成 | `docs/granularity.md` |
| (4) 附錄 insertion sorter:I0 全平行網路、I1 逐級管線網路、I2 線性位移插入排序器 | 完成 | `arch/insertion_net/`、`arch/insertion_linear/` |
| 類別二(Folding):A2 級摺疊（4 CAE）、A3 全循序（1 CAE） | 完成 | `arch/folded/` |
| 類別三(Streaming):A4 串流架構（每週期 2 筆、6 CAE、lifetime 最小緩衝） | 完成 | `arch/streaming/` |
| 延伸:跨架構 DFG 總覽(24 個 CAE node,標示 pipelining 的 cutset 與 A2 的 folding set、D_F) | 完成 | `docs/dfg.md` |
| 類別二延伸:A2h 中間 folding factor(2 CAE)、A2s perfect shuffle folding(固定接線,MUX 少 30.6%)、folding factor 取捨與 loop 的 iteration bound 分析 | 完成 | `arch/folded/`、`arch/folded_shuffle/`、`docs/folding.md` |
| 類別四(統合) | 沒做 | – |

沒做的項目、和計畫書不同的地方、數字的解讀限制都列在 [docs/known_limitations.md](docs/known_limitations.md)。

## 主要結果(N = 8,W = 16)

| 架構 | 面積 (µm²) | GE | CAE 數 | 暫存器位元數 | 關鍵路徑延遲 (ns) | 延遲週期數 | 每組週期數 | 吞吐量 (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 全平行基準 | 4735.864 | 5934.7 | 24 | 258 | 2.7142 | 2 | 1 | 2.9475 | 12854.08 |
| 逐級管線化(k = 1) | 7387.618 | 9257.7 | 24 | 903 | 0.4205 | 7 | 1 | 19.025 | 3106.49 |
| 每 2 級管線化(k = 2) | 5643.19 | 7071.7 | 24 | 516 | 0.8629 | 4 | 1 | 9.2711 | 4869.51 |
| 每 3 級管線化(k = 3) | 4990.692 | 6254 | 24 | 387 | 1.3062 | 3 | 1 | 6.1246 | 6518.84 |

- 12 個組態(全平行 1 種、管線化 3 種切法,各 W = 8、16、32)的模擬在 Icarus Verilog 與 Verilator 上全部通過且結果相同,包含黃金範例的逐級比對與 1 到 8 的全部 40,320 種排列。
- CAE 數、暫存器位元數、延遲週期數、每組週期數的理論值與實際值在 12 個組態全部一致。
- 延遲是 ABC 估計的最長組合路徑,**不含正反器的 clk→Q 與 setup 時間,也不含繞線**;吞吐量與面積時間乘積都建立在這個估計值上。面積與延遲的數值也和合成方式有關(見 [docs/granularity.md](docs/granularity.md) 的對照),只適合在本專案的架構之間比較。
- 完整數據:[results/metrics.csv](results/metrics.csv)。切割間隔的分析:[docs/granularity.md](docs/granularity.md)。

![面積、關鍵路徑延遲與面積時間乘積對切割間隔 k](docs/fig/granularity_tradeoff.png)

## 快速開始

只需要 Docker。第一次使用:

```bash
env/build.sh                                  # 建工具映像檔(約 2 分鐘)
env/check.sh                                  # 確認工具版本與元件庫檔
env/run.sh python3 common/flow/run_all.py     # 跑完整流程(約 1.5 分鐘)
```

Windows PowerShell 用 `.\env\build.ps1` 與 `.\env\run.ps1`。詳細說明與常見問題見 [env/README.md](env/README.md)。兩組腳本都在 Windows 11 + Docker Desktop + WSL 2 上實際跑過;macOS 與原生 Linux 還沒有人測試(見 [docs/known_limitations.md](docs/known_limitations.md) 的「環境」)。

## 給其他類別的負責人

1. 照 [env/README.md](env/README.md) 建好環境,確認 `env/check.sh` 通過,而且重跑流程之後結果檔沒有變動。
2. 讀 [docs/interface.md](docs/interface.md)(頂層介面)與 [docs/metrics.md](docs/metrics.md)(結果檔的欄位)。
3. 照 [arch/_template/README.md](arch/_template/README.md) 複製範本、放入 RTL、填理論值,然後執行 `env/run.sh python3 common/flow/run_all.py --arch <name>`;要 commit 結果之前再不加選項跑一次完整的 `run_all.py`。
4. 共用的部分(`common/`、`lib/`、`env/`)會影響所有架構的數字,需要改動時先討論。

## 目錄結構

```
env/                 工具環境:Dockerfile、建置與執行腳本、版本鎖定檔
lib/nangate45/       Nangate 45 nm 元件庫檔(typical)與授權
common/
  rtl/               共用 RTL:比較器、CAE(固定方向、可切換方向)、stage、network、頂層
  model/             Python 參考模型(逐級運算)與測試向量產生器
  tb/                共用 testbench、CAE 單元測試
  flow/              流程腳本:lint、模擬、合成、指標、方塊圖、run_all
arch/
  _template/         新架構的目錄範本
  parallel/          全平行基準:arch.py、tb/、results/、docs/
  pipelined/         管線化(k = 1、2、3):arch.py、tb/、results/、docs/
  folded/            類別二摺疊架構(A2 級摺疊、A2h 半級摺疊、A3 全循序):rtl/、tb/、results/、docs/
  folded_shuffle/    類別二延伸:perfect shuffle folding(A2s):rtl/、tb/、results/、docs/
  streaming/         類別三串流架構(A4 每週期 2 筆):model/、rtl/、tb/、results/、docs/
  insertion_net/     附錄插入排序網路(I0 全平行、I1 逐級管線):model/、rtl/、tb/、results/、docs/
  insertion_linear/  附錄線性插入排序器(I2 每週期 1 筆):rtl/、tb/、results/、docs/
analysis/            跨架構的分析腳本(pipeline granularity、folding、DFG)
results/             合併的結果檔(metrics.csv、granularity.csv、共用基礎檢查)
docs/                文件與圖
```

`build/` 是流程的暫存目錄,不進版本庫。

## 文件

| 文件 | 內容 |
| --- | --- |
| [env/README.md](env/README.md) | 環境搭建、日常使用、更新工具版本、常見問題 |
| [docs/interface.md](docs/interface.md) | 所有架構共用的頂層介面與時序規則 |
| [docs/flow.md](docs/flow.md) | 流程每一步做什麼、測試內容、通過條件 |
| [docs/metrics.md](docs/metrics.md) | 統一量測指標的定義與取得方式 |
| [docs/granularity.md](docs/granularity.md) | Pipeline granularity analysis |
| [docs/dfg.md](docs/dfg.md) | DFG 總覽與各架構用到的轉換 |
| [docs/folding.md](docs/folding.md) | Folding 的取捨與 loop 分析 |
| [docs/known_limitations.md](docs/known_limitations.md) | 已知限制、和計畫書不同的地方、沒做的項目 |
| [arch/parallel/README.md](arch/parallel/README.md) | 全平行基準:架構、方塊圖、理論值核對、結果 |
| [arch/pipelined/README.md](arch/pipelined/README.md) | 管線化:架構、方塊圖、理論值核對、結果 |
| [arch/folded/README.md](arch/folded/README.md) | 摺疊架構(A2、A3):DFG、排程圖、方塊圖、數據表圖、文獻 |
| [arch/streaming/README.md](arch/streaming/README.md) | 串流架構(A4):DFG、排程與 lifetime 圖、方塊圖、數據表圖、文獻 |
| [arch/insertion_net/README.md](arch/insertion_net/README.md) | 附錄插入排序網路(I0、I1):DFG、方塊圖、數據表圖、文獻 |
| [arch/insertion_linear/README.md](arch/insertion_linear/README.md) | 附錄線性插入排序器(I2):DFG、方塊圖、數據表圖、文獻 |
| [arch/_template/README.md](arch/_template/README.md) | 如何加入新架構 |

## 工具與元件庫

Icarus Verilog 12.0、Verilator 5.032、Yosys 0.52、ABC 1.01、Graphviz 2.42.4、Python 3.13.5,全部裝在 `env/Dockerfile` 定義的映像檔裡,版本固定(`env/versions.lock`)。元件庫是 Nangate 45 nm Open Cell Library 的 typical corner,來源與授權見 [lib/nangate45/README.md](lib/nangate45/README.md)。
