# Nangate 45 nm Open Cell Library(typical corner)

所有架構的合成都用這一份 Liberty 檔,不要替換或修改。`env/check.sh` 會核對下面的 SHA-256。

| 檔案 | 說明 |
| --- | --- |
| `NangateOpenCellLibrary_typical.lib` | typical corner(1.1 V、25 °C)的 Liberty 檔,NLDM 查表模型,135 個元件 |
| `LICENSE` | 來源目錄(OpenROAD-flow-scripts 的 `flow/platforms/nangate45/`)所附的授權檔(Apache License 2.0)全文 |
| `SHA256SUMS` | 以上兩個檔案的 SHA-256 |

- 來源:[The-OpenROAD-Project/OpenROAD-flow-scripts](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts) 的 `flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib`,取自該檔最後一次修改的 commit `6c6fc7e21b2d0b5b88b1a52d0a5860ea4d88e9e5`(2021-07-20)。檔案內容未經修改。
- 版本:來源目錄的說明檔標示元件庫版本為 `PDKv1.3_v2010_12.Apache.CCL`(這個字串不在 `.lib` 檔內)。`.lib` 檔頭標示它由 NGLibraryCharacterizer v2011.01-HR04-2011-01-19 產生,日期 2011-02-10,revision 1.0,corner 為 typical(TypTyp、25 °C、1.1 V)。
- 授權:`.lib` 檔頭帶有 Nangate Inc. 的著作權聲明(2004–2011),並註明該檔依授權合約提供。本目錄的 `LICENSE` 是來源目錄隨檔案一起散布的授權檔,原樣收錄;本專案沒有另外查證兩者之間的關係。要在本專案以外再散布這個檔案之前,請自行確認 Nangate Open Cell Library 的授權條款。
- 單位:時間 ns、電容 fF(檔內有宣告);面積依慣例為 µm²(檔內沒有面積單位的宣告)。
- 流程用到的數值:`NAND2_X1` 面積 0.798 µm²(GE 的基準)、`DFF_X1` 面積 4.522 µm²、`BUF_X1`(ABC 的輸入驅動元件)。
- 元件庫標為 `dont_use` 的元件(`ANTENNA_X1`、`FILLCELL_*`、`TAPCELL_X1`、`LOGIC0_X1`、`LOGIC1_X1`)ABC 不會使用。

這是教學與研究用的開放元件庫,不對應任何實際製程;用它得到的面積與延遲只適合在本專案的架構之間互相比較。
