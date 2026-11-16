# -*- coding: utf-8 -*-
"""web_search / firecrawl search → cross_platform_candidates（从结果抽社媒 URL）。"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .base import empty_result, first_str

_PLATFORM_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("twitter", re.compile(r"(?:twitter|x)\.com/([A-Za-z0-9_]{1,50})", re.I)),
    ("youtube", re.compile(r"youtube\.com/(?:@|channel/|c/)([A-Za-z0-9_\-]{1,100})", re.I)),
    ("instagram", re.compile(r"instagram\.com/([A-Za-z0-9_.]{1,50})", re.I)),
    ("facebook", re.compile(r"facebook\.com/([A-Za-z0-9.]{1,50})", re.I)),
    ("telegram", re.compile(r"t\.me/([A-Za-z0-9_]{1,50})", re.I)),
    ("github", re.compile(r"github\.com/([A-Za-z0-9_\-]{1,50})", re.I)),
    ("weibo", re.compile(r"weibo\.com/(?:u/)?([0-9]+|[A-Za-z0-9_]{1,50})", re.I)),
    ("reddit", re.compile(r"reddit\.com/(?:u|user)/([A-Za-z0-9_\-]{1,50})", re.I)),
    ("linkedin", re.compile(r"linkedin\.com/in/([A-Za-z0-9_\-]{1,80})", re.I)),
    ("tiktok", re.compile(r"tiktok\.com/@([A-Za-z0-9_.]{1,50})", re.I)),
]

_NOISE = frozenset(
    {
        "p",
        "s",
        "login",
        "search",
        "null",
        "reel",
        "home",
        "watch",
        "results",
        "channel",
        "user",
        "users",
        "explore",
        "about",
        "share",
        "status",
        "i",
    }
)


def _blob(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False, default=str)
    return str(raw)


def normalize_candidates(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    text = _blob(raw)
    if len(text) < 20:
        return empty_result()
    found: Dict[str, Dict[str, Any]] = {}
    for platform, pat in _PLATFORM_PATTERNS:
        for m in pat.finditer(text):
            handle = (m.group(1) or "").strip().rstrip("/")
            if not handle or handle.lower() in _NOISE:
                continue
            key = f"{platform}:{handle.lower()}"
            if key in found:
                continue
            found[key] = {
                "task_id": ctx["task_id"],
                "platform": platform,
                "account_id": handle[:128],
                "account_handle": handle,
                "confidence": 0.6,
                "evidence_json": {"profile_url": m.group(0), "source": "web_search"},
                "match_strategy": "web_search",
                "status": "candidate",
                "raw_json": {"url": m.group(0), "handle": handle},
                "tool_output_id": ctx.get("tool_output_id"),
                "tool_call_id": ctx.get("tool_call_id"),
            }
    rows = list(found.values())
    platforms = sorted({r["platform"] for r in rows})
    return {"profiles": [], "posts": [], "candidates": rows, "platforms": platforms}
