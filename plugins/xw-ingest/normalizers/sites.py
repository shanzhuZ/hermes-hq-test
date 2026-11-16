# -*- coding: utf-8 -*-
"""站点 → 平台识别（声明式，扩平台只加规则，不改 firecrawl 主流程）。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Pattern, Tuple
from urllib.parse import urlparse


@dataclass(frozen=True)
class SiteRule:
    """一条站点规则。"""

    platform: str
    # 主机后缀匹配（小写，不含端口），如 "x.com" 可匹配 www.x.com
    host_suffixes: Tuple[str, ...]
    # 可选：从 path 解析内容类型。返回 (kind, id)；kind=profile|post|None
    # 未配置则默认 profile，id 取 path 末段
    path_kinds: Tuple[Tuple[str, str], ...] = ()
    # path 噪声段（不当作 handle）
    noise_segments: Tuple[str, ...] = (
        "home",
        "explore",
        "search",
        "settings",
        "login",
        "i",
        "share",
        "watch",
        "shorts",
        "reel",
        "reels",
        "p",
        "posts",
        "status",
        "channel",
        "c",
        "user",
        "users",
        "u",
        "in",
        "company",
        "pub",
    )


# 扩平台：只在此追加，不必改 normalize 分支
SITE_RULES: Tuple[SiteRule, ...] = (
    SiteRule(
        platform="twitter",
        host_suffixes=("x.com", "twitter.com"),
        path_kinds=(
            ("status", "post"),
            ("statuses", "post"),
        ),
        noise_segments=("home", "explore", "search", "settings", "i", "share", "intent"),
    ),
    SiteRule(
        platform="youtube",
        host_suffixes=("youtube.com", "youtu.be", "m.youtube.com"),
        path_kinds=(
            ("watch", "post"),
            ("shorts", "post"),
        ),
        noise_segments=("feed", "results", "playlist", "account", "channel", "c", "user"),
    ),
    SiteRule(
        platform="instagram",
        host_suffixes=("instagram.com",),
        path_kinds=(
            ("p", "post"),
            ("reel", "post"),
            ("reels", "post"),
        ),
    ),
    SiteRule(
        platform="facebook",
        host_suffixes=("facebook.com", "fb.com", "fb.watch"),
        path_kinds=(
            ("posts", "post"),
            ("permalink.php", "post"),
            ("watch", "post"),
            ("story.php", "post"),
        ),
        noise_segments=("watch", "groups", "events", "marketplace", "login", "share"),
    ),
    SiteRule(
        platform="linkedin",
        host_suffixes=("linkedin.com",),
        path_kinds=(
            ("posts", "post"),
            ("pulse", "post"),
        ),
        noise_segments=("feed", "company", "school", "jobs", "login", "signup", "in", "pub"),
    ),
    SiteRule(
        platform="tiktok",
        host_suffixes=("tiktok.com",),
        path_kinds=(
            ("video", "post"),
        ),
    ),
    SiteRule(
        platform="github",
        host_suffixes=("github.com",),
        path_kinds=(),
        noise_segments=("features", "topics", "collections", "trending", "settings", "login", "orgs"),
    ),
    SiteRule(
        platform="weibo",
        host_suffixes=("weibo.com", "weibo.cn", "m.weibo.cn"),
        path_kinds=(
            ("detail", "post"),
            ("status", "post"),
        ),
        noise_segments=("u", "n", "p", "ttarticle"),
    ),
    SiteRule(
        platform="reddit",
        host_suffixes=("reddit.com", "old.reddit.com"),
        path_kinds=(
            ("comments", "post"),
        ),
        noise_segments=("r", "u", "user", "login"),
    ),
    SiteRule(
        platform="telegram",
        host_suffixes=("t.me", "telegram.me"),
        path_kinds=(),
    ),
    SiteRule(
        platform="bilibili",
        host_suffixes=("bilibili.com", "b23.tv", "space.bilibili.com"),
        path_kinds=(
            ("video", "post"),
        ),
        noise_segments=("bangumi", "read", "account"),
    ),
)


def _host_of(url: str) -> str:
    try:
        u = urlparse(url if "://" in url else "https://" + url)
        host = (u.netloc or "").lower().split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def match_site(url: str) -> Optional[SiteRule]:
    host = _host_of(url)
    if not host:
        return None
    for rule in SITE_RULES:
        for suf in rule.host_suffixes:
            if host == suf or host.endswith("." + suf):
                return rule
    return None


def classify_url(url: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """返回 (platform, kind, ref)。

    kind: profile | post | None
    ref: handle / content_id / path 片段
    """
    if not url:
        return None, None, None
    rule = match_site(url)
    try:
        u = urlparse(url if "://" in url else "https://" + url)
    except Exception:
        return (rule.platform if rule else None), None, None
    parts = [p for p in (u.path or "").split("/") if p]
    # youtu.be/<id>
    host = _host_of(url)
    if rule and rule.platform == "youtube" and host.endswith("youtu.be") and parts:
        return rule.platform, "post", parts[0]
    if not rule:
        # 未知站：不强行当社交主页
        return None, None, None

    # 显式 post 路径关键词
    for seg, kind in rule.path_kinds:
        if seg in parts:
            try:
                idx = parts.index(seg)
            except ValueError:
                continue
            # permalink.php?story_fbid= 等：用 query 或下一段
            ref = None
            if idx + 1 < len(parts):
                ref = parts[idx + 1]
            if not ref and u.query:
                m = re.search(r"(?:v|story_fbid|id|mid)=([^&]+)", u.query, re.I)
                if m:
                    ref = m.group(1)
            # youtube watch?v=
            if rule.platform == "youtube" and seg == "watch":
                m = re.search(r"[?&]v=([^&]+)", "?" + (u.query or ""), re.I)
                if m:
                    ref = m.group(1)
            return rule.platform, kind, ref

    # linkedin /in/{handle}
    if rule.platform == "linkedin" and "in" in parts:
        try:
            i = parts.index("in")
            if i + 1 < len(parts):
                return rule.platform, "profile", parts[i + 1]
        except ValueError:
            pass

    # weibo /u/{id}
    if rule.platform == "weibo" and "u" in parts:
        try:
            i = parts.index("u")
            if i + 1 < len(parts):
                return rule.platform, "profile", parts[i + 1]
        except ValueError:
            pass

    # reddit /user/{name} or /u/{name}
    if rule.platform == "reddit":
        for key in ("user", "u"):
            if key in parts:
                i = parts.index(key)
                if i + 1 < len(parts):
                    return rule.platform, "profile", parts[i + 1]

    # bilibili space.bilibili.com/{uid}
    if rule.platform == "bilibili" and host.startswith("space."):
        if parts:
            return rule.platform, "profile", parts[0]

    # youtube /@handle or /channel/UC..
    if rule.platform == "youtube":
        if parts and parts[0].startswith("@"):
            return rule.platform, "profile", parts[0].lstrip("@")
        if "channel" in parts:
            i = parts.index("channel")
            if i + 1 < len(parts):
                return rule.platform, "profile", parts[i + 1]
        if "c" in parts or "user" in parts:
            key = "c" if "c" in parts else "user"
            i = parts.index(key)
            if i + 1 < len(parts):
                return rule.platform, "profile", parts[i + 1]

    # tiktok /@handle
    if rule.platform == "tiktok" and parts and parts[0].startswith("@"):
        return rule.platform, "profile", parts[0].lstrip("@")

    # 默认：首段非噪声 → profile handle
    for p in parts:
        low = p.lower().lstrip("@")
        if low in rule.noise_segments:
            continue
        if low.endswith(".php"):
            continue
        return rule.platform, "profile", p.lstrip("@")

    return rule.platform, None, None
