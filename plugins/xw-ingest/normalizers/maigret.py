# -*- coding: utf-8 -*-
"""Maigret → cross_platform_candidates。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .base import first_str
from .youtube import youtube_channel_id_ok


def _platform_slug(item: Dict[str, Any]) -> Optional[str]:
    raw = first_str(item.get("platform"), item.get("site"), item.get("sitename"))
    if not raw:
        return None
    token = raw.lower().strip()
    mapping = {
        "x": "twitter",
        "twitter": "twitter",
        "youtube": "youtube",
        "instagram": "instagram",
        "tiktok": "tiktok",
        "telegram": "telegram",
        "weibo": "weibo",
        "bilibili": "bilibili",
        "github": "github",
        "linkedin": "linkedin",
        "facebook": "facebook",
        "reddit": "reddit",
    }
    for key, val in mapping.items():
        if key in token:
            return val
    return re.sub(r"[^a-z0-9]+", "", token) or token


def _handle_from_url(url: str) -> Optional[str]:
    u = (url or "").strip().rstrip("/")
    if not u:
        return None
    parts = [p for p in u.split("/") if p and p not in {"www", "http:", "https:"}]
    if not parts:
        return None
    last = parts[-1]
    if last in {"about", "profile"} and len(parts) >= 2:
        last = parts[-2]
    return last.lstrip("@") or None


def _youtube_channel_id_from_item(item: Dict[str, Any]) -> Optional[str]:
    ids = item.get("ids") if isinstance(item.get("ids"), dict) else {}
    cid = first_str(
        ids.get("youtube_channel_id"),
        ids.get("channel_id"),
        item.get("youtube_channel_id"),
        item.get("channel_id"),
        item.get("channelId"),
    )
    if cid and youtube_channel_id_ok(str(cid)):
        return str(cid).strip()
    return None


def normalize_candidates(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    summary = data.get("summary") or data
    accounts = summary.get("accounts") or data.get("accounts") or []
    rows: List[Dict[str, Any]] = []
    platforms: List[str] = []
    for item in accounts if isinstance(accounts, list) else []:
        if not isinstance(item, dict):
            continue
        platform = _platform_slug(item)
        account_id = first_str(item.get("account_id"), item.get("uid"), item.get("url"))
        if not platform or not account_id:
            continue
        handle = first_str(item.get("username"), item.get("handle")) or _handle_from_url(str(account_id))
        if platform == "youtube":
            yt_cid = _youtube_channel_id_from_item(item)
            if yt_cid:
                account_id = yt_cid
        elif platform == "github" and handle:
            aid = str(account_id)
            if "github.com" in aid or "gist.github" in aid or aid.startswith("http"):
                account_id = handle
        platforms.append(platform)
        rows.append(
            {
                "task_id": ctx["task_id"],
                "platform": platform,
                "account_id": str(account_id)[:128],
                "account_handle": handle,
                "confidence": item.get("confidence"),
                "evidence_json": item.get("evidence") or {},
                "match_strategy": "maigret",
                "status": item.get("status", "candidate"),
                "raw_json": item,
                "tool_output_id": ctx.get("tool_output_id"),
                "tool_call_id": ctx.get("tool_call_id"),
            }
        )
    return {
        "profiles": [],
        "posts": [],
        "candidates": rows,
        "platforms": platforms,
    }
