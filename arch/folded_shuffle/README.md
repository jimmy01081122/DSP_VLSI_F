# Perfect shuffle folding 架構(`folded_shuffle`:A2s)

類別二的延伸。`docs/folding.md` 第 1 節發現,A2 有 52% 的面積是 MUX 與控制:同一個 CAE 在不同級要接到不同的線(距離 1、2、4),每個運算元前面要有選線 MUX,寫回時每條線也要選來源。A2s 保留 A2 的 4 個 CAE 與兩排暫存器,把接線換成 H. S. Stone(1971)的 perfect shuffle,讓每一步的接線都相同,拿掉這兩層 MUX。

| 組態 | 代號 | CAE | Folding factor F(每組步數) | 說明 |
| --- | --- | --- | --- | --- |
| `ps` | **A2s** | 4(= N/2) | 9(= (log2 N)²) | 固定 shuffle 接線 + 相鄰配對的 CAE;9 步中 6 步比較、3 步只 shuffle |

RTL:`arch/folded_shuffle/rtl/bitonic_shuffle_fold_top.v`(頂層)、`arch/folded_shuffle/rtl/cae_en.v`(可關閉的 CAE),比較器使用共用的 `common/rtl/cmp_gt.v`。

## 設計原理

### 1. 為什麼固定接線可以排序

- **Perfect shuffle**:位址 a 的值移到位址 rotl(a),也就是 log2 N = n 位元的循環左移。N = 8 時 0→0、1→2、2→4、3→6、4→1、5→3、6→5、7→7。
- Shuffle 一次,位址的每個位元往高位移一格,最高位移到最低位。Shuffle t 次之後,**相鄰兩條線 (2k, 2k+1) 原本的位址只差第 (n − t) mod n 位元**。所以相鄰配對的 CAE,在第 t 次 shuffle 後做的就是原網路中距離 2^q、q = (n − t) mod n 的比較交換。
- Bitonic 網路第 p 回合合併依序需要 q = p−1、…、0。Shuffle 讓 q 依 n−1、n−2、…、0 循環,所以一回合 shuffle n 次:前 n − p 次 q 還太大,CAE 關閉只移動資料;後 p 次依序做這一回合的 p 級。
- 共 n 回合、n² 步,其中 n(n+1)/2 = S 步比較。Shuffle n² 次(n 的倍數)後每個值回到原本的位址,所以輸出的線序和其他架構相同。
- 方向:第 (p, t) 步 CAE k 的方向是原網路的規則(較小線號原位址的第 p 位元為 0 時遞增),換到目前位址是「2k 的第 (p + t) mod n 位元」;最後一回合 p = n 全部遞增。

N = 8 的 9 步 schedule(由 RTL 中同一組常數函式算出;↑ 遞增、↓ 遞減,依 CAE 0–3):

| 步 j | 回合 p | Shuffle 次數 t | 比較距離 q(原網路級) | CAE 方向 |
| --- | --- | --- | --- | --- |
| 0 | 1 | 1 | –(只 shuffle) | 關閉 |
| 1 | 1 | 2 | –(只 shuffle) | 關閉 |
| 2 | 1 | 3 | 0(S1) | ↑↓↑↓ |
| 3 | 2 | 1 | –(只 shuffle) | 關閉 |
| 4 | 2 | 2 | 1(S2) | ↑↓↑↓ |
| 5 | 2 | 3 | 0(S3) | ↑↑↓↓ |
| 6 | 3 | 1 | 2(S4) | ↑↑↑↑ |
| 7 | 3 | 2 | 1(S5) | ↑↑↑↑ |
| 8 | 3 | 3 | 0(S6) | ↑↑↑↑ |

Schedule 在寫 RTL 前先用 Python 驗證:N = 8 的全部 40,320 種排列,以及 N = 8、16、32 各 3,000 組隨機資料(含大量重複值),排序結果與每一級換回原線序後的中間值,都和 `common/model/bitonic_ref.py` 完全相同。

### 2. 資料路徑與 loop

```
in_q ─┐
      ├─ 來源選擇(start ? in_q : r)─► 固定 shuffle(只有接線)─► 4 個 CAE(相鄰配對)─► r
r ────┘                                                                             │
  ▲─────────────────────────────────────────────────────────────────────────────────┘
```

- 和 A2 相同:`in_q`(輸入暫存器)與 `r`(工作暫存器兼輸出暫存器)兩排、`in_valid`/`in_ready` 握手、每 F 週期接受一組、latency 1 + F、`rst` 只清控制暫存器。控制只有一個 0–8 的步數計數器。
- 和 A2 不同:沒有運算元選線 MUX 與寫回 MUX。Loop 只剩「來源選擇 → CAE」,所以 loop bound(也就是 iteration bound,見 `docs/folding.md` 第 2 節)比 A2 小。
- 只 shuffle 的步需要 CAE 直接放行。`cae_en.v` 與共用的 `cae_dir.v` 結構相同(一個 `cmp_gt`、兩個交換 MUX),只把交換訊號和致能做 AND;比較器仍是共用模組 `cmp_gt`,流程照常以它計數 CAE、拆分面積。共用目錄 `common/` 沒有修改。

### 3. Testbench 轉接

逐級探針:原網路第 s 級是 schedule 中第 s 個比較步。和 A2 的轉接檔相同,探針在該步的下一個週期拉高一拍,此時 `r` 存著這一級的結果;因為 `r` 處於 shuffle 後的位址,轉接檔把它換回原線序(只有接線,沒有邏輯)再交給 testbench 比對。

## 結果(N = 8)

模擬:3 個組態(W = 8、16、32)在 Icarus Verilog 與 Verilator 上全部通過且結果相同,含黃金範例的 6 級逐級比對與 40,320 種排列;lint 沒有警告。CAE 數、暫存器位元數、latency、每組週期數與串接級數,理論值與實際值全部一致([results/theory_check.md](results/theory_check.md))。

| W | 設計 | 面積 (µm²) | 暫存器 (µm²) | 比較邏輯 (µm²) | MUX 與控制 (µm²) | Critical path (ns) | 每組週期數 | Throughput (筆/ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16 | A2 | 3053.414 | 1184.764 | 280.896 | 1587.754 | 0.8517 | 6 | 1.5655 |
| 16 | **A2s** | **2571.422** | **1189.286** | **280.896** | **1101.240** | **0.7495** | 9 | 1.1860 |
| 16 | A3 | 2770.656 | 1193.808 | 70.224 | 1506.624 | 0.9365 | 24 | 0.3559 |

- 和 A2 比:MUX 與控制少 30.6%、總面積少 15.8%、critical path 少 12.0%;每組多 3 拍,throughput 少 24.2%。W = 8、32 趨勢相同(面積 −13.6%,critical path −13.3%、−12.7%)。
- 和 A3 比:面積小 7.2%,throughput 是 3.33 倍,A3 被完全超越(W = 8、32 同樣成立)。
- 分析與圖見 [docs/folding.md](../../docs/folding.md) 第 3 節。完整數據:[results/metrics.csv](results/metrics.csv)。

## 參考文獻

- H. S. Stone, "Parallel Processing with the Perfect Shuffle," *IEEE Transactions on Computers*, vol. C-20, no. 2, pp. 153–161, 1971.
