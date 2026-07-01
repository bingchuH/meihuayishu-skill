#!/usr/bin/env python3
"""
梅花易数 Skill 确定性引擎。

原则：
- 所有确定性计算（取数、取卦、动爻、互卦、变卦、体用、生克、旺衰、64 卦索引）都在代码里完成。
- 脚本输出结构化 JSON 与可直接交给大模型的 llm_context。
- 大模型只负责结合问题语境做最后解读，不手算、不臆造本卦/变卦/体用。

数据依赖：
- data/yijing64_clean.json：清洗后的 64 卦资料。
- scripts/solar_to_lunar.py：公历转农历与干支。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

try:
    from solar_to_lunar import solar_to_lunar
except ImportError:  # pragma: no cover
    from scripts.solar_to_lunar import solar_to_lunar  # type: ignore

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_YIJING_PATH = ROOT / "data" / "yijing64_clean.json"
DEFAULT_TZ = os.environ.get("MEIHUA_TZ", "Asia/Singapore")

# ---------------------------------------------------------------------------
# 核心硬编码表：来自《梅花易数》的稳定象数规则
# ---------------------------------------------------------------------------

# 周易卦数：乾一、兑二、离三、震四、巽五、坎六、艮七、坤八
GUA_BY_NUM = {1: "乾", 2: "兑", 3: "离", 4: "震", 5: "巽", 6: "坎", 7: "艮", 8: "坤"}
NUM_BY_GUA = {v: k for k, v in GUA_BY_NUM.items()}

# 三爻自下而上。1=阳，0=阴。
LINES_BY_GUA = {
    "乾": (1, 1, 1),
    "兑": (1, 1, 0),
    "离": (1, 0, 1),
    "震": (1, 0, 0),
    "巽": (0, 1, 1),
    "坎": (0, 1, 0),
    "艮": (0, 0, 1),
    "坤": (0, 0, 0),
}
GUA_BY_LINES = {v: k for k, v in LINES_BY_GUA.items()}

ELEMENT_BY_GUA = {
    "乾": "金", "兑": "金", "离": "火", "震": "木",
    "巽": "木", "坎": "水", "艮": "土", "坤": "土",
}
GENERATES = {"金": "水", "水": "木", "木": "火", "火": "土", "土": "金"}
OVERCOMES = {"金": "木", "木": "土", "土": "水", "水": "火", "火": "金"}

BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
BRANCH_NUM = {b: i + 1 for i, b in enumerate(BRANCHES)}
BRANCH_ELEMENT = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}
BRANCH_ANIMAL = {
    "子": "鼠", "丑": "牛", "寅": "虎", "卯": "兔", "辰": "龙", "巳": "蛇",
    "午": "马", "未": "羊", "申": "猴", "酉": "鸡", "戌": "犬", "亥": "猪",
}
LUNAR_MONTH_BRANCH = {
    1: "寅", 2: "卯", 3: "辰", 4: "巳", 5: "午", 6: "未",
    7: "申", 8: "酉", 9: "戌", 10: "亥", 11: "子", 12: "丑",
}

DIRECTION_GUA = {
    "南": "离", "北": "坎", "东": "震", "西": "兑",
    "西北": "乾", "东南": "巽", "东北": "艮", "西南": "坤",
    "乾方": "乾", "巽方": "巽", "坎方": "坎", "离方": "离",
    "艮方": "艮", "坤方": "坤", "兑方": "兑", "震方": "震",
}
DIRECTION_BY_GUA = {v: k for k, v in DIRECTION_GUA.items() if not k.endswith("方")}

# 核心类象：只放高频解读所需，避免上下文过大。完整 64 卦解释从 yijing64_clean.json 按需摘取。
CORE_SYMBOLS: Dict[str, Dict[str, List[str]]] = {
    "乾": {
        "nature": ["天", "刚健", "主动", "高亢"],
        "person": ["父", "老人", "大人", "官贵", "长者"],
        "body": ["头", "首", "骨", "肺"],
        "animal": ["马", "天鹅", "狮", "象"],
        "object": ["金玉", "宝珠", "圆物", "冠", "镜", "刚物"],
        "color": ["大赤", "玄黄"],
        "direction": ["西北"],
    },
    "兑": {
        "nature": ["泽", "悦", "口", "毁折", "缺"],
        "person": ["少女", "妾", "巫", "婢", "歌妓"],
        "body": ["口", "舌", "喉", "肺"],
        "animal": ["羊", "泽中之物"],
        "object": ["金器", "乐器", "有口之器", "缺器", "废物"],
        "color": ["白"],
        "direction": ["西"],
    },
    "离": {
        "nature": ["火", "日", "明", "丽", "文书", "乾燥"],
        "person": ["中女", "文人", "目疾人", "甲胄之士"],
        "body": ["目", "心", "上焦"],
        "animal": ["雉", "龟", "蟹", "鳖", "螺", "蚌"],
        "object": ["文书", "甲胄", "戈兵", "炉", "乾燥物", "有壳之物"],
        "color": ["红", "赤", "紫"],
        "direction": ["南"],
    },
    "震": {
        "nature": ["雷", "动", "惊", "发", "起"],
        "person": ["长男"],
        "body": ["足", "肝", "发", "声音"],
        "animal": ["龙", "蛇", "百虫"],
        "object": ["竹木", "乐器", "花草", "柴"],
        "color": ["青", "绿", "碧"],
        "direction": ["东"],
    },
    "巽": {
        "nature": ["风", "入", "进退", "不定", "柔顺"],
        "person": ["长女", "僧尼", "工匠", "秀士"],
        "body": ["股", "肱", "气", "风疾"],
        "animal": ["鸡", "百禽", "虫"],
        "object": ["绳", "直物", "长物", "竹木器", "工巧之器", "帆", "扇"],
        "color": ["青", "绿", "碧", "洁白"],
        "direction": ["东南"],
    },
    "坎": {
        "nature": ["水", "险", "陷", "盗", "隐伏", "漂泊"],
        "person": ["中男", "江湖之人", "盗贼", "舟人"],
        "body": ["耳", "血", "肾"],
        "animal": ["豕", "鱼", "狐", "水族"],
        "object": ["酒", "盐", "弓轮", "带核之物", "水具", "桎梏"],
        "color": ["黑"],
        "direction": ["北"],
    },
    "艮": {
        "nature": ["山", "止", "阻隔", "守静", "门径"],
        "person": ["少男", "童子", "闲人", "山中人"],
        "body": ["手", "手指", "鼻", "背", "骨"],
        "animal": ["狗", "虎", "鼠", "狐", "百兽"],
        "object": ["土石", "瓜果", "门阙", "藤生之物", "土中之物"],
        "color": ["黄"],
        "direction": ["东北"],
    },
    "坤": {
        "nature": ["地", "顺", "柔", "承载", "众多", "静"],
        "person": ["母", "老妇", "农夫", "众人", "大腹人"],
        "body": ["腹", "脾", "胃", "肉"],
        "animal": ["牛", "牝马", "百兽"],
        "object": ["方物", "布帛", "五谷", "瓦器", "舆釜", "柔物"],
        "color": ["黄", "黑"],
        "direction": ["西南"],
    },
}

DOMAIN_RULES: Dict[str, Dict[str, Any]] = {
    "general": {
        "name": "通用",
        "body_role": "自己/主方/所占之主体",
        "use_role": "所问之事/对方/外部作用",
        "rules": {
            "用生体": "外部条件助我，有进益之喜。",
            "体生用": "主体泄气，多费力、耗财、耗神。",
            "体克用": "主体能制事，较可控，可主动推进。",
            "用克体": "事情克我，多阻碍、压力、损伤。",
            "比和": "同气相求，较顺遂。",
        },
    },
    "career": {
        "name": "事业/工作/求名",
        "body_role": "自己、职位根基、主方能力",
        "use_role": "岗位、机会、上级、项目环境",
        "rules": {
            "用生体": "有贵人/机会扶助，利推进。",
            "体生用": "为事奔波投入大，宜防空耗。",
            "体克用": "能掌控项目或竞争局面，宜主动争取。",
            "用克体": "压力、制度、上级或竞争环境压身，宜守正避险。",
            "比和": "人事协调，进展较顺。",
        },
    },
    "wealth": {
        "name": "求财/交易",
        "body_role": "自己/资金根基",
        "use_role": "财源/交易对象/市场",
        "rules": {
            "用生体": "财来生我，较利得财。",
            "体生用": "我生财星，先投入后见效，防支出过大。",
            "体克用": "可取财，但需主动经营。",
            "用克体": "财务压力、破耗或被市场反制。",
            "比和": "交易顺，合作类财较稳。",
        },
    },
    "relationship": {
        "name": "感情/婚姻",
        "body_role": "自己/所占方",
        "use_role": "对方/关系走势",
        "rules": {
            "用生体": "对方或关系滋养自己，较有成意。",
            "体生用": "自己付出多，宜防一厢情愿。",
            "体克用": "自己强势，关系可控但易压制对方。",
            "用克体": "对方或关系使自己受压，宜慎重。",
            "比和": "双方气同，较易和合。",
        },
    },
    "health": {
        "name": "疾病/身体",
        "body_role": "病人正气/身体主体",
        "use_role": "病邪/症状/外部影响",
        "rules": {
            "用生体": "有恢复助力，调养有效。",
            "体生用": "正气泄于病，宜防拖延消耗。",
            "体克用": "正气能制病，恢复希望较强。",
            "用克体": "病邪克身，需谨慎就医调理。",
            "比和": "病势胶着，需看旺衰与变卦。",
        },
    },
    "travel": {
        "name": "出行/行人",
        "body_role": "自己/行人",
        "use_role": "道路/目的地/外部环境",
        "rules": {
            "用生体": "路途有助，出行较顺。",
            "体生用": "出行耗费较多。",
            "体克用": "可行但需主动处理阻碍。",
            "用克体": "路途环境不利，宜缓行或避险。",
            "比和": "出行平稳。",
        },
    },
    "lost_item": {
        "name": "失物",
        "body_role": "失物/自己所求",
        "use_role": "环境/拾得者/阻隔因素",
        "rules": {
            "用生体": "有寻回线索或外力相助。",
            "体生用": "物气外泄，可能被转移或难守。",
            "体克用": "可制其处，有机会找回。",
            "用克体": "失物受制，多难寻或有损。",
            "比和": "尚有相合之象，宜按方位类象寻。",
        },
    },
}
DOMAIN_ALIASES = {
    "求财": "wealth", "财运": "wealth", "交易": "wealth", "经商": "wealth", "投资": "wealth",
    "工作": "career", "事业": "career", "求名": "career", "考试": "career", "面试": "career",
    "感情": "relationship", "婚姻": "relationship", "恋爱": "relationship", "复合": "relationship",
    "疾病": "health", "健康": "health", "身体": "health", "病": "health",
    "出行": "travel", "行人": "travel", "旅行": "travel", "外出": "travel",
    "失物": "lost_item", "找东西": "lost_item", "遗失": "lost_item",
}

JUDGEMENT_BY_RELATION = {
    "用生体": "有进益之喜，事多助我。",
    "体生用": "有耗泄之患，事多费力或耗失。",
    "体克用": "体能制事，多主可成、可胜、可控。",
    "用克体": "事来克我，多主不利、阻碍或损伤。",
    "比和": "体用同气，比和为吉，事情较顺。",
    "无直接生克": "五行关系未构成直接生克，比照互卦、变卦、旺衰与外应再断。",
}

# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------

@dataclass
class HexagramRef:
    key: str
    name: str
    upper: str
    lower: str
    summary: str
    line_title: Optional[str] = None
    line_summary: Optional[str] = None


@dataclass
class ReadingResult:
    question: str
    topic: str
    method: str
    method_kind: str
    inputs: Dict[str, Any]
    calc: Dict[str, Any]
    hexagrams: Dict[str, Any]
    ti_yong: Dict[str, Any]
    five_element_analysis: Dict[str, Any]
    symbols: Dict[str, Any]
    yijing_reference: Dict[str, Any]
    rules: Dict[str, Any]
    steps: List[str]
    warnings: List[str]
    llm_context: str


# ---------------------------------------------------------------------------
# 基础函数
# ---------------------------------------------------------------------------

def mod1(n: int, base: int) -> int:
    """梅花式取余：整除时取 base，不取 0。"""
    if base <= 0:
        raise ValueError("base must be positive")
    r = int(n) % base
    return base if r == 0 else r


def gua_from_number(n: int) -> str:
    return GUA_BY_NUM[mod1(n, 8)]


def yao_from_number(n: int) -> int:
    return mod1(n, 6)


def lines_to_gua(lines: Sequence[int]) -> str:
    tup = tuple(int(x) for x in lines)
    if tup not in GUA_BY_LINES:
        raise ValueError(f"invalid trigram lines: {lines}")
    return GUA_BY_LINES[tup]


def hex_lines(upper: str, lower: str) -> List[int]:
    return list(LINES_BY_GUA[lower] + LINES_BY_GUA[upper])


def changed_gua(upper: str, lower: str, moving_line: int) -> Tuple[str, str]:
    lines = hex_lines(upper, lower)
    idx = moving_line - 1
    if idx < 0 or idx >= 6:
        raise ValueError("moving_line must be 1..6")
    lines[idx] = 1 - lines[idx]
    return lines_to_gua(lines[3:]), lines_to_gua(lines[:3])


def mutual_gua(upper: str, lower: str) -> Tuple[str, str]:
    lines = hex_lines(upper, lower)
    lower_mutual = lines_to_gua(lines[1:4])  # 二三四爻成下互
    upper_mutual = lines_to_gua(lines[2:5])  # 三四五爻成上互
    return upper_mutual, lower_mutual


def body_use(upper: str, lower: str, moving_line: int) -> Tuple[str, str, str]:
    if moving_line <= 3:
        return upper, lower, "动爻在下卦，动者为用，所以上卦为体、下卦为用。"
    return lower, upper, "动爻在上卦，动者为用，所以下卦为体、上卦为用。"


def element_relation(body_element: str, use_element: str) -> str:
    if body_element == use_element:
        return "比和"
    if GENERATES.get(use_element) == body_element:
        return "用生体"
    if GENERATES.get(body_element) == use_element:
        return "体生用"
    if OVERCOMES.get(use_element) == body_element:
        return "用克体"
    if OVERCOMES.get(body_element) == use_element:
        return "体克用"
    return "无直接生克"


def relation_to_body(body_element: str, other_element: str) -> str:
    if body_element == other_element:
        return "比和"
    if GENERATES.get(other_element) == body_element:
        return "生体"
    if GENERATES.get(body_element) == other_element:
        return "体泄"
    if OVERCOMES.get(other_element) == body_element:
        return "克体"
    if OVERCOMES.get(body_element) == other_element:
        return "体克"
    return "无直接生克"


def normalize_branch(branch: str) -> str:
    value = branch.strip()
    if value.endswith("时"):
        value = value[:-1]
    if len(value) > 1:
        value = value[-1]
    if value not in BRANCH_NUM:
        raise ValueError(f"未知地支/时辰：{branch}；应为 {''.join(BRANCHES)} 之一")
    return value


def branch_for_hour(hour: int) -> str:
    return BRANCHES[((hour + 1) // 2) % 12]


def parse_int_list(value: str | Sequence[int]) -> List[int]:
    if isinstance(value, str):
        nums = re.findall(r"-?\d+", value)
        if not nums:
            raise ValueError("没有识别到数字")
        return [int(x) for x in nums]
    return [int(x) for x in value]


def compact_chars(text: str) -> List[str]:
    return re.findall(r"[\w\u4e00-\u9fff]", text, re.UNICODE)


def parse_tone_seq(value: Optional[str], expected: Optional[int] = None) -> Optional[List[int]]:
    if not value:
        return None
    nums = parse_int_list(value)
    if any(n not in (1, 2, 3, 4) for n in nums):
        raise ValueError("tone-seq 只能包含 1,2,3,4：平=1，上=2，去=3，入=4")
    if expected is not None and len(nums) != expected:
        raise ValueError(f"tone-seq 长度应等于字数 {expected}，实际为 {len(nums)}")
    return nums


def now_in_timezone(tz_name: str = DEFAULT_TZ) -> dt.datetime:
    if ZoneInfo is None:
        return dt.datetime.now()
    try:
        return dt.datetime.now(ZoneInfo(tz_name))
    except Exception:
        return dt.datetime.now()


def parse_solar_datetime(value: Optional[str], timezone: str) -> dt.datetime:
    if not value:
        return now_in_timezone(timezone)
    cleaned = value.strip().replace("T", " ")
    formats = ["%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"]
    for fmt in formats:
        try:
            d = dt.datetime.strptime(cleaned, fmt)
            if fmt == "%Y-%m-%d":
                d = d.replace(hour=12, minute=0)
            return d
        except ValueError:
            pass
    raise ValueError("--solar 格式应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM")


def lunar_time_parts(moment: dt.datetime) -> Dict[str, Any]:
    converted = solar_to_lunar(moment.year, moment.month, moment.day, moment.hour, moment.minute)
    year_branch = str(converted["ganzhi_year"])[-1]
    hour_branch = normalize_branch(str(converted["time_branch"]))
    return {
        "year_branch": year_branch,
        "month": int(converted["lunar_month"]),
        "day": int(converted["lunar_day"]),
        "hour_branch": hour_branch,
        "solar_datetime": converted["solar_datetime"],
        "lunar_text": converted["lunar_text"],
        "is_leap_month": converted["is_leap_month"],
        "ganzhi_text": converted["ganzhi_text"],
        "full_text": converted.get("full_text"),
    }


def normalize_topic(topic: str, question: str = "") -> str:
    raw = (topic or "").strip()
    if raw in DOMAIN_RULES:
        return raw
    if raw in DOMAIN_ALIASES:
        return DOMAIN_ALIASES[raw]
    blob = raw + " " + question
    for k, v in DOMAIN_ALIASES.items():
        if k in blob:
            return v
    return "general"


def season_tag_from_month(month: Optional[int]) -> Optional[Dict[str, Any]]:
    if not month:
        return None
    branch = LUNAR_MONTH_BRANCH.get(int(month))
    if not branch:
        return None
    if branch in {"辰", "戌", "丑", "未"}:
        tag = "四季土月"
    elif branch in {"寅", "卯"}:
        tag = "春"
    elif branch in {"巳", "午"}:
        tag = "夏"
    elif branch in {"申", "酉"}:
        tag = "秋"
    elif branch in {"亥", "子"}:
        tag = "冬"
    else:
        tag = "未知"
    return {"lunar_month": month, "month_branch": branch, "season_tag": tag}


def gua_strength(gua: str, season_tag: Optional[str]) -> str:
    if not season_tag:
        return "未知"
    if season_tag == "春":
        if gua in {"震", "巽"}: return "旺"
        if gua in {"坤", "艮"}: return "衰"
    if season_tag == "夏":
        if gua == "离": return "旺"
        if gua in {"乾", "兑"}: return "衰"
    if season_tag == "秋":
        if gua in {"乾", "兑"}: return "旺"
        if gua in {"震", "巽"}: return "衰"
    if season_tag == "冬":
        if gua == "坎": return "旺"
        if gua == "离": return "衰"
    if season_tag == "四季土月":
        if gua in {"坤", "艮"}: return "旺"
        if gua == "坎": return "衰"
    return "平"


def symbols_for_gua(gua: str, max_items: int = 24) -> Dict[str, List[str]]:
    src = CORE_SYMBOLS.get(gua, {})
    out: Dict[str, List[str]] = {}
    used = 0
    # 按解读优先级截断，避免上下文膨胀。
    for category in ["nature", "person", "body", "animal", "object", "color", "direction"]:
        vals = src.get(category, [])
        remaining = max_items - used
        if remaining <= 0:
            break
        if vals:
            out[category] = vals[:remaining]
            used += len(out[category])
    return out


def flatten_symbols(symbols: Dict[str, List[str]], per_category: int = 5) -> str:
    parts = []
    for cat, vals in symbols.items():
        if vals:
            parts.append(f"{cat}:" + "、".join(vals[:per_category]))
    return "；".join(parts)


# ---------------------------------------------------------------------------
# 64 卦资料加载与摘要
# ---------------------------------------------------------------------------

class YijingStore:
    def __init__(self, path: Path | str = DEFAULT_YIJING_PATH):
        self.path = Path(path)
        self.raw: Dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
        self.by_pair: Dict[Tuple[str, str], Tuple[str, Any]] = {}
        self.by_name: Dict[str, Tuple[str, Any]] = {}
        for key, item in self.raw.items():
            up = item.get("up")
            down = item.get("down")
            name = self.name_from_key(key)
            self.by_pair[(up, down)] = (key, item)
            self.by_name[name] = (key, item)

    @staticmethod
    def name_from_key(key: str) -> str:
        return re.sub(r"^\d+", "", key)

    def hexagram_name(self, upper: str, lower: str) -> str:
        pair = self.by_pair.get((upper, lower))
        if pair:
            return self.name_from_key(pair[0])
        return f"{upper}上{lower}下"

    def ref(self, upper: str, lower: str, moving_line: Optional[int] = None, max_chars: int = 520) -> HexagramRef:
        pair = self.by_pair.get((upper, lower))
        if not pair:
            name = f"{upper}上{lower}下"
            return HexagramRef(key=name, name=name, upper=upper, lower=lower, summary="", line_title=None, line_summary=None)
        key, item = pair
        name = self.name_from_key(key)
        sections = item.get("sections") or []
        summary = ""
        if sections:
            summary = self.compact_section(sections[0].get("content", ""), max_chars=max_chars)
        line_title = None
        line_summary = None
        if moving_line is not None and 1 <= moving_line <= 6 and len(sections) > moving_line:
            sec = sections[moving_line]
            line_title = sec.get("section_title")
            line_summary = self.compact_section(sec.get("content", ""), max_chars=max_chars)
        return HexagramRef(key=key, name=name, upper=upper, lower=lower, summary=summary, line_title=line_title, line_summary=line_summary)

    @staticmethod
    def compact_section(text: str, max_chars: int = 520) -> str:
        text = re.sub(r"\n+", "\n", text or "").strip()
        if len(text) <= max_chars:
            return text
        # 优先保留开头的原文、象曰、白话、邵雍/运势等，不做大段全文塞入上下文。
        lines = [x.strip() for x in text.splitlines() if x.strip()]
        selected: List[str] = []
        important = ("原文", "爻辞", "象曰", "白话文解释", "邵雍解", "运势", "事业", "经商", "婚恋", "身体")
        for i, line in enumerate(lines):
            if i < 8 or any(k in line for k in important):
                selected.append(line)
            candidate = "\n".join(selected)
            if len(candidate) >= max_chars:
                return candidate[:max_chars].rstrip() + "…"
        candidate = "\n".join(selected) or text
        return candidate[:max_chars].rstrip() + "…" if len(candidate) > max_chars else candidate


# ---------------------------------------------------------------------------
# 起卦方法
# ---------------------------------------------------------------------------

def divine_by_time(store: YijingStore, args: argparse.Namespace, warnings: List[str]) -> Tuple[str, str, int, Dict[str, Any], List[str], str]:
    if args.year_branch and args.month and args.day and args.hour_branch:
        year_branch = normalize_branch(args.year_branch)
        month = int(args.month)
        day = int(args.day)
        hour_branch = normalize_branch(args.hour_branch)
        lunar_parts = None
    else:
        moment = parse_solar_datetime(args.solar, args.timezone)
        lunar_parts = lunar_time_parts(moment)
        year_branch = normalize_branch(args.year_branch) if args.year_branch else lunar_parts["year_branch"]
        month = int(args.month) if args.month else int(lunar_parts["month"])
        day = int(args.day) if args.day else int(lunar_parts["day"])
        hour_branch = normalize_branch(args.hour_branch) if args.hour_branch else lunar_parts["hour_branch"]
        if args.solar:
            warnings.append("已按给定公历时间转换为农历年月日与时支起卦。")
        else:
            warnings.append("未完整提供农历年月日时，已使用当前/给定公历时间转换后起卦。")

    y = BRANCH_NUM[year_branch]
    h = BRANCH_NUM[hour_branch]
    upper_total = y + month + day
    lower_total = upper_total + h
    upper = gua_from_number(upper_total)
    lower = gua_from_number(lower_total)
    moving = yao_from_number(lower_total)
    inputs: Dict[str, Any] = {
        "calendar": "lunar",
        "year_branch": year_branch,
        "year_number": y,
        "month": month,
        "day": day,
        "hour_branch": hour_branch,
        "hour_number": h,
        "timezone": args.timezone,
    }
    if lunar_parts:
        inputs.update(lunar_parts)
    steps = [
        f"年月日合数：年支 {year_branch}={y} + 月 {month} + 日 {day} = {upper_total}；以八除，余 {mod1(upper_total, 8)}，上卦为 {upper}。",
        f"年月日时总数：{upper_total} + 时支 {hour_branch}={h} = {lower_total}；以八除，余 {mod1(lower_total, 8)}，下卦为 {lower}。",
        f"总数 {lower_total} 以六除，余 {moving}，动爻为 {moving} 爻。",
    ]
    return upper, lower, moving, inputs, steps, "先天：年月日时起卦"


def divine_by_numbers(store: YijingStore, args: argparse.Namespace, warnings: List[str]) -> Tuple[str, str, int, Dict[str, Any], List[str], str]:
    nums = parse_int_list(args.numbers)
    if len(nums) < 1:
        raise ValueError("报数起卦至少需要一个数字")
    hour_branch = normalize_branch(args.hour_branch) if args.hour_branch else None
    hour_num = BRANCH_NUM[hour_branch] if hour_branch else None
    inputs: Dict[str, Any] = {"numbers": nums}
    steps: List[str] = []

    if len(nums) == 1:
        n = nums[0]
        if hour_num is None:
            hb = branch_for_hour(now_in_timezone(args.timezone).hour)
            hour_branch = hb
            hour_num = BRANCH_NUM[hb]
            warnings.append("只报一个数时，按物数/声音占例：该数为上卦，加当前时辰数为下卦与动爻。")
        upper_value = n
        lower_value = n + int(hour_num)
        moving_value = lower_value
        upper = gua_from_number(upper_value)
        lower = gua_from_number(lower_value)
        moving = yao_from_number(moving_value)
        steps = [
            f"报数 {n} 以八除，余 {mod1(n, 8)}，上卦为 {upper}。",
            f"报数 {n} + 时数 {hour_num} = {lower_value}；以八除，余 {mod1(lower_value, 8)}，下卦为 {lower}。",
            f"总数 {moving_value} 以六除，余 {moving}，动爻为 {moving} 爻。",
        ]
    elif len(nums) == 2:
        a, b = nums[:2]
        upper = gua_from_number(a)
        lower = gua_from_number(b)
        moving_value = a + b
        if args.add_time_to_two_number_moving:
            if hour_num is None:
                hb = branch_for_hour(now_in_timezone(args.timezone).hour)
                hour_branch = hb
                hour_num = BRANCH_NUM[hb]
                warnings.append("两数报数设置了加时取动爻，但未给时辰，已使用当前时辰。")
            moving_value += int(hour_num)
        moving = yao_from_number(moving_value)
        steps = [
            f"第一数 {a} 以八除，余 {mod1(a, 8)}，上卦为 {upper}。",
            f"第二数 {b} 以八除，余 {mod1(b, 8)}，下卦为 {lower}。",
            f"动爻总数 {moving_value} 以六除，余 {moving}，动爻为 {moving} 爻。",
        ]
    else:
        a, b, c = nums[:3]
        if len(nums) > 3:
            warnings.append("识别到三个以上报数；默认只取前三个：上卦、下卦、动爻。")
        upper = gua_from_number(a)
        lower = gua_from_number(b)
        moving = yao_from_number(c)
        steps = [
            f"第一数 {a} 以八除，余 {mod1(a, 8)}，上卦为 {upper}。",
            f"第二数 {b} 以八除，余 {mod1(b, 8)}，下卦为 {lower}。",
            f"第三数 {c} 以六除，余 {moving}，动爻为 {moving} 爻。",
        ]
    inputs.update({"hour_branch": hour_branch, "hour_number": hour_num})
    return upper, lower, moving, inputs, steps, "先天/报数：数字起卦"


def split_counts(n: int) -> Tuple[int, int]:
    if n <= 0:
        raise ValueError("字数必须大于 0")
    if n == 1:
        raise ValueError("一字占需要左右笔画/阴阳画信息；请使用 --method stroke --stroke-left/--stroke-right。")
    upper = n // 2
    lower = n - upper
    return upper, lower


def divine_by_text(store: YijingStore, args: argparse.Namespace, warnings: List[str]) -> Tuple[str, str, int, Dict[str, Any], List[str], str]:
    chars = compact_chars(args.text or "")
    n = len(chars)
    if n == 0:
        raise ValueError("文本为空，无法字占")
    upper_len, lower_len = split_counts(n)
    tones = parse_tone_seq(args.tone_seq, expected=n) if args.tone_seq else None
    use_tones = tones is not None and 4 <= n <= 10
    if use_tones:
        upper_value = sum(tones[:upper_len])
        lower_value = sum(tones[upper_len:])
        basis = "平上去入声调数"
    else:
        upper_value = upper_len
        lower_value = lower_len
        basis = "字数"
        if 4 <= n <= 10:
            warnings.append("四字以上至十字，原文宜用平上去入声调数；未提供 --tone-seq，本次按字数分割兜底。")
    upper = gua_from_number(upper_value)
    lower = gua_from_number(lower_value)
    moving_value = upper_value + lower_value
    moving = yao_from_number(moving_value)
    steps = [
        f"净化后字串：{''.join(chars)}；字数 {n}。",
        f"按{'平分' if n % 2 == 0 else '少一字为上、多一字为下'}：上部 {upper_len} 字，下部 {lower_len} 字。",
        f"以{basis}取上卦数 {upper_value}，以八除余 {mod1(upper_value, 8)}，上卦为 {upper}。",
        f"以{basis}取下卦数 {lower_value}，以八除余 {mod1(lower_value, 8)}，下卦为 {lower}。",
        f"上下数合计 {moving_value}，以六除余 {moving}，动爻为 {moving} 爻。",
    ]
    inputs = {"text": args.text, "chars": chars, "char_count": n, "tone_seq": tones}
    return upper, lower, moving, inputs, steps, "先天：字占"


def divine_by_stroke(store: YijingStore, args: argparse.Namespace, warnings: List[str]) -> Tuple[str, str, int, Dict[str, Any], List[str], str]:
    left = int(args.stroke_left)
    right = int(args.stroke_right)
    upper = gua_from_number(left)
    lower = gua_from_number(right)
    total = left + right
    moving = yao_from_number(total)
    steps = [
        f"左部/阳画数 {left} 以八除余 {mod1(left, 8)}，上卦为 {upper}。",
        f"右部/阴画数 {right} 以八除余 {mod1(right, 8)}，下卦为 {lower}。",
        f"左右合数 {total} 以六除余 {moving}，动爻为 {moving} 爻。",
    ]
    return upper, lower, moving, {"stroke_left": left, "stroke_right": right}, steps, "先天：一字左右笔画占"


def normalize_direction(direction: str) -> str:
    value = direction.strip()
    if value not in DIRECTION_GUA:
        raise ValueError(f"未知方位：{direction}；支持 {', '.join(DIRECTION_GUA.keys())}")
    return value


def divine_by_object_or_sound(store: YijingStore, args: argparse.Namespace, warnings: List[str]) -> Tuple[str, str, int, Dict[str, Any], List[str], str]:
    count = args.object_count if args.method == "object" else args.sound_count
    if count is None:
        raise ValueError("物数/声音占需要 --object-count 或 --sound-count")
    count = int(count)
    hour_branch = normalize_branch(args.hour_branch) if args.hour_branch else branch_for_hour(now_in_timezone(args.timezone).hour)
    hour_num = BRANCH_NUM[hour_branch]
    if not args.hour_branch:
        warnings.append("未提供时辰，默认使用当前时辰数。")
    upper = gua_from_number(count)
    inputs: Dict[str, Any] = {"count": count, "hour_branch": hour_branch, "hour_number": hour_num}
    if args.direction:
        direction = normalize_direction(args.direction)
        lower = DIRECTION_GUA[direction]
        lower_num = NUM_BY_GUA[lower]
        moving_total = count + lower_num + hour_num
        moving = yao_from_number(moving_total)
        inputs.update({"direction": direction, "direction_gua": lower, "direction_gua_number": lower_num})
        steps = [
            f"物数/物象数 {count} 以八除余 {mod1(count, 8)}，上卦为 {upper}。",
            f"方位 {direction} 属 {lower}，作下卦。",
            f"物卦数 {count} + 方卦数 {lower_num} + 时数 {hour_num} = {moving_total}；以六除余 {moving}，动爻为 {moving} 爻。",
        ]
        return upper, lower, moving, inputs, steps, "后天：物卦方位占"
    lower_total = count + hour_num
    lower = gua_from_number(lower_total)
    moving = yao_from_number(lower_total)
    kind = "物数占" if args.method == "object" else "声音占"
    steps = [
        f"数量/声数 {count} 以八除余 {mod1(count, 8)}，上卦为 {upper}。",
        f"数量/声数 {count} + 时数 {hour_num} = {lower_total}；以八除余 {mod1(lower_total, 8)}，下卦为 {lower}。",
        f"总数 {lower_total} 以六除余 {moving}，动爻为 {moving} 爻。",
    ]
    return upper, lower, moving, inputs, steps, f"先天：{kind}"


# ---------------------------------------------------------------------------
# 汇总、上下文生成、输出
# ---------------------------------------------------------------------------

def build_result(store: YijingStore, args: argparse.Namespace) -> ReadingResult:
    warnings: List[str] = []
    method = args.method
    if method == "auto":
        if args.numbers:
            method = "numbers"
        elif args.text:
            method = "text"
        elif args.stroke_left is not None and args.stroke_right is not None:
            method = "stroke"
        elif args.object_count is not None:
            method = "object"
        elif args.sound_count is not None:
            method = "sound"
        else:
            method = "time"
    dispatch = {
        "time": divine_by_time,
        "numbers": divine_by_numbers,
        "text": divine_by_text,
        "stroke": divine_by_stroke,
        "object": divine_by_object_or_sound,
        "sound": divine_by_object_or_sound,
    }
    if method not in dispatch:
        raise ValueError(f"未知起卦方法：{method}")
    args.method = method
    upper, lower, moving, inputs, method_steps, method_kind = dispatch[method](store, args, warnings)

    changed_upper, changed_lower = changed_gua(upper, lower, moving)
    mutual_upper, mutual_lower = mutual_gua(upper, lower)
    body, use, body_step = body_use(upper, lower, moving)
    body_el = ELEMENT_BY_GUA[body]
    use_el = ELEMENT_BY_GUA[use]
    relation = element_relation(body_el, use_el)

    main_ref = store.ref(upper, lower, moving_line=moving, max_chars=args.max_yijing_chars)
    changed_ref = store.ref(changed_upper, changed_lower, max_chars=args.max_yijing_chars)
    mutual_ref = store.ref(mutual_upper, mutual_lower, max_chars=240)

    topic_key = normalize_topic(args.topic, args.question or "")
    domain = DOMAIN_RULES[topic_key]
    month = inputs.get("month")
    season = season_tag_from_month(month)
    season_tag = season.get("season_tag") if season else None

    calc = {
        "upper_gua": upper,
        "lower_gua": lower,
        "upper_number": NUM_BY_GUA[upper],
        "lower_number": NUM_BY_GUA[lower],
        "moving_line": moving,
        "changed_upper_gua": changed_upper,
        "changed_lower_gua": changed_lower,
        "mutual_upper_gua": mutual_upper,
        "mutual_lower_gua": mutual_lower,
    }
    hexagrams = {
        "main": {"name": main_ref.name, "upper": upper, "lower": lower, "key": main_ref.key},
        "changed": {"name": changed_ref.name, "upper": changed_upper, "lower": changed_lower, "key": changed_ref.key},
        "mutual": {"name": mutual_ref.name, "upper": mutual_upper, "lower": mutual_lower, "key": mutual_ref.key},
    }
    ti_yong = {
        "body_gua": body,
        "body_element": body_el,
        "use_gua": use,
        "use_element": use_el,
        "relation": relation,
        "judgement_hint": JUDGEMENT_BY_RELATION[relation],
        "body_use_step": body_step,
    }
    changed_relations = [
        {"gua": changed_upper, "element": ELEMENT_BY_GUA[changed_upper], "relation_to_body": relation_to_body(body_el, ELEMENT_BY_GUA[changed_upper])},
        {"gua": changed_lower, "element": ELEMENT_BY_GUA[changed_lower], "relation_to_body": relation_to_body(body_el, ELEMENT_BY_GUA[changed_lower])},
    ]
    mutual_relations = [
        {"gua": mutual_upper, "element": ELEMENT_BY_GUA[mutual_upper], "relation_to_body": relation_to_body(body_el, ELEMENT_BY_GUA[mutual_upper])},
        {"gua": mutual_lower, "element": ELEMENT_BY_GUA[mutual_lower], "relation_to_body": relation_to_body(body_el, ELEMENT_BY_GUA[mutual_lower])},
    ]
    five_element_analysis = {
        "body_use": relation,
        "body_use_hint": JUDGEMENT_BY_RELATION[relation],
        "mutual_relations_to_body": mutual_relations,
        "changed_relations_to_body": changed_relations,
        "season": season,
        "body_strength": gua_strength(body, season_tag),
        "use_strength": gua_strength(use, season_tag),
    }
    symbols = {
        "body": {"gua": body, "symbols": symbols_for_gua(body, args.max_symbols)},
        "use": {"gua": use, "symbols": symbols_for_gua(use, args.max_symbols)},
        "mutual_upper": {"gua": mutual_upper, "symbols": symbols_for_gua(mutual_upper, 12)},
        "mutual_lower": {"gua": mutual_lower, "symbols": symbols_for_gua(mutual_lower, 12)},
    }
    yijing_reference = {
        "main_summary": main_ref.summary,
        "moving_line_title": main_ref.line_title,
        "moving_line_summary": main_ref.line_summary,
        "changed_summary": changed_ref.summary,
    }
    rules = {
        "topic_key": topic_key,
        "topic_name": domain["name"],
        "body_role": domain["body_role"],
        "use_role": domain["use_role"],
        "matched_rule": domain["rules"].get(relation, DOMAIN_RULES["general"]["rules"].get(relation)),
    }
    steps = method_steps + [
        f"本卦为 {main_ref.name}（上{upper}下{lower}），{moving} 爻动。",
        f"{body_step}",
        f"体卦 {body} 属{body_el}，用卦 {use} 属{use_el}，关系为：{relation}。",
        f"动爻变后为 {changed_ref.name}（上{changed_upper}下{changed_lower}）；互卦为 {mutual_ref.name}（上互{mutual_upper}、下互{mutual_lower}）。",
    ]

    result_without_context = {
        "question": args.question or "",
        "topic": rules["topic_name"],
        "method": method,
        "method_kind": method_kind,
        "inputs": inputs,
        "calc": calc,
        "hexagrams": hexagrams,
        "ti_yong": ti_yong,
        "five_element_analysis": five_element_analysis,
        "symbols": symbols,
        "yijing_reference": yijing_reference,
        "rules": rules,
        "steps": steps,
        "warnings": warnings,
    }
    llm_context = render_llm_context(result_without_context)
    return ReadingResult(llm_context=llm_context, **result_without_context)


def render_llm_context(data: Dict[str, Any]) -> str:
    calc = data["calc"]
    ti = data["ti_yong"]
    hx = data["hexagrams"]
    fa = data["five_element_analysis"]
    sy = data["symbols"]
    rules = data["rules"]
    yj = data["yijing_reference"]
    warnings = data.get("warnings") or []
    warning_text = "\n".join([f"- {w}" for w in warnings]) if warnings else "- 无"
    steps_text = "\n".join([f"{i+1}. {s}" for i, s in enumerate(data["steps"])])
    mutual_text = "；".join([f"{x['gua']}({x['element']}):{x['relation_to_body']}" for x in fa["mutual_relations_to_body"]])
    changed_text = "；".join([f"{x['gua']}({x['element']}):{x['relation_to_body']}" for x in fa["changed_relations_to_body"]])
    season = fa.get("season") or {}
    return f"""【梅花易数确定性测算结果】
问题：{data.get('question') or '未提供'}
问题类型：{rules['topic_name']}；体代表：{rules['body_role']}；用代表：{rules['use_role']}
起卦法：{data['method_kind']}

【卦象】
本卦：{hx['main']['name']}（上{calc['upper_gua']}下{calc['lower_gua']}）
动爻：{calc['moving_line']}爻
变卦：{hx['changed']['name']}（上{calc['changed_upper_gua']}下{calc['changed_lower_gua']}）
互卦：{hx['mutual']['name']}（上互{calc['mutual_upper_gua']}、下互{calc['mutual_lower_gua']}）

【体用与五行】
体卦：{ti['body_gua']}，五行：{ti['body_element']}
用卦：{ti['use_gua']}，五行：{ti['use_element']}
体用关系：{ti['relation']}。提示：{ti['judgement_hint']}
本领域匹配规则：{rules['matched_rule']}

【互变对体】
互卦对体：{mutual_text}
变卦对体：{changed_text}
时令：{season.get('season_tag', '未知')}（月支：{season.get('month_branch', '未知')}）；体卦旺衰：{fa.get('body_strength')}；用卦旺衰：{fa.get('use_strength')}

【本次相关类象】
体卦{sy['body']['gua']}：{flatten_symbols(sy['body']['symbols'])}
用卦{sy['use']['gua']}：{flatten_symbols(sy['use']['symbols'])}
上互{sy['mutual_upper']['gua']}：{flatten_symbols(sy['mutual_upper']['symbols'], 3)}
下互{sy['mutual_lower']['gua']}：{flatten_symbols(sy['mutual_lower']['symbols'], 3)}

【周易参考】
本卦摘要：{yj.get('main_summary') or '无'}
动爻参考：{yj.get('moving_line_title') or '无'}\n{yj.get('moving_line_summary') or ''}
变卦摘要：{yj.get('changed_summary') or '无'}

【计算步骤】
{steps_text}

【警告/不确定项】
{warning_text}

【给大模型的解读要求】
只基于上述确定性结果进行解读；不要重新手算卦象。输出时按“结论倾向 → 起卦链路 → 体用生克 → 互卦/变卦 → 类象映射 → 建议/应期”的顺序。涉及现实决策时保持审慎，不做绝对断言。""".strip()


def render_markdown(result: ReadingResult) -> str:
    d = asdict(result)
    warnings = "\n".join(f"> ⚠️ {w}" for w in result.warnings)
    steps = "\n".join(f"{i+1}. {s}" for i, s in enumerate(result.steps))
    return f"""# 梅花易数测算结果
{warnings}

## 核心卦象
- 本卦：{result.hexagrams['main']['name']}（上{result.calc['upper_gua']}下{result.calc['lower_gua']}）
- 动爻：{result.calc['moving_line']} 爻
- 变卦：{result.hexagrams['changed']['name']}（上{result.calc['changed_upper_gua']}下{result.calc['changed_lower_gua']}）
- 互卦：{result.hexagrams['mutual']['name']}（上互{result.calc['mutual_upper_gua']}，下互{result.calc['mutual_lower_gua']}）

## 体用
- 体卦：{result.ti_yong['body_gua']}（{result.ti_yong['body_element']}）
- 用卦：{result.ti_yong['use_gua']}（{result.ti_yong['use_element']}）
- 关系：{result.ti_yong['relation']}
- 提示：{result.ti_yong['judgement_hint']}
- 本领域规则：{result.rules['matched_rule']}

## 步骤
{steps}

## 可交给大模型的上下文
```text
{result.llm_context}
```
""".strip()


def cmd_divine(args: argparse.Namespace) -> int:
    store = YijingStore(args.yijing)
    result = build_result(store, args)
    if args.format == "json":
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    elif args.format == "context":
        print(result.llm_context)
    elif args.format == "markdown":
        print(render_markdown(result))
    else:
        raise ValueError(f"未知输出格式：{args.format}")
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    store = YijingStore(args.yijing)
    if args.kind == "hexagram":
        name = args.keyword
        if name in store.by_name:
            key, item = store.by_name[name]
            data = {"key": key, "name": name, "up": item.get("up"), "down": item.get("down"), "sections": item.get("sections", [])[: args.limit]}
        else:
            matches = []
            for n, pair in store.by_name.items():
                if name in n:
                    key, item = pair
                    matches.append({"key": key, "name": n, "up": item.get("up"), "down": item.get("down")})
            data = matches[: args.limit]
    elif args.kind == "gua":
        gua = args.keyword.strip()
        data = {"gua": gua, "number": NUM_BY_GUA.get(gua), "element": ELEMENT_BY_GUA.get(gua), "lines_bottom_to_top": LINES_BY_GUA.get(gua), "symbols": symbols_for_gua(gua, 99)}
    elif args.kind == "symbol":
        kw = args.keyword.strip()
        matches = []
        for gua, cats in CORE_SYMBOLS.items():
            for cat, vals in cats.items():
                for v in vals:
                    if kw in v or v in kw:
                        matches.append({"symbol": v, "gua": gua, "category": cat, "element": ELEMENT_BY_GUA[gua]})
        data = matches[: args.limit]
    else:
        raise ValueError("kind must be hexagram/gua/symbol")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="梅花易数 Skill 确定性引擎：起卦、体用、生克、互变、64卦摘要、LLM上下文")
    p.add_argument("--yijing", default=str(DEFAULT_YIJING_PATH), help="64卦 JSON 路径")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("divine", help="起卦并输出结构化结果/context")
    d.add_argument("--method", choices=["auto", "time", "numbers", "text", "stroke", "object", "sound"], default="auto")
    d.add_argument("--question", default="", help="用户问题，原样进入上下文")
    d.add_argument("--topic", default="general", help="问题类型：general/career/wealth/relationship/health/travel/lost_item，或中文别名如 求财/婚姻/工作")
    d.add_argument("--numbers", help="报数，如 '12'、'12 34'、'12 34 5'")
    d.add_argument("--text", help="字占文本")
    d.add_argument("--tone-seq", help="字音序列：平=1，上=2，去=3，入=4；如 '1,4,3,1'")
    d.add_argument("--stroke-left", type=int, help="一字占：左部/阳画数")
    d.add_argument("--stroke-right", type=int, help="一字占：右部/阴画数")
    d.add_argument("--object-count", type=int, help="物数占：物的数量；若给 --direction 则按物卦方位占")
    d.add_argument("--sound-count", type=int, help="声音占：声数/敲击数/鸣叫数")
    d.add_argument("--direction", help="方位：东、西、南、北、西北、东南、东北、西南，或乾方等")
    d.add_argument("--solar", help="公历时间，格式 YYYY-MM-DD 或 YYYY-MM-DD HH:MM；未给完整农历时使用")
    d.add_argument("--year-branch", help="年支，如 辰")
    d.add_argument("--month", type=int, help="农历月数，正月=1，腊月=12")
    d.add_argument("--day", type=int, help="农历日数，初一=1，三十=30")
    d.add_argument("--hour-branch", help="时支，如 申 或 申时")
    d.add_argument("--timezone", default=DEFAULT_TZ)
    d.add_argument("--add-time-to-two-number-moving", action="store_true", help="两数报数时，动爻总数额外加时数")
    d.add_argument("--format", choices=["json", "context", "markdown"], default="json")
    d.add_argument("--max-yijing-chars", type=int, default=520, help="卦/爻摘要最大字符数")
    d.add_argument("--max-symbols", type=int, default=24, help="每个体/用卦最多注入多少个类象")
    d.set_defaults(func=cmd_divine)

    q = sub.add_parser("query", help="轻量查询：不做图谱漫游，只查硬编码小表或64卦索引")
    q.add_argument("kind", choices=["hexagram", "gua", "symbol"])
    q.add_argument("keyword")
    q.add_argument("--limit", type=int, default=8)
    q.set_defaults(func=cmd_query)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
