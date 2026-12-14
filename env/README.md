# 工具環境

全部使用開源工具,裝在一個 Docker 映像檔裡。每個類別的負責人在自己的電腦上建同一個映像檔,就會得到完全相同的工具版本,不需要在主機上安裝任何 EDA 工具。

| 工具 | 版本 | 用途 |
| --- | --- | --- |
| Icarus Verilog | 12.0 | 主要模擬器 |
| Verilator | 5.032 | 交叉比對用的第二個模擬器、lint |
| Yosys | 0.52 | 合成、結構匯出 |
| ABC(`yosys-abc`) | 1.01 | 技術對映、延遲估計 |
| Graphviz | 2.42.4 | 方塊圖排版 |
| rsvg-convert | 2.60.0 | SVG 轉 PNG |
| Python | 3.13.5(matplotlib 3.10.1) | 參考模型、流程腳本、圖表 |

完整版本字串在 [versions.lock](versions.lock)。固定版本的方法:基底映像檔以 digest 指定,套件從指定日期的 Debian snapshot(`snapshot.debian.org`,2026-12-01)安裝,而且一律使用 x86-64 版本(`image.conf` 的 `PLATFORM=linux/amd64`)。目的是不論哪一天、在哪一台電腦上建,都得到同樣的工具;目前只在一台電腦上驗證過(見文末)。

## 第一次使用

需要先裝好 Docker:Windows 與 macOS 用 Docker Desktop,Linux 用 Docker Engine。確認 `docker version` 能同時印出 Client 與 Server。

### Linux、macOS、WSL、Git Bash

```bash
git clone git@github.com:jimmy01081122/DSP_VLSI_F.git
cd DSP_VLSI_F
env/build.sh          # 建映像檔,第一次約 2 分鐘,需要網路,映像檔約 1.4 GB
env/check.sh          # 核對工具版本與元件庫檔,並讓每個工具跑一個小工作
env/run.sh python3 common/flow/run_all.py     # 跑完整流程,約 1.5 分鐘
```

### Windows PowerShell

```powershell
git clone git@github.com:jimmy01081122/DSP_VLSI_F.git
cd DSP_VLSI_F
.\env\build.ps1
.\env\run.ps1 python3 env/check_env.py
.\env\run.ps1 python3 common/flow/run_all.py
```

如果 PowerShell 以執行原則為由拒絕執行腳本,改用 `powershell -ExecutionPolicy Bypass -File .\env\run.ps1 <指令>`(只對這一次執行有效)。repo 放在 Windows 檔案系統上時,完整流程約需 4 分鐘(掛載的檔案系統較慢)。

`env/check.sh` 最後一行是 `environment check: PASS` 才算環境正確。跑完 `run_all.py` 之後執行 `git status`,除了 `arch/*/results/logs/` 與 `results/logs/` 裡的 log(內含執行時間)以外不應該有任何檔案被改動;這表示你的環境重現了版本庫裡的全部結果。

## 日常使用

```bash
env/run.sh <指令>     # 在容器裡執行一個指令,repo 掛在 /work
env/run.sh            # 開一個互動式 shell
```

例如:

```bash
env/run.sh python3 common/flow/sim.py --arch pipelined
env/run.sh yosys -V
env/run.sh iverilog -g2012 -o build/a.vvp my_test.v
```

`env/run.sh` 讓容器以呼叫者的使用者身分執行,產生的檔案不會變成 root 所有。`env\run.ps1` 的容器以 root 執行(Windows 檔案系統上的檔案沒有 Unix 擁有者,不受影響)。容器每次用完就刪除,所有要保留的東西都寫在 repo 目錄裡。

## 檔案

| 檔案 | 內容 |
| --- | --- |
| `Dockerfile` | 映像檔的定義 |
| `image.conf` | 映像檔名稱與標籤(`bitonic-eda:1`) |
| `build.sh`、`build.ps1` | 建映像檔(`--force` / `-Force` 重建) |
| `run.sh`、`run.ps1` | 在容器裡執行指令 |
| `check.sh`、`check_env.py` | 檢查環境 |
| `versions.lock` | 映像檔內的工具版本 |

## 更新工具版本

工具版本是所有類別共用的,改動會讓所有架構的數字一起變,所以要一次改完、全部重跑:

1. 改 `Dockerfile` 的基底映像檔 digest 與 `DEBIAN_SNAPSHOT`,並把 `image.conf` 的標籤加一。
2. `env/build.sh --force`,然後 `env/check.sh --update` 重寫 `versions.lock`。
3. `env/run.sh python3 common/flow/run_all.py` 重跑所有架構。
4. 把 `Dockerfile`、`image.conf`、`versions.lock` 與所有變動的結果檔放在同一個 commit。

## 常見問題

- **`docker: command not found`(在 WSL 裡)**:Docker Desktop 的 Settings → Resources → WSL integration 要對你使用的發行版開啟;只開「default WSL distro」時,非預設的發行版沒有 `docker` 指令,也無法掛載該發行版裡的目錄。用 `wsl -l -v` 看哪一個是預設(有 `*` 的那個);如果預設變成了 `docker-desktop`,執行 `wsl --set-default <你的發行版>` 即可,不需要重開 Docker Desktop。
- **建映像檔時下載很慢或失敗**:`snapshot.debian.org` 有時會限速。重跑 `env/build.sh` 即可,Dockerfile 已設定自動重試。
- **`env/check.sh` 顯示版本不同**:映像檔是舊的或被改過。執行 `env/build.sh --force` 重建。
- **Windows 上 clone 之後 `.sh` 無法執行**:repo 的 `.gitattributes` 已把換行固定為 LF;如果仍然出現 `\r` 錯誤,檢查 git 的 `core.autocrlf` 設定後重新 clone。
- **Apple silicon(arm64)**:腳本指定 `--platform linux/amd64`,Docker Desktop 會用模擬方式執行,速度較慢但工具與 x86-64 的電腦相同。這條路徑還沒有人測試過。
- **不能用 Docker 的情況**:可以自行安裝上表相同版本的工具後直接執行 `python3 common/flow/run_all.py`;但版本不同時合成結果會不同,這樣得到的數字不要 commit 進結果檔。

## 在哪些環境實際跑過

見 [docs/known_limitations.md](../docs/known_limitations.md) 的「環境」一節。
