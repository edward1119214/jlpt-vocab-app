#!/usr/bin/env python3
"""
enrich_vocab.py — 使用 Gemini API 離線批次補齊 JLPT 單字繁中釋義、中文詞性、核心語感、
振假名標記（漢字[かな]）、搭配詞、易混淆字與例句。

使用前請安裝套件：
    pip install google-genai python-dotenv

並將專案根目錄的 .env.example 複製為 .env，填入自己的 GEMINI_API_KEY。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

# 支援從專案根目錄直接執行或以模組匯入
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from ja_conjugation import find_valid_target_forms  # noqa: E402

# ==============================================================================
# 可調參數區（集中管理，依 Google AI Studio 免費層最新可用型號與配額調整）
# ==============================================================================
# 提醒：若未來型號更新或免費層支援變更，請直接替換 MODEL_NAME，或使用 --model 參數覆寫。
MODEL_NAME = "gemini-3.5-flash-lite"
BATCH_SIZE = 15                                 # 預設每批單字數（可用 --batch-size 覆寫）
SLEEP_SECONDS = 6.0                             # 每批之間的間隔秒數（免費層 RPM 緩衝）
SUB_BATCH_SLEEP_SECONDS = 2.0                   # 拆分／重試子批之間的短暫緩衝秒數
API_MAX_RETRIES = 6                             # 503/500/逾時等暫時性 API 錯誤最大重試次數
API_RETRY_BACKOFF_SECONDS = [15.0, 30.0, 60.0, 90.0, 120.0]  # API 尖峰錯誤退避等待秒數（合計 315 秒）
FORMAT_MAX_RETRIES = 2                          # 單筆格式／JSON 解析錯誤最大重試次數
# ==============================================================================

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT_DIR / "data" / "n1_skeleton.json"
DEFAULT_OUTPUT = ROOT_DIR / "data" / "n1.json"

# ==============================================================================
# OpenJLPT pos 代碼 -> 臺灣繁體中文詞性對照表
#
# 實測 data/n1_skeleton.json 共 38 個不重複代碼（另有 6 筆空 pos）：
#   n, vs, vt, vi, adj-no, adj-na, v1, adv, v5r, n-suf, v5s, adj-i, v5m,
#   adv-to, v5k, v5u, ctr, suf, pref, vs-s, v5g, exp, int, adj-t, conj,
#   adj-f, adj-pn, vz, v5t, pn, prt, n-pref, vs-i, v5b, num, aux-v,
#   adj-nari, v5u-s
# 另預留 N2～N5 常見代碼：vk, v5n, v5k-s, v5r-i, v5aru, v5uru, v1-s, adj-ix
#
# 對照策略：
# 1. 先依 POS_ZH_MAP 轉換所有明確代碼並去重，保留原始 pos 欄位。
# 2. 下列情況標記為 needs_pos_refinement，交由 Gemini 補齊／修正寫入 pos_zh：
#    - 原始 pos 為空（例：N1 中 6 筆缺漏資料）
#    - 含 v1 / v1-s（OpenJLPT 未區分「上一段動詞」與「下一段動詞」）
#    - 出現未收錄於 POS_ZH_MAP 的新代碼
# ==============================================================================
POS_ZH_MAP: dict[str, str] = {
    "n": "名詞",
    "n-suf": "名詞性接尾辭",
    "n-pref": "名詞性接頭辭",
    "pn": "代名詞",
    "num": "數詞",
    "ctr": "助數詞",
    # 動詞活用類
    "v5r": "五段動詞",
    "v5s": "五段動詞",
    "v5m": "五段動詞",
    "v5k": "五段動詞",
    "v5u": "五段動詞",
    "v5g": "五段動詞",
    "v5t": "五段動詞",
    "v5b": "五段動詞",
    "v5u-s": "五段動詞",
    "v5n": "五段動詞",
    "v5k-s": "五段動詞",
    "v5r-i": "五段動詞",
    "v5aru": "五段動詞",
    "v5uru": "五段動詞",
    "v1": "一段動詞",      # 需由 Gemini 細分為「上一段動詞」或「下一段動詞」
    "v1-s": "一段動詞",    # 同上
    "vs": "サ變動詞",
    "vs-s": "サ變動詞",
    "vs-i": "サ變動詞",
    "vk": "カ變動詞",
    "vz": "ザ變動詞",
    "vt": "他動詞",
    "vi": "自動詞",
    "aux-v": "助動詞",
    # 形容詞類
    "adj-i": "い形容詞",
    "adj-ix": "い形容詞",
    "adj-na": "な形容詞",
    "adj-no": "の形容詞",
    "adj-t": "たる形容詞",
    "adj-nari": "なり形容詞（文語）",
    "adj-f": "連體修飾語",
    "adj-pn": "連體詞",
    # 其他詞類
    "adv": "副詞",
    "adv-to": "と副詞",
    "conj": "連詞",
    "int": "感嘆詞",
    "prt": "助詞",
    "pref": "接頭辭",
    "suf": "接尾辭",
    "exp": "慣用表現",
}

NEEDS_REFINEMENT_CODES = {"v1", "v1-s"}

SCHEMA_KEYS = [
    "id",
    "word",
    "word_ruby",
    "reading",
    "furigana",
    "levels",
    "pos",
    "pos_zh",
    "meaning_zh",
    "core_nuance",
    "collocations",
    "confusables",
    "example_ja",
    "example_ja_ruby",
    "example_zh",
    "audio_word_url",
    "audio_example_url",
]

RUBY_TAG_RE = re.compile(r"\[([^\]]*)\]")
RUBY_STRIP_RE = re.compile(r"\[[^\]]*\]")
HTML_RUBY_RE = re.compile(r"</?(?:ruby|rt|rp)\b", re.IGNORECASE)
# 振假名 [...] 內容僅允許平假名、片假名與長音符（含 ゔ / ヴ / ヶ / ヵ）
RUBY_READING_RE = re.compile(r"^[\u3041-\u3096\u30a1-\u30f6\u30fc]+$")


class DailyQuotaExceeded(RuntimeError):
    """自訂例外：遇每日配額上限（429 RPD）時立即存檔中止。"""


def strip_ruby(text: str) -> str:
    """移除半形方括號振假名標記 [...]，保留所有合法日文字元與全形標點（如「」『』【】）。"""
    return RUBY_STRIP_RE.sub("", text or "")


def has_unbalanced_brackets(text: str) -> bool:
    """檢查半形方括號 [...] 是否不成對或巢狀。"""
    depth = 0
    for ch in text:
        if ch == "[":
            depth += 1
            if depth > 1:
                return True
        elif ch == "]":
            depth -= 1
            if depth < 0:
                return True
    return depth != 0


def validate_ruby_syntax(item_id: str, field_name: str, ruby_text: str) -> None:
    """驗證振假名欄位本身不含 HTML 標籤、方括號成對且 [...] 內皆為假名／長音符。"""
    if not ruby_text:
        raise ValueError(f"id={item_id} 缺少 {field_name}")
    if HTML_RUBY_RE.search(ruby_text):
        raise ValueError(
            f"id={item_id} 的 {field_name} 不可包含 HTML ruby 標籤：{field_name}={ruby_text!r}"
        )
    if has_unbalanced_brackets(ruby_text):
        raise ValueError(
            f"id={item_id} 的 {field_name} 方括號不成對或巢狀：{field_name}={ruby_text!r}"
        )
    for reading in RUBY_TAG_RE.findall(ruby_text):
        if not RUBY_READING_RE.match(reading):
            raise ValueError(
                f"id={item_id} 的 {field_name} 含非法振假名標記 [{reading}]"
                f"（只允許平假名／片假名／長音符）：{field_name}={ruby_text!r}"
            )


def validate_ruby_pair(
    item_id: str,
    plain_name: str,
    plain_text: str,
    ruby_name: str,
    ruby_text: str,
) -> None:
    """驗證振假名標記欄位格式，並確認去括號後與骨架原字完全一致。"""
    validate_ruby_syntax(item_id, ruby_name, ruby_text)
    stripped = strip_ruby(ruby_text)
    if stripped != plain_text:
        raise ValueError(
            f"id={item_id} 的 {ruby_name} 去括號後與 {plain_name} 不一致："
            f"{plain_name}={plain_text!r}, {ruby_name}={ruby_text!r}, stripped={stripped!r}"
        )


def convert_pos_to_zh(raw_pos: str) -> tuple[str, bool]:
    """回傳 (中文詞性字串, 是否需要交由 Gemini 細分／補齊)。"""
    raw = (raw_pos or "").strip()
    if not raw:
        return ("", True)

    codes = [p.strip() for p in re.split(r"[;,]+", raw) if p.strip()]
    if not codes:
        return ("", True)

    labels: list[str] = []
    needs_refinement = False

    for code in codes:
        if code in NEEDS_REFINEMENT_CODES:
            needs_refinement = True
        mapped = POS_ZH_MAP.get(code)
        if not mapped:
            needs_refinement = True
            continue
        if mapped not in labels:
            labels.append(mapped)

    if not labels:
        return ("", True)
    return ("・".join(labels), needs_refinement)


def build_response_schema(types: Any) -> Any:
    """使用 google-genai types.Schema 建立 Structured Outputs 結構定義。

    Single Source of Truth：LLM 僅輸出 example_ja_ruby 與 collocations[].ja_ruby，
    不輸出 example_ja 與 collocations[].ja（改由 Python 以 strip_ruby() 產生）。
    """
    collocation_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "ja_ruby": types.Schema(type=types.Type.STRING),
            "zh": types.Schema(type=types.Type.STRING),
        },
        required=["ja_ruby", "zh"],
        property_ordering=["ja_ruby", "zh"],
    )

    entry_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "id": types.Schema(type=types.Type.STRING),
            "pos_zh": types.Schema(type=types.Type.STRING),
            "word_ruby": types.Schema(type=types.Type.STRING),
            "meaning_zh": types.Schema(type=types.Type.STRING),
            "core_nuance": types.Schema(type=types.Type.STRING),
            "collocations": types.Schema(
                type=types.Type.ARRAY,
                items=collocation_schema,
                min_items=1,
                max_items=3,
            ),
            "confusables": types.Schema(type=types.Type.STRING, nullable=True),
            "example_ja_ruby": types.Schema(type=types.Type.STRING),
            "example_zh": types.Schema(type=types.Type.STRING),
        },
        required=[
            "id",
            "pos_zh",
            "word_ruby",
            "meaning_zh",
            "core_nuance",
            "collocations",
            "confusables",
            "example_ja_ruby",
            "example_zh",
        ],
        property_ordering=[
            "id",
            "pos_zh",
            "word_ruby",
            "meaning_zh",
            "core_nuance",
            "collocations",
            "confusables",
            "example_ja_ruby",
            "example_zh",
        ],
    )

    return types.Schema(
        type=types.Type.ARRAY,
        items=entry_schema,
    )


def load_dotenv_and_client():
    """延遲載入外部套件，讓 --help、py_compile 與離線測試在無金鑰環境也能執行。"""
    try:
        from dotenv import load_dotenv
    except ImportError as exc:
        raise SystemExit(
            "缺少 python-dotenv 套件，請先執行：pip install google-genai python-dotenv"
        ) from exc

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise SystemExit(
            "缺少 google-genai 套件，請先執行：pip install google-genai python-dotenv"
        ) from exc

    env_path = ROOT_DIR / ".env"
    load_dotenv(dotenv_path=env_path)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "YOUR_KEY_HERE":
        raise SystemExit(
            "找不到有效的 GEMINI_API_KEY。請確認專案根目錄的 .env 已填入正確金鑰。"
        )

    client = genai.Client(api_key=api_key)
    return client, types


def load_json_list(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"檔案格式錯誤（預期為 JSON Array）：{path}")
    return data


def atomic_write_json(path: Path, data: list[dict[str, Any]]) -> None:
    """使用同目錄暫存檔 + os.replace 進行原子寫入，避免中斷造成檔案損毀。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            json.dump(data, tmp_file, ensure_ascii=False, indent=2)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def derive_failed_path(output_path: Path) -> Path:
    return output_path.with_name(f"{output_path.stem}_failed.json")


def build_prompt(
    batch: list[dict[str, Any]],
    retry_hints: dict[str, str] | None = None,
) -> str:
    payload = []
    for item in batch:
        pos_zh_hint, needs_refine = convert_pos_to_zh(item.get("pos", ""))
        entry: dict[str, Any] = {
            "id": item["id"],
            "word": item["word"],
            "reading": item["reading"],
            "pos": item.get("pos", ""),
            "pos_zh_hint": pos_zh_hint,
            "needs_pos_refinement": needs_refine,
        }
        if retry_hints and item["id"] in retry_hints:
            entry["previous_error_must_fix"] = retry_hints[item["id"]]
        payload.append(entry)
    payload_json = json.dumps(payload, ensure_ascii=False, indent=2)

    return f"""你是專業的日語教材編輯，熟悉臺灣繁體中文用語與日語語法。
請為以下 JLPT 單字補齊學習欄位，並嚴格回傳符合 Schema 的 JSON Array（不要包含 Markdown 圍欄或任何多餘文字）。

【振假名標記規則（非常重要，禁止輸出 HTML <ruby> 標籤）】
- 統一採用「漢字[かな]」格式：只在漢字（或熟語）後面加上 [ひらがな]。
- 方括號 `[...]` 內只准填寫平假名、片假名或長音符（`ぁ-んァ-ヶー`），嚴禁放入漢字、英文、數字或空白。
- 送假名（送り仮名）必須放在中括號外面，讓假名精準對齊漢字上方。
  正確範例：
  - "悪化[あっか]"
  - "仰[あお]ぐ"
  - "夜空[よぞら]を見上[みあ]げて満月[まんげつ]を仰[あお]いだ。"
  - "今日[きょう]"
  - 嚴禁重複漢字或把整詞讀音塞到字尾（錯誤範例："営[営]む[いとなむ]"、"幾多[いくた]の"；正確範例："営[いとな]む"、"幾多[いくた]"）。
- 純平假名或片假名單字（如 "やっぱり"、"アンケート"）維持原樣，不加中括號。
- `word_ruby` 移除所有 "[...]" 後必須與輸入的 `word` 完全一致。

【單一資料來源與標點規則】
- 不要輸出 `example_ja` 或 `collocations[].ja`（程式會自動從 `example_ja_ruby` 與 `collocations[].ja_ruby` 去除振假名產生）。
- 所有說明與翻譯文字內**禁止使用半形雙引號 `"`**，需要引號時一律改用全形「」或『』。

【詞性／自他性／搭配詞／字體硬規則（非常重要）】
- `example_ja_ruby` 與每一筆 `collocations[].ja_ruby` **必須嚴格維持詞條本身的詞性、自他性與活用形**，禁止換成對應的他動詞或自動詞（例如詞條為自動詞「赤らむ」，就必須用「頬が赤らむ／赤らんだ／赤らみながら」，嚴禁寫成他動詞「顔を赤らめる／赤らめた」）。
- 若輸入項目附有 `previous_error_must_fix`，務必優先修正該錯誤！
- `collocations` 必須是**精簡自然的高頻短搭配**（例如「星を仰ぐ」「師と仰ぐ」），避免寫成過長的完整子句。
- 所有繁體中文欄位（pos_zh、meaning_zh、core_nuance、example_zh、collocations[].zh、confusables）一律使用**臺灣繁體中文**，嚴禁混入簡體字或日文新字體（如 `頼`、`黒`、`発`、`証`、`観`、`駅`、`図` 等，必須寫成 `賴`、`黑`、`發`、`證`、`觀`、`站`／`驛`、`圖`）。

【每筆輸出欄位（固定鍵名）】
1. "id"：必須與輸入完全一致，不可修改或遺漏。
2. "pos_zh"：繁體中文詞性（如：名詞、五段動詞、上一段動詞、下一段動詞、サ變動詞、カ變動詞、自動詞、他動詞、い形容詞、な形容詞、副詞、連詞、感嘆詞、接頭辭、接尾辭）。
   - 若 needs_pos_refinement 為 true（例如缺漏或標為「一段動詞」），務必補齊或細分為正確的「上一段動詞」／「下一段動詞」。
   - 若 needs_pos_refinement 為 false，可直接沿用 pos_zh_hint。
3. "word_ruby"：word 的「漢字[かな]」振假名標記版本。
4. "meaning_zh"：列出現代常用義（臺灣繁體中文），最常見的主義必須排在第 1 個（簡潔精準）。
5. "core_nuance"：極簡 1 句（約 15～35 字，臺灣繁體中文），說明使用情境、語感、語體（書面／口語／褒貶）或常見主詞與對象。
6. "collocations"：長度為 1～3 的陣列（依實際常用度彈性決定數量）。每筆物件只含：
   {{ "ja_ruby": "悪化[あっか]を招[まね]く", "zh": "導致惡化" }}
7. "confusables"：易混淆字簡短臺灣繁體中文提示（1～2 句內）；若無明顯易混淆字請填 null（不可填 "無" 或空字串）。
8. "example_ja_ruby"：1 則自然常用的日文例句（含 `漢字[かな]` 標記），偏好「日常對話、新聞報導、商務職場」語境。
   - 必須對應 meaning_zh 的第 1 個最常見主義，禁止選用冷門或偏僻義（例如「悪」不要寫竹筍澀味「アク」）。
   - 保留日本新字體漢字。
9. "example_zh"：上述例句的自然臺灣繁體中文翻譯。

【嚴格要求】
- 不可輸出 pitch_accent、example_reading、example_ja 或 collocations[].ja。
- 輸出陣列長度必須等於 {len(batch)}。

輸入單字：
{payload_json}
"""


def extract_json_array(text: str) -> list[dict[str, Any]]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if not match:
            raise
        parsed = json.loads(match.group(0))

    if not isinstance(parsed, list):
        raise ValueError("模型回傳結果不是 JSON Array")
    return parsed


def is_daily_quota_error(exc: Exception) -> bool:
    """判斷是否為每日配額上限（RPD / daily quota 429）。"""
    msg = str(exc).lower()
    is_429 = "429" in msg or "resource_exhausted" in msg or "quota" in msg
    if not is_429:
        return False
    daily_markers = [
        "per day",
        "perday",
        "daily",
        "rpd",
        "requests per day",
        "generaterequestsperday",
        "quota exceeded for metric",
    ]
    return any(marker in msg for marker in daily_markers)


def is_transient_api_error(exc: Exception) -> bool:
    """判斷是否為 503/500/逾時/網路/每分鐘 429 等可退避重試的 API 暫時性錯誤。"""
    msg = str(exc).lower()
    transient_markers = [
        "429",
        "500",
        "502",
        "503",
        "504",
        "unavailable",
        "timeout",
        "timed out",
        "rate limit",
        "resource_exhausted",
        "overloaded",
        "connection",
        "internal",
    ]
    return any(marker in msg for marker in transient_markers)


def normalize_collocations(raw: Any, item_id: str) -> list[dict[str, str]]:
    """單一資料來源：由 collocations[].ja_ruby 自動計算出 ja。"""
    if not isinstance(raw, list):
        raise ValueError(f"id={item_id} 的 collocations 必須為陣列")

    out: list[dict[str, str]] = []
    for c_idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            continue
        ja_ruby = str(entry.get("ja_ruby") or "").strip()
        zh = str(entry.get("zh") or "").strip()
        if not ja_ruby or not zh:
            continue
        validate_ruby_syntax(item_id, f"collocations[{c_idx}].ja_ruby", ja_ruby)
        ja = strip_ruby(ja_ruby).strip()
        if not ja:
            raise ValueError(
                f"id={item_id} 的 collocations[{c_idx}].ja_ruby 去括號後為空：{ja_ruby!r}"
            )
        out.append({"ja": ja, "ja_ruby": ja_ruby, "zh": zh})
        if len(out) >= 3:
            break

    if not out:
        raise ValueError(f"id={item_id} 至少需要 1 個有效 collocation 物件（ja_ruby / zh）")
    return out


def normalize_enriched_entry(
    skeleton: dict[str, Any], enriched: dict[str, Any]
) -> dict[str, Any]:
    """將模型輸出轉成固定 17 欄位 Schema；example_ja 與 collocations[].ja 由 *_ruby 自動算出。"""
    item_id = skeleton["id"]
    word = skeleton["word"]
    pos_raw = skeleton.get("pos") or ""
    pos_zh_hint, needs_refine = convert_pos_to_zh(pos_raw)
    llm_pos_zh = str(enriched.get("pos_zh") or "").strip()

    # 若骨架代碼已明確無歧義，優先採用確定性對照結果；否則採用模型細分／補齊結果
    if not needs_refine and pos_zh_hint:
        pos_zh = pos_zh_hint
    else:
        pos_zh = llm_pos_zh or pos_zh_hint

    if not pos_zh:
        raise ValueError(f"id={item_id} 缺少 pos_zh")

    word_ruby = str(enriched.get("word_ruby") or "").strip()
    validate_ruby_pair(item_id, "word", word, "word_ruby", word_ruby)

    meaning_zh = str(enriched.get("meaning_zh") or "").strip()
    core_nuance = str(enriched.get("core_nuance") or "").strip()
    example_ja_ruby = str(enriched.get("example_ja_ruby") or "").strip()
    example_zh = str(enriched.get("example_zh") or "").strip()

    if not meaning_zh or not core_nuance or not example_ja_ruby or not example_zh:
        raise ValueError(
            f"id={item_id} 缺少必要欄位（meaning_zh / core_nuance / example_ja_ruby / example_zh）"
            f"：example_ja_ruby={example_ja_ruby!r}"
        )

    validate_ruby_syntax(item_id, "example_ja_ruby", example_ja_ruby)
    example_ja = strip_ruby(example_ja_ruby).strip()
    if not example_ja:
        raise ValueError(
            f"id={item_id} 的 example_ja_ruby 去括號後為空：{example_ja_ruby!r}"
        )

    collocations = normalize_collocations(enriched.get("collocations"), item_id)
    reading = str(skeleton.get("reading") or "")

    # 活用硬檢查：example_ja 與每一筆 collocations[].ja 都必須包含詞條合法活用形
    ex_check = find_valid_target_forms(example_ja, word, pos_raw, reading)
    if not ex_check["valid"]:
        raise ValueError(
            f"id={item_id} ({word}, pos={pos_raw}) 的 example_ja 活用檢查失敗：{ex_check['reason']}；"
            f"example_ja={example_ja!r}"
        )

    for c_idx, c in enumerate(collocations):
        c_check = find_valid_target_forms(c["ja"], word, pos_raw, reading)
        if not c_check["valid"]:
            raise ValueError(
                f"id={item_id} ({word}, pos={pos_raw}) 的 collocations[{c_idx}].ja 活用檢查失敗：{c_check['reason']}；"
                f"ja={c['ja']!r}"
            )

    raw_confusables = enriched.get("confusables")
    confusables: str | None
    if raw_confusables is None:
        confusables = None
    else:
        conf_text = str(raw_confusables).strip()
        if not conf_text or conf_text.lower() in {"null", "none", "無", "なし", "n/a"}:
            confusables = None
        else:
            confusables = conf_text

    return {
        "id": item_id,
        "word": word,
        "word_ruby": word_ruby,
        "reading": skeleton["reading"],
        "furigana": skeleton.get("furigana") or skeleton["reading"],
        "levels": skeleton.get("levels") or ["N1"],
        "pos": pos_raw,
        "pos_zh": pos_zh,
        "meaning_zh": meaning_zh,
        "core_nuance": core_nuance,
        "collocations": collocations,
        "confusables": confusables,
        "example_ja": example_ja,
        "example_ja_ruby": example_ja_ruby,
        "example_zh": example_zh,
        "audio_word_url": skeleton.get("audio_word_url", None),
        "audio_example_url": skeleton.get("audio_example_url", None),
    }


def make_gemini_caller(client: Any, types: Any, model_name: str) -> Callable[..., str]:
    """建立使用 Structured Outputs（types.Schema）的 Gemini API 呼叫函式。"""
    response_schema = build_response_schema(types)

    def _call(batch: list[dict[str, Any]], retry_hints: dict[str, str] | None = None) -> str:
        prompt = build_prompt(batch, retry_hints=retry_hints)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.3,
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=config,
        )
        return response.text or ""

    return _call


def _call_with_optional_hints(
    call_fn: Callable[..., str],
    chunk: list[dict[str, Any]],
    retry_hints: dict[str, str] | None,
) -> str:
    """相容只接受單一 batch 參數的測試 mock 函式。"""
    if not retry_hints:
        return call_fn(chunk)
    try:
        return call_fn(chunk, retry_hints)
    except TypeError:
        return call_fn(chunk)


def invoke_with_api_retry(
    call_fn: Callable[..., str],
    chunk: list[dict[str, Any]],
    sleep_fn: Callable[[float], None] = time.sleep,
    retry_hints: dict[str, str] | None = None,
) -> str:
    """只針對 API 連線／503／500／逾時／RPM 429 進行退避重試，與格式錯誤分開計數。"""
    last_error: Exception | None = None
    for attempt in range(1, API_MAX_RETRIES + 1):
        try:
            return _call_with_optional_hints(call_fn, chunk, retry_hints)
        except DailyQuotaExceeded:
            raise
        except Exception as exc:
            last_error = exc
            if is_daily_quota_error(exc):
                raise DailyQuotaExceeded(str(exc)) from exc
            if not is_transient_api_error(exc) or attempt >= API_MAX_RETRIES:
                raise
            wait_sec = API_RETRY_BACKOFF_SECONDS[
                min(attempt - 1, len(API_RETRY_BACKOFF_SECONDS) - 1)
            ]
            print(
                f"  [API 重試 {attempt}/{API_MAX_RETRIES}] 暫時性錯誤：{exc}，等待 {wait_sec:.0f} 秒後重試...",
                file=sys.stderr,
            )
            sleep_fn(wait_sec)
    raise RuntimeError(f"API 呼叫失敗：{last_error}")


def process_chunk(
    chunk: list[dict[str, Any]],
    call_fn: Callable[..., str],
    on_success: Callable[[list[dict[str, Any]]], None],
    on_failed: Callable[[dict[str, Any], str], None],
    sleep_fn: Callable[[float], None] = time.sleep,
    format_attempt: int = 0,
    depth: int = 0,
    retry_hints: dict[str, str] | None = None,
) -> tuple[int, int]:
    """處理一批單字：支援逐筆驗證部分存檔、JSON 損毀自動切半遞迴、單筆失敗寫入 failed。

    回傳 (成功筆數, 失敗跳過筆數)。
    """
    if not chunk:
        return (0, 0)

    indent = "  " * depth
    label = f"{chunk[0]['word']}" if len(chunk) == 1 else f"{chunk[0]['word']} ... {chunk[-1]['word']}"
    print(f"{indent}送出 {len(chunk)} 筆（{label}）...")

    raw_text = invoke_with_api_retry(call_fn, chunk, sleep_fn=sleep_fn, retry_hints=retry_hints)

    # 1. 解析 JSON Array；若損毀且筆數 > 1，立刻對半拆分遞迴
    try:
        items = extract_json_array(raw_text)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"{indent}  [JSON 解析失敗] {exc}", file=sys.stderr)
        if len(chunk) > 1:
            mid = (len(chunk) + 1) // 2
            print(
                f"{indent}  自動對半拆分：{len(chunk)} 筆 -> {mid} + {len(chunk) - mid} 筆",
                file=sys.stderr,
            )
            sleep_fn(SUB_BATCH_SLEEP_SECONDS)
            ok1, f1 = process_chunk(
                chunk[:mid], call_fn, on_success, on_failed, sleep_fn, 0, depth + 1, retry_hints
            )
            sleep_fn(SUB_BATCH_SLEEP_SECONDS)
            ok2, f2 = process_chunk(
                chunk[mid:], call_fn, on_success, on_failed, sleep_fn, 0, depth + 1, retry_hints
            )
            return (ok1 + ok2, f1 + f2)

        if format_attempt < FORMAT_MAX_RETRIES:
            print(
                f"{indent}  [單筆格式重試 {format_attempt + 1}/{FORMAT_MAX_RETRIES}] {chunk[0]['word']} ({chunk[0]['id']})",
                file=sys.stderr,
            )
            sleep_fn(SUB_BATCH_SLEEP_SECONDS)
            next_hints = {chunk[0]["id"]: f"JSON 解析失敗：{exc}"}
            return process_chunk(
                chunk, call_fn, on_success, on_failed, sleep_fn, format_attempt + 1, depth, next_hints
            )

        on_failed(chunk[0], f"JSON 解析失敗（已重試 {FORMAT_MAX_RETRIES} 次）：{exc}")
        return (0, 1)

    # 2. 逐筆驗證（Partial Save：合法單字立刻存檔，不被壞字拖累）
    chunk_ids = {item["id"] for item in chunk}
    raw_by_id: dict[str, dict[str, Any]] = {}
    for obj in items:
        if isinstance(obj, dict) and obj.get("id") in chunk_ids:
            raw_by_id[obj["id"]] = obj

    ok_items: list[dict[str, Any]] = []
    retry_items: list[tuple[dict[str, Any], str]] = []

    for skel in chunk:
        raw_obj = raw_by_id.get(skel["id"])
        if raw_obj is None:
            retry_items.append((skel, "模型漏回傳該筆 id"))
            continue
        try:
            normalized = normalize_enriched_entry(skel, raw_obj)
            ok_items.append(normalized)
        except ValueError as exc:
            print(f"{indent}  [單筆驗證失敗] {exc}", file=sys.stderr)
            retry_items.append((skel, str(exc)))

    if ok_items:
        on_success(ok_items)

    ok_count = len(ok_items)
    fail_count = 0

    if not retry_items:
        return (ok_count, fail_count)

    # 3. 處理失敗／遺漏的子集合（將具體錯誤原因傳回重試 Prompt）
    bad_skels = [s for s, _ in retry_items]
    bad_reasons = {s["id"]: r for s, r in retry_items}

    if len(chunk) == 1:
        only_skel = bad_skels[0]
        if format_attempt < FORMAT_MAX_RETRIES:
            print(
                f"{indent}  [單筆驗證重試 {format_attempt + 1}/{FORMAT_MAX_RETRIES}] {only_skel['word']} ({only_skel['id']})",
                file=sys.stderr,
            )
            sleep_fn(SUB_BATCH_SLEEP_SECONDS)
            r_ok, r_fail = process_chunk(
                [only_skel],
                call_fn,
                on_success,
                on_failed,
                sleep_fn,
                format_attempt + 1,
                depth,
                {only_skel["id"]: bad_reasons[only_skel["id"]]},
            )
            return (ok_count + r_ok, fail_count + r_fail)

        on_failed(only_skel, bad_reasons[only_skel["id"]])
        return (ok_count, fail_count + 1)

    if len(bad_skels) == len(chunk) and len(chunk) > 1:
        mid = (len(chunk) + 1) // 2
        print(
            f"{indent}  整批驗證／回傳異常，自動對半拆分：{len(chunk)} 筆 -> {mid} + {len(chunk) - mid} 筆",
            file=sys.stderr,
        )
        sleep_fn(SUB_BATCH_SLEEP_SECONDS)
        ok1, f1 = process_chunk(
            bad_skels[:mid], call_fn, on_success, on_failed, sleep_fn, 0, depth + 1, bad_reasons
        )
        sleep_fn(SUB_BATCH_SLEEP_SECONDS)
        ok2, f2 = process_chunk(
            bad_skels[mid:], call_fn, on_success, on_failed, sleep_fn, 0, depth + 1, bad_reasons
        )
        return (ok_count + ok1 + ok2, fail_count + f1 + f2)

    # 部分成功（例如 14 筆成功、1 筆失敗）：只針對失敗的那幾筆獨立重試並附上錯誤提示
    print(
        f"{indent}  已保留存檔 {ok_count} 筆，僅對失敗／遺漏的 {len(bad_skels)} 筆進行重試...",
        file=sys.stderr,
    )
    sleep_fn(SUB_BATCH_SLEEP_SECONDS)
    if len(bad_skels) > 1:
        r_ok, r_fail = process_chunk(
            bad_skels, call_fn, on_success, on_failed, sleep_fn, 0, depth + 1, bad_reasons
        )
    else:
        r_ok, r_fail = process_chunk(
            bad_skels, call_fn, on_success, on_failed, sleep_fn, 1, depth + 1, bad_reasons
        )
    return (ok_count + r_ok, fail_count + r_fail)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="使用 Gemini API 離線批次補料 JLPT 單字資料（支援斷點續傳與自動切半）"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help=f"骨架 JSON 路徑（預設：{DEFAULT_INPUT}）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"輸出 JSON 路徑（預設：{DEFAULT_OUTPUT}）",
    )
    parser.add_argument(
        "--failed",
        type=Path,
        default=None,
        help="失敗單字紀錄檔路徑（預設：<output_stem>_failed.json，如 data/n1_failed.json）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="本次最多處理筆數（例如 --limit 15 只跑前 1 批試跑驗收）",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
        help=f"每批送出的單字數（預設：{BATCH_SIZE}）",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=MODEL_NAME,
        help=f"Gemini 模型名稱（預設：{MODEL_NAME}，遇長期 503 可切換其他免費層型號）",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.batch_size <= 0:
        print("--batch-size 必須為正整數。", file=sys.stderr)
        return 1
    batch_size = args.batch_size
    model_name = args.model.strip() or MODEL_NAME
    failed_path = args.failed or derive_failed_path(args.output)

    if not args.input.exists():
        print(f"找不到輸入檔：{args.input}", file=sys.stderr)
        print("請先執行 python scripts/build_skeleton.py --level N1", file=sys.stderr)
        return 1

    skeleton_items = load_json_list(args.input)
    existing_items = load_json_list(args.output)
    existing_by_id: dict[str, dict[str, Any]] = {
        item["id"]: item for item in existing_items if isinstance(item, dict) and "id" in item
    }

    failed_items = load_json_list(failed_path)
    failed_by_id: dict[str, dict[str, Any]] = {
        item["id"]: item for item in failed_items if isinstance(item, dict) and "id" in item
    }

    pending_items = [item for item in skeleton_items if item["id"] not in existing_by_id]

    if args.limit is not None:
        if args.limit <= 0:
            print("--limit 必須為正整數。", file=sys.stderr)
            return 1
        pending_items = pending_items[: args.limit]

    print(
        f"模型：{model_name} | 每批：{batch_size} 字 | 間隔：{SLEEP_SECONDS} 秒 | "
        f"API 退避：{API_RETRY_BACKOFF_SECONDS}"
    )
    print(
        f"骨架總數：{len(skeleton_items)} | 已完成：{len(existing_by_id)} | "
        f"本次待處理：{len(pending_items)} | 失敗紀錄檔：{failed_path.name}"
    )

    if not pending_items:
        print("沒有需要補料的單字，全部已完成。")
        return 0

    client, types = load_dotenv_and_client()
    call_fn = make_gemini_caller(client, types, model_name)
    skeleton_order = {item["id"]: idx for idx, item in enumerate(skeleton_items)}

    def save_progress() -> None:
        ordered = sorted(
            existing_by_id.values(),
            key=lambda x: skeleton_order.get(x["id"], 10**9),
        )
        atomic_write_json(args.output, ordered)

    def save_failed() -> None:
        ordered = sorted(
            failed_by_id.values(),
            key=lambda x: skeleton_order.get(x["id"], 10**9),
        )
        atomic_write_json(failed_path, ordered)

    def on_success(items: list[dict[str, Any]]) -> None:
        resolved_any = False
        for item in items:
            existing_by_id[item["id"]] = item
            if item["id"] in failed_by_id:
                del failed_by_id[item["id"]]
                resolved_any = True
        save_progress()
        if resolved_any:
            save_failed()
        print(
            f"  已安全存檔 +{len(items)} 筆 -> {args.output.name}"
            f"（累計完成 {len(existing_by_id)}/{len(skeleton_items)}）"
        )

    def on_failed(skel: dict[str, Any], reason: str) -> None:
        failed_by_id[skel["id"]] = {
            "id": skel["id"],
            "word": skel["word"],
            "reading": skel.get("reading", ""),
            "error": reason,
        }
        save_failed()
        print(
            f"  [已記錄失敗並跳過] {skel['word']} ({skel['id']}) -> {failed_path.name}：{reason}",
            file=sys.stderr,
        )

    total_batches = (len(pending_items) + batch_size - 1) // batch_size
    succeeded_now = 0
    failed_now = 0

    try:
        for batch_idx in range(total_batches):
            start = batch_idx * batch_size
            batch = pending_items[start : start + batch_size]
            print(f"[{batch_idx + 1}/{total_batches}] 處理第 {start + 1}～{start + len(batch)} 筆...")

            ok_n, fail_n = process_chunk(
                batch,
                call_fn=call_fn,
                on_success=on_success,
                on_failed=on_failed,
                sleep_fn=time.sleep,
            )
            succeeded_now += ok_n
            failed_now += fail_n

            if batch_idx + 1 < total_batches:
                time.sleep(SLEEP_SECONDS)

    except DailyQuotaExceeded as exc:
        save_progress()
        if failed_by_id:
            save_failed()
        print("\n" + "=" * 60, file=sys.stderr)
        print("【每日配額已達上限（429 RPD）】", file=sys.stderr)
        print(f"已完成進度已安全存檔至：{args.output}", file=sys.stderr)
        print(
            f"本次新增：{succeeded_now} 筆 | 跳過失敗：{failed_now} 筆 | "
            f"累計完成：{len(existing_by_id)}/{len(skeleton_items)} 筆",
            file=sys.stderr,
        )
        print("請於配額重置後（隔天）直接重跑相同指令，即可自動斷點續傳。", file=sys.stderr)
        print(f"原始訊息：{exc}", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        save_progress()
        if failed_by_id:
            save_failed()
        print(
            f"\n使用者手動中斷，已保存進度（累計 {len(existing_by_id)}/{len(skeleton_items)} 筆，跳過 {failed_now} 筆）。重跑可續傳。",
            file=sys.stderr,
        )
        return 130
    except Exception as exc:
        save_progress()
        if failed_by_id:
            save_failed()
        print(f"\n處理中斷，已保存先前完成的進度：{exc}", file=sys.stderr)
        return 1

    print(
        f"\n全部批次處理完成！本次新增 {succeeded_now} 筆、失敗跳過 {failed_now} 筆，"
        f"目前總計 {len(existing_by_id)}/{len(skeleton_items)} 筆。"
    )
    if failed_by_id:
        print(f"有 {len(failed_by_id)} 筆待人工檢視或重跑：{failed_path}")
    print(f"建議下一步執行驗證：python scripts/validate_data.py --input {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
