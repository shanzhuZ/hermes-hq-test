# -*- coding: utf-8 -*-
"""firecrawl_scrape → collect_profiles / collect_posts。

设计：
1. URL → platform/kind 由 sites.SITE_RULES 声明式识别（扩平台加规则）
2. 字段抽取用通用别名表（json + markdown），不按平台写死分支
3. 平台特有补丁极少，仅当通用字段不够时再加
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

from .base import (
    empty_result,
    first_str,
    parse_fuzzy_count,
    parse_json,
    post_row,
    profile_row,
    published_at_from_item,
    safe_int,
)
from .sites import classify_url, match_site

# 通用身份字段别名（模型 jsonOptions / 各 provider 常见键）
_HANDLE_KEYS = ("handle", "username", "screen_name", "user_name", "account_handle", "slug", "customUrl")
_ID_KEYS = ("id", "user_id", "userId", "uid", "rest_id", "account_id", "channelId", "channel_id", "mid")
_NAME_KEYS = ("display_name", "displayName", "name", "full_name", "title", "channelName", "nickname")
_BIO_KEYS = ("bio", "description", "about", "intro", "signature", "summary")
_AVATAR_KEYS = ("avatar_url", "avatar", "profile_image_url", "profile_image_url_https", "thumbnailUrl", "photo")
_PROFILE_URL_KEYS = ("profile_url", "url", "profileUrl", "link", "website")
_FOLLOWER_KEYS = ("followers", "followers_count", "follower_count", "subscriberCount", "fans")
_FOLLOWING_KEYS = ("following", "following_count", "friends_count")
_CONTENT_COUNT_KEYS = ("statuses_count", "content_count", "videoCount", "posts_count")
_VERIFIED_KEYS = ("verified", "is_verified", "isVerified")

_TEXT_KEYS = ("text", "content", "content_text", "full_text", "caption", "body", "title")
_CONTENT_ID_KEYS = ("id", "content_id", "post_id", "tweet_id", "videoId", "status_id", "mid", "aweme_id")
_LIKE_KEYS = ("like_count", "likes", "favorite_count", "digg_count")
_COMMENT_KEYS = ("comment_count", "comments", "reply_count", "comments_count")
_REPOST_KEYS = ("repost_count", "retweet_count", "share_count", "reposts_count")
_VIEW_KEYS = ("view_count", "views", "play_count", "viewer_count")
_TIME_KEYS = ("created_at", "published_at", "publishedAt", "date", "createTime", "timestamp")


def _as_dict(raw: Any) -> Dict[str, Any]:
    data = parse_json(raw)
    if isinstance(data, str):
        data = parse_json(data)
    return data if isinstance(data, dict) else {}


def _unwrap_scrape(raw: Any) -> Dict[str, Any]:
    data = _as_dict(raw)
    if not data:
        return {}
    if any(k in data for k in ("markdown", "json", "metadata", "html")):
        return data
    inner = data.get("result")
    if isinstance(inner, str):
        parsed = parse_json(inner)
        return parsed if isinstance(parsed, dict) else {}
    if isinstance(inner, dict):
        return inner
    return data


def _url_from_ctx(ctx: Dict[str, Any], data: Dict[str, Any]) -> str:
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    js = data.get("json") if isinstance(data.get("json"), dict) else {}
    return first_str(args.get("url"), meta.get("url"), meta.get("sourceURL"), js.get("url"), js.get("profile_url")) or ""


def _md_field(md: str, key: str) -> Optional[str]:
    if not md:
        return None
    m = re.search(rf"\*\*{re.escape(key)}\*\*\s*:\s*(.+)", md, re.I)
    if not m:
        return None
    return m.group(1).strip().strip("`").strip()


def _pick(js: Dict[str, Any], md: str, keys: Sequence[str]) -> Optional[str]:
    vals: List[Any] = []
    for k in keys:
        if k in js and js.get(k) not in (None, ""):
            vals.append(js.get(k))
        mv = _md_field(md, k)
        if mv:
            vals.append(mv)
    return first_str(*vals)


def _verified(val: Optional[str]) -> Optional[int]:
    if val is None:
        return None
    s = str(val).strip().lower()
    if s in {"1", "true", "yes", "verified"}:
        return 1
    if s in {"0", "false", "no", "unverified"}:
        return 0
    return None


def _guess_platform_from_payload(js: Dict[str, Any], md: str, ctx: Dict[str, Any]) -> Optional[str]:
    """无 URL 时的弱推断：仅作兜底。"""
    blob = " ".join(
        [
            str(js.get("url") or ""),
            str(js.get("profile_url") or ""),
            str(js.get("website") or ""),
            md[:500],
            str((ctx.get("tool_args") or {}).get("url") or ""),
        ]
    ).lower()
    for host, plat in (
        ("x.com", "twitter"),
        ("twitter.com", "twitter"),
        ("youtube.com", "youtube"),
        ("youtu.be", "youtube"),
        ("instagram.com", "instagram"),
        ("linkedin.com", "linkedin"),
        ("tiktok.com", "tiktok"),
        ("github.com", "github"),
        ("weibo.com", "weibo"),
        ("facebook.com", "facebook"),
        ("bilibili.com", "bilibili"),
        ("reddit.com", "reddit"),
        ("t.me", "telegram"),
    ):
        if host in blob:
            return plat
    return None


def _build_profile(
    *,
    ctx: Dict[str, Any],
    platform: str,
    data: Dict[str, Any],
    ref: Optional[str],
    url: str,
) -> Dict[str, Any]:
    js = data.get("json") if isinstance(data.get("json"), dict) else {}
    md = first_str(data.get("markdown")) or ""
    handle = _pick(js, md, _HANDLE_KEYS) or (ref.lstrip("@") if ref else None)
    if handle:
        handle = handle.lstrip("@")
    account_id = _pick(js, md, _ID_KEYS) or first_str(ctx.get("account_id"), handle)
    if not account_id:
        return empty_result()
    # 状态页误判为 profile：有正文且 URL 已识别为 post 时不进这里
    row = profile_row(
        ctx,
        platform=platform,
        account_id=str(account_id)[:128],
        account_handle=handle,
        display_name=_pick(js, md, _NAME_KEYS),
        bio=_pick(js, md, _BIO_KEYS),
        avatar_url=_pick(js, md, _AVATAR_KEYS),
        profile_url=_pick(js, md, _PROFILE_URL_KEYS) or (url if url else None),
        follower_count=parse_fuzzy_count(_pick(js, md, _FOLLOWER_KEYS)),
        following_count=parse_fuzzy_count(_pick(js, md, _FOLLOWING_KEYS)),
        content_count=safe_int(_pick(js, md, _CONTENT_COUNT_KEYS)),
        verified=_verified(_pick(js, md, _VERIFIED_KEYS)),
        raw=data,
    )
    return {"profiles": [row], "posts": [], "candidates": [], "platforms": [platform]}


def _build_post(
    *,
    ctx: Dict[str, Any],
    platform: str,
    data: Dict[str, Any],
    ref: Optional[str],
    url: str,
) -> Dict[str, Any]:
    js = data.get("json") if isinstance(data.get("json"), dict) else {}
    md = first_str(data.get("markdown")) or ""
    content_id = _pick(js, md, _CONTENT_ID_KEYS) or ref
    if not content_id:
        return empty_result()
    handle = _pick(js, md, _HANDLE_KEYS)
    if handle:
        handle = handle.lstrip("@")
    account_id = first_str(ctx.get("account_id"), _pick(js, md, _ID_KEYS), handle, "unknown")
    # 若 markdown id 与 status id 相同且同时有 username，account 用 handle
    if platform == "twitter" and handle and str(content_id).isdigit() and len(str(content_id)) > 10:
        account_id = first_str(ctx.get("account_id"), handle)
    text = _pick(js, md, _TEXT_KEYS)
    published = _pick(js, md, _TIME_KEYS)
    content_type = "video" if platform in {"youtube", "tiktok", "bilibili"} else "post"
    row = post_row(
        ctx,
        platform=platform,
        account_id=str(account_id)[:128],
        content_id=str(content_id)[:128],
        content_type=content_type,
        title=_pick(js, md, ("title", "name")) if content_type == "video" else None,
        content_text=text,
        content_url=url or None,
        published_at=published_at_from_item({"created_at": published}) if published else None,
        view_count=safe_int(_pick(js, md, _VIEW_KEYS)),
        like_count=safe_int(_pick(js, md, _LIKE_KEYS)),
        comment_count=safe_int(_pick(js, md, _COMMENT_KEYS)),
        repost_count=safe_int(_pick(js, md, _REPOST_KEYS)),
        raw=data,
    )
    return {"profiles": [], "posts": [row], "candidates": [], "platforms": [platform]}


def normalize_scrape(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    data = _unwrap_scrape(raw)
    if not data:
        return empty_result()

    url = _url_from_ctx(ctx, data)
    platform, kind, ref = classify_url(url)

    js = data.get("json") if isinstance(data.get("json"), dict) else {}
    md = first_str(data.get("markdown")) or ""

    # URL 未命中站点规则：若 scrape json 已有身份字段，仍尝试通用主页入库
    if not platform:
        platform = _guess_platform_from_payload(js, md, ctx) or "web"
        if kind is None:
            if _pick(js, md, _TEXT_KEYS) and _pick(js, md, _CONTENT_ID_KEYS):
                kind = "post"
            elif _pick(js, md, _HANDLE_KEYS) or _pick(js, md, _ID_KEYS) or _pick(js, md, _NAME_KEYS):
                kind = "profile"

    if kind == "post":
        return _build_post(ctx=ctx, platform=platform, data=data, ref=ref, url=url)
    if kind == "profile":
        return _build_profile(ctx=ctx, platform=platform, data=data, ref=ref, url=url)

    # 已知社交站但路径无法分类：有身份字段则当 profile
    if match_site(url) and (_pick(js, md, _HANDLE_KEYS) or _pick(js, md, _ID_KEYS) or _pick(js, md, _NAME_KEYS)):
        return _build_profile(ctx=ctx, platform=platform or "web", data=data, ref=ref, url=url)

    return empty_result()
