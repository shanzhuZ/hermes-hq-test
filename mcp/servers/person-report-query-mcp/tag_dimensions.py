# -*- coding: utf-8 -*-
"""成报结构化标签受控维度（与 plugins/xw-ingest/tag_dimensions.py 对齐）。"""

from __future__ import annotations

from typing import Dict, List

TAG_DIMENSIONS: Dict[str, str] = {
    "ethnicity_foreign_non_chinese": "主体民族：外籍非华人",
    "personality_extrovert": "性格外向（多平台自拍/日常/活动；爱好如徒步、唱歌等）",
    "platform_consulting_trade_law_media": "自带平台：咨询/贸易/律所/媒体等或自雇于此类",
    "motive_political": "动机明确·zz：公开反体制/反建制，或少数族裔、性少数等公开身份相关动机线索",
    "motive_economic": "动机明确·经济：公开可检索资产/公司收入线索，或涉赌/借贷等公开信息",
    "motive_emotional": "动机明确·情感：公开婚恋状态异常（离异/单亲等）或交友相关公开线索",
    "link_a_social_or_travel_or_edu": "涉A链路总括：社交圈/出行/学历任一涉A公开线索",
    "link_a_travel_5y": "涉A：近5年赴A行程（公开可见）",
    "link_a_edu_sais": "涉A学历：Johns Hopkins SAIS",
    "link_a_edu_kennedy": "涉A学历：Harvard Kennedy School",
    "link_a_edu_gwu": "涉A学历：George Washington University",
    "link_a_edu_american": "涉A学历：American University",
    "status_high": "层次较高：学历/职业社会地位/收入偏高",
    "age_80s": "年纪较轻：80后（公开出生年可判）",
}

TAG_VALUES = frozenset({"yes", "no", "unknown"})
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}


def is_known_dimension(code: str) -> bool:
    return (code or "").strip() in TAG_DIMENSIONS


def confidences_at_least(min_confidence: str) -> List[str]:
    """min_confidence=medium → ['high','medium']。"""
    floor = CONFIDENCE_RANK.get((min_confidence or "medium").strip().lower(), 2)
    return [k for k, v in CONFIDENCE_RANK.items() if v >= floor]


def dimensions_payload() -> List[Dict[str, str]]:
    return [
        {"dimension_code": code, "label": label}
        for code, label in TAG_DIMENSIONS.items()
    ]
