# -*- coding: utf-8 -*-
"""Normalizer 公共工具（自 hermes-xa 移植并精简）。"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional


def parse_json(raw: Any) -> Any:
    if raw is None:
        return None
    if isinstance(raw, (dict, list)):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def parse_json_lenient(raw: Any) -> Any:
    """解析 JSON；兼容 Crustdata MCP 在 result 字符串尾部追加 ``_credits: ..._`` 的情况。"""
    direct = parse_json(raw)
    if direct is not None:
        return direct
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    # 去掉 markdown 积分脚注后再解析
    cut = re.split(r"\n\s*_credits\s*:", text, maxsplit=1, flags=re.I)
    if len(cut) > 1:
        cleaned = cut[0].strip()
        parsed = parse_json(cleaned)
        if parsed is not None:
            return parsed
    # 抽取首个完整 JSON 对象/数组（尾部杂文）
    if text[0] in "{[":
        opener, closer = ("{", "}") if text[0] == "{" else ("[", "]")
        depth = 0
        in_str = False
        esc = False
        for i, ch in enumerate(text):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
                continue
            if ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    return parse_json(text[: i + 1])
    return None


def unwrap_tool_payload(raw: Any) -> Any:
    """解析 Hook 落库的 tool_output / MCP 返回（含 result 字符串与 structuredContent）。

    现网偶发 ``{"result": "<json string of {result: ...}>"}`` 双层包裹，最多剥 4 层。
    Crustdata 等 MCP 会在 result 字符串后追加 ``_credits:`` 脚注，需宽松解析。
    """
    data = parse_json_lenient(raw)
    for _ in range(4):
        if not isinstance(data, dict):
            return data
        sc = data.get("structuredContent")
        if isinstance(sc, dict) and (
            sc.get("items") is not None
            or sc.get("summary") is not None
            or sc.get("posts") is not None
            or sc.get("matches") is not None
        ):
            data = sc
            continue
        if "result" not in data:
            return data
        inner = data.get("result")
        if isinstance(inner, (dict, list)):
            data = inner
            continue
        if isinstance(inner, str):
            parsed = parse_json_lenient(inner)
            if parsed is not None:
                data = parsed
                continue
            # 纯文本 result：保留外层，避免丢掉 structured 字段
            return data
        return data
    return data


def safe_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_fuzzy_count(value: Any) -> Optional[int]:
    if value is None:
        return None
    direct = safe_int(value)
    if direct is not None:
        return direct
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    m = re.match(r"^([\d.]+)\s*([KkMmBb])?$", text)
    if not m:
        return None
    try:
        num = float(m.group(1))
    except ValueError:
        return None
    suffix = (m.group(2) or "").upper()
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(suffix, 1)
    return int(num * mult)


def first_str(*values: Any) -> Optional[str]:
    for v in values:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            return s
    return None


def normalize_published_at(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        ts = float(value)
        if ts > 1e12:
            ts = ts / 1000.0
        if 1e9 <= ts < 1e11:
            try:
                return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                return None
    text = first_str(value)
    if not text:
        return None
    if re.match(r"^\d{10,13}$", text):
        try:
            ts = float(text)
            if ts > 1e12:
                ts = ts / 1000.0
            return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return None
    if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", text):
        return text
    iso = text.replace("T", " ").strip()
    if iso.endswith("Z"):
        iso = iso[:-1]
    iso = re.sub(r"[+-]\d{2}:?\d{2}$", "", iso).strip()
    if "." in iso:
        iso = iso.split(".", 1)[0]
    if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", iso):
        return iso[:19]
    for fmt in ("%a %b %d %H:%M:%S %z %Y", "%a %b %d %H:%M:%S %Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def published_at_from_item(item: Dict[str, Any], *extra_keys: str) -> Optional[str]:
    if not isinstance(item, dict):
        return None
    keys = (
        "published_at",
        "publishedAt",
        "created_at",
        "createdAt",
        "date",
        "datetime",
        "time",
        "timestamp",
        "takenAt",
        "createTime",
        "create_time",
        "publishTime",
    ) + tuple(extra_keys)
    for key in keys:
        if key not in item:
            continue
        parsed = normalize_published_at(item.get(key))
        if parsed:
            return parsed
    return None


def profile_row(
    ctx: Dict[str, Any],
    *,
    platform: str,
    account_id: str,
    account_handle: Optional[str] = None,
    display_name: Optional[str] = None,
    bio: Optional[str] = None,
    avatar_url: Optional[str] = None,
    profile_url: Optional[str] = None,
    follower_count: Optional[int] = None,
    following_count: Optional[int] = None,
    content_count: Optional[int] = None,
    verified: Optional[int] = None,
    raw: Any = None,
    collect_status: str = "success",
) -> Dict[str, Any]:
    return {
        "task_id": ctx["task_id"],
        "name": str(ctx.get("person_name") or ctx.get("name") or "").strip()[:128],
        "platform": platform,
        "account_id": account_id,
        "account_handle": account_handle,
        "display_name": display_name,
        "bio": bio,
        "avatar_url": avatar_url,
        "profile_url": profile_url,
        "follower_count": follower_count,
        "following_count": following_count,
        "content_count": content_count,
        "verified": verified,
        "visibility": "public",
        "collect_status": collect_status,
        "tool_output_id": ctx.get("tool_output_id"),
        "tool_call_id": ctx.get("tool_call_id"),
        "raw_json": json.dumps(raw, ensure_ascii=False, default=str) if raw is not None else None,
    }


def post_row(
    ctx: Dict[str, Any],
    *,
    platform: str,
    account_id: str,
    content_id: str,
    content_type: str = "post",
    title: Optional[str] = None,
    content_text: Optional[str] = None,
    content_url: Optional[str] = None,
    published_at: Optional[str] = None,
    view_count: Optional[int] = None,
    like_count: Optional[int] = None,
    comment_count: Optional[int] = None,
    repost_count: Optional[int] = None,
    media: Any = None,
    raw: Any = None,
) -> Dict[str, Any]:
    text = content_text or ""
    truncated = 1 if len(text) > 8000 else 0
    if truncated:
        text = text[:8000]
    media_json = None
    if media is not None:
        media_json = media if isinstance(media, str) else json.dumps(media, ensure_ascii=False, default=str)
    return {
        "task_id": ctx["task_id"],
        "name": str(ctx.get("person_name") or ctx.get("name") or "").strip()[:128],
        "platform": platform,
        "account_id": account_id,
        "content_id": content_id,
        "content_type": content_type,
        "parent_content_id": None,
        "title": title,
        "content_text": text,
        "content_url": content_url,
        "published_at": normalize_published_at(published_at),
        "view_count": view_count,
        "like_count": like_count,
        "comment_count": comment_count,
        "repost_count": repost_count,
        "media_json": media_json,
        "tool_output_id": ctx.get("tool_output_id"),
        "tool_call_id": ctx.get("tool_call_id"),
        "raw_json": json.dumps(raw, ensure_ascii=False, default=str) if raw is not None else None,
        "text_truncated": truncated,
    }


def normalize_mcp_tool_name(tool_name: str) -> str:
    """mcp__twitter__get_user_info → mcp_twitter_get_user_info。"""
    name = (tool_name or "").strip()
    if not name.startswith("mcp__"):
        return name
    rest = name[5:]
    if "__" not in rest:
        return f"mcp_{rest}"
    server, tool = rest.split("__", 1)
    return f"mcp_{server}_{tool}"


def infer_mcp_server(tool_name: str) -> Optional[str]:
    if not tool_name:
        return None
    name = normalize_mcp_tool_name(tool_name)
    m = re.match(r"mcp_([^_]+)", name)
    return m.group(1) if m else None


def empty_result() -> Dict[str, Any]:
    return {
        "profiles": [],
        "posts": [],
        "candidates": [],
        "platforms": [],
        "display_records": [],
        "images": [],
    }
