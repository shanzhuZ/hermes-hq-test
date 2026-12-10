# -*- coding: utf-8 -*-
"""成报后人物画像打标：对齐 test.json 字段结构。"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Tuple

# 顶层数组字段（顺序与 test.json 一致）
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

SOCIAL_LINK_KEYS: Tuple[str, ...] = (
    "instagram",
    "facebook",
    "linkedin",
    "tiktok",
    "youtube",
    "x",
)

# 固定选项（数组承载；无依据用 []，不要硬猜）
ENUM_OPTIONS: Dict[str, Tuple[str, ...]] = {
    "status": ("活跃", "低活跃", "不活跃", "未知"),
    "education_level": ("高中及以下", "大专", "本科", "硕士", "博士", "未知"),
    "public_expression": ("积极正面", "中立客观", "批评性", "未知"),
    "social_activity": ("高", "中", "低", "未知"),
}

CONFIDENCE_VALUES = frozenset({"high", "medium", "low"})

FIELD_DESCRIPTIONS: Dict[str, str] = {
    "status": "人物状态：活跃/低活跃/不活跃/未知",
    "country_region": "国家/地区（公开资料明确显示，勿凭姓名推测）",
    "industry": "所属行业（可多选）",
    "work_skills": "工作技能（须有履历依据）",
    "education_experience": "教育经历（院校/专业/留学等）",
    "education_level": "教育程度：高中及以下/大专/本科/硕士/博士/未知",
    "age_generation": "年龄及出生年代（如80后；不可凭照片推测）",
    "public_expression": "对华公开表达：积极正面/中立客观/批评性/未知",
    "personality_traits": "性格特征（须有公开行为依据）",
    "social_interaction_style": "社交互动风格（经常分享/主动互动等）",
    "social_activity": "社交活跃度：高/中/低/未知",
    "interests": "兴趣爱好",
    "career_background": "职业背景",
    "business_resources": "商业资源（本人公开创办/经营/参与管理的机构等）",
    "public_needs": "公开需求及关注方向",
    "business_intent": "商业合作意向（仅明确公开证据）",
    "network_experience": "A链路及关联经历（公开合作/任职/校友等）",
    "social_professional_level": "社会及职业层级",
    "social_links": "社交平台链接（固定六平台；未认定填空串）",
    "research_evidence": "调研证据：source_urls/last_verified/confidence",
}

# 兼容旧 MCP/文档引用
TAG_DIMENSIONS: Dict[str, str] = dict(FIELD_DESCRIPTIONS)
TAG_VALUES = frozenset({"yes", "no", "unknown"})  # 旧值；新画像不用
TAG_CONFIDENCE = CONFIDENCE_VALUES

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def empty_profile() -> Dict[str, Any]:
    """完整空模板（与 test.json 字段一致）。"""
    links = {k: "" for k in SOCIAL_LINK_KEYS}
    return {
        **{k: [] for k in ARRAY_FIELDS},
        "social_links": links,
        "research_evidence": {
            "source_urls": [],
            "last_verified": "",
            "confidence": "",
        },
    }


def is_known_dimension(code: str) -> bool:
    """兼容旧名：顶层字段名视为已知。"""
    return (code or "").strip() in FIELD_DESCRIPTIONS


def dimensions_payload() -> List[Dict[str, Any]]:
    """供 list_tag_dimensions / 工具说明。"""
    out: List[Dict[str, Any]] = []
    for code in list(ARRAY_FIELDS) + ["social_links", "research_evidence"]:
        item: Dict[str, Any] = {
            "field": code,
            "description": FIELD_DESCRIPTIONS.get(code, ""),
            "type": "object" if code in ("social_links", "research_evidence") else "string[]",
        }
        if code in ENUM_OPTIONS:
            item["enum"] = list(ENUM_OPTIONS[code])
        if code == "social_links":
            item["keys"] = list(SOCIAL_LINK_KEYS)
        if code == "research_evidence":
            item["keys"] = ["source_urls", "last_verified", "confidence"]
            item["confidence_enum"] = sorted(CONFIDENCE_VALUES)
        out.append(item)
    return out


def _as_string_list(raw: Any, field: str, errors: List[str]) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s] if s else []
    if not isinstance(raw, list):
        errors.append(f"{field} 须为字符串数组")
        return []
    out: List[str] = []
    for i, item in enumerate(raw):
        if item is None:
            continue
        if not isinstance(item, (str, int, float)):
            errors.append(f"{field}[{i}] 须为字符串")
            continue
        s = str(item).strip()
        if s:
            out.append(s[:256])
    return out


def _normalize_social_links(raw: Any, errors: List[str]) -> Dict[str, str]:
    base = {k: "" for k in SOCIAL_LINK_KEYS}
    if raw is None or raw == "":
        return base
    if not isinstance(raw, dict):
        errors.append("social_links 须为对象")
        return base
    for k in raw.keys():
        key = str(k).strip().lower()
        if key not in SOCIAL_LINK_KEYS:
            errors.append(f"social_links 不允许字段: {k}")
    for k in SOCIAL_LINK_KEYS:
        if k not in raw:
            continue
        v = raw.get(k)
        if v is None:
            base[k] = ""
        elif isinstance(v, str):
            base[k] = v.strip()[:1024]
        else:
            errors.append(f"social_links.{k} 须为字符串")
            base[k] = ""
    return base


def _normalize_research_evidence(raw: Any, errors: List[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "source_urls": [],
        "last_verified": "",
        "confidence": "",
    }
    if raw is None or raw == "":
        return out
    if not isinstance(raw, dict):
        errors.append("research_evidence 须为对象")
        return out
    urls = _as_string_list(raw.get("source_urls"), "research_evidence.source_urls", errors)
    out["source_urls"] = [u[:1024] for u in urls]
    lv = raw.get("last_verified")
    if lv is None or lv == "":
        out["last_verified"] = ""
    elif isinstance(lv, str):
        s = lv.strip()
        if not s:
            out["last_verified"] = ""
        elif not _DATE_RE.match(s):
            errors.append("research_evidence.last_verified 须为 YYYY-MM-DD")
            out["last_verified"] = ""
        else:
            out["last_verified"] = s
    else:
        errors.append("research_evidence.last_verified 须为字符串")
    conf = raw.get("confidence")
    if conf is None or conf == "":
        out["confidence"] = ""
    else:
        c = str(conf).strip().lower()
        if c not in CONFIDENCE_VALUES:
            errors.append("research_evidence.confidence 须为 high/medium/low")
            out["confidence"] = ""
        else:
            out["confidence"] = c
    return out


def normalize_profile(raw: Any) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """
    校验并规范化画像对象。
    返回 (profile, errors)；errors 非空时 profile 仍尽量给出规范化结果供调试，
    调用方应在 errors 非空时拒绝入库。
    """
    errors: List[str] = []
    if raw is None:
        return None, ["profile_required"]
    if isinstance(raw, str):
        import json

        try:
            raw = json.loads(raw)
        except Exception:
            return None, ["profile 须为 JSON 对象"]
    if not isinstance(raw, dict):
        return None, ["profile 须为对象"]

    # 兼容误把整份包在 profile 键下再包一层
    if "profile" in raw and isinstance(raw.get("profile"), dict) and not any(
        k in raw for k in ARRAY_FIELDS
    ):
        raw = raw["profile"]

    out = empty_profile()
    for field in ARRAY_FIELDS:
        vals = _as_string_list(raw.get(field), field, errors)
        if field in ENUM_OPTIONS:
            allowed = set(ENUM_OPTIONS[field])
            bad = [v for v in vals if v not in allowed]
            if bad:
                errors.append(
                    f"{field} 取值须在 {list(ENUM_OPTIONS[field])} 内，非法: {bad}"
                )
                vals = [v for v in vals if v in allowed]
        out[field] = vals

    out["social_links"] = _normalize_social_links(raw.get("social_links"), errors)
    out["research_evidence"] = _normalize_research_evidence(
        raw.get("research_evidence"), errors
    )
    return out, errors


def profile_from_row(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """从表行组装 test.json 形状对象（不含 task_id/时间）。"""
    if not row:
        return None
    import json

    def _parse(v: Any, default: Any) -> Any:
        if v is None:
            return copy.deepcopy(default)
        if isinstance(v, (dict, list)):
            return v
        if isinstance(v, (bytes, bytearray)):
            v = v.decode("utf-8", errors="replace")
        if isinstance(v, str):
            s = v.strip()
            if not s:
                return copy.deepcopy(default)
            try:
                return json.loads(s)
            except Exception:
                return copy.deepcopy(default)
        return v

    out = empty_profile()
    for field in ARRAY_FIELDS:
        out[field] = _parse(row.get(field), [])
        if not isinstance(out[field], list):
            out[field] = []
    out["social_links"] = _parse(row.get("social_links"), {k: "" for k in SOCIAL_LINK_KEYS})
    if not isinstance(out["social_links"], dict):
        out["social_links"] = {k: "" for k in SOCIAL_LINK_KEYS}
    out["research_evidence"] = _parse(
        row.get("research_evidence"),
        {"source_urls": [], "last_verified": "", "confidence": ""},
    )
    if not isinstance(out["research_evidence"], dict):
        out["research_evidence"] = {
            "source_urls": [],
            "last_verified": "",
            "confidence": "",
        }
    return out
