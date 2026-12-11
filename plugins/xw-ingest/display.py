# -*- coding: utf-8 -*-
"""前端展示层：业务行 / 工具原文 → [{label,value}] 卡片。

不照搬 xa 的 DATA_TYPE_BY_STEP；step_key 一律由调用方传入（通常 = current_phase）。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

# 粗 data_type（前端过滤用；不绑死 xa 枚举）
DT_PROFILE = "profile"
DT_POST = "post"
DT_CANDIDATE = "candidate"
DT_WEB = "web"
DT_VERDICT = "verdict"
DT_IMAGE_ANALYSIS = "image_analysis"
DT_OTHER = "other"

# 与 xa data_type 列兼容的别名（双写时用业务表语义）
DT_COLLECT_PROFILES = "collect_profiles"
DT_COLLECT_POSTS = "collect_posts"
DT_CROSS_CANDIDATES = "cross_platform_candidates"

# 这些工具结果不应写 display 兜底（元数据/脚手架/内部编排）
_SKIP_FALLBACK_EXACT = frozenset(
    {
        "tool_search",
        "tool_describe",
        "skill_view",
        "skill_list",
        "skills_list",
        "terminal",
        "execute_code",
        "read_file",
        "write_file",
        "patch",
        "search_files",
        "delegate_task",
        "cronjob",
        "todo_write",
        "memory",
        "process",
        "clarify",
    }
)
_SKIP_FALLBACK_PREFIXES = (
    "xw_",
    "skill_",
)


def should_write_display_fallback(tool_name: str) -> bool:
    """是否允许把该工具的原文/schema 写成 display 兜底卡。

    tool_search / skill_view / xw_* 等会把工具说明书或 Skill 正文灌进节点，污染 xa 对齐值。
    """
    name = (tool_name or "").strip()
    if not name:
        return False
    low = name.lower()
    if low in _SKIP_FALLBACK_EXACT:
        return False
    for p in _SKIP_FALLBACK_PREFIXES:
        if low.startswith(p):
            return False
    if "skill_view" in low or "tool_search" in low or "tool_describe" in low:
        return False
    return True


def looks_like_tool_schema(data: Any) -> bool:
    """识别 tool_describe / 工具目录条目 / tool_search 信封，避免写成业务卡。"""
    if isinstance(data, str):
        s = data.strip()
        if not s:
            return False
        if s[0] in "{[":
            try:
                data = json.loads(s)
            except Exception:
                return False
        else:
            return False
    if not isinstance(data, dict):
        return False
    if data.get("parameters") is not None or data.get("inputSchema") is not None:
        return True
    if "matches" in data and ("query" in data or "total_available" in data):
        return True
    desc = str(data.get("description") or "").strip()
    name = str(data.get("name") or data.get("title") or "").strip()
    # 典型：{name, description, source} 工具说明书
    noise_keys = {
        "name",
        "title",
        "description",
        "source",
        "source_name",
        "type",
        "parameters",
        "inputSchema",
        "metadata",
    }
    useful = [k for k in data.keys() if k not in noise_keys and data.get(k) not in (None, "", [], {})]
    if desc and not useful:
        if (
            "Args:" in desc
            or "参数" in desc
            or "Usage Example" in desc
            or "可选值" in desc
            or name.startswith("mcp__")
            or name.startswith("xw_")
            or (name and " " not in name and len(desc) > 40)
        ):
            return True
    return False

_PLATFORM_ZH = {
    "twitter": "X/Twitter",
    "x": "X/Twitter",
    "youtube": "YouTube",
    "weibo": "微博",
    "linkedin": "LinkedIn",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "tiktok": "TikTok",
    "github": "GitHub",
    "reddit": "Reddit",
    "bilibili": "B站",
    "telegram": "Telegram",
    "web": "网页",
}

_PROFILE_LABELS = {
    "name": "调研对象",
    "platform": "平台",
    "account_id": "账号ID",
    "account_handle": "账号",
    "display_name": "昵称",
    "bio": "简介",
    "avatar_url": "头像",
    "profile_url": "主页",
    "follower_count": "粉丝数",
    "following_count": "关注数",
    "content_count": "内容数",
    "verified": "认证",
    "visibility": "可见性",
    "collect_status": "采集状态",
}

_POST_LABELS = {
    "name": "调研对象",
    "platform": "平台",
    "account_id": "账号ID",
    "content_id": "内容ID",
    "content_type": "类型",
    "title": "标题",
    "content_text": "正文",
    "content_url": "链接",
    "published_at": "发布时间",
    "view_count": "浏览量",
    "like_count": "点赞",
    "comment_count": "评论",
    "repost_count": "转发",
}

_CANDIDATE_LABELS = {
    "platform": "平台",
    "account_id": "账号ID",
    "account_handle": "账号",
    "confidence": "置信度",
    "match_strategy": "匹配策略",
    "status": "状态",
}

_PROFILE_ORDER = [
    "name",
    "platform",
    "account_handle",
    "account_id",
    "display_name",
    "bio",
    "profile_url",
    "avatar_url",
    "follower_count",
    "following_count",
    "content_count",
    "verified",
    "visibility",
    "collect_status",
]

_POST_ORDER = [
    "name",
    "platform",
    "account_id",
    "content_type",
    "title",
    "content_text",
    "content_url",
    "published_at",
    "view_count",
    "like_count",
    "comment_count",
    "repost_count",
    "content_id",
]

_CANDIDATE_ORDER = [
    "platform",
    "account_handle",
    "account_id",
    "confidence",
    "match_strategy",
    "status",
]

_EXCLUDE = {
    "task_id",
    "raw_json",
    "extra_json",
    "media_json",
    "metrics_json",
    "evidence_json",
    "tool_output_id",
    "tool_call_id",
    "collect_options_json",
    "matched_keywords",
    "text_truncated",
    "parent_content_id",
    "id",
    "created_at",
    "collected_at",
    "updated_at",
}


def _platform_label(platform: Optional[str]) -> str:
    if not platform:
        return ""
    p = str(platform).strip().lower()
    return _PLATFORM_ZH.get(p, str(platform).strip())


def _fmt_value(key: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if key == "platform":
        return _platform_label(str(value))
    if key == "confidence" and isinstance(value, (int, float)):
        v = float(value)
        return f"{v:.2%}" if v <= 1 else str(value)
    if key in {
        "follower_count",
        "following_count",
        "content_count",
        "view_count",
        "like_count",
        "comment_count",
        "repost_count",
    } and isinstance(value, (int, float)):
        return f"{int(value):,}"
    if isinstance(value, (dict, list)):
        try:
            text = json.dumps(value, ensure_ascii=False)
        except Exception:
            text = str(value)
    else:
        text = str(value).strip()
    if len(text) > 2000:
        return text[:2000] + "…"
    return text


def _build_fields(
    row: Dict[str, Any],
    labels: Dict[str, str],
    order: List[str],
) -> List[Dict[str, str]]:
    keys: List[str] = []
    for k in order:
        if k not in keys and k not in _EXCLUDE:
            keys.append(k)
    for k in row.keys():
        sk = str(k)
        if sk not in keys and sk not in _EXCLUDE and not sk.startswith("_"):
            keys.append(sk)
    fields: List[Dict[str, str]] = []
    for key in keys:
        raw = row.get(key)
        if raw is None or raw == "":
            continue
        val = _fmt_value(key, raw)
        if not val:
            continue
        fields.append({"label": labels.get(key, key), "value": val})
    return fields


def build_profile_fields(row: Dict[str, Any]) -> List[Dict[str, str]]:
    return _build_fields(row, _PROFILE_LABELS, _PROFILE_ORDER)


def build_post_fields(row: Dict[str, Any]) -> List[Dict[str, str]]:
    return _build_fields(row, _POST_LABELS, _POST_ORDER)


def build_candidate_fields(row: Dict[str, Any]) -> List[Dict[str, str]]:
    return _build_fields(row, _CANDIDATE_LABELS, _CANDIDATE_ORDER)


def build_record_title(data_type: str, row: Dict[str, Any]) -> str:
    platform = row.get("platform") or ""
    plabel = _platform_label(str(platform) if platform else None)
    if data_type in (DT_PROFILE, DT_COLLECT_PROFILES):
        handle = row.get("account_handle") or row.get("account_id") or ""
        return f"{plabel} · @{handle}".rstrip(" · @") if handle else (plabel or "主页")
    if data_type in (DT_POST, DT_COLLECT_POSTS):
        title = row.get("title") or row.get("content_id") or "发文"
        text = str(title).replace("\n", " ").strip()
        if len(text) > 48:
            text = text[:48] + "…"
        return f"{plabel} · {text}".strip(" ·")
    if data_type in (DT_CANDIDATE, DT_CROSS_CANDIDATES):
        handle = row.get("account_handle") or row.get("account_id") or ""
        return f"{plabel} · {handle}".strip(" ·") or "候选账号"
    if data_type == DT_VERDICT:
        handle = row.get("account_handle") or row.get("account_id") or row.get("record_title") or ""
        return f"{plabel} · {handle}".strip(" ·") or "认定结论"
    if data_type == DT_WEB:
        title = row.get("title") or row.get("url") or "网页"
        text = str(title).replace("\n", " ").strip()
        if len(text) > 64:
            text = text[:64] + "…"
        return text
    return plabel or data_type or "记录"


def stable_source_ref(*parts: Any) -> str:
    """生成 ≤128 的稳定 source_ref。"""
    raw = "|".join("" if p is None else str(p) for p in parts).strip("|")
    if not raw:
        raw = "empty"
    if len(raw) <= 128:
        return raw
    h = hashlib.sha1(raw.encode("utf-8", errors="replace")).hexdigest()[:16]
    return raw[:100] + ":" + h


def _parse_result(result: Any) -> Any:
    if result is None:
        return None
    if isinstance(result, (dict, list)):
        return result
    if isinstance(result, str):
        s = result.strip()
        if not s:
            return None
        if s[0] in "{[":
            try:
                return json.loads(s)
            except Exception:
                return {"_raw": s[:4000]}
        return {"_raw": s[:4000]}
    return {"_raw": str(result)[:4000]}


def _first_url(args: Any, data: Any) -> str:
    if isinstance(args, dict):
        for k in ("url", "urls", "link", "profile_url", "pageUrl", "startUrls"):
            v = args.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v.strip()
            if isinstance(v, list) and v:
                first = v[0]
                if isinstance(first, str) and first.startswith("http"):
                    return first.strip()
                if isinstance(first, dict):
                    u = first.get("url") or first.get("href")
                    if isinstance(u, str) and u.startswith("http"):
                        return u.strip()
    if isinstance(data, dict):
        for k in ("url", "metadata", "data"):
            v = data.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v.strip()
            if isinstance(v, dict):
                u = v.get("sourceURL") or v.get("url") or v.get("ogUrl")
                if isinstance(u, str) and u.startswith("http"):
                    return u.strip()
    return ""


def _clip(s: Any, n: int) -> str:
    if s is None:
        return ""
    text = str(s).strip()
    return text if len(text) <= n else text[:n] + "…"


def build_tool_fallback_records(
    tool_name: str,
    args: Any,
    result: Any,
    *,
    tool_call_id: str = "",
    tool_output_id: Any = None,
) -> List[Dict[str, Any]]:
    """无业务映射时：从工具返回拼 1～N 条仅展示记录。"""
    if not should_write_display_fallback(tool_name):
        return []
    data = _parse_result(result)
    if looks_like_tool_schema(data):
        return []
    url = _first_url(args, data)
    title = ""
    markdown = ""
    description = ""
    if isinstance(data, dict):
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        title = (
            str(data.get("title") or meta.get("title") or data.get("name") or "").strip()
        )
        markdown = str(data.get("markdown") or data.get("content") or "").strip()
        description = str(
            data.get("description")
            or meta.get("description")
            or data.get("snippet")
            or ""
        ).strip()
        # web_search 常见：results / organic
        items = data.get("results") or data.get("organic") or data.get("data")
        if isinstance(items, list) and items and not markdown:
            out: List[Dict[str, Any]] = []
            for i, item in enumerate(items[:20]):
                if not isinstance(item, dict):
                    continue
                iu = str(item.get("url") or item.get("link") or "").strip()
                it = str(item.get("title") or item.get("name") or iu or f"结果{i+1}").strip()
                sn = str(item.get("snippet") or item.get("description") or "").strip()
                fields = []
                if it:
                    fields.append({"label": "标题", "value": _clip(it, 256)})
                if iu:
                    fields.append({"label": "链接", "value": iu})
                if sn:
                    fields.append({"label": "摘要", "value": _clip(sn, 800)})
                if not fields:
                    continue
                ref = stable_source_ref(
                    tool_call_id or tool_output_id or tool_name, iu or it, i
                )
                out.append(
                    {
                        "data_type": DT_WEB,
                        "source_table": "tool_event",
                        "source_ref": ref,
                        "platform": "web",
                        "account_id": None,
                        "record_title": _clip(it, 256),
                        "display_fields": fields,
                    }
                )
            if out:
                return out
    elif isinstance(data, list):
        # 列表结果：每项一条简卡（最多 15）
        out = []
        for i, item in enumerate(data[:15]):
            if isinstance(item, dict):
                fields = []
                for k, v in list(item.items())[:12]:
                    if k.startswith("_") or v is None or v == "":
                        continue
                    if isinstance(v, (dict, list)):
                        continue
                    fields.append({"label": str(k), "value": _clip(v, 500)})
                if not fields:
                    continue
                title_i = str(
                    item.get("title") or item.get("name") or item.get("url") or f"项{i+1}"
                )
                out.append(
                    {
                        "data_type": DT_OTHER,
                        "source_table": "tool_event",
                        "source_ref": stable_source_ref(
                            tool_call_id or tool_output_id or tool_name, title_i, i
                        ),
                        "platform": None,
                        "account_id": None,
                        "record_title": _clip(title_i, 256),
                        "display_fields": fields,
                    }
                )
            else:
                text = _clip(item, 800)
                if not text:
                    continue
                out.append(
                    {
                        "data_type": DT_OTHER,
                        "source_table": "tool_event",
                        "source_ref": stable_source_ref(
                            tool_call_id or tool_output_id or tool_name, i, text[:40]
                        ),
                        "platform": None,
                        "account_id": None,
                        "record_title": f"{tool_name} · 项{i+1}",
                        "display_fields": [{"label": "内容", "value": text}],
                    }
                )
        if out:
            return out

    fields: List[Dict[str, str]] = []
    if title:
        fields.append({"label": "标题", "value": _clip(title, 256)})
    if url:
        fields.append({"label": "链接", "value": url})
    if description:
        fields.append({"label": "摘要", "value": _clip(description, 800)})
    if markdown:
        fields.append({"label": "正文摘录", "value": _clip(markdown, 1500)})
    if not fields and isinstance(data, dict) and data.get("_raw"):
        fields.append({"label": "原文摘录", "value": _clip(data.get("_raw"), 1500)})
    if not fields:
        # 最后兜底：工具名 + 简短结果串
        raw = _clip(result, 1200)
        if not raw:
            return []
        fields.append({"label": "工具返回", "value": raw})

    ref = stable_source_ref(tool_call_id or tool_output_id or tool_name, url or title or "1")
    rec_title = title or url or tool_name or "工具结果"
    # 粗判 web
    tn = (tool_name or "").lower()
    dtype = DT_WEB if ("firecrawl" in tn or "web_" in tn or "browser" in tn or url) else DT_OTHER
    return [
        {
            "data_type": dtype,
            "source_table": "tool_event",
            "source_ref": ref,
            "platform": "web" if dtype == DT_WEB else None,
            "account_id": None,
            "record_title": _clip(rec_title, 256),
            "display_fields": fields,
        }
    ]


def normalize_manual_fields(fields: Any) -> List[Dict[str, str]]:
    """模型提交的 fields → [{label,value}]。"""
    if fields is None:
        return []
    if isinstance(fields, str):
        try:
            fields = json.loads(fields)
        except Exception:
            return [{"label": "内容", "value": _clip(fields, 2000)}]
    if isinstance(fields, dict):
        out = []
        for k, v in list(fields.items())[:40]:
            if v is None or v == "":
                continue
            out.append({"label": str(k), "value": _fmt_value(str(k), v)})
        return out
    if isinstance(fields, list):
        out = []
        for x in fields[:60]:
            if isinstance(x, dict) and ("label" in x or "Label" in x):
                lab = x.get("label") if "label" in x else x.get("Label")
                val = x.get("value") if "value" in x else x.get("Value")
                if val is None or val == "":
                    continue
                out.append({"label": str(lab or ""), "value": _clip(val, 2000)})
            else:
                out.append({"label": "项", "value": _clip(x, 800)})
        return out
    return [{"label": "内容", "value": _clip(fields, 2000)}]
