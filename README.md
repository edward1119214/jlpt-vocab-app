# JLPT 日文單字學習 Web PWA（N1 MVP）

一個可離線瀏覽、支援 GitHub Pages 靜態部署的 JLPT 日文單字閃卡學習工具（MVP 第一版為 N1，架構預留擴充 N2～N5）。

## 目錄結構

- `index.html`、`style.css`、`app.js`：前端 UI 與學習邏輯（零建置工具、原生 HTML/CSS/JS；常駐 `<ruby>` 振假名顯示）
- `manifest.json`、`sw.js`：PWA 清單與 Service Worker（靜態資源快取、單字 JSON 採 Network-First）
- `icons/`：PWA 圖示（`icon-192.png`、`icon-512.png`）
- `data/`
  - `n1_sample.json`：15 筆真實 N1 示範單字（供 UI 預覽測試）
  - `n1_skeleton.json`：由 `scripts/build_skeleton.py` 合併產出的骨架資料
  - `n1.json`：由 `scripts/enrich_vocab.py` 補料完成的正式字庫
- `scripts/`
  - `build_skeleton.py`：合併開源資料集（僅使用 Python 標準函式庫）
  - `enrich_vocab.py`：呼叫 Gemini API 離線批次補料（含 `pos_zh` 中文詞性對照、`<ruby>` 振假名標記、斷點續傳）
  - `validate_data.py`：資料品質與振假名一致性檢查工具（零 API 消耗，僅使用 Python 標準函式庫）
  - `ja_conjugation.py`：日文動詞／形容詞活用規則檢查模組（零 API 消耗，僅使用 Python 標準函式庫）
  - `review_vocab.py`：呼叫 Gemini API 對補料結果進行語意與自然度複審（需指定 `--model` 或 `REVIEW_MODEL`）
- `raw_sources/`：開源資料集下載暫存區（已列入 `.gitignore`）
- `.env.example`：環境變數範本

## 環境需求

- Python 3.10+（建置骨架與資料驗證僅需標準函式庫）
- Git
- 執行 `scripts/enrich_vocab.py` 前需安裝：
  ```powershell
  pip install google-genai python-dotenv
  ```
- 複製 `.env.example` 為 `.env`，並填入自己的 `GEMINI_API_KEY`（`.env` 已被 `.gitignore` 排除，切勿提交到版本庫）。

## 使用步驟

### 1. 建置 N1 資料骨架
```powershell
python scripts/build_skeleton.py --level N1
```
若尚未下載開源資料集，請先於 `raw_sources/` 準備以下兩個倉庫（或加上 `--download` 自動下載，需有網路與 Git）：
- `raw_sources/OpenJLPT`（`https://github.com/evanclan/OpenJLPT`）
- `raw_sources/open-anki-jlpt-decks`（`https://github.com/jamsinclair/open-anki-jlpt-decks`）

產出：`data/n1_skeleton.json`。

### 2. 離線批次補料（試跑與全量）
先試跑前 1 批（15 字）確認品質與配額消耗：
```powershell
python scripts/enrich_vocab.py --input data/n1_skeleton.json --output data/n1.json --limit 15
```
確認無誤後去掉 `--limit` 執行全量補料（支援斷點續傳；若遇每日配額 429 上限會自動存檔停止，隔天重跑相同指令即可續傳）：
```powershell
python scripts/enrich_vocab.py --input data/n1_skeleton.json --output data/n1.json
```
可於 `scripts/enrich_vocab.py` 頂部修改 `MODEL_NAME`（預設 `gemini-3.5-flash-lite`）、`BATCH_SIZE`、`SLEEP_SECONDS` 、`API_MAX_RETRIES` 與 `FORMAT_MAX_RETRIES`。

### 3. 資料驗證（零 API 消耗）
```powershell
python scripts/validate_data.py --input data/n1.json --skeleton data/n1_skeleton.json
```

### 4. 本機預覽測試
```powershell
python -m http.server 8000
```
開啟 `http://localhost:8000/` 即可使用。若尚未產出 `data/n1.json`，畫面會提示並提供一鍵切換至 `data/n1_sample.json` 預覽。

> 註：PWA（Service Worker）僅在 `http://localhost` 或 `https://` 環境下啟用，請勿直接雙擊開啟 `index.html`。

## 後續擴充 N2～N5

1. 建置對應級別骨架與字庫：
   ```powershell
   python scripts/build_skeleton.py --level N2
   python scripts/enrich_vocab.py --input data/n2_skeleton.json --output data/n2.json
   python scripts/validate_data.py --input data/n2.json --skeleton data/n2_skeleton.json
   ```
2. 在 `app.js` 的 `LEVELS` 設定中，將對應級別的 `enabled` 改為 `true`，並更新 `sw.js` 的 `CACHE_VERSION`。

## 配色客製化

所有明亮／深色主題色票皆集中於 `style.css` 頂部的 `:root` 與 `[data-theme="dark"]` 區塊，可直接替換變數對齊既有網站（如 `nihongo-news`）。

## 授權與資料來源標註

- **OpenJLPT**（`https://github.com/evanclan/OpenJLPT`）：CC BY-SA 4.0
- **open-anki-jlpt-decks**（`https://github.com/jamsinclair/open-anki-jlpt-decks`）：用於跨級別比對標記

依據 CC BY-SA 4.0 授權精神，衍生資料集亦應註明來源與授權條款。
