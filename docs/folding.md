# Folding 的取捨與 loop 分析(N = 8)

Folding 把比較器從 24 個減到 4 個,面積卻只少三到四成:省下的比較邏輯大部分被選線 MUX 吃掉。針對這個瓶頸,改用每一步接線都相同的 perfect shuffle 網路(A2s),MUX 與控制少了 30.6%,總面積比 A2 小 15.8%,而且比只有 1 個 CAE 的 A3 還小、throughput 是 A3 的 3.3 倍。

數據來自 `arch/parallel`、`arch/folded` 與 `arch/folded_shuffle` 的結果檔(同一套流程,Yosys + ABC、Nangate 45 nm);圖由 `analysis/folding.py` 產生。這次新增兩個設計:A2h(2 個 CAE,RTL 與 A2、A3 相同,只改參數 `CAES = 2`)與 A2s(新架構,見第 3 節)。

## 1. Folding factor 的取捨

| 設計 | CAE | Folding factor F(每組週期數) | 面積 (µm²) | 暫存器 | 比較邏輯 | MUX 與控制 | Critical path (ns) | Throughput (筆/ns) | 面積時間乘積 (µm²·ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 全平行 | 24 | 1 | 4735.864 | 24.6% | 35.6% | 39.8% | 2.7142 | 2.9475 | 12854.08 |
| A2 | 4 | 6 | 3053.414 | 38.8% | 9.2% | 52.0% | 0.8517 | 1.5655 | 15603.56 |
| A2s | 4 | 9 | 2571.422 | 46.2% | 10.9% | 42.8% | 0.7495 | 1.1860 | 17345.53 |
| A2h | 2 | 12 | 3063.522 | 38.8% | 4.6% | 56.6% | 0.9740 | 0.6845 | 35806.45 |
| A3 | 1 | 24 | 2770.656 | 43.1% | 2.5% | 54.4% | 0.9365 | 0.3559 | 62273.26 |

W = 16。百分比是面積組成(三項相加為 100%)。面積時間乘積 = 面積 × 每組週期數 × critical path,越小越好。

![Folding factor 對面積、critical path 與面積時間乘積](fig/folding_tradeoff.png)

![W = 16 的面積組成](fig/folding_area_W16.png)

### 觀察

1. **比較器少了 83%,面積只少 35.5%。** A2 的比較器是全平行的 1/6,但總面積只比全平行小 35.5%(W = 8:37.6%,W = 32:40.0%)。原因有兩個:
   - 暫存器沒有變少。Folded 版本有輸入暫存器 `in_q` 與工作暫存器 `r` 兩排,和全平行的輸入、輸出兩排一樣是 2·N·W 位元,另加幾個控制位元。
   - MUX 與控制佔了 52.0%。同一個 CAE 在不同級要讀不同的線(`docs/dfg.md` 第 3 張圖),所以每個運算元前面要有選線 MUX,寫回時每條線也要選擇來源。
2. **A2h 被 A2 完全超越。** 比較器減半(W = 16 少 140.448 µm²),MUX 與控制卻多了 146.034 µm²,總面積反而大 0.3%(W = 8:+1.8%,W = 32:+1.2%),critical path 也長 14.4%(W = 8:+12.9%,W = 32:+15.9%),每組週期數還加倍。從 RTL 可以看出兩個原因:
   - 每級分 T = 2 步做完時,沒輪到的線要保持原值,寫回前多一層保持 MUX(`bitonic_fold_top.v` 的 `g_hold`,只在 T > 1 時產生);
   - 每個 CAE 要處理每一級的 2 對,運算元的選擇範圍是「2 步 × 3 種距離」,最多 6 選 1;A2 每個 CAE 每級只處理 1 對,最多 3 選 1(`arch/folded/README.md`)。

   所以 folding 的取捨曲線在 A2 與 A3 之間不是單調的:只改 CAE 個數,得不到比 A2 更好的設計。
3. **Folding 不會提高面積效率。** 面積時間乘積 A2 比全平行大 21.4%(W = 8:+18.9%,W = 32:+11.9%),A2h、A3 更大。Folding 的用途是在 throughput 要求不高時把面積壓到最小,而不是換取更好的效率;在只改 CAE 個數的設計中,A3 面積最小(比全平行小 41.5%);第 3 節的 A2s 更小。

## 2. Folding 之後的 loop 與 iteration bound

全平行網路的 DFG 沒有 loop,iteration bound T∞ = 0(`docs/dfg.md` 第 1 張圖)。Folding 之後,同一排工作暫存器被每一級重複使用,硬體出現 loop(`arch/folded/rtl/bitonic_fold_top.v`):

```
r ──► 來源選擇(start ? in_q : r) ──► 運算元選線 MUX ──► CAE ──► 寫回 MUX(T > 1 時加保持 MUX)──► r
```

這個 loop 上只有 `r` 這一個 delay,依課程講義 Iteration Bound(第 2 章),loop bound 是 loop 的計算時間除以 delay 數;只有這一個 loop,iteration bound 就等於它的 loop bound:

$$
T_\infty = \frac{T_{\text{src}} + T_{\text{MUX,read}} + T_{\text{CAE}} + T_{\text{MUX,write}}}{1}
$$

合成結果與此一致:A2 的 critical path(W = 16 為 0.8517 ns)終點是 `r` 之前的寫回 MUX,途中經過 1 個 CAE(`arch/folded/results/theory_check.md`),也就是 loop 本身的組合邏輯。所以 **A2 的 clock period 已經等於 iteration bound**(以本流程的 critical path 模型而言)。

由此可以推得:

- **Retiming 無法讓 A2 更快。** Retiming 不會改變 loop 上的 delay 總數,也不會改變 iteration bound(課程講義 Retiming,第 4 章);loop 裡永遠只有 1 個 delay,整圈的組合邏輯必須在一個 clock period 內走完。
- **也不能直接在 loop 中插入 pipelining 暫存器。** 那會讓 loop 有 2 個 delay,第 s 級的結果要晚一拍才回到 CAE,演算法的意義就變了。
- **要突破 T∞,必須讓 loop 有更多 delay 而且仍然正確。** 課程中的做法是 slow-down:讓兩組獨立的資料交錯使用同一個 loop(奇數拍處理第 1 組、偶數拍處理第 2 組),loop 就有 2 個 delay、T∞ 減半,再用 retiming 把新增的那排暫存器移到 CAE 的比較器與交換 MUX 之間。預期代價是多一排 N·W 位元的暫存器與交錯控制;這一項還沒有實作。

## 3. 改良:Perfect shuffle folding(A2s,`arch/folded_shuffle`)

第 1、2 節的結論是:folding 的成本在選線與寫回 MUX,而 MUX 的來源是「同一個 CAE 在不同級要接到不同的線」。A2s 保留 A2 的 4 個 CAE 與兩排暫存器,只把接線換成 H. S. Stone(1971)的 perfect shuffle:

- 每一步都先做一次固定的 perfect shuffle(位址 a 的值移到位址 rotl(a),log2 N 位元的循環左移),再讓相鄰的兩條線 (2k, 2k+1) 進 CAE。接線每一步都一樣,**運算元選線 MUX 與寫回 MUX 都不需要**。
- Shuffle t 次之後,相鄰兩條線原本的位址只差第 (n − t) mod n 位元(n = log2 N)。第 p 回合合併需要距離 q = p−1 … 0,所以一回合要 shuffle n 次,其中前 n − p 次只移動資料(CAE 不交換),後 p 次比較。Schedule 共 n² 步(N = 8 為 9 步),比 A2 的 S = 6 步多 3 步。
- Shuffle n² 次後每個值回到原本的位址,所以結果的線序和其他架構相同,介面與控制(`in_valid`/`in_ready`、latency 1 + F)也和 A2 相同。

| W | 設計 | 面積 (µm²) | MUX 與控制 (µm²) | Critical path (ns) | 每組週期數 | Throughput (筆/ns) |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | A2 | 1568.336 | 795.340 | 0.7171 | 6 | 1.8593 |
| 8 | **A2s** | **1355.536** | **578.018** | **0.6220** | 9 | 1.4291 |
| 16 | A2 | 3053.414 | 1587.754 | 0.8517 | 6 | 1.5655 |
| 16 | **A2s** | **2571.422** | **1101.240** | **0.7495** | 9 | 1.1860 |
| 32 | A2 | 5858.916 | 2918.552 | 0.9036 | 6 | 1.4756 |
| 32 | **A2s** | **5060.916** | **2116.030** | **0.7887** | 9 | 1.1270 |

### 觀察

1. **MUX 與控制少 27%–31%,總面積少 13.6%–15.8%。** 暫存器與比較邏輯和 A2 相同(多 1 個計數器位元),差異全部來自拿掉的選線與寫回 MUX,正好命中第 1 節找到的瓶頸。
2. **Clock period 反而更短(critical path 少 12.0%–13.3%)。** Loop 從「來源選擇 → 選線 MUX → CAE → 寫回 MUX」縮短成「來源選擇 → CAE」(shuffle 只是接線),loop bound 跟著變小。第 2 節說 retiming 無法讓 A2 變快;這裡是用改變架構縮短 loop 本身。
3. **代價是步數多 50%。** 每組 9 拍而 A2 是 6 拍;clock period 變短抵銷一部分,throughput 少 23.1%–24.2%,面積時間乘積比 A2 大 11.2%–13.1%。
4. **A3 被 A2s 完全超越。** A2s 比 A3 小 6.9%–8.3%,throughput 是 A3 的 3.33–3.44 倍,三種位元寬度都成立。加上第 1 節的 A2h,N = 8 的 folded 設計中,面積與 throughput 的取捨曲線上只剩 A2(較快)與 A2s(較小)兩點;A2s 比全平行小 45.7%–48.2%,是 bitonic folded 設計中面積最小的(不同演算法的 insertion sorter I2 更小,見 `arch/insertion_linear`)。

## 4. 結論

| 問題 | 結論 | 依據 |
| --- | --- | --- |
| Folding 省了什麼 | 比較邏輯(A2:−83%) | 第 1 節表格 |
| Folding 的主要成本 | 選線與寫回 MUX(A2:佔 52.0%),暫存器不減 | 第 1 節觀察 1 |
| Folding factor 越大一定越省嗎 | 不一定:A2h 比 A2 大又慢 | 第 1 節觀察 2 |
| A2 能用 retiming 加速嗎 | 不能:clock period 已等於 iteration bound T∞ | 第 2 節 |
| 換成固定接線(A2s)省多少 | MUX 少 30.6%、面積少 15.8%、critical path 少 12.0%,代價是每組 9 拍 | 第 3 節 |
| Folded 設計中值得保留的 | A2(較快)與 A2s(較小);A2h、A3 被超越 | 第 1、3 節 |

尚未實作的延伸:**縮短 clock period**。slow-down 加 retiming(第 2 節最後一點)同樣適用於 A2s;A2s 的 loop 只剩來源選擇與 CAE,插入第二排暫存器後兩段的 critical path 會更接近。
