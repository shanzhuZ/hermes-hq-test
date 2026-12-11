# -*- coding: utf-8 -*-
"""人物画像字段（与 plugins/xw-ingest/tag_dimensions.py / test.json 对齐）。"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

ARRAY_FIELDS: Tuple[str, ...] = (
    "status",
    "country_region",
    "industry",
    "work_skills",
    "education_experience",
    "education_level",
    "age_generation",
    "public_expression",
    "personality_traits",
    "social_interaction_style",
    "social_activity",
    "interests",
    "career_background",
    "business_resources",
    "public_needs",
    "business_intent",
    "network_experience",
    "social_professional_level",
)

ENUM_OPTIONS: Dict[str, Tuple[str, ...]] = {
    "status": ("活跃", "低活跃", "不活跃", "未知"),
    "education_level": ("高中及以下", "大专", "本科", "硕士", "博士", "未知"),
    "public_expression": ("积极正面", "中立客观", "批评性", "未知"),
    "social_activity": ("高", "中", "低", "未知"),
}

FIELD_DESCRIPTIONS: Dict[str, str] = {
    "person_name": "调研目标主名称",
    "status": "人物状态：活跃/低活跃/不活跃/未知",
    "country_region": "国家/地区",
    "industry": "所属行业",
    "work_skills": "工作技能",
    "education_experience": "教育经历",
    "education_level": "教育程度",
    "age_generation": "年龄及出生年代",
    "public_expression": "对华公开表达特征",
    "personality_traits": "性格特征",
    "social_interaction_style": "社交互动风格",
    "social_activity": "社交活跃度：高/中/低/未知",
    "interests": "兴趣爱好",
    "career_background": "职业背景",
    "business_resources": "商业资源",
    "public_needs": "公开需求",
    "business_intent": "商业合作意向",
    "network_experience": "A链路及关联经历",
    "social_professional_level": "社会及职业层级",
    "social_links": "社交平台链接",
    "research_evidence": "调研证据",
    "research_evidence.confidence": "资料可信度 high/medium/low",
}

# 可用于 JSON_CONTAINS 筛人的字段
FILTERABLE_FIELDS = frozenset(ARRAY_FIELDS) | {"research_evidence.confidence"}

CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}
CONFIDENCE_VALUES = frozenset({"high", "medium", "low"})


def is_known_field(code: str) -> bool:
    c = (code or "").strip()
    return c in FILTERABLE_FIELDS or c in FIELD_DESCRIPTIONS


def confidences_at_least(min_confidence: str) -> List[str]:
    floor = CONFIDENCE_RANK.get((min_confidence or "medium").strip().lower(), 2)
    return [k for k, v in CONFIDENCE_RANK.items() if v >= floor]


def dimensions_payload() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = [
        {
            "field": "person_name",
            "dimension_code": "person_name",
            "label": FIELD_DESCRIPTIONS["person_name"],
            "type": "string",
            "filter_hint": "画像字段；筛人请用任务侧短标题/正文检索，不走 JSON_CONTAINS",
        }
    ]
    for code in ARRAY_FIELDS:
        item: Dict[str, Any] = {
            "field": code,
            "dimension_code": code,  # 兼容旧参数名
            "label": FIELD_DESCRIPTIONS.get(code, ""),
            "type": "TaggedValue[]",
            "item_shape": {
                "value": "string",
                "source_urls": "string[]",
                "note": "string",
                "confidence": "high|medium|low",
            },
            "filter_hint": "筛选时 value 填要匹配的单个中文取值（匹配 $[*].value）",
        }
        if code in ENUM_OPTIONS:
            item["enum"] = list(ENUM_OPTIONS[code])
        out.append(item)
    out.append(
        {
            "field": "research_evidence.confidence",
            "dimension_code": "research_evidence.confidence",
            "label": FIELD_DESCRIPTIONS["research_evidence.confidence"],
            "type": "string",
            "enum": sorted(CONFIDENCE_VALUES),
        }
    )
    return out
