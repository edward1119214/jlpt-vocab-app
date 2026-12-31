#!/usr/bin/env python3
"""
validate_data.py — 零 API 消耗驗證 JLPT 單字 JSON 資料品質（僅使用 Python 標準函式庫）。
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from ja_conjugation import find_valid_target_forms  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT_DIR / "data" / "n1.json"
DEFAULT_SKELETON = ROOT_DIR / "data" / "n1_skeleton.json"

REQUIRED_KEYS = [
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

NON_EMPTY_STR_KEYS = [
    "id",
    "word",
    "word_ruby",
    "reading",
    "pos_zh",
    "meaning_zh",
    "core_nuance",
    "example_ja",
    "example_ja_ruby",
    "example_zh",
]

DEPRECATED_KEYS = ["pitch_accent", "example_reading"]

RUBY_TAG_RE = re.compile(r"\[[^\]]*\]")
HTML_RUBY_RE = re.compile(r"</?(?:ruby|rt|rp)\b", re.IGNORECASE)
KANJI_RE = re.compile(r"[\u4e00-\u9fff]")

# 常見簡體專屬字抽檢集合（僅針對繁中欄位檢查，避免誤報日文新字體）
STRICT_SIMPLIFIED = set(
    "这们说时动对过还进发经现开关学实问机无点样产线总义处员头专张业书农党厂历厅变叶听启响团图圆场坏块坝坠垄备夸夺奋妇妈孙宝审宽导寿将尔尝尽层届属屿岁岗币帅师帐带帮广庆库应废庙庞异弃弹归录彻态怀怜恳恶恼悬惊惧惩愿戏战执扩扫扬扰技投抢报拟拥拨择损换据掀摆摇摊敌昼显晋晒晓晕暂术杂权条极构枪枯标栋栏树档桥检椭楼概欢欧残毁气氢汉汗污汤沟沦沧泽泻洋洪洲洼浅浆浇浊测济浑浓浙浚涨液涵淋淤深混清渐渔渗渡渣温港游湖湾湿溃溅滑滔滚滞满滤滥滨滩漆漏演漠漫潜潮澜激灭灯灰灵灾灶灿炉炒烦烧热焦焰然煮燃爱爷牵牺犹独狮狱猎猪猫献猴玄率环现电画畅疗疾痛痕瘫监盖盗盘盾睁瞒矫矿码研砖破硬确碎磁礼祝祸离种秒税稳稻稿穷窝竖竭笑笔签简算管籍系紧累繁纠红纤约级纪纬纯纱纲纳纵纶纷纸纹纺纽线练组绅细织终绊绍经绑绒结绕绘给络绝绞统绢绣继绩绪续绮维绵绶绸综绿缀罗罚罢罪置署群习翻职联聚聪脱脸腾致与举乐买乱争亏亚亲亿仅从仓仪价众优伙伞伟传伤伦伪体余佣侠侦侧侨俩俭债倾储儿兑兰兴兹养兽军冯冲决况冻净准凉减凑凝几凭凯击函凿刘则刚创删剂剑剧劝办务励劲劳势勋区医华协单卖卢卫却压厌厕厢厦参双叙叠叹吓吕吗吨呐呗哑啸喷喻嘱严丧丰临丽么乌乔乡"
)
TRAD_OVERLAP = set(
    "白百的皆皇皮益直省看真眠眼着睡矛示社神票禁福科秘租秤移稀谷空穿突窗立章童端笛符第等筋答策粉粒粗精糖羊美羽翁老考者而耍耐耳肉肚肝股肢肥肩肯育肺肾胃背胡脉脚臣自臭至松林果架某染柔查根格桌毛气汉汗污汤油治沿泉法泛波泥注泪泰泳洗洞津浅浮海浸消涉浪洋洪洲活洼派流深混清渐港游湖湾湿滑滚满漆漏演漠漫潜潮激火灰炎炒炭炮炸焦焰然照煮熟燃版物特状玉王玻珍珠班理瓜瓦"
    "台內干才里向面表並"
    "不中人以作來個內再出分到前加去可同味和品國地多大型天太字安家實對小就少展工市常年應後心意成房手打日早明是時最本東校正此民水法物用生白目知示科種空立第精約素純組終經給網線美老而能自色花表見言說請變賣走轉過還這那部都間電面高"
    "修假俱俯侵侮侯俸俺"
    "痛疾症癌疲酸麻登盒盛盟筒策範節築簡糧聊聖胸腐膝膠膨舌舍航茂茫荷薄薪虛蜜融衍衝衰補裕裙褲診証評誇誠諸諾謀講謝謹議警譯護讚豪販貪賞軟較輛辛辣逐遊違遙遭遮遲遺避酷醒醜針釣銀銅銷鋪鍋鍵鎖鎮鏡閒院陪陸陽隨險隱雷霍霧露霸鞋響須頑頒頓頻顆額顏願飽飾養餘駐驚髮鬼默"
    "碎磁盾率監累稿"
    "所由各名合向因在均外大好如存定官少屋山工已平序店度建式引形得必快性息成我或房手承把指按接放政教整文料新方明易是更最有機民汁求派消物率界番知短石社私空等米素群翻肉能致英落要角言谷赤起足身近連造速配酒野量針防限除集雪需非面音首馬高黃黑齊龍"
    "味品售問喜單器土報場增夜夢失女始字季學完客宣室家密富寫寺就局居展左右布常年幸底座庭弟影往待很從微忘念思急怨怪情想慢投折持排採推提換支收改故效散數旁旅星昨普晚景晴暗書月朋服村束校格正步每比池活流清父片牛田男病相秋移穿紅紙組結給綠考花草藥血衣西追送退運達遠閉阿零飯館香"
    "共制刷券刻副割加助努勇勉勾包化北升午半博印危即厚原及友反取受口古句另叫史司吃吉君否含吹告呢周呼命和商善喊回固圍園坐坦城基堂堆填夏夠奇套她妻姐妹姓委威娘婚子孔字它守宗宙宜容宿寄寒寸封射尊尋尺尼尾岸島川州巡巨差己希帝幹幼府廉延張強役彼律復忍忙忠志怕恐恨恩您悲惜惠愛慌戒戶托批找技抄抱抵抽拍拒拖招拜拼拿挑挖授掉掌掛探控措插握搞搭播操敢敬敷斗斜斷施旗旨旬旺昂昏昔映昭智曲曾替朝朵材杯櫃樣概樂樓標模權次欲止武段母毒氏永汽泊泡泣泰泳洞洛淺測浮浸涉液淡淨減湖源準溝溫溶漢潔潘潤"
    "烈烏無熱燈燒爭爸牌牙犬犯狂狗猛玩現產甲申留略畫皿盤盼督瞧矣研破硬確祝神秀穩究站竹笑符算管箱粉粒系細終絕統維緊總編續美義聯職股育腦腳脫臉臨舒舞船良藏處虎蛋街衛裝覆規覺覽親觀訂訊記設許訴詞試詩詳話該語誤說課調談請論證識讀變讓負財貨貫責貴買貸費貼貿賀資質赴超越跑距跟跳踏車軌軍輕輸轉辦辨返迎逃逆透通逼遇適選還邊醫采釋重鐘錢錯鐵長門開關陣陰陳隊階隔際難雜離雲震靜革項順預頭題顧顯飛餐飲"
    "喻痕凝函掀枯浙浚涵淋淤渡渣滔猴玄秒稻竭籍繁罪置署聚"
)
CHECK_SIMPLIFIED_SET = STRICT_SIMPLIFIED - TRAD_OVERLAP

# 常見日文新字體誤混入臺灣繁體中文欄位之對照表
SHINJITAI_MAP: dict[str, str] = {
    "頼": "賴",
    "黒": "黑",
    "証": "證",
    "発": "發",
    "駅": "站／驛",
    "図": "圖",
    "観": "觀",
    "売": "賣",
    "読": "讀",
    "続": "續",
    "聴": "聽",
    "広": "廣",
    "関": "關",
    "気": "氣",
    "価": "價",
    "伝": "傳",
    "払": "拂",
    "変": "變",
    "実": "實",
    "学": "學",
    "楽": "樂",
    "験": "驗",
    "総": "總",
    "経": "經",
    "済": "濟",
    "鉄": "鐵",
    "満": "滿",
    "訳": "譯",
    "覚": "覺",
    "厳": "嚴",
    "帰": "歸",
    "挙": "舉",
    "芸": "藝",
    "権": "權",
    "県": "縣",
    "険": "險",
    "歳": "歲",
    "残": "殘",
    "産": "產",
    "賛": "贊",
    "歯": "齒",
    "辞": "辭",
    "従": "從",
    "獣": "獸",
    "処": "處",
    "条": "條",
    "乗": "乘",
    "浄": "淨",
    "数": "數",
    "声": "聲",
    "静": "靜",
    "専": "專",
    "戦": "戰",
    "単": "單",
    "遅": "遲",
    "昼": "晝",
    "転": "轉",
    "党": "黨",
    "届": "屆",
    "悩": "惱",
    "拝": "拜",
    "廃": "廢",
    "抜": "拔",
    "辺": "邊",
    "穂": "穗",
    "宝": "寶",
    "豊": "豐",
    "薬": "藥",
    "様": "樣",
    "来": "來",
    "乱": "亂",
    "両": "兩",
    "霊": "靈",
    "恋": "戀",
    "労": "勞",
    "湾": "灣",
    "悪": "惡",
    "圧": "壓",
    "医": "醫",
    "営": "營",
    "円": "圓",
    "応": "應",
    "温": "溫",
    "仮": "假",
    "画": "畫",
    "会": "會",
    "壊": "壞",
    "拡": "擴",
    "殻": "殼",
    "勧": "勸",
    "寛": "寬",
    "顔": "顏",
    "旧": "舊",
    "郷": "鄉",
    "暁": "曉",
    "区": "區",
    "駆": "驅",
    "勲": "勳",
    "軽": "輕",
    "継": "繼",
    "撃": "擊",
    "献": "獻",
    "鉱": "礦",
    "国": "國",
    "雑": "雜",
    "惨": "慘",
    "写": "寫",
    "釈": "釋",
    "渋": "澀",
    "縦": "縱",
    "譲": "讓",
    "醸": "釀",
    "嘱": "囑",
    "触": "觸",
    "尽": "盡",
    "粋": "粹",
    "枢": "樞",
    "潜": "潛",
    "繊": "纖",
    "壮": "壯",
    "装": "裝",
    "騒": "騷",
    "臓": "臟",
    "帯": "帶",
    "滞": "滯",
    "滝": "瀧",
    "択": "擇",
    "沢": "澤",
    "団": "團",
    "弾": "彈",
    "断": "斷",
    "鋳": "鑄",
    "庁": "廳",
    "徴": "徵",
    "独": "獨",
    "縄": "繩",
    "脳": "腦",
    "麦": "麥",
    "浜": "濱",
    "誉": "譽",
    "踊": "踴",
    "齢": "齡",
    "礼": "禮",
    "歴": "歷",
    "炉": "爐",
    "録": "錄",
}

ALLOWED_ENGLISH = {
    "JLPT", "NHK", "CEO", "CFO", "CTO", "ATM", "URL", "API", "PDF", "DVD",
    "USB", "GDP", "WTO", "WHO", "SNS", "WIFI", "EMAIL", "LINE", "HTML",
    "JSON", "HTTP", "HTTPS", "OPENJLPT", "APP",
}
ENGLISH_WORD_RE = re.compile(r"\b[A-Za-z]{4,}\b")


def strip_ruby(text: str) -> str:
    return RUBY_TAG_RE.sub("", text or "")


def has_unbalanced_brackets(text: str) -> bool:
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


def find_simplified_chars(text: str) -> list[str]:
    return sorted({ch for ch in text if ch in CHECK_SIMPLIFIED_SET})


def find_shinjitai_chars(text: str) -> list[str]:
    return sorted({f"{ch}→{SHINJITAI_MAP[ch]}" for ch in text if ch in SHINJITAI_MAP})


def find_english_leaks(text: str) -> list[str]:
    return [m for m in ENGLISH_WORD_RE.findall(text) if m.upper() not in ALLOWED_ENGLISH]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="驗證 JLPT 單字 JSON 資料品質（零 API 消耗）")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="待驗證 JSON 路徑")
    parser.add_argument(
        "--skeleton",
        type=Path,
        default=DEFAULT_SKELETON,
        help="用來比對筆數與 id 的 skeleton JSON 路徑",
    )
    parser.add_argument("--samples", type=int, default=5, help="隨機抽樣印出筆數（預設 5）")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not args.input.exists():
        print(f"找不到待驗證檔案：{args.input}", file=sys.stderr)
        return 1

    try:
        with args.input.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        print(f"[嚴重] JSON 語法錯誤：{exc}", file=sys.stderr)
        return 1

    if not isinstance(data, list):
        print("[嚴重] 根層級必須為 JSON Array。", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    ruby_errors: list[str] = []
    conjugation_errors: list[str] = []
    simplified_warnings: list[str] = []
    shinjitai_warnings: list[str] = []
    english_warnings: list[str] = []
    deprecated_warnings: list[str] = []
    reading_issues: list[str] = []

    skel_pos_map: dict[str, str] = {}
    if args.skeleton.exists():
        with args.skeleton.open("r", encoding="utf-8") as f:
            skel_preview = json.load(f)
        if isinstance(skel_preview, list):
            skel_pos_map = {
                s["id"]: str(s.get("pos") or "")
                for s in skel_preview
                if isinstance(s, dict) and "id" in s
            }

    seen_ids: dict[str, int] = {}
    missing_key_count = 0
    empty_field_count = 0
    collocation_issues = 0

    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            errors.append(f"第 {idx} 筆不是物件 (object)")
            continue

        item_id = item.get("id")
        if isinstance(item_id, str):
            if item_id in seen_ids:
                errors.append(f"重複 id：{item_id}（位置 {seen_ids[item_id]} 與 {idx}）")
            else:
                seen_ids[item_id] = idx
        else:
            errors.append(f"第 {idx} 筆缺少字串型別的 id")

        for old_key in DEPRECATED_KEYS:
            if old_key in item:
                deprecated_warnings.append(f"id={item_id} 仍殘留舊欄位：{old_key}")

        for key in REQUIRED_KEYS:
            if key not in item:
                missing_key_count += 1
                errors.append(f"id={item_id} 缺少欄位：{key}")

        for key in NON_EMPTY_STR_KEYS:
            val = item.get(key)
            if not isinstance(val, str) or not val.strip():
                empty_field_count += 1
                errors.append(f"id={item_id} 欄位為空或非字串：{key}")

        if not isinstance(item.get("levels"), list) or len(item.get("levels", [])) == 0:
            errors.append(f"id={item_id} 的 levels 必須為非空陣列")

        # 振假名標記一致性：word_ruby / example_ja_ruby
        word = str(item.get("word") or "")
        word_ruby = str(item.get("word_ruby") or "")
        if word_ruby:
            if HTML_RUBY_RE.search(word_ruby) or has_unbalanced_brackets(word_ruby):
                ruby_errors.append(f"id={item_id} word_ruby 格式錯誤（禁 HTML ruby / 括號不平衡）：{word_ruby}")
            elif strip_ruby(word_ruby) != word:
                ruby_errors.append(f"id={item_id} word_ruby 去括號後與 word 不一致：{word_ruby!r} vs {word!r}")

        example_ja = str(item.get("example_ja") or "")
        example_ja_ruby = str(item.get("example_ja_ruby") or "")
        if example_ja_ruby:
            if HTML_RUBY_RE.search(example_ja_ruby) or has_unbalanced_brackets(example_ja_ruby):
                ruby_errors.append(f"id={item_id} example_ja_ruby 格式錯誤：{example_ja_ruby}")
            elif strip_ruby(example_ja_ruby) != example_ja:
                ruby_errors.append(
                    f"id={item_id} example_ja_ruby 去括號後與 example_ja 不一致：{example_ja_ruby!r} vs {example_ja!r}"
                )

        # collocations：長度 1～3 的物件陣列 { ja, ja_ruby, zh }
        collocations = item.get("collocations")
        collocation_zh_fields: list[tuple[str, str]] = []
        if not isinstance(collocations, list) or not (1 <= len(collocations) <= 3):
            collocation_issues += 1
            errors.append(f"id={item_id} 的 collocations 必須為長度 1～3 的物件陣列")
        else:
            for c_idx, c in enumerate(collocations):
                if not isinstance(c, dict):
                    collocation_issues += 1
                    errors.append(f"id={item_id} 的 collocations[{c_idx}] 不是物件")
                    continue
                ja = c.get("ja")
                ja_ruby = c.get("ja_ruby")
                zh = c.get("zh")
                if not all(isinstance(v, str) and v.strip() for v in (ja, ja_ruby, zh)):
                    collocation_issues += 1
                    errors.append(f"id={item_id} 的 collocations[{c_idx}] 缺少非空 ja / ja_ruby / zh")
                    continue
                if HTML_RUBY_RE.search(ja_ruby) or has_unbalanced_brackets(ja_ruby):
                    ruby_errors.append(f"id={item_id} collocations[{c_idx}].ja_ruby 格式錯誤：{ja_ruby}")
                elif strip_ruby(ja_ruby) != ja:
                    ruby_errors.append(
                        f"id={item_id} collocations[{c_idx}].ja_ruby 與 ja 不一致：{ja_ruby!r} vs {ja!r}"
                    )
                collocation_zh_fields.append((f"collocations[{c_idx}].zh", zh))

        confusables = item.get("confusables")
        if confusables is not None and not isinstance(confusables, str):
            errors.append(f"id={item_id} 的 confusables 必須為字串或 null")
        elif isinstance(confusables, str) and not confusables.strip():
            warnings.append(f"id={item_id} 的 confusables 為空白字串（建議統一填 null）")

        reading = str(item.get("reading") or "")
        if KANJI_RE.search(reading):
            reading_issues.append(f"id={item_id} ({word}): reading 含漢字「{reading}」")

        # 活用硬檢查：example_ja 與每筆 collocations[].ja（優先以 item.pos，缺漏時回查 skeleton）
        pos_for_check = str(item.get("pos") or skel_pos_map.get(str(item_id), "") or "")
        if word and example_ja:
            ex_check = find_valid_target_forms(example_ja, word, pos_for_check, reading)
            if not ex_check["valid"]:
                conjugation_errors.append(
                    f"id={item_id} ({word}, pos={pos_for_check or '空'}) [example_ja] {ex_check['reason']} -> {example_ja}"
                )
        if word and isinstance(collocations, list):
            for c_idx, c in enumerate(collocations):
                if not isinstance(c, dict):
                    continue
                c_ja = str(c.get("ja") or "")
                if not c_ja:
                    continue
                c_check = find_valid_target_forms(c_ja, word, pos_for_check, reading)
                if not c_check["valid"]:
                    conjugation_errors.append(
                        f"id={item_id} ({word}, pos={pos_for_check or '空'}) [collocations[{c_idx}].ja] {c_check['reason']} -> {c_ja}"
                    )

        # 簡體字與日文新字體檢查只針對繁體中文欄位
        zh_fields = [
            ("pos_zh", str(item.get("pos_zh") or "")),
            ("meaning_zh", str(item.get("meaning_zh") or "")),
            ("core_nuance", str(item.get("core_nuance") or "")),
            ("example_zh", str(item.get("example_zh") or "")),
            ("confusables", str(item.get("confusables") or "")),
            *collocation_zh_fields,
        ]
        for fname, text in zh_fields:
            if not text:
                continue
            shinjitai_target = (
                re.sub(r"「[^」]*」", "", text) if fname == "confusables" else text
            )
            shinjitai = find_shinjitai_chars(shinjitai_target)
            if shinjitai:
                shinjitai_warnings.append(
                    f"id={item_id} ({word}) [{fname}] 疑似日文新字體：{'、'.join(shinjitai)} -> {text[:40]}"
                )
            simp = find_simplified_chars(text)
            if simp:
                simplified_warnings.append(
                    f"id={item_id} ({word}) [{fname}] 疑似簡體字：{''.join(simp)} -> {text[:36]}"
                )
            eng = find_english_leaks(text)
            if eng:
                english_warnings.append(
                    f"id={item_id} ({word}) [{fname}] 疑似英文漏翻：{eng} -> {text[:36]}"
                )

    errors.extend(ruby_errors)
    errors.extend(conjugation_errors)

    # 比對 skeleton
    skel_info = "（未提供或找不到 skeleton 檔）"
    if args.skeleton.exists():
        with args.skeleton.open("r", encoding="utf-8") as f:
            skel = json.load(f)
        skel_ids = {s["id"] for s in skel if isinstance(s, dict) and "id" in s}
        data_ids = set(seen_ids.keys())
        missing_from_data = skel_ids - data_ids
        extra_in_data = data_ids - skel_ids
        skel_info = (
            f"skeleton 筆數：{len(skel)} | 尚未補料：{len(missing_from_data)} | 多餘 id：{len(extra_in_data)}"
        )
        if extra_in_data:
            warnings.append(f"輸出檔含 {len(extra_in_data)} 筆不存在於 skeleton 的 id")

    total_warnings = (
        len(warnings)
        + len(shinjitai_warnings)
        + len(simplified_warnings)
        + len(english_warnings)
        + len(reading_issues)
        + len(deprecated_warnings)
    )

    print("=" * 60)
    print(f"驗證目標：{args.input}")
    print(f"總筆數：{len(data)} | 唯一 id：{len(seen_ids)}")
    print(skel_info)
    print(
        f"錯誤數：{len(errors)}（缺欄位 {missing_key_count}、空白欄位 {empty_field_count}、"
        f"collocations 格式錯誤 {collocation_issues}、振假名不一致 {len(ruby_errors)}、活用錯誤 {len(conjugation_errors)}）"
    )
    print(
        f"警告數：{total_warnings}（殘留舊欄位 {len(deprecated_warnings)}、疑似日文新字體 {len(shinjitai_warnings)}、"
        f"疑似簡體 {len(simplified_warnings)}、疑似英文漏翻 {len(english_warnings)}、reading 含漢字 {len(reading_issues)}）"
    )
    print("=" * 60)

    if errors:
        print("\n【嚴重錯誤（最多顯示 20 筆）】")
        for line in errors[:20]:
            print("  -", line)

    if deprecated_warnings:
        print("\n【舊欄位殘留警告（最多顯示 10 筆）】")
        for line in deprecated_warnings[:10]:
            print("  -", line)

    if reading_issues:
        print("\n【reading 含漢字警告（最多顯示 10 筆）】")
        for line in reading_issues[:10]:
            print("  -", line)

    if shinjitai_warnings:
        print("\n【疑似日文新字體警告（最多顯示 15 筆）】")
        for line in shinjitai_warnings[:15]:
            print("  -", line)

    if simplified_warnings:
        print("\n【疑似簡體字警告（最多顯示 15 筆）】")
        for line in simplified_warnings[:15]:
            print("  -", line)

    if english_warnings:
        print("\n【疑似英文漏翻警告（最多顯示 10 筆）】")
        for line in english_warnings[:10]:
            print("  -", line)

    if warnings:
        print("\n【其他警告（最多顯示 10 筆）】")
        for line in warnings[:10]:
            print("  -", line)

    sample_count = min(args.samples, len(data))
    if sample_count > 0:
        print(f"\n【隨機抽樣 {sample_count} 筆】")
        for s in random.sample(data, sample_count):
            print("-" * 50)
            print(
                f"id={s.get('id')} | {s.get('word_ruby')} | levels={s.get('levels')} | pos_zh={s.get('pos_zh')}"
            )
            print(f"  釋義：{s.get('meaning_zh')}")
            print(f"  語感：{s.get('core_nuance')}")
            print(f"  搭配：{s.get('collocations')}")
            print(f"  易混：{s.get('confusables')}")
            print(f"  例句：{s.get('example_ja_ruby')}")
            print(f"  翻譯：{s.get('example_zh')}")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
