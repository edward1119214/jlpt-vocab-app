#!/usr/bin/env python3
"""
ja_conjugation.py — 純 Python 標準函式庫的日文活用表面形驗證模組。

用途：
- 依 skeleton 的 word、pos、reading 驗證例句（example_ja）與搭配詞（collocations[].ja）
  是否包含該詞條「合法的活用表面形」。
- 嚴格區分五段動詞與一段動詞，避免如「赤らむ（v5m）」誤配到他動詞「赤らめる／赤らめた」。
"""

from __future__ import annotations

import re
from typing import Any

# 五段動詞活用表：pos -> (字典形尾字, {語尾群})
# 注意：預設不包含五段可能形（-eる），避免與對應的一段他動詞（如 赤らむ / 赤らめる）混淆！
# -e 段假定形（ば）與命令形（句尾／標點前）則明確區隔，禁止後接一段活用語尾。
GODAN_RULES: dict[str, dict[str, Any]] = {
    "v5u": {
        "dict": "う",
        "mizen": ("わ",),
        "renyo": ("い",),
        "rentai": ("う",),
        "katei": ("え",),
        "vol": ("おう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5u-s": {
        # 問う・請う・乞う
        "dict": "う",
        "mizen": ("わ",),
        "renyo": ("い",),
        "rentai": ("う",),
        "katei": ("え",),
        "vol": ("おう",),
        "onbin": ("うた", "うて", "うたり", "うたら"),
    },
    "v5k": {
        "dict": "く",
        "mizen": ("か",),
        "renyo": ("き",),
        "rentai": ("く",),
        "katei": ("け",),
        "vol": ("こう",),
        "onbin": ("いた", "いて", "いたり", "いたら"),
    },
    "v5k-s": {
        # 行く
        "dict": "く",
        "mizen": ("か",),
        "renyo": ("き",),
        "rentai": ("く",),
        "katei": ("け",),
        "vol": ("こう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5g": {
        "dict": "ぐ",
        "mizen": ("が",),
        "renyo": ("ぎ",),
        "rentai": ("ぐ",),
        "katei": ("げ",),
        "vol": ("ごう",),
        "onbin": ("いだ", "いで", "いだり", "いだら"),
    },
    "v5s": {
        "dict": "す",
        "mizen": ("さ",),
        "renyo": ("し",),
        "rentai": ("す",),
        "katei": ("せ",),
        "vol": ("そう",),
        "onbin": ("した", "して", "したり", "したら"),
    },
    "v5t": {
        "dict": "つ",
        "mizen": ("た",),
        "renyo": ("ち",),
        "rentai": ("つ",),
        "katei": ("て",),
        "vol": ("とう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5n": {
        "dict": "ぬ",
        "mizen": ("な",),
        "renyo": ("に",),
        "rentai": ("ぬ",),
        "katei": ("ね",),
        "vol": ("のう",),
        "onbin": ("んだ", "んで", "んだり", "んだら"),
    },
    "v5b": {
        "dict": "ぶ",
        "mizen": ("ば",),
        "renyo": ("び",),
        "rentai": ("ぶ",),
        "katei": ("べ",),
        "vol": ("ぼう",),
        "onbin": ("んだ", "んで", "んだり", "んだら"),
    },
    "v5m": {
        "dict": "む",
        "mizen": ("ま",),
        "renyo": ("み",),
        "rentai": ("む",),
        "katei": ("め",),
        "vol": ("もう",),
        "onbin": ("んだ", "んで", "んだり", "んだら"),
    },
    "v5r": {
        "dict": "る",
        "mizen": ("ら",),
        "renyo": ("り",),
        "rentai": ("る",),
        "katei": ("れ",),
        "vol": ("ろう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5r-i": {
        # ある
        "dict": "る",
        "mizen": ("ら",),
        "renyo": ("り",),
        "rentai": ("る",),
        "katei": ("れ",),
        "vol": ("ろう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5aru": {
        # いらっしゃる・おっしゃる・くださる・なさる・ござる
        "dict": "る",
        "mizen": ("ら",),
        "renyo": ("い", "り"),
        "rentai": ("る",),
        "katei": ("れ",),
        "vol": ("ろう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
    "v5uru": {
        "dict": "る",
        "mizen": ("ら",),
        "renyo": ("り",),
        "rentai": ("る",),
        "katei": ("れ",),
        "vol": ("ろう",),
        "onbin": ("った", "って", "ったり", "ったら"),
    },
}

# 五段動詞已然／命令形（-e）後「絕不允許」出現的一段／他動詞活用後續
ICHIDAN_FOLLOW_BLOCK = "るたてなまれさよろずぬ"

# 句尾／標點判斷（用於允許純五段命令形）
CLAUSE_END_CHARS = r"$。、，．！？!?\s」』）】〉》）—…・「"

# 一段動詞語尾
ICHIDAN_ENDINGS = (
    "る",
    "ます", "ました", "ません", "ましょう", "ませんで",
    "ない", "なか", "なく", "なけれ", "な", "ず", "ぬ", "ん",
    "たい", "たく", "たかっ", "たけれ",
    "た", "て", "たり", "たら", "てる", "ていた", "ている", "てい", "ておく", "てお",
    "られ", "させ", "よう", "れば", "ろ", "よ",
    "ながら", "すぎ", "そう", "やす", "にく", "つつ", "方",
)

# 形容詞活用語尾
ADJ_I_ENDINGS = (
    "い", "く", "かっ", "けれ", "さ", "そう", "すぎ", "げ", "み", "め", "がる", "がり", "がっ",
)

# サ行變格語尾（含 ずる / じる 文語派生）
SURU_ENDINGS = (
    "する", "した", "して", "したり", "したら", "しない", "しなか", "しなく", "しず", "せず", "せぬ", "せよ",
    "しろ", "しまう", "しよう", "し", "され", "させ", "すれ", "できる", "でき",
)

SURU_S_ENDINGS = (
    # 愛する / 察する / 称する / 害する / 化する
    "する", "した", "して", "したり", "したら", "しない", "しなか", "しなく", "しず", "せ", "さ", "し",
    "すれ", "そう", "しろ",
)

ZURU_ENDINGS = (
    # 禁ずる / 演ずる / 重んずる
    "ずる", "じた", "じて", "じたり", "じたら", "じない", "じなか", "じなく", "じず", "ぜ", "ざ", "じ",
    "ずれ", "じる",
)

KURU_FORMS_KANJI = (
    "来る", "来ます", "来ました", "来ません", "来ましょう", "来ない", "来なか", "来なく",
    "来た", "来て", "来たり", "来たら", "来られ", "来させ", "来よう", "来れば", "来い", "来",
)
KURU_FORMS_KANA = (
    "くる", "きます", "きました", "きません", "きましょう", "こない", "こなか", "こなく",
    "きた", "きて", "きたり", "きたら", "こられ", "こさせ", "こよう", "くれば", "こい",
)

POS_SPLIT_RE = re.compile(r"[;,]+")
KANJI_RE = re.compile(r"[\u4e00-\u9fff]")


def parse_pos_codes(pos: str) -> list[str]:
    if not pos:
        return []
    return [p.strip() for p in POS_SPLIT_RE.split(pos) if p.strip()]


def _build_patterns_for_base(
    base: str,
    codes: list[str],
    kind: str,
) -> list[tuple[re.Pattern[str], str, bool]]:
    """為單一表記（漢字形或純假名形）建立合法表面形 Regex 清單。

    回傳 [(compiled_pattern, rule_name, is_strict_verb)]
    """
    patterns: list[tuple[re.Pattern[str], str, bool]] = []
    if not base:
        return patterns

    esc_base = re.escape(base)
    code_set = set(codes)

    def add_regex(expr: str, rule: str, is_verb: bool = True) -> None:
        patterns.append((re.compile(expr), rule, is_verb))

    # 1. 五段動詞（嚴格防範五段 vs 一段混淆）
    for pos_code, rule in GODAN_RULES.items():
        if pos_code in code_set and base.endswith(rule["dict"]):
            stem = re.escape(base[:-1])
            # 明確合法形：辭書形、連用形（ます/ながら等）、未然形（ない/れる/せる等）、促音/撥音/イ音便、意志形
            direct_suffixes = sorted(
                set(
                    [rule["dict"]]
                    + list(rule["renyo"])
                    + list(rule["mizen"])
                    + list(rule["onbin"])
                    + list(rule["vol"])
                ),
                key=len,
                reverse=True,
            )
            add_regex(stem + "(?:" + "|".join(re.escape(s) for s in direct_suffixes) + ")", f"{pos_code}:{kind}")

            # 假定形（-eば）明確合法
            for katei in rule["katei"]:
                add_regex(stem + re.escape(katei) + "ば", f"{pos_code}-katei:{kind}")
                # 純五段命令形（僅在句尾／標點／引號前；嚴格排除 -eる / -eた / -eて / -eない / -eます / -eられ 等一段形！）
                add_regex(
                    stem + re.escape(katei) + f"(?=[{CLAUSE_END_CHARS}])",
                    f"{pos_code}-imp:{kind}",
                )

    # 2. 一段動詞（v1 / v1-s）
    if ("v1" in code_set or "v1-s" in code_set) and base.endswith("る"):
        stem = re.escape(base[:-1])
        suffix_alt = "|".join(re.escape(s) for s in sorted(ICHIDAN_ENDINGS, key=len, reverse=True))
        # 也允許連用形（語幹）單獨出現（如「食べ」＋複合詞或中止形），但排除純單字語幹誤配
        add_regex(stem + f"(?:{suffix_alt})", f"v1:{kind}")
        if len(base[:-1]) >= 1:
            # 允許連用中止形／複合形（不緊接 ASCII）
            add_regex(stem + r"(?=[、。，．！？!?\s」』）】）—…・始終続出込上合返直忘慣過]|\b|$)", f"v1-stem:{kind}")

    # 3. サ行變格（vs / vs-i / vs-s）與 ザ行變格（vz）
    if "vs-s" in code_set and base.endswith("する"):
        stem = re.escape(base[:-2])
        suffix_alt = "|".join(re.escape(s) for s in sorted(SURU_S_ENDINGS, key=len, reverse=True))
        add_regex(stem + f"(?:{suffix_alt})", f"vs-s:{kind}")
    elif "vs-i" in code_set and base.endswith("する"):
        stem = re.escape(base[:-2])
        suffix_alt = "|".join(re.escape(s) for s in sorted(SURU_ENDINGS, key=len, reverse=True))
        add_regex(stem + f"(?:{suffix_alt})", f"vs-i:{kind}")
    elif "vz" in code_set and base.endswith("ずる"):
        stem = re.escape(base[:-2])
        suffix_alt = "|".join(re.escape(s) for s in sorted(ZURU_ENDINGS, key=len, reverse=True))
        add_regex(stem + f"(?:{suffix_alt})", f"vz:{kind}")

    if "vs" in code_set:
        # 一般名詞型 サ變（如「運用」「悪化」「把握」）：直接匹配原詞幹（涵蓋 運用する / 運用した / 運用開始 等）
        if base.endswith("する"):
            stem = re.escape(base[:-2])
            suffix_alt = "|".join(re.escape(s) for s in sorted(SURU_ENDINGS, key=len, reverse=True))
            add_regex(stem + f"(?:{suffix_alt})", f"vs:{kind}")
        else:
            add_regex(esc_base, f"vs-noun:{kind}", is_verb=False)

    # 4. カ行變格（vk）
    if "vk" in code_set:
        if base.endswith("来る"):
            prefix = re.escape(base[:-2])
            forms = "|".join(re.escape(f) for f in sorted(KURU_FORMS_KANJI, key=len, reverse=True))
            add_regex(prefix + f"(?:{forms})", f"vk:{kind}")
        elif base.endswith("くる"):
            prefix = re.escape(base[:-2])
            forms = "|".join(re.escape(f) for f in sorted(KURU_FORMS_KANA, key=len, reverse=True))
            add_regex(prefix + f"(?:{forms})", f"vk:{kind}")

    # 5. い形容詞（adj-i / adj-ix）
    if "adj-i" in code_set or "adj-ix" in code_set:
        if base in ("いい", "よい"):
            alt = "いい|よ[いくけさ]|よかっ|よそう|よすぎ|よげ"
            add_regex(alt, f"adj-ix:{kind}", is_verb=False)
        elif base.endswith("い"):
            stem = re.escape(base[:-1])
            suffix_alt = "|".join(re.escape(s) for s in sorted(ADJ_I_ENDINGS, key=len, reverse=True))
            add_regex(stem + f"(?:{suffix_alt})", f"adj-i:{kind}", is_verb=False)

    # 6. 名詞／な形容詞／副詞／連體詞／助數詞等非活用或固定語幹類
    non_verb_codes = {
        "n", "n-suf", "n-pref", "pn", "num", "ctr",
        "adj-na", "adj-no", "adj-t", "adj-nari", "adj-f", "adj-pn",
        "adv", "adv-to", "conj", "int", "prt", "pref", "suf", "exp", "aux-v",
    }
    if code_set & non_verb_codes:
        add_regex(esc_base, f"base:{kind}", is_verb=False)
        # 若為「〜と」副詞（如 煌々と），允許有無「と」
        if "adv-to" in code_set and base.endswith("と") and len(base) >= 2:
            add_regex(re.escape(base[:-1]), f"adv-to-stem:{kind}", is_verb=False)

    return patterns


def describe_expected_forms(word: str, pos: str) -> str:
    """產出簡短提示，供重試 Prompt 或錯誤訊息說明合法詞形。"""
    codes = parse_pos_codes(pos)
    code_set = set(codes)
    hints: list[str] = []

    for pos_code, rule in GODAN_RULES.items():
        if pos_code in code_set and word.endswith(rule["dict"]):
            stem = word[:-1]
            hints.append(
                f"{stem}{rule['dict']}／{stem}{rule['renyo'][0]}／{stem}{rule['onbin'][0]}／"
                f"{stem}{rule['onbin'][1]}／{stem}{rule['mizen'][0]}ない（嚴禁換成對應一段動詞形如 {stem}める・{stem}めた）"
            )
            break

    if not hints and ("v1" in code_set or "v1-s" in code_set) and word.endswith("る"):
        stem = word[:-1]
        hints.append(f"{word}／{stem}た／{stem}て／{stem}ない／{stem}ます")

    if not hints and "adj-i" in code_set and word.endswith("い"):
        stem = word[:-1]
        hints.append(f"{word}／{stem}く／{stem}かった／{stem}さ")

    if not hints and word:
        hints.append(f"原形「{word}」或其合法活用形")

    return "；".join(hints)


def find_valid_target_forms(
    text: str,
    word: str,
    pos: str = "",
    reading: str = "",
) -> dict[str, Any]:
    """檢查 text 是否包含詞條 word（含合法活用形）之表面形。

    回傳 dict：
    - valid: bool
    - matches: list[{start, end, text, kind, rule}]（依起始位置排序，長匹配優先）
    - reason: str（未通過或保守回退原因）
    - expected_hint: str
    - fallback: bool（是否因 pos 缺失／未知代碼採保守原形比對）
    """
    target_text = text or ""
    clean_word = (word or "").strip()
    clean_reading = (reading or "").strip()
    codes = parse_pos_codes(pos)
    expected_hint = describe_expected_forms(clean_word, pos)

    if not clean_word:
        return {
            "valid": False,
            "matches": [],
            "reason": "skeleton 缺少 word",
            "expected_hint": "",
            "fallback": True,
        }

    patterns: list[tuple[re.Pattern[str], str, bool]] = []
    fallback = False
    fallback_reason = ""

    if not codes:
        fallback = True
        fallback_reason = "pos 缺失，僅採保守原形比對"
        patterns.append((re.compile(re.escape(clean_word)), "fallback-word:kanji", False))
        if clean_reading and clean_reading != clean_word:
            patterns.append((re.compile(re.escape(clean_reading)), "fallback-reading:kana", False))
    else:
        patterns.extend(_build_patterns_for_base(clean_word, codes, "kanji"))
        # 若原字含漢字，同時建立純假名表記的合法活用形（並明確標記 kind='kana'）
        if clean_reading and clean_reading != clean_word and KANJI_RE.search(clean_word):
            patterns.extend(_build_patterns_for_base(clean_reading, codes, "kana"))

        # 若該詞條為未知 pos 代碼，保守回退至原形比對並註明原因
        if not patterns:
            fallback = True
            fallback_reason = f"無法從 pos={pos!r} 推斷活用規則，僅採保守原形比對"
            patterns.append((re.compile(re.escape(clean_word)), "fallback-word:kanji", False))
            if clean_reading and clean_reading != clean_word:
                patterns.append((re.compile(re.escape(clean_reading)), "fallback-reading:kana", False))

    raw_matches: list[dict[str, Any]] = []
    for pat, rule, _is_verb in patterns:
        for m in pat.finditer(target_text):
            if m.start() == m.end():
                continue
            kind = "kana" if rule.endswith(":kana") else "kanji"
            raw_matches.append(
                {
                    "start": m.start(),
                    "end": m.end(),
                    "text": m.group(0),
                    "kind": kind,
                    "rule": rule,
                }
            )

    # 依「起始位置由小到大、同起點長匹配優先、漢字優先」去重重疊區段
    raw_matches.sort(key=lambda x: (x["start"], -(x["end"] - x["start"]), 0 if x["kind"] == "kanji" else 1))
    matches: list[dict[str, Any]] = []
    last_end = -1
    for m in raw_matches:
        if m["start"] >= last_end:
            matches.append(m)
            last_end = m["end"]

    if matches:
        return {
            "valid": True,
            "matches": matches,
            "reason": fallback_reason,
            "expected_hint": expected_hint,
            "fallback": fallback,
        }

    # 進一步偵測是否誤用「五段 -> 一段」他動詞／混淆形（例如 赤らむ 寫成 赤らめる / 赤らめた）
    code_set = set(codes)
    extra_diag = ""
    for pos_code, rule in GODAN_RULES.items():
        if pos_code in code_set and clean_word.endswith(rule["dict"]):
            stem = clean_word[:-1]
            e_kana = rule["katei"][0]
            bad_pat = re.compile(re.escape(stem + e_kana) + f"[{ICHIDAN_FOLLOW_BLOCK}]")
            bad_m = bad_pat.search(target_text)
            if bad_m:
                extra_diag = (
                    f"偵測到疑似五段／一段混淆形「{bad_m.group(0)}」（屬 {stem}{e_kana}る 系，非詞條 {clean_word} [{pos_code}]）"
                )
                break

    reason = (
        extra_diag
        or f"句子未包含詞條「{clean_word}」（pos={pos or '空'}）的合法活用形（可用形式：{expected_hint}）"
    )
    return {
        "valid": False,
        "matches": [],
        "reason": reason,
        "expected_hint": expected_hint,
        "fallback": fallback,
    }
