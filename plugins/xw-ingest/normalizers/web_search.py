# -*- coding: utf-8 -*-
"""web_search / firecrawl search → 社媒候选 + 公开网页/新闻入库。

- 社媒主页/发文 URL → cross_platform_candidates
- 其余公开网页（新闻/官网等）→ collect_posts(platform=web) + display_records(data_type=web)
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .base import empty_result, first_str, post_row, published_at_from_item
from .sites import classify_url, match_site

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

# 这些站的主页/发文不算「公开新闻」，只走社媒候选
_SOCIAL_HOST_HINTS = (
    "twitter.com",
    "x.com",
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "facebook.com",
    "fb.com",
    "tiktok.com",
    "linkedin.com",
    "weibo.com",
    "weibo.cn",
    "reddit.com",
    "t.me",
    "telegram.me",
    "github.com",
    "bilibili.com",
    "b23.tv",
)

_MAX_WEB_ITEMS = 30


def _blob(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False, default=str)
    return str(raw)


def _clip(s: Any, n: int) -> str:
    text = "" if s is None else str(s).strip()
    if len(text) <= n:
        return text
    return text[:n] + "…"


def _host_of(url: str) -> str:
    try:
        host = (urlparse(url).netloc or "").lower().split(":")[0]
    except Exception:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def _normalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        p = urlparse(raw)
    except Exception:
        return raw.rstrip("/")
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (p.path or "").rstrip("/")
    return f"{p.scheme or 'https'}://{host}{path}"


def _content_id_for_url(url: str) -> str:
    norm = _normalize_url(url) or url.strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:40]


def _is_social_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    host = _host_of(url)
    if any(host == h or host.endswith("." + h) for h in _SOCIAL_HOST_HINTS):
        return True
    if match_site(url):
        return True
    plat, _, _ = classify_url(url)
    return bool(plat)


def _iter_web_items(raw: Any) -> List[Dict[str, Any]]:
    """从 web_search / firecrawl_search 多种包络中抽出 {url,title,description,...}。"""
    items: List[Dict[str, Any]] = []

    def take_list(seq: Any) -> None:
        if not isinstance(seq, list):
            return
        for it in seq:
            if isinstance(it, dict):
                items.append(it)
            elif isinstance(it, str) and it.startswith("http"):
                items.append({"url": it})

    if isinstance(raw, list):
        take_list(raw)
        return items[: _MAX_WEB_ITEMS * 2]

    if not isinstance(raw, dict):
        return []

    # 常见：{success, data:{web:[...]}}
    data = raw.get("data")
    if isinstance(data, dict):
        for key in ("web", "results", "organic", "news", "items"):
            take_list(data.get(key))
        # firecrawl 偶发 data 本身是 list
    elif isinstance(data, list):
        take_list(data)

    for key in ("web", "results", "organic", "news", "items"):
        take_list(raw.get(key))

    # 去重保序
    seen: set[str] = set()
    out: List[Dict[str, Any]] = []
    for it in items:
        url = first_str(it.get("url"), it.get("link"), it.get("href")) or ""
        key = _normalize_url(url) or first_str(it.get("title")) or ""
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
        if len(out) >= _MAX_WEB_ITEMS:
            break
    return out


def _extract_candidates(raw: Any, ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    text = _blob(raw)
    if len(text) < 20:
        return []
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
    return list(found.values())


def _web_display_record(
    ctx: Dict[str, Any],
    *,
    url: str,
    title: str,
    snippet: str,
    content_id: str,
    published_at: Optional[str] = None,
) -> Dict[str, Any]:
    from .. import display as disp

    fields: List[Dict[str, str]] = []
    if title:
        fields.append({"label": "标题", "value": _clip(title, 256)})
    if url:
        fields.append({"label": "链接", "value": url})
    if snippet:
        fields.append({"label": "摘要", "value": _clip(snippet, 800)})
    if published_at:
        fields.append({"label": "发布时间", "value": published_at})
    host = _host_of(url)
    if host:
        fields.append({"label": "来源", "value": host})
    return {
        "data_type": disp.DT_WEB,
        "source_table": "collect_posts",
        "source_ref": disp.stable_source_ref("web", content_id, url),
        "platform": "web",
        "account_id": host or None,
        "record_title": _clip(title or url or "网页", 256),
        "display_fields": fields,
    }


def _web_posts_and_display(
    raw: Any, ctx: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    posts: List[Dict[str, Any]] = []
    displays: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for item in _iter_web_items(raw):
        url = first_str(item.get("url"), item.get("link"), item.get("href")) or ""
        if not url.startswith("http"):
            continue
        # 社媒链接只做候选，不当新闻帖
        if _is_social_url(url):
            continue
        title = first_str(item.get("title"), item.get("name")) or ""
        snippet = first_str(
            item.get("description"),
            item.get("snippet"),
            item.get("content"),
            item.get("markdown"),
        ) or ""
        # 至少要有标题或摘要，避免空壳
        if not title and not snippet:
            continue
        content_id = _content_id_for_url(url)
        if content_id in seen_ids:
            continue
        seen_ids.add(content_id)
        host = _host_of(url) or "web"
        published = published_at_from_item(
            item, "published_at", "publishedAt", "date", "date_posted"
        )
        posts.append(
            post_row(
                ctx,
                platform="web",
                account_id=host[:128],
                content_id=content_id,
                content_type="article",
                title=_clip(title, 512) or None,
                content_text=snippet,
                content_url=url,
                published_at=published,
                raw=item,
            )
        )
        displays.append(
            _web_display_record(
                ctx,
                url=url,
                title=title or url,
                snippet=snippet,
                content_id=content_id,
                published_at=published,
            )
        )
    return posts, displays


def normalize_candidates(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """兼容旧路由名：社媒候选 + 公开网页/新闻双写。"""
    candidates = _extract_candidates(raw, ctx)
    posts, displays = _web_posts_and_display(raw, ctx)
    platforms = sorted({r["platform"] for r in candidates})
    if posts and "web" not in platforms:
        platforms.append("web")
    return {
        "profiles": [],
        "posts": posts,
        "candidates": candidates,
        "platforms": platforms,
        "display_records": displays,
    }
