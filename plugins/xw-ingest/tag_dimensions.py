# -*- coding: utf-8 -*-
"""成报前人物画像打标：数组字段每条取值必须自带佐证。"""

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

# 行为/表达类：不能只写短 note 或只贴主页；须具体帖文/页面链接或充分文字摘录
BEHAVIOR_FIELDS = frozenset(
    {
        "public_expression",
        "personality_traits",
        "social_interaction_style",
        "social_activity",
        "interests",
        "public_needs",
        "business_intent",
        "status",
    }
)

# note 长度下限（字符，去空白后）
MIN_NOTE_WITH_URLS = 40
MIN_NOTE_ONLY = 80
MIN_NOTE_BEHAVIOR = 60
MIN_BEHAVIOR_URLS = 2
NOTE_MAX_LEN = 1500

FIELD_DESCRIPTIONS: Dict[str, str] = {
    "person_name": "调研目标主名称（必填；成报/列表短标题用，如 Jensen Huang）",
    "status": "人物状态：活跃/低活跃/不活跃/未知；每条须带佐证",
    "country_region": "国家/地区（公开资料明确显示，勿凭姓名推测）；每条须带佐证",
    "industry": "所属行业（可多选）；每条须带佐证",
    "work_skills": "工作技能（须有履历依据）；每条须带佐证",
    "education_experience": "教育经历（院校/专业/留学等）；每条须带佐证",
    "education_level": "教育程度：高中及以下/大专/本科/硕士/博士/未知；每条须带佐证",
    "age_generation": "年龄及出生年代（如80后；不可凭照片推测）；每条须带佐证",
    "public_expression": "对华公开表达：积极正面/中立客观/批评性/未知；每条须带佐证",
    "personality_traits": "性格特征（须有公开行为依据）；每条须带佐证",
    "social_interaction_style": "社交互动风格；每条须带佐证",
    "social_activity": "社交活跃度：高/中/低/未知；每条须带佐证",
    "interests": "兴趣爱好；每条须带佐证",
    "career_background": "职业背景；每条须带佐证",
    "business_resources": "商业资源；每条须带佐证",
    "public_needs": "公开需求及关注方向；每条须带佐证",
    "business_intent": "商业合作意向（仅明确公开证据）；每条须带佐证",
    "network_experience": "A链路及关联经历；每条须带佐证",
    "social_professional_level": "社会及职业层级；每条须带佐证",
    "social_links": "社交平台链接；有 URL 时须带佐证，空串表示未认定",
    "research_evidence": "整份调研总览：source_urls/last_verified/confidence",
}

# 兼容旧 MCP/文档引用
TAG_DIMENSIONS: Dict[str, str] = dict(FIELD_DESCRIPTIONS)
TAG_VALUES = frozenset({"yes", "no", "unknown"})  # 旧值；新画像不用
TAG_CONFIDENCE = CONFIDENCE_VALUES

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HTTP_RE = re.compile(r"^https?://", re.I)


def empty_profile() -> Dict[str, Any]:
    """完整空模板。"""
    links = {k: {"url": "", "source_urls": [], "note": "", "confidence": ""} for k in SOCIAL_LINK_KEYS}
    return {
        "person_name": "",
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
    out: List[Dict[str, Any]] = [
        {
            "field": "person_name",
            "description": FIELD_DESCRIPTIONS["person_name"],
            "type": "string",
            "required": True,
        }
    ]
    for code in list(ARRAY_FIELDS) + ["social_links", "research_evidence"]:
        item: Dict[str, Any] = {
            "field": code,
            "description": FIELD_DESCRIPTIONS.get(code, ""),
            "type": "object" if code in ("social_links", "research_evidence") else "TaggedValue[]",
        }
        if code in ENUM_OPTIONS:
            item["enum"] = list(ENUM_OPTIONS[code])
        if code in ARRAY_FIELDS:
            item["item_shape"] = {
                "value": "string（必填）",
                "source_urls": "string[]（行为类至少2条内容permalink，勿只填主页）",
                "note": "string（有链接≥40/60字；无链接≥80字；须写具体依据）",
                "confidence": "high|medium|low（可选）",
            }
        if code == "social_links":
            item["keys"] = list(SOCIAL_LINK_KEYS)
            item["item_shape"] = {
                "url": "string（空串=未认定，无需佐证）",
                "source_urls": "string[]（url 非空时与 note 至少填其一）",
                "note": "string",
                "confidence": "high|medium|low（可选）",
            }
        if code == "research_evidence":
            item["keys"] = ["source_urls", "last_verified", "confidence"]
            item["confidence_enum"] = sorted(CONFIDENCE_VALUES)
        out.append(item)
    return out


def _as_url_list(raw: Any, field: str, errors: List[str]) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        return [s[:1024]] if s else []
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
            out.append(s[:1024])
    return out


def _normalize_confidence(raw: Any, field: str, errors: List[str]) -> str:
    if raw is None or raw == "":
        return ""
    c = str(raw).strip().lower()
    if c not in CONFIDENCE_VALUES:
        errors.append(f"{field} 须为 high/medium/low")
        return ""
    return c


def _has_evidence(source_urls: List[str], note: str) -> bool:
    return bool(source_urls) or bool((note or "").strip())


def _is_profile_home_url(url: str) -> bool:
    """主页/频道根路径（不足以支撑「多次发文」类结论）。"""
    u = (url or "").strip().lower()
    if not u:
        return False
    # 带 status/posts/activity 等视为具体内容
    if re.search(
        r"/(status|statuses|posts|pulse|activity-|ugcPost-|watch\?|p/|reel/)",
        u,
        re.I,
    ):
        return False
    if re.search(r"(?:twitter|x)\.com/[^/]+/?$", u):
        return True
    if re.search(r"linkedin\.com/in/[^/]+/?$", u):
        return True
    if re.search(r"instagram\.com/[^/]+/?$", u):
        return True
    if re.search(r"(?:youtube\.com/(?:@|channel/|c/)|youtu\.be/)[^/]+/?$", u):
        return True
    return False


def _content_urls(urls: List[str]) -> List[str]:
    return [u for u in urls if not _is_profile_home_url(u)]


def _validate_evidence_quality(
    field: str,
    prefix: str,
    value_s: str,
    urls: List[str],
    note: str,
    errors: List[str],
) -> None:
    """有取值时：佐证须具体；行为类优先多条内容链 + 充分 note。"""
    note_s = (note or "").strip()
    if not _has_evidence(urls, note_s):
        errors.append(f"{prefix} 须提供佐证：source_urls 非空 或 note 非空")
        return

    # 「未知」等占位：说明「为何无法判定」即可，不强制内容链
    placeholder = value_s in ("未知", "暂无明确需求")
    if placeholder:
        if len(note_s) < MIN_NOTE_WITH_URLS:
            errors.append(
                f"{prefix}.note 至少 {MIN_NOTE_WITH_URLS} 字，"
                f"须说明为何标「{value_s}」（查了什么、缺什么），当前 {len(note_s)} 字"
            )
        return

    # 仅 note：必须写清依据，禁止几个字糊弄
    if not urls:
        if len(note_s) < MIN_NOTE_ONLY:
            errors.append(
                f"{prefix}.note 在无链接时至少 {MIN_NOTE_ONLY} 字，"
                f"须写明具体依据（原文摘录/时间/出处），当前 {len(note_s)} 字"
            )
        return

    # 有链接时 note 也要说明「从这些链接看到了什么」，禁止「发文多次…」这种空话
    min_note = MIN_NOTE_BEHAVIOR if field in BEHAVIOR_FIELDS else MIN_NOTE_WITH_URLS
    if len(note_s) < min_note:
        errors.append(
            f"{prefix}.note 至少 {min_note} 字，"
            f"须概括链接中的具体内容（可含原文短摘），当前 {len(note_s)} 字"
        )

    if field not in BEHAVIOR_FIELDS:
        return

    content = _content_urls(urls)
    home_only = urls and not content
    if home_only:
        errors.append(
            f"{prefix}.source_urls 行为/表达类不能只填主页；"
            f"请给出至少 {MIN_BEHAVIOR_URLS} 条具体发文/报道链接"
            f"（如 x.com/.../status/...、linkedin.com/posts/...）"
        )
        return
    if len(content) < MIN_BEHAVIOR_URLS:
        errors.append(
            f"{prefix}.source_urls 行为/表达类至少 {MIN_BEHAVIOR_URLS} 条"
            f"具体内容链接以支撑「多次/经常」类判断，当前内容链 {len(content)} 条"
        )


def _normalize_tagged_value(
    raw: Any, field: str, index: int, errors: List[str]
) -> Optional[Dict[str, Any]]:
    """单条取值：{value, source_urls, note, confidence}。"""
    prefix = f"{field}[{index}]"
    if isinstance(raw, str):
        errors.append(
            f"{prefix} 须为对象 {{value, source_urls/note}}，不能只传字符串"
        )
        return None
    if not isinstance(raw, dict):
        errors.append(f"{prefix} 须为对象")
        return None

    value = raw.get("value")
    if value is None or (isinstance(value, str) and not value.strip()):
        # 兼容误把取值写在 label/text
        value = raw.get("label") or raw.get("text") or raw.get("tag")
    if value is None or not str(value).strip():
        errors.append(f"{prefix}.value 必填")
        return None
    if not isinstance(value, (str, int, float)):
        errors.append(f"{prefix}.value 须为字符串")
        return None
    value_s = str(value).strip()[:256]

    if field in ENUM_OPTIONS and value_s not in ENUM_OPTIONS[field]:
        errors.append(
            f"{prefix}.value 须在 {list(ENUM_OPTIONS[field])} 内，非法: {value_s}"
        )
        return None

    urls = _as_url_list(raw.get("source_urls"), f"{prefix}.source_urls", errors)
    note = raw.get("note")
    if note is None:
        note = ""
    elif isinstance(note, str):
        note = note.strip()[:NOTE_MAX_LEN]
    else:
        errors.append(f"{prefix}.note 须为字符串")
        note = ""

    _validate_evidence_quality(field, prefix, value_s, urls, note, errors)

    conf = _normalize_confidence(raw.get("confidence"), f"{prefix}.confidence", errors)
    return {
        "value": value_s,
        "source_urls": urls,
        "note": note,
        "confidence": conf,
    }


def _normalize_array_field(raw: Any, field: str, errors: List[str]) -> List[Dict[str, Any]]:
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        errors.append(f"{field} 须为对象数组，不能只传字符串")
        return []
    if not isinstance(raw, list):
        errors.append(f"{field} 须为对象数组")
        return []
    out: List[Dict[str, Any]] = []
    for i, item in enumerate(raw):
        row = _normalize_tagged_value(item, field, i, errors)
        if row is not None:
            out.append(row)
    return out


def _normalize_social_links(raw: Any, errors: List[str]) -> Dict[str, Dict[str, Any]]:
    base = {
        k: {"url": "", "source_urls": [], "note": "", "confidence": ""}
        for k in SOCIAL_LINK_KEYS
    }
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
        # 兼容误传纯 URL 字符串：视为未带佐证，报错
        if isinstance(v, str):
            s = v.strip()
            if not s:
                continue
            errors.append(
                f"social_links.{k} 须为对象 {{url, source_urls/note}}，不能只传 URL 字符串"
            )
            base[k] = {
                "url": s[:1024],
                "source_urls": [],
                "note": "",
                "confidence": "",
            }
            continue
        if v is None:
            continue
        if not isinstance(v, dict):
            errors.append(f"social_links.{k} 须为对象")
            continue
        url = v.get("url")
        if url is None:
            url = ""
        elif isinstance(url, str):
            url = url.strip()[:1024]
        else:
            errors.append(f"social_links.{k}.url 须为字符串")
            url = ""
        urls = _as_url_list(v.get("source_urls"), f"social_links.{k}.source_urls", errors)
        note = v.get("note")
        if note is None:
            note = ""
        elif isinstance(note, str):
            note = note.strip()[:512]
        else:
            errors.append(f"social_links.{k}.note 须为字符串")
            note = ""
        conf = _normalize_confidence(
            v.get("confidence"), f"social_links.{k}.confidence", errors
        )
        if url and not _has_evidence(urls, note):
            errors.append(
                f"social_links.{k} 有 url 时须提供佐证：source_urls 或 note"
            )
        if url and not _HTTP_RE.match(url):
            errors.append(f"social_links.{k}.url 须为 http(s) 链接")
        base[k] = {
            "url": url,
            "source_urls": urls,
            "note": note,
            "confidence": conf,
        }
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
    out["source_urls"] = _as_url_list(
        raw.get("source_urls"), "research_evidence.source_urls", errors
    )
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
    out["confidence"] = _normalize_confidence(
        raw.get("confidence"), "research_evidence.confidence", errors
    )
    return out


def normalize_profile(raw: Any) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """
    校验并规范化画像对象。
    返回 (profile, errors)；errors 非空时拒绝入库。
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
    pname = raw.get("person_name")
    if pname is None or (isinstance(pname, str) and not pname.strip()):
        pname = raw.get("name") or raw.get("display_name")
    if pname is None or not str(pname).strip():
        errors.append("person_name 必填（调研目标主名称）")
        out["person_name"] = ""
    elif not isinstance(pname, (str, int, float)):
        errors.append("person_name 须为字符串")
        out["person_name"] = ""
    else:
        out["person_name"] = str(pname).strip()[:128]

    for field in ARRAY_FIELDS:
        out[field] = _normalize_array_field(raw.get(field), field, errors)

    out["social_links"] = _normalize_social_links(raw.get("social_links"), errors)
    out["research_evidence"] = _normalize_research_evidence(
        raw.get("research_evidence"), errors
    )
    return out, errors


def profile_from_row(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """从表行组装画像对象（不含 task_id/时间）。"""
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
    out["person_name"] = str(row.get("person_name") or "").strip()
    for field in ARRAY_FIELDS:
        out[field] = _parse(row.get(field), [])
        if not isinstance(out[field], list):
            out[field] = []
    out["social_links"] = _parse(
        row.get("social_links"),
        {k: {"url": "", "source_urls": [], "note": "", "confidence": ""} for k in SOCIAL_LINK_KEYS},
    )
    if not isinstance(out["social_links"], dict):
        out["social_links"] = {
            k: {"url": "", "source_urls": [], "note": "", "confidence": ""}
            for k in SOCIAL_LINK_KEYS
        }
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
