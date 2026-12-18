# DFG 總覽(N = 8)

這份文件用課程講義(第 2、3、6 章:Iteration Bound、Pipelining、Folding)的 DFG 表示法畫出 bitonic 排序網路,作為**跨架構的理論總覽**:同一張演算法層級的圖上,標出 pipelining 用的 cutset 與 folding 用的 folding set、D_F。

它和各架構目錄裡的圖是不同層級的東西,不互相取代:

- `arch/*/docs/block_*.png` 與 `arch/folded/docs/dfg_A2.png` 等是**硬體方塊圖**:畫的是暫存器、選線 MUX、CAE 模組怎麼接,由 RTL 或架構說明產生。
- 這裡的圖是**演算法層級的 DFG**:每個 node 是一次比較交換運算(N = 8 共 24 個),edge 上標 delay 數 w(e),課程的 cutset、folding equation 都在這個層級推導。

圖由 `analysis/dfg.py` 依網路定義產生(線號、級數與方向和 `common/rtl/bitonic_net.v`、`common/model/bitonic_ref.py` 相同),不是手畫的:

```bash
env/run.sh python3 analysis/dfg.py        # Windows:.\env\run.ps1 python3 analysis/dfg.py
```

## 表示法

- **Node**:一個比較交換運算(CAE)。N = 8 有 S = 6 級、每級 4 個,共 24 個 node。Node 內的 ↑ 表示較小的值放到編號小的線(遞增),↓ 相反。
- **Edge**:一條線在兩個運算之間的一段;每個 node 有 2 條輸入 edge、2 條輸出 edge。
- **Delay**:edge 上的 D 方塊是一個 delay(一排暫存器中的一筆),w(e) 是 D 的個數。
- x0–x7 是輸入、y0–y7 是輸出;級的編號 (p, q) 同 `docs/interface.md`。

## 1. 全平行基準(`arch/parallel`)

![全平行基準的 DFG](dfg/dfg_base_N8.png)

- 輸入 edge 與輸出 edge 各有 w = 1(頂層的輸入暫存器與輸出暫存器),網路內部的 edge w = 0。
- 所有輸入到輸出的路徑都經過 6 個 CAE,critical path(紅色)= 6 個 CAE。
- 圖中**沒有任何 loop**,依課程講義第 2 章,iteration bound T∞ = 0:任何 feed-forward cutset 都可以切開做 pipelining,不受 loop 限制。

## 2. Cutset pipelining(`arch/pipelined`)

![Pipelining 的 cutset](dfg/dfg_pipelined_N8.png)

- 每條虛線切過全部 8 條 edge,而且方向相同,是合法的 feed-forward cutset;在 cutset 的每條 edge 上加一個 D,功能不變,latency 加 1 個週期。
- 間隔 k 的 pipelining 使用標 k 的 cutset:k = 1 在每一級之後各加一排,k = 2 在 S2、S4 之後,k = 3 在 S3 之後(S6 之後的輸出暫存器三者都有)。
- 暫存器之間串接的 CAE 數就是 k,和 `arch/pipelined/README.md` 的理論值一致。

## 3. Folding set(`arch/folded` A2)

![A2 的 folding set](dfg/dfg_folded_A2_N8.png)

- 課程講義第 6 章的 folding:同一個顏色的 node 由同一個硬體 CAE 執行,folding set 為 {S1 第 m 對, S2 第 m 對, …, S6 第 m 對},m = 0–3,folding factor N = 6。Node 內的 `m|u` 是「硬體 CAE 編號 | 執行的 time unit」,第 s 級在 u = s − 1 執行。
- 每條 S_s → S_s+1 的 edge:w = 0、CAE 為組合電路 P_U = 0,folding equation D_F(U→V) = N·w(e) − P_U + v − u = 6·0 − 0 + s − (s − 1) = 1。全部 ≥ 0,不需要先做 retiming;每個值的 lifetime 只有 1 個 time unit,所以一排 N 筆暫存器就夠(和 `arch/folded/README.md` 的工作暫存器 `r` 一致)。
- 同一個硬體 CAE 在不同時間讀不同的線(例如 m0 在 S1 讀 x0、x1,在 S4 讀 x0、x4),這就是 folding 之後需要選線 MUX 的原因。
