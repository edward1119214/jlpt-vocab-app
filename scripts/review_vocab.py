#!/usr/bin/env python3
"""
review_vocab.py — 第二階段低 token 消耗 AI 語意審查腳本。

用途：
- 針對已完成補料的 data/n1.json（絕不覆蓋或修改），檢查硬規則抓不到的問題：
  (a) 例句／搭配詞是否符合詞條詞性、自他性與活用；
  (b) 助詞與語感是否自然、是否與第一釋義一致；
  (c) 搭配詞是否過長／生硬；
  (d) 繁中翻譯／核心語感是否有誤譯或混用日文新字體；
  (e) 振假名 [...] 讀音是否明顯錯讀（如重箱／湯桶／音訓誤讀）。
- 支援斷點續傳、503 退避重試、429 RPD 每日上限安全存檔結束（exit code 2）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT_DIR / "data" / "n1.json"
DEFAULT_SKELETON = ROOT_DIR / "data" / "n1_skeleton.json"
DEFAULT_REPORT = ROOT_DIR / "data" / "n1_review_report.json"

BATCH_SIZE = 10
SLEEP_SECONDS = 4.0
API_MAX_RETRIES = 4
API_RETRY_BACKOFF_SECONDS = [15.0, 30.0, 60.0, 90.0]


class DailyQuotaExceeded(RuntimeError):
    """自訂例外：遇每日配額上限（429 RPD）時立即存檔中止。"""


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def atomic_write_json(path: Path, data: Any) -> None:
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


def build_report_payload(
    input_path: Path,
    model_name: str,
    items_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    ordered_items = list(items_by_id.values())
    critical_ids = [x["id"] for x in ordered_items if x.get("severity") == "critical"]
    minor_ids = [x["id"] for x in ordered_items if x.get("severity") == "minor"]
    ok_count = sum(1 for x in ordered_items if x.get("severity") == "ok" and x.get("pass"))

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "input": str(input_path),
        "model": model_name,
        "summary": {
            "total_reviewed": len(ordered_items),
            "ok": ok_count,
            "minor": len(minor_ids),
            "critical": len(critical_ids),
        },
        "critical_ids": critical_ids,
        "minor_ids": minor_ids,
        "items": ordered_items,
    }


def build_response_schema(types: Any) -> Any:
    """低輸出 token 結構化 Schema。"""
    review_item_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "id": types.Schema(type=types.Type.STRING),
            "pass": types.Schema(type=types.Type.BOOLEAN),
            "severity": types.Schema(type=types.Type.STRING, enum=["ok", "minor", "critical"]),
            "issues": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING),
            ),
            "suggested_note": types.Schema(type=types.Type.STRING, nullable=True),
        },
        required=["id", "pass", "severity", "issues", "suggested_note"],
        property_ordering=["id", "pass", "severity", "issues", "suggested_note"],
    )
    return types.Schema(type=types.Type.ARRAY, items=review_item_schema)


def build_review_prompt(batch: list[dict[str, Any]]) -> str:
    slim_payload = []
    for item in batch:
        slim_payload.append(
            {
                "id": item["id"],
                "word": item.get("word", ""),
                "word_ruby": item.get("word_ruby", ""),
                "reading": item.get("reading", ""),
                "pos": item.get("pos", ""),
                "pos_zh": item.get("pos_zh", ""),
                "meaning_zh": item.get("meaning_zh", ""),
                "core_nuance": item.get("core_nuance", ""),
                "collocations": item.get("collocations", []),
                "confusables": item.get("confusables"),
                "example_ja_ruby": item.get("example_ja_ruby", ""),
                "example_zh": item.get("example_zh", ""),
            }
        )
    payload_json = json.dumps(slim_payload, ensure_ascii=False, indent=2)

    return f"""你是嚴格的日語教材審稿編輯（臺灣繁體中文母語者）。
請審查以下 JLPT 單字資料，檢查硬規則抓不到的語意與品質問題，並嚴格回傳符合 Schema 的 JSON Array。

審查面向：
(a) 例句／搭配詞是否符合該詞條的詞性、自他性與活用（如把自動詞寫成對應他動詞，屬 critical）；
(b) 助詞與語感是否自然、是否與 meaning_zh 的第 1 釋義一致；
(c) 搭配詞是否過長（變成完整子句）或生硬不常見；
(d) 繁體中文欄位（pos_zh、meaning_zh、core_nuance、example_zh、collocations[].zh、confusables）是否有誤譯、簡體字或混用日文新字體（如 頼/黒/発/証/観/駅/図）；
(e) 振假名 [...] 讀音是否明顯錯讀（如重箱／湯桶／音訓誤讀／送假名包進括號）。

嚴重度判準：
- "ok"（pass=true）：無明顯問題，issues 回傳 []，suggested_note 回傳 null。
- "minor"（pass=true 或 false）：輕微不自然、搭配稍長、可更好但未錯義。
- "critical"（pass=false）：自他性／詞性錯誤、誤譯、明顯錯讀、例句未對應第一釋義或混入錯誤漢字。

請保持精簡以節省輸出 token；所有 issues 與 suggested_note 使用臺灣繁體中文，且禁止在字串內使用半形雙引號 "。
輸出陣列長度必須等於 {len(batch)}，且 id 必須與輸入完全一致。

待審查資料：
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
        raise ValueError("審查模型回傳結果不是 JSON Array")
    return parsed


def is_daily_quota_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    is_429 = "429" in msg or "resource_exhausted" in msg or "quota" in msg
    if not is_429:
        return False
    daily_markers = [
        "per day", "perday", "daily", "rpd",
        "requests per day", "generaterequestsperday", "quota exceeded for metric",
    ]
    return any(m in msg for m in daily_markers)


def is_transient_api_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    markers = [
        "429", "500", "502", "503", "504",
        "unavailable", "timeout", "timed out", "rate limit",
        "resource_exhausted", "overloaded", "connection", "internal",
    ]
    return any(m in msg for m in markers)


def invoke_with_api_retry(
    call_fn: Callable[[list[dict[str, Any]]], str],
    batch: list[dict[str, Any]],
    sleep_fn: Callable[[float], None] = time.sleep,
) -> str:
    last_error: Exception | None = None
    for attempt in range(1, API_MAX_RETRIES + 1):
        try:
            return call_fn(batch)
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


def normalize_review_item(expected_id: str, obj: dict[str, Any]) -> dict[str, Any]:
    severity = str(obj.get("severity") or "minor").strip().lower()
    if severity not in {"ok", "minor", "critical"}:
        severity = "minor"

    passed = bool(obj.get("pass"))
    if severity == "critical":
        passed = False

    raw_issues = obj.get("issues")
    issues = [str(x).strip() for x in raw_issues if str(x).strip()] if isinstance(raw_issues, list) else []

    raw_note = obj.get("suggested_note")
    suggested_note: str | None = None
    if raw_note is not None:
        note_str = str(raw_note).strip()
        if note_str and note_str.lower() not in {"null", "none"}:
            suggested_note = note_str

    return {
        "id": expected_id,
        "pass": passed,
        "severity": severity,
        "issues": issues,
        "suggested_note": suggested_note,
    }


def process_review_batch(
    batch: list[dict[str, Any]],
    call_fn: Callable[[list[dict[str, Any]]], str],
    on_results: Callable[[list[dict[str, Any]]], None],
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    raw_text = invoke_with_api_retry(call_fn, batch, sleep_fn=sleep_fn)
    parsed = extract_json_array(raw_text)

    expected_ids = {item["id"] for item in batch}
    by_id: dict[str, dict[str, Any]] = {}
    for obj in parsed:
        if isinstance(obj, dict) and obj.get("id") in expected_ids:
            by_id[obj["id"]] = obj

    results: list[dict[str, Any]] = []
    for item in batch:
        raw_obj = by_id.get(item["id"])
        if raw_obj is None:
            continue
        results.append(normalize_review_item(item["id"], raw_obj))

    if results:
        on_results(results)
    return results


def load_dotenv_and_client():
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

    load_dotenv(dotenv_path=ROOT_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "YOUR_KEY_HERE":
        raise SystemExit("找不到有效的 GEMINI_API_KEY。請確認 .env 已填入正確金鑰。")

    return genai.Client(api_key=api_key), types


def make_gemini_reviewer(client: Any, types: Any, model_name: str) -> Callable[[list[dict[str, Any]]], str]:
    response_schema = build_response_schema(types)

    def _call(batch: list[dict[str, Any]]) -> str:
        prompt = build_review_prompt(batch)
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=0.1,
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=config,
        )
        return response.text or ""

    return _call


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="第二階段低 token AI 審查 JLPT 單字資料（絕不修改來源 JSON）")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="待審查 JSON 路徑")
    parser.add_argument("--skeleton", type=Path, default=DEFAULT_SKELETON, help="參考 skeleton JSON 路徑")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="審查報告輸出路徑")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help=f"每批審查筆數（預設：{BATCH_SIZE}）")
    parser.add_argument("--limit", type=int, default=None, help="本次最多審查筆數")
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="審查用 Gemini 模型名稱（必填，或透過環境變數 REVIEW_MODEL 設定；請指定確認可用的模型）",
    )
    parser.add_argument(
        "--export-failed-ids",
        type=Path,
        default=None,
        help="另行將 critical_ids 匯出為純 id JSON 陣列檔（方便定向重跑）",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.batch_size <= 0:
        print("--batch-size 必須為正整數。", file=sys.stderr)
        return 1

    if not args.input.exists():
        print(f"找不到待審查檔案：{args.input}", file=sys.stderr)
        return 1

    model_name = (args.model or os.getenv("REVIEW_MODEL") or "").strip()
    if not model_name:
        print(
            "請以 --model <模型名稱> 明確指定要使用的審查模型（或設定環境變數 REVIEW_MODEL）。",
            file=sys.stderr,
        )
        return 1

    source_items = load_json(args.input, [])
    if not isinstance(source_items, list):
        print("來源檔案格式錯誤（預期為 JSON Array）。", file=sys.stderr)
        return 1

    # 若有 skeleton，補齊可能缺漏的 pos 資訊供審查對照（唯讀，絕不修改原檔）
    if args.skeleton.exists():
        skel_map = {s["id"]: s for s in load_json(args.skeleton, []) if isinstance(s, dict) and "id" in s}
    source_items = [
            {**item, "pos": skel_map[item["id"]].get("pos", "")}
            if (not item.get("pos") and item.get("id") in skel_map)
            else item
            for item in source_items
        ]

    existing_report = load_json(args.report, {})
    existing_list = existing_report.get("items", []) if isinstance(existing_report, dict) else []
    items_by_id: dict[str, dict[str, Any]] = {
        x["id"]: x for x in existing_list if isinstance(x, dict) and "id" in x
    }

    pending = [item for item in source_items if item.get("id") not in items_by_id]
    if args.limit is not None:
        if args.limit <= 0:
            print("--limit 必須為正整數。", file=sys.stderr)
            return 1
        pending = pending[: args.limit]

    print(
        f"審查模型：{model_name} | 每批：{args.batch_size} 字 | "
        f"來源總數：{len(source_items)} | 已審查：{len(items_by_id)} | 本次待審：{len(pending)}"
    )

    def save_report() -> dict[str, Any]:
        payload = build_report_payload(args.input, model_name, items_by_id)
        atomic_write_json(args.report, payload)
        if args.export_failed_ids:
            atomic_write_json(args.export_failed_ids, payload["critical_ids"])
        return payload

    if not pending:
        payload = save_report()
        print(f"沒有待審單字。目前摘要：{payload['summary']}")
        return 0

    client, types = load_dotenv_and_client()
    call_fn = make_gemini_reviewer(client, types, model_name)

    def on_results(batch_results: list[dict[str, Any]]) -> None:
        for r in batch_results:
            items_by_id[r["id"]] = r
        payload = save_report()
        print(
            f"  已寫回報告（累計 {payload['summary']['total_reviewed']}/{len(source_items)}："
            f"ok={payload['summary']['ok']}, minor={payload['summary']['minor']}, critical={payload['summary']['critical']}）"
        )

    total_batches = (len(pending) + args.batch_size - 1) // args.batch_size

    try:
        for idx in range(total_batches):
            start = idx * args.batch_size
            batch = pending[start : start + args.batch_size]
            print(f"[{idx + 1}/{total_batches}] 審查第 {start + 1}～{start + len(batch)} 筆...")
            process_review_batch(batch, call_fn=call_fn, on_results=on_results, sleep_fn=time.sleep)
            if idx + 1 < total_batches:
                time.sleep(SLEEP_SECONDS)
    except DailyQuotaExceeded as exc:
        payload = save_report()
        print("\n" + "=" * 60, file=sys.stderr)
        print("【每日配額已達上限（429 RPD）】", file=sys.stderr)
        print(f"審查進度已安全存檔至：{args.report}", file=sys.stderr)
        print(f"目前摘要：{payload['summary']}", file=sys.stderr)
        print("請於配額重置後重跑相同指令，即可自動斷點續傳。", file=sys.stderr)
        print(f"原始訊息：{exc}", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        save_report()
        print("\n使用者手動中斷，審查進度已保存。重跑可續傳。", file=sys.stderr)
        return 130
    except Exception as exc:
        save_report()
        print(f"\n審查中斷，已保存先前進度：{exc}", file=sys.stderr)
        return 1

    payload = save_report()
    print(f"\n審查完成！摘要：{payload['summary']}")
    if payload["critical_ids"]:
        print(f"critical_ids（共 {len(payload['critical_ids'])} 筆）：{payload['critical_ids'][:20]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
