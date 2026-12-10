#!/usr/bin/env python3
"""
hermes-xw Twitter MCP 启动器：仅注入 HTTP 代理，启动上游 twikit-mcp。

- 不导入、不注册任何画像/persona 工具
- 对 get_user_by_screen_name / get_user_by_id / get_user_tweets 做一次瞬态重试
- 空错误补全异常类型，避免上层只看到 "Error executing tool xxx: "
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

# 新版 twitter_mcp.server 在 import 时强制读 OAuth 四元组；
# cookie/twikit 模式实际不使用它们，给占位即可。
os.environ.setdefault("CONSUMER_KEY", "cookie-mode")
os.environ.setdefault("CONSUMER_SECRET", "cookie-mode")
os.environ.setdefault("ACCESS_TOKEN", "cookie-mode")
os.environ.setdefault("ACCESS_TOKEN_SECRET", "cookie-mode")

from twitter_mcp._vendor.twikit import Client
from twitter_mcp._vendor.twikit.errors import NotFound, TooManyRequests

log = logging.getLogger("twitter-mcp-launcher")


def _configure_windows_stdio_utf8() -> None:
    if os.name != "nt":
        return
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("FASTMCP_SHOW_SERVER_BANNER", "false")
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf:
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _resolve_proxy() -> str | None:
    for key in ("TWITTER_PROXY", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY"):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    return None


def _enrich_exc(exc: BaseException) -> BaseException:
    """把空 message 的异常改成带类型名，便于 agent/熔断日志定位。"""
    msg = (str(exc) or "").strip()
    if msg:
        return exc
    name = type(exc).__name__
    try:
        exc.args = (f"{name} (empty message)",)
    except Exception:
        return RuntimeError(f"{name} (empty message)")
    return exc


def _is_transient_twikit_error(exc: BaseException) -> bool:
    if isinstance(exc, (NotFound, TooManyRequests)):
        return False
    msg = (str(exc) or "").strip().lower()
    if not msg or "empty message" in msg:
        return True
    return any(
        k in msg
        for k in ("timeout", "timed out", "connection", "temporarily", "502", "503", "reset")
    )


def _wrap_with_one_retry(coro_fn):
    async def _wrapped(*args, **kwargs):
        try:
            return await coro_fn(*args, **kwargs)
        except Exception as first:
            first = _enrich_exc(first)
            if not _is_transient_twikit_error(first):
                raise first
            log.warning("twikit 瞬态失败，1.5s 后重试一次: %s", first)
            await asyncio.sleep(1.5)
            try:
                return await coro_fn(*args, **kwargs)
            except Exception as second:
                raise _enrich_exc(second)

    return _wrapped


def _patch_get_client() -> None:
    import twitter_mcp.server as srv

    proxy = _resolve_proxy()
    cookies_path = srv.COOKIES_PATH
    if proxy:
        # 只打 scheme/host，避免日志泄露完整代理串
        safe = proxy.split("@")[-1] if "@" in proxy else proxy
        log.info("twitter MCP proxy=%s cookies=%s", safe, cookies_path)
    else:
        log.warning("twitter MCP 未配置 TWITTER_PROXY/HTTPS_PROXY，直连易超时")

    async def _get_client() -> Client:
        cookies = json.loads(Path(cookies_path).read_text(encoding="utf-8"))
        if not cookies.get("auth_token") or not cookies.get("ct0"):
            raise RuntimeError("TWITTER_COOKIES 缺少 auth_token/ct0")
        client = Client("en", proxy=proxy)
        client.set_cookies(
            {"auth_token": cookies["auth_token"], "ct0": cookies["ct0"]}
        )
        client.get_user_by_screen_name = _wrap_with_one_retry(client.get_user_by_screen_name)  # type: ignore[method-assign]
        client.get_user_by_id = _wrap_with_one_retry(client.get_user_by_id)  # type: ignore[method-assign]
        if hasattr(client, "get_user_tweets"):
            client.get_user_tweets = _wrap_with_one_retry(client.get_user_tweets)  # type: ignore[method-assign]
        return client

    srv._get_client = _get_client  # type: ignore[method-assign]


def _patch_get_user_tweets_media() -> None:
    """增强 get_user_tweets：附带 media_types / has_video。"""
    import twitter_mcp.server as srv
    from mcp.server.fastmcp.tools.base import Tool

    async def get_user_tweets(screen_name: str, count: int = 100) -> str:
        """Get recent tweets from a specific user（含媒体类型）。

        Args:
            screen_name: Twitter username (without @).
            count: Number of tweets to fetch（默认/下限 100）。
        """
        try:
            count = int(count or 100)
        except (TypeError, ValueError):
            count = 100
        count = max(100, count)
        try:
            client = await srv._get_client()
            user = await client.get_user_by_screen_name(screen_name)
            tweets = await client.get_user_tweets(user.id, tweet_type="Tweets", count=count)
        except Exception as exc:
            raise _enrich_exc(exc)
        result = []
        for t in tweets:
            media_types: list[str] = []
            has_video = False
            try:
                media = getattr(t, "media", None) or []
                for m in media:
                    mtype = getattr(m, "type", None) or (
                        m.get("type") if isinstance(m, dict) else None
                    )
                    if mtype:
                        media_types.append(str(mtype))
                        if str(mtype).lower() in {"video", "animated_gif"}:
                            has_video = True
            except Exception:
                pass
            result.append(
                {
                    "id": t.id,
                    "text": t.full_text,
                    "created_at": str(t.created_at),
                    "likes": t.favorite_count,
                    "retweets": t.retweet_count,
                    "media_types": media_types,
                    "has_media": bool(media_types),
                    "has_video": has_video,
                }
            )
        return srv._dumps(result)

    try:
        srv.mcp.remove_tool("get_user_tweets")
    except Exception as exc:
        log.warning("remove_tool get_user_tweets: %s", exc)
    try:
        srv.mcp.add_tool(get_user_tweets)
        log.info("已注册增强版 get_user_tweets（含 has_video）")
    except Exception as exc:
        log.warning("add_tool get_user_tweets 失败: %s", exc)
        try:
            tool = Tool.from_function(get_user_tweets)
            srv.mcp._tool_manager._tools["get_user_tweets"] = tool
            log.info("已手动写入 ToolManager get_user_tweets")
        except Exception as exc2:
            log.warning("挂接 get_user_tweets 失败: %s", exc2)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        datefmt="%m/%d/%y %H:%M:%S",
    )
    _configure_windows_stdio_utf8()
    _patch_get_client()
    _patch_get_user_tweets_media()
    from twitter_mcp.server import main as twikit_main

    twikit_main()


if __name__ == "__main__":
    main()
