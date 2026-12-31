#!/usr/bin/env python3
"""
build_skeleton.py — 合併開源 JLPT 單字資料集產出骨架 JSON（僅使用 Python 標準函式庫）。

資料來源（位於 raw_sources/）：
1. 主骨架：OpenJLPT（raw_sources/OpenJLPT/data/csv/vocab-n{1..5}.csv，CC BY-SA 4.0）
2. 跨級別比對：open-anki-jlpt-decks（raw_sources/open-anki-jlpt-decks/src/n{1..5}.csv）
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "raw_sources"
DATA_DIR = ROOT_DIR / "data"

LEVEL_ORDER = ["N5", "N4", "N3", "N2", "N1"]
LEVEL_RANK = {lv: i for i, lv in enumerate(LEVEL_ORDER)}

REPOS = {
    "OpenJLPT": "https://github.com/evanclan/OpenJLPT.git",
    "open-anki-jlpt-decks": "https://github.com/jamsinclair/open-anki-jlpt-decks.git",
}

SPACE_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """全半形正規化並移除所有空白（僅用於比對 key，不改寫輸出欄位）。"""
    normalized = unicodedata.normalize("NFKC", text or "")
    return SPACE_RE.sub("", normalized).strip()


def kata_to_hira(text: str) -> str:
    """將片假名轉為平假名（僅用於跨級別讀音比對 key）。"""
    out = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def make_match_key(word: str, reading: str) -> tuple[str, str]:
    return (normalize_text(word), kata_to_hira(normalize_text(reading)))


def ensure_repos(download: bool) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in REPOS.items():
        dest = RAW_DIR / name
        if dest.exists():
            continue
        if not download:
            raise FileNotFoundError(
                f"找不到資料集目錄：{dest}。\n請先將倉庫下載至 raw_sources/，或加上 --download 參數自動執行 git clone。"
            )
        print(f"正在下載 {name} ...")
        subprocess.run(
            ["git", "clone", "--depth", "1", url, str(dest)],
            check=True,
        )


def load_open_anki_levels() -> dict[tuple[str, str], set[str]]:
    """讀取 open-anki-jlpt-decks N1～N5 CSV，建立 (word, reading) -> set(levels) 對照表。"""
    anki_dir = RAW_DIR / "open-anki-jlpt-decks" / "src"
    mapping: dict[tuple[str, str], set[str]] = {}

    for lv in LEVEL_ORDER:
        csv_path = anki_dir / f"{lv.lower()}.csv"
        if not csv_path.exists():
            print(f"[警告] 找不到跨級別比對檔：{csv_path}", file=sys.stderr)
            continue
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                word = (row.get("expression") or "").strip()
                reading = (row.get("reading") or "").strip()
                if not word or not reading:
                    continue
                key = make_match_key(word, reading)
                mapping.setdefault(key, set()).add(lv)
    return mapping


def format_pos(raw_pos: str) -> str:
    """整理 OpenJLPT CSV 的詞性欄位，去除多餘空白。"""
    if not raw_pos:
        return ""
    parts = [p.strip() for p in re.split(r"[;,]+", raw_pos) if p.strip()]
    return ", ".join(parts)


def build_skeleton(level: str, output_path: Path) -> dict[str, Any]:
    level = level.upper()
    if level not in LEVEL_RANK:
        raise ValueError(f"不支援的級別：{level}（支援：{', '.join(LEVEL_ORDER)}）")

    vocab_csv = RAW_DIR / "OpenJLPT" / "data" / "csv" / f"vocab-{level.lower()}.csv"
    if not vocab_csv.exists():
        raise FileNotFoundError(f"找不到 OpenJLPT 主骨架檔：{vocab_csv}")

    anki_levels = load_open_anki_levels()

    items: list[dict[str, Any]] = []
    cross_level_count = 0
    seen_ids: set[str] = set()

    with vocab_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            item_id = (row.get("id") or "").strip()
            word = (row.get("word") or "").strip()
            reading = (row.get("reading") or "").strip()
            if not item_id or not word or not reading:
                continue
            if item_id in seen_ids:
                continue
            seen_ids.add(item_id)

            key = make_match_key(word, reading)

            # 合併跨級別標籤（永遠包含主骨架級別，依 N5 -> N1 排序）
            matched_levels = set(anki_levels.get(key, set()))
            matched_levels.add(level)
            levels = sorted(matched_levels, key=lambda lv: LEVEL_RANK.get(lv, 99))
            if len(levels) > 1:
                cross_level_count += 1

            items.append(
                {
                    "id": item_id,
                    "word": word,
                    "reading": reading,
                    "furigana": reading,
                    "levels": levels,
                    "pos": format_pos(row.get("pos") or ""),
                    "audio_word_url": None,
                    "audio_example_url": None,
                }
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)

    return {
        "level": level,
        "output": str(output_path),
        "total": len(items),
        "cross_level": cross_level_count,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="建置 JLPT 單字骨架 JSON（僅使用標準函式庫）")
    parser.add_argument(
        "--level",
        default="N1",
        choices=LEVEL_ORDER,
        help="要建置的目標級別（預設：N1）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="輸出路徑（預設：data/<level>_skeleton.json）",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="若 raw_sources/ 缺少倉庫，自動執行 git clone --depth 1 下載",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = args.output or (DATA_DIR / f"{args.level.lower()}_skeleton.json")

    try:
        ensure_repos(download=args.download)
        stats = build_skeleton(args.level, output_path)
    except Exception as exc:
        print(f"建置失敗：{exc}", file=sys.stderr)
        return 1

    total = stats["total"]
    cross_pct = (stats["cross_level"] / total * 100) if total else 0

    print("=" * 60)
    print(f"級別：{stats['level']} -> {stats['output']}")
    print(f"總筆數：{total}")
    print(f"含跨級別標記筆數：{stats['cross_level']}（{cross_pct:.1f}%）")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
