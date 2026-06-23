# video-to-text · 影片字幕轉錄平台

一個可以自架的 Web 平台：把影片拖到瀏覽器，後端用開源的 **Whisper** 模型轉錄，下載 **SRT / TXT / JSON** 字幕檔。

- 無需帳號、不留紀錄（檔案在可設定的保留時間後自動清除）
- 純開源：Whisper 模型權重 + faster-whisper 推論引擎
- 多架構：M1/M2 Mac、Ubuntu CPU、Ubuntu + NVIDIA GPU 皆可
- 介面繁體中文，自帶中英混雜內容的最佳化建議

---

## 目錄

- [快速開始](#快速開始)
- [系統架構](#系統架構)
- [核心技術原理](#核心技術原理)
- [模型完整比較](#模型完整比較)
- [硬體與模型對應](#硬體與模型對應)
- [Server 部署規格參考](#server-部署規格參考)
- [我該用哪個模型？決策樹](#我該用哪個模型決策樹)
- [怎麼切換模型](#怎麼切換模型)
- [部署情境](#部署情境)
- [關於 Docker 跟 GPU](#關於-docker-跟-gpu)
- [環境變數](#環境變數)
- [字幕排版規則](#字幕排版規則)
- [本機開發（不用 Docker）](#本機開發不用-docker)
- [專案結構](#專案結構)
- [參考資料](#參考資料)

---

## 快速開始

```bash
git clone https://github.com/Peter-To-Better/video-to-text
cd video-to-text
cp .env.example .env
docker compose -f infra/docker-compose.yml up -d
# 開啟 http://localhost
```

第一次上傳會觸發**一次性的模型權重下載**（`medium` 約 1.5 GB、`large-v3` 約 3 GB），介面會卡在 `loading_model` 數分鐘屬正常。建議先預先暖機：

```bash
docker compose -f infra/docker-compose.yml exec backend \
  python -c 'from faster_whisper import WhisperModel; WhisperModel("medium")'
```

---

## 系統架構

```mermaid
flowchart LR
    Browser["瀏覽器<br/>React SPA"]
    API["FastAPI<br/>+ asyncio worker"]
    WAV["16 kHz mono wav"]
    Segs["原始 segments"]
    Cues["display-ready cues"]
    Out["SRT / TXT / JSON"]
    FS[("工作目錄<br/>JOBS_DIR/&lt;id&gt;/")]

    Browser -->|"POST /api/jobs<br/>multipart 上傳"| API
    API -->|"ffmpeg -ar 16000 -ac 1"| WAV
    WAV -->|"faster-whisper<br/>+ Silero VAD<br/>逐 segment"| Segs
    Segs -->|"字幕排版後處理<br/>CJK 寬度・cue 切分"| Cues
    Cues --> Out
    Out --> FS
    FS -.->|"GET /api/jobs/&lt;id&gt;/output/&lt;fmt&gt;<br/>下載"| Browser
    Browser <-.->|"每秒輪詢進度"| API
```

### 技術選型

| 層             | 選用                                                                                      | 為什麼                                                                                         |
| -------------- | ----------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| **前端**       | React 18、Vite、TypeScript、Tailwind、TanStack Query、react-dropzone                      | SPA 體驗最直接；TanStack Query 的 `refetchInterval` 內建解決輪詢，省掉自己寫 `useEffect`       |
| **後端 API**   | FastAPI、Uvicorn、Pydantic v2                                                             | Async 原生、自帶 OpenAPI、跟 worker 共用同一個 process                                         |
| **推論引擎**   | [faster-whisper](https://github.com/SYSTRAN/faster-whisper)（CTranslate2 重寫的 Whisper） | 比原版 Whisper 快 ~4×、記憶體用更少；同樣的權重檔；支援 CPU + GPU                              |
| **音訊預處理** | ffmpeg / ffprobe                                                                          | 把任何容器（mp4、mov、mkv、webm、mp3、wav、m4a）統一抽成 16 kHz mono PCM wav，方便丟給 Whisper |
| **靜音偵測**   | Silero VAD（faster-whisper 內建）                                                         | 在丟給模型前先剔除靜音段，**大幅減少 Whisper 的幻覺輸出**                                      |
| **任務佇列**   | `asyncio.Queue`（process-internal）                                                       | 自架單一使用者場景不需要 Redis / Celery；同 process 直接傳 job id 最簡單                       |
| **儲存**       | 本機檔案系統（`JOBS_DIR`）                                                                | 單機部署不需要 S3；ffmpeg 跟 Whisper 都要本機檔案存取                                          |
| **部署**       | Docker Compose（CPU baseline + 可選 GPU override）                                        | 一行 `docker compose up` 跑起來；GPU 是 opt-in override，CPU 環境零摩擦                        |

---

## 核心技術原理

### 1. Whisper：架構是「Encoder–Decoder Transformer」

Whisper 是 OpenAI 在 2022 年釋出的語音辨識模型，訓練資料是 68 萬小時的多語言音訊。它的結構：

1. **音訊輸入**：16 kHz mono → 80-channel log-Mel spectrogram（梅爾頻譜圖，把波形轉成「圖」）
2. **Encoder**：Transformer 編碼器把頻譜圖編成 representation
3. **Decoder**：Transformer 解碼器以 autoregressive 方式產出 token（含語言標記、時間戳）

關鍵特性：

- **自帶時間戳**：每個 segment 有 `start` / `end` 秒數，所以可以直接產 SRT 不用額外對齊
- **多語言**：99 種語言訓練，中文（普通話）表現很好
- **可自動偵測語言**：丟未知音訊進去會先輸出語言標籤
- **可指定語言**：給 `language="zh"` 跳過偵測、稍微提速

### 2. faster-whisper：跟 Whisper 同樣的權重，快 4 倍

我們不直接用 OpenAI 的 Whisper Python 套件，改用 **faster-whisper**：

- 底層是 **CTranslate2**（一個 Transformer 推論引擎，支援 int8/float16 量化）
- 載入的是同一份 Whisper 權重（從 Hugging Face 自動下載）
- 在 GPU 上快 ~4×、CPU 上快 ~3×
- VRAM 用量降一半（讓 `large-v3` 能在 10 GB VRAM 的卡跑得起來）

### 3. Silero VAD：解決 Whisper 最常見的「幻覺」問題

Whisper 在長靜音、純音樂、低音量背景音上會「腦補」字幕（產生根本沒講的話）。本平台預設啟用 **Silero VAD（Voice Activity Detection）**：

- 在丟給 Whisper 前，先用 Silero 判斷哪些音訊段是「人聲」
- 靜音/音樂段直接丟掉，Whisper 根本不會看到
- 副作用：偶爾會把「氣音/耳語/極輕聲」誤判為靜音

可以在 `.env` 設 `WHISPER_VAD_ENABLED=false` 關掉（極輕聲內容時用）。

### 4. 字幕排版後處理（本平台原創邏輯）

Whisper 原始 segment 對人類閱讀不友善（單段可能 12 秒長、80 字寬）。我們在 worker 內加了一層 layout pass，輸出符合**專業字幕慣例**的 cue：

- **CJK 寬度感知**：每行最多 42 寬度單位（中日韓字算 2、其他算 1）
- **每 cue 最多 2 行、最長 7 秒**：太長的會在標點處切開
- **cue 間至少 100 ms gap**：避免字幕無縫銜接造成閱讀疲勞
- **微短 cue 合併**：< 1 秒的 cue 嘗試跟下一個合併
- **三種輸出共用同一份 cue**：SRT、TXT、JSON 的 segment 完全對應，方便交叉參考

設定值都是 `SUB_*` env var，可以調整（見[字幕排版規則](#字幕排版規則)）。

### 5. Job 狀態機 & 工作流程

```mermaid
stateDiagram-v2
    [*] --> queued: 上傳完成
    queued --> extracting_audio
    extracting_audio --> transcribing
    transcribing --> done
    queued --> failed
    extracting_audio --> failed: ffmpeg 錯誤
    transcribing --> failed: OOM / timeout / 模型錯誤
    done --> [*]: 保留時間後清除
    failed --> [*]: 保留時間後清除
```

- `extracting_audio` 階段跑 ffmpeg 抽 wav
- `transcribing` 階段用 faster-whisper，每 segment 更新 progress
- `done` / `failed` 是 sticky 終態，直到 retention window 過後被清除
- 每次狀態轉換寫一份 `job.json` 快照到工作目錄

---

## 模型完整比較

Whisper 原始有 5 個尺寸，OpenAI 在 2024 年 10 月額外推出 `large-v3-turbo`（精簡版 large-v3，速度快 2–3 倍、準確度幾乎持平）。本平台**伺服器接受下表所有型號**，但 UI dropdown 只顯示 `medium` 跟 `large-v3-turbo` 跟 `large-v3`。要用 `tiny` / `base` / `small` / `distil-large-v3` 可以透過 `.env` 設定 `DEFAULT_MODEL`。

| 模型                  | 發布日期    | 權重大小 | 記憶體需求 | CPU 速度 (Xeon E5) | GPU 速度 (RTX 3090) | 中文準確度           | 英文準確度            | 備註                    |
| --------------------- | ----------- | -------- | ---------- | ------------------ | ------------------- | -------------------- | --------------------- | ----------------------- |
| `tiny`                | 2022-09     | ~75 MB   | ~1 GB      | ~5× 即時           | ~50× 即時           | 差（WER ~50%）       | 中（WER ~15%）        | demo / 邊緣裝置用       |
| `base`                | 2022-09     | ~140 MB  | ~1.5 GB    | ~4× 即時           | ~40× 即時           | 一般（WER ~35%）     | 不錯（WER ~10%）      | demo 用                 |
| `small`               | 2022-09     | ~500 MB  | ~2 GB      | ~2× 即時           | ~25× 即時           | 不錯（WER ~20%）     | 好（WER ~8%）         | 純英文甜蜜點            |
| `medium`              | 2022-09     | ~1.5 GB  | ~5 GB      | ~0.5× 即時         | ~12× 即時           | **好**（WER ~12%）   | **很好**（WER ~6%）   | CPU 預設推薦            |
| `distil-large-v3`     | 2023-11     | ~1.5 GB  | ~6 GB      | ~0.3× 即時         | ~8× 即時            | **好**（WER ~8%）    | **頂級**（WER ~4.5%） | large-v3 蒸餾版，小且快 |
| `large-v3-turbo` ⭐   | **2024-10** | ~1.6 GB  | ~6 GB      | ~0.3× 即時         | ~8× 即時            | **頂級**（WER ~7%）  | **頂級**（WER ~4.1%） | **CPU 部署首選**        |
| `large-v3`            | 2023-11     | ~3 GB    | ~10 GB     | ~0.1× 即時         | ~5× 即時            | **頂級**（WER ~7%）  | **頂級**（WER ~4%）   | 品質最高，速度最慢      |

**速度欄位是「× 即時」**：`0.5× 即時` = 10 分鐘音訊大約跑 20 分鐘；`0.1× 即時` = 10 分鐘音訊要跑 100 分鐘。Xeon E5-2650 v4 的數字是根據 48 執行緒 CPU-only 估算，比 M1 慢但比一般筆電快。

**WER（Word Error Rate）** 是字詞錯誤率，越低越好。實際表現因內容類型（演講 / 訪談 / 帶口音）差很多，上面只是粗略指標。

### 2025–2026 開源競爭格局

> 以下模型在英文 Benchmark 上超越 Whisper，但目前**不支援 faster-whisper**、或中文能力有限，不適合本平台直接替換。列出供參考。

| 模型                      | 英文 WER（HF 排行榜） | 中文支援    | 需要 GPU | 說明                              |
| ------------------------- | --------------------- | ----------- | -------- | --------------------------------- |
| NVIDIA Canary-Qwen 2.5B   | 2025-Q1 | **5.63%（榜首）**  | ❌ 英文為主 | ✅ 必要  | 2025 年英文準確度最強             |
| IBM Granite Speech 3.3 8B | 2025-Q2 | 5.85%（榜二）      | 有限        | ✅ 必要  | 企業級，8B 參數                   |
| NVIDIA Parakeet TDT 1.1B  | 2024-Q4 | ~18%               | ❌ 純英文   | ✅ 必要  | 速度極快（>2000× 即時），純英文   |
| Qwen3-ASR（阿里巴巴）     | 2026-01 | 不明               | ✅ 52 語言  | ✅ 必要  | 含中文，生態待成熟                |

**結論**：有中文需求 + CPU-only 部署 → 目前最佳選擇仍是 `large-v3-turbo`。

### 各模型的關鍵特性

| 模型               | 強項                                                                    | 弱項                                    |
| ------------------ | ----------------------------------------------------------------------- | --------------------------------------- |
| `tiny`             | 極快、可在 Raspberry Pi 跑                                              | 中文幾乎不可用；連專有名詞都會錯        |
| `base`             | 英文短句堪用                                                            | 中文表現崩潰；長句結構容易亂            |
| `small`            | 速度跟品質的甜蜜點（純英文內容）                                        | 中文有點吃力，技術術語常拼錯            |
| `medium`           | **中文已可實用**；CPU 也跑得動；GPU 上很快                              | 對重口音、極快語速、罕見詞彙不穩        |
| `distil-large-v3`  | large-v3 蒸餾版，體積小；英文準確度接近 large-v3                        | 中文稍遜於 large-v3-turbo               |
| `large-v3-turbo` ⭐ | **CPU 部署甜蜜點**；準確度幾乎追平 large-v3；比 large-v3 快 2–3 倍     | 比 medium 仍慢；首次需下載 ~1.6 GB 權重 |
| `large-v3`         | **品質絕對最高**；中英混雜、口音、術語都頂；訓練資料含 2023 年後新詞   | 最慢；CPU only 場景除非夜間批次否則太久 |

---

## 我該用哪個模型？決策樹

```mermaid
flowchart TD
    Start{有 NVIDIA GPU?}
    Start -->|有| LargeGPU["large-v3<br/>≈ 5× 即時 · 品質最高 · 無犧牲"]
    Start -->|沒有 CPU only| Content{內容類型?}
    Content -->|純英文 · 要快| Small["small<br/>≈ 2× 即時 · 英文 WER ~8%"]
    Content -->|中文 / 中英混雜<br/>一般品質| Medium["medium<br/>≈ 0.5× 即時 · CPU 入門點"]
    Content -->|中文 / 中英混雜<br/>高品質首選| Turbo["large-v3-turbo ⭐<br/>≈ 0.3× 即時 · 準確度近 large-v3"]
    Content -->|品質絕對第一<br/>時間不是問題| LargeCPU["large-v3<br/>+ JOB_TIMEOUT_SECONDS=0<br/>≈ 0.1× 即時 · 10 min 影片 ≈ 1.5–3 hr"]

    style LargeGPU fill:#d4edda,stroke:#155724
    style Turbo fill:#d4edda,stroke:#155724
    style LargeCPU fill:#fff3cd,stroke:#856404
    style Medium fill:#d1ecf1,stroke:#0c5460
    style Small fill:#d1ecf1,stroke:#0c5460
```

### 實際場景對照表

| 情境                                  | 推薦模型                                | 補充設定                      |
| ------------------------------------- | --------------------------------------- | ----------------------------- |
| YouTube 影片做字幕（中文 + 英文術語） | `large-v3-turbo`（CPU）<br>`large-v3`（GPU） | 留 `WHISPER_VAD_ENABLED=true` |
| Podcast 逐字稿（單人講話、純中文）    | `large-v3-turbo`                             | 設 `language=zh` 跳過偵測     |
| 會議錄音逐字稿（多人、口音重）        | `large-v3-turbo` 或 `large-v3`              | 不要關 VAD                    |
| 教學影片（清晰、慢速、有專業術語）    | `large-v3`                                   | 術語最關鍵時選最強的           |
| 快速 demo / 測試串接                  | `tiny` 或 `small`                            | `DEFAULT_MODEL=tiny` 跑超快   |
| 長影片夜間批次（沒人盯）              | `large-v3`                                   | `JOB_TIMEOUT_SECONDS=0`       |
| Raspberry Pi / 邊緣裝置               | `tiny` 或 `base`                             | 注意記憶體                    |

### 重點觀察

1. **沒有 GPU 又要中文 → `large-v3-turbo` 是新的現實選擇**（2024/10 發布）。準確度幾乎追平 `large-v3`，CPU 速度快 2–3 倍，128 GB RAM 的伺服器完全撐得住。
2. **GPU 上沒理由不用 `large-v3`**。RTX 3090 跑 `large-v3` 是 5× 即時，10 分鐘影片只要 2 分鐘。
3. **`small` 在純英文場景很划算**。中文場景則建議直接跳到 `large-v3-turbo`。
4. **`tiny` / `base` 主要是 demo 用**。真實內容慎用。
5. **英文榜首（Canary-Qwen / Granite）不適合本平台**。需要 GPU、不支援 faster-whisper、中文能力有限。

---

## 硬體與模型對應

把上面的「模型比較表」反過來看 — **手上的硬體適合跑哪些模型 / 速度體感如何**。表內速度是粗略指標（× 即時），實際會因 batch、靜音比例、語言、量化設定變動。

| 硬體層級                           | 規格代表                                                                                                                               | 推薦模型              | 主要瓶頸                  | 預估速度                                      |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | --------------------- | ------------------------- | --------------------------------------------- |
| 邊緣 / 教學用                      | Raspberry Pi 4/5（4–8 GB）                                                                                                             | `tiny`                | 記憶體 + CPU              | tiny ≈ 0.3–0.5×                               |
| 一般筆電 CPU                       | Intel i5/i7、AMD Ryzen 5/7、8–16 GB RAM                                                                                                | `small` / `medium`    | CPU 單執行緒              | small 2× · medium 0.5×                        |
| **MacBook M1/M2/M3（Docker CPU）** | M1 8/16 GB、M2/M3 同級                                                                                                                 | `small` / `medium`    | Docker 只給 CPU（見下節） | medium 1× · large 0.1×                        |
| MacBook M-series（原生 Metal）     | 用 [WhisperKit](https://github.com/argmaxinc/WhisperKit) / [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) | `medium` / `large-v3` | Apple Silicon GPU         | medium 6× · large 1.5× _（不在本平台 scope）_ |
| 桌面 GPU 入門                      | RTX 3060 12 GB                                                                                                                         | `large-v3`（fp16）    | VRAM 剛好                 | large 3×                                      |
| 桌面 GPU 主流                      | RTX 3090 / 4070 Ti / 4080（16–24 GB）                                                                                                  | `large-v3`（fp16）    | 充裕                      | large 5×                                      |
| 桌面 GPU 高階                      | RTX 4090（24 GB）                                                                                                                      | `large-v3` batched    | 通常 IO bound             | large 8–10×                                   |
| Server GPU                         | NVIDIA T4（16 GB）                                                                                                                     | `large-v3`（int8）    | VRAM 中等                 | large 3–4×                                    |
| Datacenter GPU                     | A100 40/80 GB · H100                                                                                                                   | `large-v3` 大 batch   | 幾乎沒有                  | large 15× 以上                                |

### 不同硬體上的「效果」差別在哪？

效果差別主要由**模型大小**決定，**不是硬體決定的**。同一個模型在 RTX 4090 跟 RTX 3060 上跑出來的字幕**字面內容一樣**，只是時間差。硬體決定的是「你能跑多大的模型 / 跑多快」。

但有兩個例外要注意：

1. **量化精度的影響**：int8 vs fp16 vs fp32 的權重精度會稍微影響字幕品質。GPU 上預設 fp16，CPU 上預設 int8。實測 WER 差異 < 1%，但長尾錯字（罕見詞、專有名詞）可能多一兩個。
2. **VRAM 不足會被迫降階**：`large-v3` 在 8 GB 卡上要走 int8 量化才跑得起來，這時品質會比 fp16 稍差。

> **結論**：要追求最好效果就用 `large-v3`、配能跑 fp16 的硬體（10 GB+ VRAM）。退而求其次用 `medium` 配 GPU。沒 GPU 就接受 `medium` CPU 的 1× 速度 + 中等品質。

---

## Server 部署規格參考

上一節列的是個人 / 工作站；本節聚焦在 **production 部署在伺服器** 的規格，分四個 tier 對應不同工作量，含雲端機型對照。

### 先估算工作量

在挑硬體前回答這三題：

1. 預期每日 job 數？平均 / 高峰各多少
2. 影片平均長度？決定 GPU 使用時間
3. 使用者能等多久？決定要不要多 worker 並行

每 job 在不同模型 + 硬體上的處理時間粗估：

| 模型 + GPU               | 10 min 影片 | 60 min 影片 |
| ------------------------ | ----------- | ----------- |
| `large-v3` + NVIDIA T4   | ~3 min      | ~18 min     |
| `large-v3` + NVIDIA L4   | ~2 min      | ~12 min     |
| `large-v3` + NVIDIA L40S | ~1 min      | ~6 min      |
| `large-v3` + NVIDIA A100 | ~40 s       | ~4 min      |
| `medium` + NVIDIA T4     | ~1.5 min    | ~9 min      |
| `medium` + NVIDIA L4     | ~50 s       | ~5 min      |

### Tier 1 — 輕量 production

**適用**：內部小組工具、每日 < 50 jobs、平均影片 ≤ 30 分鐘、可接受 5 分鐘排隊。

| 項目               | 規格                                                                                                                   |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| GPU                | **NVIDIA T4 16GB** 或 **NVIDIA L4 24GB**（推薦 L4，能效跟推論吞吐都更好）                                              |
| CPU                | 8 vCPU（Intel Xeon Silver / AMD EPYC 7xx3 同級）                                                                       |
| RAM                | 32 GB DDR4/DDR5 ECC                                                                                                    |
| 系統碟             | 100 GB NVMe SSD                                                                                                        |
| 工作碟             | 200 GB NVMe SSD（給 `JOBS_DIR` + `MODEL_CACHE_DIR`）                                                                   |
| 網路               | 1 Gbps                                                                                                                 |
| 雲端對應           | AWS `g4dn.xlarge` (T4) / `g6.xlarge` (L4) · GCP `n1-standard-4` + T4 / `g2-standard-4` (L4) · Azure `NC4as_T4_v3` (T4) |
| 約略月費（雲端）   | USD 350–500                                                                                                            |
| 自架硬體（一次性） | USD 5,000–8,000                                                                                                        |

### Tier 2 — 標準 production

**適用**：部門級平台、每日 100–500 jobs、需要 < 2 分鐘啟動穩定性。

| 項目               | 規格                                                                                           |
| ------------------ | ---------------------------------------------------------------------------------------------- |
| GPU                | **NVIDIA L4 24GB** ×1 或 **NVIDIA A10G 24GB**                                                  |
| CPU                | 16 vCPU                                                                                        |
| RAM                | 64 GB DDR5 ECC                                                                                 |
| 系統碟             | 200 GB NVMe                                                                                    |
| 工作碟             | 500 GB NVMe RAID-1（資料安全）                                                                 |
| 網路               | 10 Gbps（高峰多人同時上傳）                                                                    |
| 雲端對應           | AWS `g5.xlarge` (A10G) / `g6.2xlarge` (L4) · GCP `g2-standard-8` (L4) · Azure `NV12ads_A10_v5` |
| 約略月費（雲端）   | USD 750–1,200                                                                                  |
| 自架硬體（一次性） | USD 12,000–18,000                                                                              |

### Tier 3 — 高吞吐 / 批次處理

**適用**：企業整合、每日 1000+ jobs、含長影片、多 worker 並行。

| 項目               | 規格                                                                                                       |
| ------------------ | ---------------------------------------------------------------------------------------------------------- |
| GPU                | **NVIDIA L40S 48GB** ×1–2 或 **NVIDIA A100 40/80GB**                                                       |
| CPU                | 32+ vCPU                                                                                                   |
| RAM                | 128 GB DDR5 ECC                                                                                            |
| 系統碟             | 500 GB NVMe                                                                                                |
| 工作碟             | 2 TB NVMe RAID-10                                                                                          |
| 網路               | 10 Gbps × 2 NIC LACP（含 bonding）                                                                         |
| 雲端對應           | AWS `g6e.2xlarge` (L40S) / `p4d.24xlarge` (8× A100 40GB) · GCP `a2-highgpu-1g` (A100) · Azure `ND_A100_v4` |
| 約略月費（雲端）   | USD 2,500–8,000                                                                                            |
| 自架硬體（一次性） | USD 40,000–80,000+                                                                                         |

**多 worker 部署**：跑多個 backend container，每個用 `docker-compose.gpu.yml` 的 `device_ids: ['0']` / `['1']` 指定獨佔的 GPU，前面放 nginx upstream 做 round-robin。

### Tier 4 — CPU-only server（無 GPU）

**適用**：法規 / 政策禁止 GPU、極緊預算、可接受長等待時間。

| 項目               | 規格                                                                                                     |
| ------------------ | -------------------------------------------------------------------------------------------------------- |
| CPU                | 雙路 **Intel Xeon Gold 6448Y**（含 AMX 指令集，對 ML 推論有實質加速）或 **AMD EPYC 9354**（32 core × 2） |
| RAM                | 128 GB DDR5 ECC（large-v3 載入需要 ~10 GB）                                                              |
| 系統碟             | 200 GB NVMe                                                                                              |
| 工作碟             | 500 GB NVMe                                                                                              |
| 網路               | 10 Gbps                                                                                                  |
| 雲端對應           | AWS `c7i.8xlarge`（Sapphire Rapids + AMX）· GCP `c3-standard-44` · Azure `Standard_D32s_v6`              |
| 約略月費（雲端）   | USD 600–900                                                                                              |
| 自架硬體（一次性） | USD 8,000–15,000                                                                                         |

> **重要**：CPU-only server **不要預設 `large-v3`**。30 分鐘影片要 5 小時，使用者等不下去。`.env` 設 `DEFAULT_MODEL=medium`，UI 上 dropdown 也應該調整為不顯示 `large-v3`（或加強提示文字）。

#### 實際案例：Xeon E5-2650 v4 雙路伺服器

| 項目 | 規格 |
| ---- | ---- |
| CPU | Intel Xeon E5-2650 v4 @ 2.20 GHz × 2（雙路，共 24 核 / 48 執行緒） |
| RAM | 128 GB DDR4（16 × 8 GB） |
| 顯示晶片 | Matrox MGA G200EH（BMC 管理晶片，**無法用於 ML 推論**） |
| GPU | **無**（CPU-only 部署） |

**Matrox MGA G200EH 說明**：這顆晶片是伺服器主機板內建的 BMC 顯示輸出，專供 IPMI / iDRAC 遠端主控台使用，沒有 CUDA / OpenCL 通用運算能力。`lshw -display` 看到它不代表有可用 GPU，faster-whisper 會自動 fallback 到 CPU。

**模型推薦**：

| 選項 | 發布日期 | 理由 |
| ---- | -------- | ---- |
| `large-v3-turbo`（**推薦**） | 2024-10 | 準確度幾乎追平 large-v3；CPU 速度快 2–3 倍；128 GB RAM 完全撐得住 |
| `large-v3` | 2023-11 | 品質絕對最高；夜間批次 / 不趕時間時選這個 |
| `medium` | 2022-09 | 最快，適合需要快速出稿的場景 |

```bash
# 切換到 large-v3-turbo（在 .env 設定）
DEFAULT_MODEL=large-v3-turbo

# 預先下載模型（避免第一次上傳等很久）
docker compose -f infra/docker-compose.yml exec backend \
  python -c 'from faster_whisper import WhisperModel; WhisperModel("large-v3-turbo")'
```

> 48 執行緒可以讓 faster-whisper 的 CPU 矩陣運算平行化，`large-v3` 實際速度會比 `0.1× 即時` 的理論值稍快，但仍是 CPU-only 的數量級。

### 儲存規劃

每個 job 工作目錄的內容跟大小：

| 檔案                                        | 大小（粗略）                                                       |
| ------------------------------------------- | ------------------------------------------------------------------ |
| `upload.<ext>`                              | 原始上傳大小。10 min 1080p mp4 ≈ 200 MB；60 min 1080p mp4 ≈ 1.2 GB |
| `audio.wav`                                 | 16 kHz mono PCM ≈ **2 MB / 分鐘**。60 min 影片 ≈ 120 MB            |
| `output.srt` + `output.txt` + `output.json` | 合計 < 100 KB                                                      |
| `job.json` 狀態快照                         | < 1 KB                                                             |

**容量估算公式**：

```
工作碟容量 ≥ (高峰並發 job 數 + retention window 內已完成 job 數) × 平均影片大小 × 1.2
```

`× 1.2` 是 `audio.wav` 跟 outputs 的額外開銷。預設 `RETENTION_SECONDS=3600` 表示完成 1 小時內的 job 都還在碟上。

**模型權重 cache**（`MODEL_CACHE_DIR`）：

| 模型       | 權重大小 |
| ---------- | -------- |
| `tiny`     | ~75 MB   |
| `small`    | ~500 MB  |
| `medium`   | ~1.5 GB  |
| `large-v3` | ~3 GB    |
| Silero VAD | ~50 MB   |
| 全部都載   | ~5.5 GB  |

模型 cache 一次下載永久使用，不算進工作目錄 quota。

### 網路頻寬

- **入向（上傳）頻寬是主要瓶頸**：使用者上傳大檔案的時間直接影響體感，比後端轉錄時間更敏感
- 內網（園區網路）：1 Gbps NIC 通常夠
- 對外（網際網路）：建議 10 Gbps，外面套 reverse proxy（Caddy / nginx）做 TLS termination + IP-level rate limiting
- **只暴露 frontend port 80/443，不暴露 backend 8000**

### 監控 / 可觀測性

平台自帶 `GET /api/health` 回傳：

- `jobs_dir_free_bytes`：工作碟剩餘空間
- `model_cache_present`：模型權重是否已下載

production 部署建議再加上：

| 指標                         | 工具 / 來源                                                                             |
| ---------------------------- | --------------------------------------------------------------------------------------- |
| GPU 使用率 / VRAM / 溫度     | `dcgm-exporter` → Prometheus → Grafana                                                  |
| Container CPU / RAM          | `cAdvisor`                                                                              |
| Job 數 / 排隊深度 / 處理時間 | 自行加 Prometheus metrics endpoint（目前未內建，是 [openspec 列出的 future change](#)） |
| 錯誤率                       | 後端 log 解析 `failed` 計數                                                             |
| 上傳 / 下載延遲              | reverse proxy access log 或 APM（Datadog / New Relic）                                  |

### 高可用（HA）

目前架構是 **單機部署、單一 SPOF（API + worker + storage 在同一個 process）**。要做 HA：

1. **多實例**：跑 N 個 backend container，各自獨佔 GPU 跟工作目錄
2. **負載平衡**：前面放 nginx upstream 或 cloud LB（AWS ALB / GCP Cloud LB）
3. **共用模型 cache**：用 NFS / EFS 掛同一份 `MODEL_CACHE_DIR`，避免每個實例都各下一份 3 GB 模型
4. **持久化 job 狀態**：目前 job 狀態是 in-memory dict，重啟丟失。HA 場景要改成 Redis（目前 OpenSpec design.md 的 Decision 2 列為 future change）
5. **儲存外接**：把 `JOBS_DIR` 接到外部 NFS / S3 + s3fs，避免 work-in-flight job 綁在某台機器上

### 一頁式建議（給交付對象參考）

> **適用情境快速對照**：
>
> - 小團隊內部工具、每日 < 50 jobs → **Tier 1**（單台 L4，月費約 500 USD）
> - 部門級服務、每日 100–500 jobs → **Tier 2**（單台 L4 / A10G，月費約 1,000 USD）
> - 企業整合、批次處理 → **Tier 3**（L40S / A100，月費 3,000+ USD）
> - 預算極緊 / 政策禁 GPU → **Tier 4 CPU only**，必須改用 `medium`、放棄 `large-v3`
>
> **常見的誤判**：
>
> - 高估「我只是內部用」需要的等級 → Tier 1 / L4 通常就夠
> - 低估儲存：高峰並發 10 個 1 GB 上傳，工作碟瞬間吃掉 12 GB
> - 用 Mac mini / iMac 當 server：Docker 永遠走不到 GPU（見[關於 Docker 跟 GPU](#關於-docker-跟-gpu)）

---

## 怎麼切換模型

### 方法 1：UI 上每次選（最簡單）

上傳頁面的「轉錄模型」下拉選單：

- `medium`（預設，快）
- `large-v3`（較慢，準確度高）

不需要重啟服務，每次上傳自己選即可。

### 方法 2：改預設值（透過環境變數）

編輯 `.env`：

```bash
DEFAULT_MODEL=small   # 想預設用 small（伺服器接受 tiny/base/small/medium/large-v3）
```

然後重啟：

```bash
docker compose -f infra/docker-compose.yml up -d
```

預設值影響的是「使用者沒選模型時的 fallback」。如果使用者在 UI 選了模型，預設值無效。

### 方法 3：透過 API 直接指定

繞過 UI，用 `curl`：

```bash
curl -X POST http://localhost/api/jobs \
  -F "file=@your-video.mp4" \
  -F "model=large-v3" \
  -F "language=zh"
```

回傳 `{"job_id": "..."}` 後輪詢 `/api/jobs/<id>` 看狀態。

### 預先下載模型權重（避免第一次上傳卡住）

```bash
docker compose -f infra/docker-compose.yml exec backend \
  python -c 'from faster_whisper import WhisperModel; WhisperModel("large-v3")'
```

模型存在 `models-volume`，重啟容器不會重下。

---

## 部署情境

| 情境                                             | 啟動指令                                                                           | 後端 image                                     |
| ------------------------------------------------ | ---------------------------------------------------------------------------------- | ---------------------------------------------- |
| Mac M-series 開發（無 GPU）                      | `docker compose -f infra/docker-compose.yml up -d`                                 | `python:3.11-slim`（CPU、arm64）               |
| Ubuntu 無 GPU                                    | `docker compose -f infra/docker-compose.yml up -d`                                 | `python:3.11-slim`（CPU、amd64）               |
| Ubuntu + NVIDIA GPU + `nvidia-container-toolkit` | `docker compose -f infra/docker-compose.yml -f infra/docker-compose.gpu.yml up -d` | `nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04` |

預設 image 是 multi-arch，同一個 compose 檔 M1 跟 Ubuntu 都能跑。GPU override 會切到 CUDA image 並把所有 NVIDIA 裝置接給 container。

**CPU 部署備註**：CPU 上 `medium` 大約 1× 即時（5 分鐘影片要 5–10 分鐘）。如果太慢，`.env` 設 `DEFAULT_MODEL=small`，速度約 4× 快、品質下降但通常還能用。

---

## 關於 Docker 跟 GPU

> 「Docker 是虛擬層，他可以直接調用本地的 GPU 運算嗎？」 — 這個問題的答案分平台。

**Docker 不是完整虛擬化（不是 VMware / VirtualBox 那種模擬整台機器）**，它是 **OS-level container**——同 host 共用 kernel，process 只是被隔離在 cgroup / namespace 裡。GPU 是否可用，取決於作業系統能不能把 GPU 直通給 container。

| 環境                                  | GPU 可用？ | 機制                                                                                                                                            | 效能損失         |
| ------------------------------------- | ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ---------------- |
| **Linux + NVIDIA + Docker**           | ✅         | [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) 把 driver + device 直通 | < 5%             |
| **Linux + AMD + Docker**              | ⚠️ 部分    | ROCm passthrough（`--device=/dev/kfd --device=/dev/dri`）                                                                                       | 看 driver 支援度 |
| **macOS (M1/M2/M3) + Docker Desktop** | ❌         | Docker Desktop 內部跑 Linux VM（HyperKit / Apple VZ.framework），**Metal GPU 不接給 VM**                                                        | 強制 CPU only    |
| **Windows + NVIDIA + Docker Desktop** | ✅         | WSL2 + [CUDA on WSL](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)                                                                    | < 10%            |

**關鍵差異**：Linux 上 container 跟 host 共用同一個 kernel，NVIDIA driver 在 host 上，container 透過綁定 mount 直接呼叫——CUDA call 就是 syscall，效能幾乎無損。Mac 上 Docker Desktop 其實是「在 Mac 上跑一個 Linux 虛擬機，再在那個 VM 裡跑 container」，Mac 的 GPU 屬於 host hypervisor，不會接給 VM、更不會接給 container。

### 對你的部署的具體含義

- **你的 M1 dev 機**：Docker 內**永遠是 CPU only**，跟你 Mac GPU 多強無關。要用 M1 的 GPU 跑 Whisper 必須**跳出 Docker** 跑原生（用 [WhisperKit](https://github.com/argmaxinc/WhisperKit) 或 [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper)），但這超出本平台目前的 scope。實務上 dev 機就接受 CPU 跑 `small` / `medium`。
- **你未來的 Ubuntu prod 機**：
  - 沒 GPU → 跟 Mac dev 差不多，CPU 跑 `medium`
  - 有 NVIDIA GPU → 裝 `nvidia-container-toolkit`、用 `docker-compose.gpu.yml` override → container 直接吃 GPU，速度跟原生跑 faster-whisper 幾乎一樣
- **驗證 GPU 接通了沒**：跑 `docker compose exec backend nvidia-smi`。看到 GPU 資訊代表通了；`command not found` 或 `no devices found` 代表沒接通（檢查 `nvidia-container-toolkit` 跟 `docker-compose.gpu.yml` 是否都有 merge）。

### 為什麼 Linux Docker 上 GPU 幾乎無損？

NVIDIA Container Toolkit 做的事情很簡單：

1. 在 container 啟動時，把 host 的 `/usr/lib/x86_64-linux-gnu/libnvidia-*` 跟 `/dev/nvidia*` 綁定 mount 進 container
2. 設定 `LD_LIBRARY_PATH` 讓 container 內的 CUDA runtime 找得到 host driver
3. 用 `cgroup` 把 GPU device 加進 container 的可見裝置清單

整個過程只是「把檔案路徑接過去」，CUDA call 從 container 進入 host driver 是直通的——這是為什麼 NVIDIA 自己也推薦在 production 用 Docker 跑 ML workload。延遲只有 mount / library lookup 的微小 overhead，跑得越久占比越低。

---

## 環境變數

完整列表見 `.env.example`。重點整理：

| 變數                     | 預設                                     | 說明                                                                      |
| ------------------------ | ---------------------------------------- | ------------------------------------------------------------------------- |
| `MAX_UPLOAD_MB`          | `0`                                      | `0` = disk-aware（每個上傳上限 = `free_disk / 3`）；正整數 = 硬上限（MB） |
| `MAX_DURATION_MIN`       | `0`                                      | `0` = 不檢查長度；正整數 = 拒絕音訊長度超過該分鐘數                       |
| `JOB_TIMEOUT_SECONDS`    | `7200`                                   | 單 job 轉錄逾時（秒）。`0` 關閉。預設 2 hr 避免卡死的 job 擋住佇列        |
| `RETENTION_SECONDS`      | `3600`                                   | 完成的 job 多久後自動清除（秒）                                           |
| `DEFAULT_MODEL`          | `medium`                                 | 使用者沒選時用的模型（接受 `tiny`/`base`/`small`/`medium`/`large-v3`）    |
| `WHISPER_VAD_ENABLED`    | `true`                                   | Silero VAD。只有極輕聲音訊被誤刪時才設 `false`                            |
| `SUB_MAX_CHARS_PER_LINE` | `42`                                     | 每行字幕最大寬度（CJK 字算 2、其他算 1）                                  |
| `SUB_MAX_LINES_PER_CUE`  | `2`                                      | 每個 cue 最多幾行                                                         |
| `SUB_MAX_CUE_SECONDS`    | `7.0`                                    | 單 cue 最長秒數                                                           |
| `SUB_MIN_CUE_SECONDS`    | `1.0`                                    | 微短 cue 合併閾值                                                         |
| `SUB_MIN_GAP_MS`         | `100`                                    | cue 間最小間隙（毫秒）                                                    |
| `CORS_ALLOW_ORIGINS`     | `http://localhost:5173,http://localhost` | 允許的前端 origin，逗號分隔                                               |

---

## 字幕排版規則

預設規則符合 Netflix / TED 級別的字幕慣例：

- **單行寬度上限 42**（CJK 字算 2、其他算 1）
  - 純中文 → 約 21 字／行
  - 純英文 → 約 42 字元／行
  - 中英混雜 → 動態混算
- **每 cue 最多 2 行**
- **單 cue 1–7 秒**
- **cue 間至少 100 ms gap**

所有閾值都可以透過 `SUB_*` env var 調整。改完重啟即生效，**不需要重新轉錄已存在的 job**（每次轉錄都會重跑 layout）。

---

## 本機開發（不用 Docker）

### 後端

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload --port 8000
```

跑測試：

```bash
pytest                              # 單元測試（快）
RUN_LIFECYCLE_TEST=1 pytest         # 整合測試（會下載 tiny 模型，~30 秒）
```

### 前端

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173，自動 proxy /api 到 :8000
npm run lint         # ESLint（kebab-case 檔名、no-bad-useEffect、≤150 行/元件）
npm test             # vitest
```

### 程式碼規範

前端有強制規範，見 `frontend/CONVENTIONS.md`：

1. 檔名一律 kebab-case（`upload-zone.tsx`、`use-job.ts`）
2. **避免 useEffect**：能用 derived state → useMemo → event handler 解決就不要用 effect
3. **優先用 useMemo** 穩定 reference
4. **元件拆分**：單一元件 ≤ 150 行

ESLint 會擋下違反規則的 commit（透過 husky pre-commit hook）。

---

## 專案結構

```
video-to-text/
├── README.md                  ← 你正在看的這份
├── .env.example               ← 環境變數範本
├── backend/                   ← FastAPI app + worker
│   ├── app/
│   │   ├── api/               ← HTTP routers（jobs / health）
│   │   ├── jobs/              ← Job model、JobStore、Worker、Paths
│   │   ├── subtitles/         ← width / layout / render（純函式，沒副作用）
│   │   ├── audio/             ← ffmpeg 包裝
│   │   ├── transcribe.py      ← faster-whisper 包裝（OOM 重試、cancel 支援）
│   │   ├── settings.py        ← Pydantic settings（env → 型別安全的物件）
│   │   └── main.py            ← FastAPI app + lifespan
│   ├── tests/                 ← pytest
│   ├── pyproject.toml
│   ├── Dockerfile             ← CPU baseline（multi-arch）
│   └── Dockerfile.gpu         ← CUDA base（給 GPU host 用）
├── frontend/                  ← React SPA
│   ├── src/
│   │   ├── components/        ← 元件（kebab-case 檔名）
│   │   ├── hooks/             ← use-job / use-upload-job
│   │   ├── lib/api.ts         ← API client
│   │   └── App.tsx
│   ├── CONVENTIONS.md         ← 前端編碼規範
│   ├── package.json
│   ├── Dockerfile             ← 多階段 build（Node build → nginx serve）
│   └── nginx.conf
├── infra/
│   ├── docker-compose.yml     ← CPU baseline（預設）
│   └── docker-compose.gpu.yml ← GPU override（merge 進來用）
└── openspec/                  ← 完整規格、設計文件、實作 tasks
    └── changes/video-to-subtitle-platform/
        ├── proposal.md
        ├── design.md
        ├── specs/             ← 每個能力的需求 + 測試 scenarios
        └── tasks.md
```

完整的設計決策、權衡、規格可以看 `openspec/changes/video-to-subtitle-platform/design.md`。

---

## 參考資料

### Whisper 模型本身

- **[Robust Speech Recognition via Large-Scale Weak Supervision (Radford et al., 2022)](https://arxiv.org/abs/2212.04356)** — Whisper 原始論文，含完整 WER 表（Table 8 / 9）跟 multilingual benchmark
- **[OpenAI Whisper GitHub](https://github.com/openai/whisper)** — 官方 repo + model card
- **[whisper-large-v3 on Hugging Face](https://huggingface.co/openai/whisper-large-v3)** — 最新版模型卡，含中文等 99 語言 WER

### 推論引擎

- **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)** — 我們用的引擎，README 有「Real-time factor」表（faster-whisper vs OpenAI whisper vs whisper.cpp on TitanRTX / V100 / CPU）
- **[CTranslate2](https://github.com/OpenNMT/CTranslate2)** — faster-whisper 底層的 inference engine，量化跟 GPU/CPU backend
- **[Silero VAD](https://github.com/snakers4/silero-vad)** — 我們用來預過濾靜音、抑制幻覺的 VAD 模型

### 排行榜 & 第三方比較

- **[Open ASR Leaderboard (Hugging Face)](https://huggingface.co/spaces/hf-audio/open_asr_leaderboard)** — 即時更新的多模型 WER 排行，含 LibriSpeech、CommonVoice、Tedlium 等
- **[WhisperKit Benchmarks](https://huggingface.co/spaces/argmaxinc/whisperkit-benchmarks)** — Apple Silicon 上 faster-whisper / whisper.cpp / WhisperKit / mlx-whisper 互比，含 M1/M2/M3 各機型實測
- **[Whisper Discussion Thread #722](https://github.com/openai/whisper/discussions/722)** — 社群整理的不同硬體 + 模型尺寸的速度測試
- **[Apple's Improving Whisper Accuracy in Real-Time Transcription](https://machinelearning.apple.com/research/long-form-asr)** — Apple research blog 對 Whisper 長語音表現的分析

### Docker GPU

- **[NVIDIA Container Toolkit 安裝文件](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)** — Linux + NVIDIA 部署的官方指南
- **[CUDA on WSL User Guide](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)** — Windows + Docker Desktop + WSL2 GPU 教學
- **[Docker docs: Runtime options with Memory, CPUs, and GPUs](https://docs.docker.com/config/containers/resource_constraints/#gpu)** — `--gpus` flag 的官方說明
- **[Docker Desktop forum: Mac M1 GPU 無法直通](https://forums.docker.com/t/docker-desktop-using-mac-m1-gpu/126774)** — 官方確認 Mac Docker 不支援 GPU 直通的討論串

### 字幕排版規範參考

- **[Netflix Timed Text Style Guide](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215758617-Timed-Text-Style-Guide-General-Requirements)** — 業界字幕排版標準（每行字數、duration、gap）
- **[BBC Subtitle Guidelines](https://bbc.github.io/subtitle-guidelines/)** — BBC 的字幕排版參考（CJK 寬度的計算依據之一）
- **[TED Subtitle Guidelines](https://www.ted.com/participate/translate/guidelines)** — TED 的「最多 42 字元 / 行」就是我們預設值的來源
