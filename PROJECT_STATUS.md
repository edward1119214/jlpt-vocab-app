# PROJECT_STATUS — JLPT 日文單字學習 Web PWA（N1 MVP）

最後更新：2026-12-30

## 1. 已鎖定的產品與 UI 規格
- 目標：零建置工具原生 HTML/CSS/JS 的離線 Web PWA（MVP 為 N1，架構預留 N2～N5）。
- **已確認保留 / 移除**：
  - 移除高低音調（`pitch_accent`）。
  - 移除假名開關，改為**常駐振假名**（`<ruby>`）。
  - **保留**手動 `▶ 自動連播` 按鈕。
- 資料格式：Single Source of Truth，LLM 只輸出 `word_ruby`、`example_ja_ruby`、`collocations[].ja_ruby`，純文字欄位 `example_ja` 與 `collocations[].ja` 由 Python `strip_ruby()` 自動生成；禁止 HTML `<ruby>` 標籤與半形雙引號。
- 繁中欄位一律使用臺灣繁體中文，不混用簡體字或日文新字體（日文原字與引述例字則保留日本新字體）。
- 詞庫來源標註：OpenJLPT（CC BY-SA 4.0）＋ open-anki-jlpt-decks 跨級別比對。

## 2. 目前檔案狀態（已核對 vs 待確認）

### 已上傳並完成核對
- `scripts/build_skeleton.py`（212 行）：純標準函式庫，正常。
- `scripts/ja_conjugation.py`（468 行）：純標準函式庫，實測可擋下 `赤らむ -> 赤らめた/赤らめる`；L153 字串重複一個 `ま`（無害，可順手清）。
- `scripts/enrich_vocab.py`（1,025 行）：`MODEL_NAME="gemini-3.5-flash-lite"`、`BATCH_SIZE=15`、`SLEEP_SECONDS=6.0`、整合活用檢查與 `previous_error_must_fix`，17 欄位（含 `furigana`）。
- `scripts/review_vocab.py`（457 行）：**待修 Bug（L373–376）**，`item = {**item, "pos": ...}` 未寫回 `source_items`；`--model` 必填或設 `REVIEW_MODEL`。
- `scripts/validate_data.py`（558 行）：實測 `n1.json` 回傳 Exit Code `1`；待評估是否將 `furigana` 加入 `REQUIRED_KEYS`，並排除 `confusables` 日文引述內的 `証→證` 誤報。
- `data/n1.json`（15 筆舊試跑檔）：含 2 筆活用硬錯（`赤らむ`）與多筆語意／事實錯（`嗚呼` 和→我、`愛想` 愛想を笑う、`相対` 誤稱同音、`相` 相変らず/相変わり、`仰ぐ` 搭配過長、`証` 日文引述警告）。
- `index.html`、`manifest.json`、`.env.example`：已核對，符合 3-1 與 3-2 決策。`index.html` L12/L273 未加 `?v=` 查詢參數。
- `README.md`：**待更新**（L46 `--limit 40`、L52 `MAX_RETRIES`、補列 `ja_conjugation.py` 與 `review_vocab.py`）。

### 尚未於本輪上傳核對（新對話請優先附上）
- `app.js`、`style.css`、`sw.js`（本機回報 `Cache Storage` 為 `jlpt-vocab-static-v2.1.0`，但 `Elements` 找不到 `<span class="target-highlight">`，無紅色 Console 錯誤）。
- `data/n1_skeleton.json`（確認實際總筆數與空 `pos` 筆數）。

## 3. 已查證事實 vs 未確認項
- 已查證：前次上傳副本的 `app.js` 含 `target-highlight` 邏輯（模擬 `嗚呼` 可命中 `[0, 2]`）；前次上傳副本的 `style.css` 缺少 `.target-highlight` 規則。
- 未確認：本機磁碟上的 `app.js` / `style.css` / `sw.js` 目前實際內容（需在 Disable cache 下檢查 Network Response 或直接上傳新對話）。
- 未確認：跑 `enrich_vocab.py` 與 `review_vocab.py` 當下 Google AI Studio 免費層可用型號與 RPD 配額（執行前需重新查詢確認，不可憑記憶寫死）。

## 4. 建議執行順序
1. 確認本機 `app.js` / `style.css` / `sw.js` 實際內容：補齊 `.target-highlight` 樣式、確保 `app.js` 含高亮邏輯、視需要遞增 `sw.js` 的 `CACHE_VERSION`（並在 `index.html` 考慮加 `?v=` 或在 `app.js` 補 SW 更新提醒）。
2. 修復 `scripts/review_vocab.py` L373–376（改為寫回 `source_items[idx]`）。
3. 視需要微調 `validate_data.py`（補 `furigana` 檢查、區分 `confusables` 日文引述）與 `ja_conjugation.py` L153、更新 `README.md`。
4. 備份並清空舊的 `data/n1.json` 試跑檔（15 筆），使用現行可用的 Gemini 模型重跑 1 批（`--limit 15`）驗收，依序跑 `validate_data.py` → `review_vocab.py` 驗收通過後，再啟動全量補料（支援斷點續傳）。