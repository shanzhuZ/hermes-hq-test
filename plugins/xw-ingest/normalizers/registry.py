# -*- coding: utf-8 -*-
"""tool_name → normalizer 路由。"""

from __future__ import annotations

import logging
import re
from typing import Any, Callable, Dict, Optional, Tuple

from . import crustdata, firecrawl, maigret, twitter, vision, web_search, weibo, youtube
from .base import empty_result, first_str, normalize_mcp_tool_name, unwrap_tool_payload

logger = logging.getLogger(__name__)

Handler = Callable[[Any, Dict[str, Any]], Dict[str, Any]]

# tool_name -> (handler, kind)
REGISTRY: Dict[str, Tuple[Handler, str]] = {
    # Twitter MCP（若本机已启用）
    "mcp_twitter_get_user_info": (twitter.normalize_profile, "profile"),
    "mcp_twitter_get_user_tweets": (twitter.normalize_posts, "posts"),
    # Maigret
    "mcp_maigret_collect_accounts": (maigret.normalize_candidates, "candidates"),
    "mcp_maigret_search_username": (maigret.normalize_candidates, "candidates"),
    "mcp_maigret_search_usernames": (maigret.normalize_candidates, "candidates"),
    # YouTube
    "mcp_youtube_get_channel_stats": (youtube.normalize_profile, "profile"),
    "mcp_youtube_analyze_channel_videos": (youtube.normalize_posts, "posts"),
    # Weibo
    "mcp_weibo_get_profile": (weibo.normalize_profile, "profile"),
    "mcp_weibo_get_feeds": (weibo.normalize_posts, "posts"),
    "mcp_weibo_get_user_feeds": (weibo.normalize_posts, "posts"),
    "mcp_weibo_search_content": (weibo.normalize_posts, "posts"),
    # Crustdata → LinkedIn profiles / posts
    "mcp_crustdata_crustdata_people_enrich_v2": (crustdata.normalize_enrich, "profile"),
    "mcp_crustdata_people_enrich_v2": (crustdata.normalize_enrich, "profile"),
    "mcp_crustdata_crustdata_person_identify": (crustdata.normalize_enrich, "profile"),
    "mcp_crustdata_person_identify": (crustdata.normalize_enrich, "profile"),
    "mcp_crustdata_crustdata_social_post_search": (crustdata.normalize_social_posts, "posts"),
    "mcp_crustdata_social_post_search": (crustdata.normalize_social_posts, "posts"),
    # Vision / OCR → 展示层图片流（不写 profiles/posts）
    "mcp_image_analysis_analyze_image": (vision.normalize_analyze_image, "vision"),
    "mcp_image_analysis_batch_analyze_images": (vision.normalize_batch_analyze, "vision"),
    "mcp_image_analysis_audit_china_sensitivity": (vision.normalize_audit, "vision"),
    "mcp_ocr_perform_ocr": (vision.normalize_ocr, "ocr"),
    "mcp_ocr_image_to_data": (vision.normalize_ocr, "ocr"),
    "mcp_ocr_perform_batch_ocr": (vision.normalize_ocr, "ocr"),
    # Hermes 内置视觉（非 MCP）
    "vision_analyze": (vision.normalize_vision_analyze, "vision"),
    # 网页检索 → 候选
    "web_search": (web_search.normalize_candidates, "candidates"),
    "firecrawl_search": (web_search.normalize_candidates, "candidates"),
    "mcp_firecrawl_firecrawl_search": (web_search.normalize_candidates, "candidates"),
    "mcp_firecrawl_search": (web_search.normalize_candidates, "candidates"),
    # firecrawl scrape（现网主账号常走这条，含 x-com provider）
    "mcp_firecrawl_firecrawl_scrape": (firecrawl.normalize_scrape, "mixed"),
    "mcp_firecrawl_scrape": (firecrawl.normalize_scrape, "mixed"),
    "firecrawl_scrape": (firecrawl.normalize_scrape, "mixed"),
}


def resolve(tool_name: str) -> Optional[Tuple[Handler, str]]:
    name = normalize_mcp_tool_name(tool_name)
    if name in REGISTRY:
        return REGISTRY[name]
    # 宽松匹配
    low = name.lower()
    if "firecrawl" in low and "scrape" in low:
        return firecrawl.normalize_scrape, "mixed"
    if "web_search" in low or ("firecrawl" in low and "search" in low):
        return web_search.normalize_candidates, "candidates"
    if "maigret" in low and ("collect" in low or "search" in low):
        return maigret.normalize_candidates, "candidates"
    if "image_analysis" in low or "image-analysis" in low:
        if "batch" in low:
            return vision.normalize_batch_analyze, "vision"
        if "audit" in low:
            return vision.normalize_audit, "vision"
        return vision.normalize_analyze_image, "vision"
    if low.startswith("mcp_ocr_") or ("ocr" in low and "perform" in low):
        return vision.normalize_ocr, "ocr"
    if "ocr" in low and ("image_to_data" in low or "batch" in low):
        return vision.normalize_ocr, "ocr"
    if low in ("vision_analyze", "vision_analyse") or low.endswith("_vision_analyze"):
        return vision.normalize_vision_analyze, "vision"
    if "crustdata" in low:
        if "social_post" in low:
            return crustdata.normalize_social_posts, "posts"
        if "enrich" in low or "identify" in low or "person" in low:
            return crustdata.normalize_enrich, "profile"
        return crustdata.normalize_dispatch, "mixed"
    return None


def _account_id_from_args(tool_args: Any) -> Optional[str]:
    if not isinstance(tool_args, dict):
        return None
    # Crustdata MCP 常把真实入参包在 params 下
    params = tool_args.get("params") if isinstance(tool_args.get("params"), dict) else tool_args
    urls = params.get("professional_network_profile_urls") if isinstance(params, dict) else None
    url0 = None
    if isinstance(urls, list) and urls:
        url0 = first_str(urls[0])
    linkedin_slug = None
    if url0:
        m = re.search(r"(?i)/in/([^/?#\s]+)", url0)
        if m:
            linkedin_slug = m.group(1).rstrip("/")
    return first_str(
        linkedin_slug,
        params.get("account_id") if isinstance(params, dict) else None,
        tool_args.get("account_id"),
        tool_args.get("user_id"),
        tool_args.get("userId"),
        tool_args.get("channel_id"),
        tool_args.get("channelId"),
        tool_args.get("uid"),
        tool_args.get("screen_name"),
        tool_args.get("username"),
        tool_args.get("handle"),
    )


def dispatch(tool_name: str, raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    tool_name = normalize_mcp_tool_name(tool_name)
    entry = resolve(tool_name)
    if not entry:
        return empty_result()
    handler, _kind = entry
    payload = unwrap_tool_payload(raw)
    # 补 account_id 到 ctx，便于 posts 挂作者
    if not ctx.get("account_id"):
        aid = _account_id_from_args(ctx.get("tool_args"))
        if aid:
            ctx = {**ctx, "account_id": aid.lstrip("@")}
    try:
        out = handler(payload, ctx)
        if not isinstance(out, dict):
            return empty_result()
        out.setdefault("profiles", [])
        out.setdefault("posts", [])
        out.setdefault("candidates", [])
        out.setdefault("platforms", [])
        out.setdefault("display_records", [])
        out.setdefault("images", [])
        return out
    except Exception as exc:
        logger.exception("normalizer 失败 tool=%s: %s", tool_name, exc)
        return {**empty_result(), "error": str(exc)}
