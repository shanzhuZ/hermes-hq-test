# -*- coding: utf-8 -*-
"""Crustdata MCP → collect_profiles / collect_posts（LinkedIn）。

覆盖：
- crustdata_people_enrich_v2 / person enrich：领英账号 → collect_profiles
  （若返回 social_posts 一并写入 collect_posts）
- crustdata_social_post_search：领英发文 → collect_posts
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .base import (
    empty_result,
    first_str,
    normalize_published_at,
    post_row,
    profile_row,
    published_at_from_item,
    safe_int,
)

_PLATFORM = "linkedin"


def _linkedin_slug(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    text = str(url).strip()
    if not text:
        return None
    m = re.search(r"(?i)linkedin\.com/in/([^/?#\s]+)", text)
    if m:
        return m.group(1).rstrip("/")
    m = re.search(r"(?i)/in/([^/?#\s]+)", text)
    if m:
        return m.group(1).rstrip("/")
    return None


def _canonical_profile_url(url: Optional[str], slug: Optional[str] = None) -> Optional[str]:
    s = slug or _linkedin_slug(url)
    if s:
        return f"https://www.linkedin.com/in/{s}"
    if url and "linkedin.com" in str(url).lower():
        try:
            p = urlparse(str(url).strip())
            path = (p.path or "").rstrip("/")
            return f"https://www.linkedin.com{path}" if path else str(url).strip()
        except Exception:
            return str(url).strip()
    return None


def _content_id_from_post(item: Dict[str, Any]) -> Optional[str]:
    urn = first_str(item.get("share_urn"), item.get("entity_urn"), item.get("backend_urn"))
    if urn:
        # urn:li:activity:123 / urn:li:share:123
        m = re.search(r":(\d+)\s*$", urn)
        if m:
            return m.group(1)
        digest = hashlib.sha1(urn.encode("utf-8")).hexdigest()[:20]
        return digest
    url = first_str(item.get("share_url"), item.get("url"), item.get("content_url"))
    if url:
        m = re.search(r"(?:activity|ugcPost|share)-(\d+)", url, re.I)
        if m:
            return m.group(1)
        m = re.search(r"/posts/([^/?#]+)", url, re.I)
        if m:
            return m.group(1)[:128]
        return hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]
    text = first_str(item.get("text"), item.get("content"))
    if text:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]
    return None


def _media_from_post(item: Dict[str, Any]) -> Optional[List[Dict[str, str]]]:
    out: List[Dict[str, str]] = []
    seen: set[str] = set()

    def add(typ: str, url: Optional[str]) -> None:
        u = (url or "").strip()
        if not u or not u.startswith("http") or u in seen:
            return
        seen.add(u)
        out.append({"type": typ or "photo", "url": u})

    hyper = item.get("hyperlinks") if isinstance(item.get("hyperlinks"), dict) else {}
    for u in hyper.get("media_urls") or []:
        if isinstance(u, str):
            add("video" if item.get("has_video") else "photo", u)
    for key in ("image_url", "thumbnail_url", "media_url"):
        add("photo", first_str(item.get(key)))
    return out or None


def _engagement(item: Dict[str, Any]) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    eng = item.get("engagement") if isinstance(item.get("engagement"), dict) else {}
    like = safe_int(
        eng.get("total_reactions")
        if eng.get("total_reactions") is not None
        else item.get("total_reactions")
    )
    comment = safe_int(
        eng.get("total_comments")
        if eng.get("total_comments") is not None
        else item.get("total_comments")
    )
    repost = safe_int(
        eng.get("num_shares") if eng.get("num_shares") is not None else item.get("num_shares")
    )
    return like, comment, repost


def _tool_params(ctx: Dict[str, Any]) -> Dict[str, Any]:
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    params = args.get("params") if isinstance(args.get("params"), dict) else args
    return params if isinstance(params, dict) else {}


def _account_hint_from_ctx(ctx: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """返回 (account_id/slug, profile_url)。"""
    params = _tool_params(ctx)
    urls = params.get("professional_network_profile_urls")
    if isinstance(urls, list) and urls:
        u = first_str(urls[0])
        return _linkedin_slug(u), _canonical_profile_url(u)
    u = first_str(
        params.get("professional_network_profile_url"),
        params.get("linkedin_url"),
        params.get("profile_url"),
        params.get("url"),
    )
    if u:
        return _linkedin_slug(u), _canonical_profile_url(u)
    # social_post_search filters
    filters = params.get("filters")
    if isinstance(filters, list):
        for f in filters:
            if not isinstance(f, dict):
                continue
            field = str(f.get("field") or "").lower()
            val = first_str(f.get("value"))
            if not val:
                continue
            if "professional_network_url" in field or "linkedin" in field:
                return _linkedin_slug(val), _canonical_profile_url(val)
    aid = first_str(ctx.get("account_id"))
    if aid:
        return aid.lstrip("@"), _canonical_profile_url(None, aid.lstrip("@"))
    return None, None


def _iter_enrich_records(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        if isinstance(raw.get("matches"), list) or raw.get("match_status") or raw.get("person_data"):
            return [raw]
        for key in ("data", "results", "items"):
            val = raw.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


def _person_data_from_record(rec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    matches = rec.get("matches")
    if isinstance(matches, list) and matches:
        first = matches[0]
        if isinstance(first, dict):
            pd = first.get("person_data")
            if isinstance(pd, dict):
                return pd
            if first.get("basic_profile") or first.get("social_handles"):
                return first
    pd = rec.get("person_data")
    if isinstance(pd, dict):
        return pd
    if rec.get("basic_profile") or rec.get("social_handles"):
        return rec
    return None


def _profile_from_person_data(
    ctx: Dict[str, Any],
    person: Dict[str, Any],
    *,
    matched_on: Optional[str] = None,
    raw: Any = None,
) -> Optional[Dict[str, Any]]:
    basic = person.get("basic_profile") if isinstance(person.get("basic_profile"), dict) else {}
    social = person.get("social_handles") if isinstance(person.get("social_handles"), dict) else {}
    pn_id = social.get("professional_network_identifier")
    if not isinstance(pn_id, dict):
        pn_id = {}
    prof_meta = (
        person.get("professional_network")
        if isinstance(person.get("professional_network"), dict)
        else {}
    )

    profile_url = _canonical_profile_url(
        first_str(
            pn_id.get("profile_url"),
            matched_on,
            basic.get("profile_url"),
        )
    )
    slug = _linkedin_slug(profile_url) or _linkedin_slug(matched_on)
    account_id = first_str(
        slug,
        person.get("crustdata_person_id"),
        ctx.get("account_id"),
    )
    if not account_id:
        return None

    avatar = first_str(
        basic.get("profile_picture_permalink"),
        prof_meta.get("profile_picture_permalink"),
    )
    follower = safe_int(prof_meta.get("followers"))
    following = safe_int(prof_meta.get("connections"))
    return profile_row(
        ctx,
        platform=_PLATFORM,
        account_id=str(account_id)[:128],
        account_handle=slug or str(account_id),
        display_name=first_str(basic.get("name"), basic.get("professional_network_name")),
        bio=first_str(basic.get("summary"), basic.get("headline"), basic.get("current_title")),
        avatar_url=avatar,
        profile_url=profile_url,
        follower_count=follower,
        following_count=following,
        verified=None,
        raw=raw if raw is not None else person,
    )


def _posts_from_social_list(
    ctx: Dict[str, Any],
    posts: Any,
    *,
    account_id: str,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not isinstance(posts, list):
        return rows
    for item in posts:
        if not isinstance(item, dict):
            continue
        cid = _content_id_from_post(item)
        if not cid:
            continue
        like, comment, repost = _engagement(item)
        rows.append(
            post_row(
                ctx,
                platform=_PLATFORM,
                account_id=str(account_id)[:128],
                content_id=str(cid)[:128],
                content_text=first_str(item.get("text"), item.get("content")),
                content_url=first_str(item.get("share_url"), item.get("url")),
                published_at=published_at_from_item(item, "date_posted")
                or normalize_published_at(item.get("date_posted")),
                like_count=like,
                comment_count=comment,
                repost_count=repost,
                media=_media_from_post(item),
                raw=item,
            )
        )
    return rows


def normalize_enrich(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """people_enrich / person_identify → LinkedIn profiles（+ 可选 social_posts）。"""
    records = _iter_enrich_records(raw)
    if not records:
        return empty_result()

    hint_slug, hint_url = _account_hint_from_ctx(ctx)
    profiles: List[Dict[str, Any]] = []
    posts: List[Dict[str, Any]] = []
    seen_accounts: set[str] = set()

    for rec in records:
        status = str(rec.get("match_status") or "").lower()
        if status in ("not_found", "redacted"):
            continue
        person = _person_data_from_record(rec)
        if not person:
            continue
        matched_on = first_str(rec.get("matched_on"), hint_url)
        row = _profile_from_person_data(ctx, person, matched_on=matched_on, raw=rec)
        if not row:
            # 无 person 细节时，至少用 matched_on 落一条账号
            slug = _linkedin_slug(matched_on) or hint_slug
            if not slug:
                continue
            row = profile_row(
                ctx,
                platform=_PLATFORM,
                account_id=str(slug)[:128],
                account_handle=slug,
                display_name=None,
                bio=None,
                profile_url=_canonical_profile_url(matched_on, slug),
                raw=rec,
            )
        aid = str(row["account_id"])
        if aid not in seen_accounts:
            seen_accounts.add(aid)
            profiles.append(row)
        social_posts = person.get("social_posts")
        posts.extend(_posts_from_social_list(ctx, social_posts, account_id=aid))

    platforms = [_PLATFORM] if profiles or posts else []
    return {
        "profiles": profiles,
        "posts": posts,
        "candidates": [],
        "platforms": platforms,
    }


def normalize_social_posts(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """social_post_search → LinkedIn posts。"""
    data = raw if isinstance(raw, dict) else {}
    posts_raw = raw if isinstance(raw, list) else (data.get("posts") or data.get("items") or [])
    if isinstance(posts_raw, dict):
        posts_raw = posts_raw.get("posts") or posts_raw.get("items") or []

    hint_slug, hint_url = _account_hint_from_ctx(ctx)
    account_id = first_str(hint_slug, ctx.get("account_id")) or "unknown"

    # 仅当返回体带 actor 时才写 profile，避免空档案覆盖 enrich 已落库字段
    profiles: List[Dict[str, Any]] = []
    if isinstance(posts_raw, list) and posts_raw:
        first = posts_raw[0] if isinstance(posts_raw[0], dict) else {}
        actor = first.get("actor") if isinstance(first.get("actor"), dict) else {}
        actor_url = first_str(
            actor.get("professional_network_url"),
            actor.get("profile_url"),
        )
        slug = _linkedin_slug(actor_url) or first_str(
            actor.get("linkedin_id"),
            hint_slug if actor else None,
        )
        if slug:
            account_id = str(slug)
        if actor and (first_str(actor.get("name")) or actor_url):
            profiles.append(
                profile_row(
                    ctx,
                    platform=_PLATFORM,
                    account_id=str(account_id)[:128],
                    account_handle=_linkedin_slug(actor_url) or str(account_id),
                    display_name=first_str(actor.get("name")),
                    bio=first_str(actor.get("headline"), actor.get("title")),
                    avatar_url=first_str(actor.get("profile_picture_url")),
                    profile_url=_canonical_profile_url(actor_url, _linkedin_slug(actor_url)),
                    raw=actor or None,
                )
            )

    # 若库里已有 linkedin 档案，优先沿用其 account_id（与 twitter 一致）
    if (account_id == "unknown" or account_id == hint_slug) and ctx.get("task_id"):
        try:
            from .. import db

            prow = db.fetch_one(
                """
                SELECT account_id FROM collect_profiles
                WHERE task_id=%s AND platform='linkedin'
                ORDER BY id DESC LIMIT 1
                """,
                (ctx["task_id"],),
            )
            existing = first_str((prow or {}).get("account_id"))
            if existing:
                account_id = existing
        except Exception:
            pass
    if account_id == "unknown" and hint_slug:
        account_id = hint_slug

    rows = _posts_from_social_list(ctx, posts_raw, account_id=str(account_id))
    platforms = [_PLATFORM] if rows or profiles else []
    return {
        "profiles": profiles,
        "posts": rows,
        "candidates": [],
        "platforms": platforms,
    }


def normalize_dispatch(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """按 payload 形状自动分流（宽松路由兜底）。"""
    if isinstance(raw, dict) and (
        isinstance(raw.get("posts"), list)
        or raw.get("total_count") is not None
        or raw.get("next_cursor") is not None
    ):
        return normalize_social_posts(raw, ctx)
    if isinstance(raw, list) and raw and isinstance(raw[0], dict):
        if "share_url" in raw[0] or "share_urn" in raw[0] or "date_posted" in raw[0]:
            return normalize_social_posts(raw, ctx)
        if "match_status" in raw[0] or "matches" in raw[0] or "person_data" in raw[0]:
            return normalize_enrich(raw, ctx)
    if isinstance(raw, dict) and (
        raw.get("match_status") or raw.get("matches") or raw.get("person_data")
    ):
        return normalize_enrich(raw, ctx)
    tool = str(ctx.get("tool_name") or "").lower()
    if "social_post" in tool:
        return normalize_social_posts(raw, ctx)
    if "enrich" in tool or "identify" in tool or "person" in tool:
        return normalize_enrich(raw, ctx)
    return empty_result()
