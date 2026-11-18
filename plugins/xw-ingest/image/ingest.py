# -*- coding: utf-8 -*-
"""图片资产入库编排：索引 → 下载 → HBase/本地 → 分析回填。"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .. import db
from . import downloader, hbase_store

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"^https?://", re.I)
_COVER_KEYS = (
    "cover_url",
    "cover",
    "banner_url",
    "banner",
    "profile_banner_url",
    "profile_banner",
    "header_image",
    "headerImage",
    "coverPhoto",
    "cover_photo",
    "background_image",
    "backgroundImage",
)


def make_image_id(
    task_id: str,
    source_type: str,
    platform: str,
    account_id: str,
    post_id: str,
    origin_url: str,
) -> str:
    raw = "|".join(
        [
            task_id or "",
            source_type or "",
            (platform or "").lower(),
            account_id or "",
            post_id or "",
            (origin_url or "").strip(),
        ]
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    return f"img_{digest}"


def _first_str(*vals: Any) -> Optional[str]:
    for v in vals:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            return s
    return None


def _as_dict(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="ignore")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return {}
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}
    return {}


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="ignore")
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, list) else []
        except Exception:
            return []
    return []


def _looks_like_image_url(url: str) -> bool:
    if not url or not _URL_RE.match(url):
        return False
    lower = url.lower()
    if any(ext in lower for ext in (".mp4", ".m3u8", ".webm", ".mov", ".avi")):
        return False
    return True


def _pick_cover_from_raw(raw: Dict[str, Any]) -> Optional[str]:
    for key in _COVER_KEYS:
        if key in raw:
            url = _first_str(raw.get(key))
            if url and _looks_like_image_url(url):
                return url
    for nest_key in ("user", "profile", "author", "channel"):
        nested = raw.get(nest_key)
        if isinstance(nested, dict):
            url = _pick_cover_from_raw(nested)
            if url:
                return url
    return None


def _media_urls(media_json: Any, raw_json: Any) -> List[str]:
    urls: List[str] = []
    seen: Set[str] = set()

    def add(u: Optional[str]) -> None:
        if not u or not _looks_like_image_url(u):
            return
        if u in seen:
            return
        seen.add(u)
        urls.append(u)

    for item in _as_list(media_json):
        if isinstance(item, str):
            add(item)
            continue
        if not isinstance(item, dict):
            continue
        typ = str(item.get("type") or item.get("media_type") or "").lower()
        if typ in {"video", "gif", "animated_gif"}:
            add(
                _first_str(
                    item.get("thumb"),
                    item.get("thumbnail"),
                    item.get("preview"),
                    item.get("cover"),
                    item.get("url"),
                )
            )
            continue
        add(
            _first_str(
                item.get("url"),
                item.get("display_url"),
                item.get("media_url"),
                item.get("media_url_https"),
                item.get("src"),
                item.get("thumb"),
            )
        )

    raw = _as_dict(raw_json)
    for url in _as_list(raw.get("media_urls")):
        if isinstance(url, str):
            add(url)
        elif isinstance(url, dict):
            add(
                _first_str(
                    url.get("url"),
                    url.get("media_url_https"),
                    url.get("media_url"),
                    url.get("thumb"),
                )
            )
    for key in ("media", "images", "photos", "attachments", "entities"):
        val = raw.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, str):
                    add(item)
                elif isinstance(item, dict):
                    add(
                        _first_str(
                            item.get("url"),
                            item.get("media_url_https"),
                            item.get("media_url"),
                            item.get("display_url"),
                            item.get("thumb"),
                        )
                    )
        elif isinstance(val, dict):
            media = val.get("media")
            if isinstance(media, list):
                for item in media:
                    if isinstance(item, dict):
                        add(
                            _first_str(
                                item.get("media_url_https"),
                                item.get("media_url"),
                                item.get("url"),
                            )
                        )
    return urls


def upsert_image_pending(item: Dict[str, Any]) -> None:
    db.execute(
        """
        INSERT INTO collect_images (
            image_id, task_id, task_type, source_type, platform,
            account_id, post_id, profile_id, origin_url,
            storage_status, analyze_status
        ) VALUES (
            %(image_id)s, %(task_id)s, %(task_type)s, %(source_type)s, %(platform)s,
            %(account_id)s, %(post_id)s, %(profile_id)s, %(origin_url)s,
            'pending', 'pending'
        )
        ON DUPLICATE KEY UPDATE
            task_type=VALUES(task_type),
            origin_url=VALUES(origin_url),
            account_id=VALUES(account_id),
            post_id=VALUES(post_id),
            profile_id=VALUES(profile_id),
            updated_at=CURRENT_TIMESTAMP(3)
        """,
        item,
    )


def mark_downloading(image_id: str) -> None:
    db.execute(
        """
        UPDATE collect_images
        SET storage_status='downloading', error_message=NULL, updated_at=CURRENT_TIMESTAMP(3)
        WHERE image_id=%s
        """,
        (image_id,),
    )


def mark_stored(
    image_id: str,
    hbase_row_key: str,
    content_sha256: str,
    mime_type: str,
    file_size: int,
) -> None:
    db.execute(
        """
        UPDATE collect_images
        SET storage_status='stored',
            hbase_row_key=%s,
            content_sha256=%s,
            mime_type=%s,
            file_size=%s,
            stored_at=CURRENT_TIMESTAMP(3),
            error_message=NULL,
            updated_at=CURRENT_TIMESTAMP(3)
        WHERE image_id=%s
        """,
        (hbase_row_key, content_sha256, mime_type, file_size, image_id),
    )


def mark_storage_failed(image_id: str, error_message: str) -> None:
    msg = (error_message or "")[:1000]
    db.execute(
        """
        UPDATE collect_images
        SET storage_status='failed',
            error_message=%s,
            retry_count=retry_count+1,
            updated_at=CURRENT_TIMESTAMP(3)
        WHERE image_id=%s
        """,
        (msg, image_id),
    )


def mark_analyze_completed(
    image_id: str,
    *,
    ocr_text: Optional[str] = None,
    vision_text: Optional[str] = None,
    analysis_json: Any = None,
    tool_output_id: Optional[int] = None,
) -> None:
    # 合并已有文本，避免 OCR/Vision 互相覆盖
    existing = db.fetch_one(
        "SELECT ocr_text, vision_text, analysis_json FROM collect_images WHERE image_id=%s",
        (image_id,),
    ) or {}
    ocr = ocr_text if ocr_text is not None else existing.get("ocr_text")
    vision = vision_text if vision_text is not None else existing.get("vision_text")
    aj = analysis_json
    if aj is None:
        aj = existing.get("analysis_json")
    db.execute(
        """
        UPDATE collect_images
        SET analyze_status='completed',
            ocr_text=%s,
            vision_text=%s,
            analysis_json=%s,
            tool_output_id=COALESCE(%s, tool_output_id),
            analyzed_at=CURRENT_TIMESTAMP(3),
            error_message=NULL,
            updated_at=CURRENT_TIMESTAMP(3)
        WHERE image_id=%s
        """,
        (ocr, vision, db.json_dumps(aj) if aj is not None else None, tool_output_id, image_id),
    )


def get_image_row(image_id: str) -> Optional[Dict[str, Any]]:
    return db.fetch_one("SELECT * FROM collect_images WHERE image_id=%s", (image_id,))


def find_stored_by_sha(task_id: str, sha256: str) -> Optional[str]:
    row = db.fetch_one(
        """
        SELECT hbase_row_key FROM collect_images
        WHERE task_id=%s AND content_sha256=%s AND storage_status='stored'
          AND hbase_row_key IS NOT NULL
        LIMIT 1
        """,
        (task_id, sha256),
    )
    return str(row["hbase_row_key"]) if row and row.get("hbase_row_key") else None


def _candidate_row(
    task_id: str,
    task_type: Optional[str],
    source_type: str,
    platform: str,
    account_id: str,
    post_id: str,
    profile_id: str,
    origin_url: str,
) -> Dict[str, Any]:
    return {
        "image_id": make_image_id(
            task_id, source_type, platform, account_id, post_id, origin_url
        ),
        "task_id": task_id,
        "task_type": (task_type or "")[:32] or None,
        "source_type": source_type,
        "platform": (platform or "")[:32] or None,
        "account_id": (account_id or "")[:128] or None,
        "post_id": (post_id or "")[:128] or None,
        "profile_id": (profile_id or account_id or "")[:128] or None,
        "origin_url": origin_url,
    }


def discover_from_profile(
    task_id: str,
    profile: Dict[str, Any],
    *,
    task_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    platform = str(profile.get("platform") or "")
    account_id = str(profile.get("account_id") or "")
    out: List[Dict[str, Any]] = []
    avatar = _first_str(profile.get("avatar_url"))
    if avatar and _looks_like_image_url(avatar):
        out.append(
            _candidate_row(
                task_id,
                task_type,
                "profile_avatar",
                platform,
                account_id,
                "",
                account_id,
                avatar,
            )
        )
    raw = _as_dict(profile.get("raw_json"))
    cover = _pick_cover_from_raw(raw) or _pick_cover_from_raw(
        _as_dict(profile.get("extra_json"))
    )
    if cover:
        out.append(
            _candidate_row(
                task_id,
                task_type,
                "profile_cover",
                platform,
                account_id,
                "",
                account_id,
                cover,
            )
        )
    return out


def discover_from_post(
    task_id: str,
    post: Dict[str, Any],
    *,
    task_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    platform = str(post.get("platform") or "")
    account_id = str(post.get("account_id") or "")
    post_id = str(post.get("content_id") or "")
    out: List[Dict[str, Any]] = []
    for url in _media_urls(post.get("media_json"), post.get("raw_json")):
        out.append(
            _candidate_row(
                task_id,
                task_type,
                "post_media",
                platform,
                account_id,
                post_id,
                account_id,
                url,
            )
        )
    return out


def ensure_store_image(
    item: Dict[str, Any],
    *,
    content: Optional[bytes] = None,
    mime_type: Optional[str] = None,
    retry_failed: bool = False,
) -> Dict[str, Any]:
    """
    写索引并尽量下载入库。
    返回 {image_id, storage_status, hbase_row_key?, error?}
    """
    image_id = str(item.get("image_id") or "")
    task_id = str(item.get("task_id") or "")
    url = str(item.get("origin_url") or "").strip()
    if not image_id or not task_id or not url:
        return {"image_id": image_id, "storage_status": "failed", "error": "missing_fields"}

    upsert_image_pending(item)
    row = get_image_row(image_id) or {}
    status = row.get("storage_status")
    if status == "stored" and row.get("hbase_row_key"):
        return {
            "image_id": image_id,
            "storage_status": "stored",
            "hbase_row_key": row.get("hbase_row_key"),
            "content_sha256": row.get("content_sha256"),
        }
    if status == "failed" and not retry_failed and content is None:
        return {
            "image_id": image_id,
            "storage_status": "failed",
            "error": row.get("error_message") or "previously_failed",
        }

    try:
        mark_downloading(image_id)
        if content is not None:
            blob = content
            sha = hashlib.sha256(blob).hexdigest()
            mime = mime_type or "application/octet-stream"
            # 简单 magic
            if mime == "application/octet-stream":
                try:
                    mime = downloader._guess_mime(blob, "")
                except Exception:
                    mime = "image/jpeg"
            dl = {
                "bytes": blob,
                "sha256": sha,
                "mime_type": mime,
                "file_size": len(blob),
            }
        else:
            dl = downloader.download_image(url, platform=item.get("platform"))

        existing_key = find_stored_by_sha(task_id, dl["sha256"])
        if existing_key:
            row_key = existing_key
        else:
            row_key = hbase_store.put_image(
                task_id=task_id,
                sha256=dl["sha256"],
                content=dl["bytes"],
                mime_type=dl["mime_type"],
                origin_url=url,
                file_size=dl["file_size"],
            )
        mark_stored(
            image_id=image_id,
            hbase_row_key=row_key,
            content_sha256=dl["sha256"],
            mime_type=dl["mime_type"],
            file_size=dl["file_size"],
        )
        return {
            "image_id": image_id,
            "storage_status": "stored",
            "hbase_row_key": row_key,
            "content_sha256": dl["sha256"],
        }
    except Exception as exc:
        logger.warning("store image failed image_id=%s err=%s", image_id, exc)
        mark_storage_failed(image_id, str(exc))
        return {"image_id": image_id, "storage_status": "failed", "error": str(exc)}


def apply_analysis_for_url(
    task_id: str,
    origin_url: str,
    *,
    source_type: str = "profile_avatar",
    platform: Optional[str] = None,
    account_id: Optional[str] = None,
    post_id: Optional[str] = None,
    task_type: Optional[str] = None,
    ocr_text: Optional[str] = None,
    vision_text: Optional[str] = None,
    analysis_json: Any = None,
    tool_output_id: Optional[int] = None,
    content: Optional[bytes] = None,
    mime_type: Optional[str] = None,
) -> Dict[str, Any]:
    """OCR/Vision 钩子：确保资产行 + 原图入库 + 回填分析。"""
    url = (origin_url or "").strip()
    if not task_id or not url:
        return {"ok": False, "error": "missing_url_or_task"}
    item = _candidate_row(
        task_id,
        task_type,
        source_type or "profile_avatar",
        platform or "",
        account_id or "",
        post_id or "",
        account_id or "",
        url,
    )
    stored = ensure_store_image(item, content=content, mime_type=mime_type)
    try:
        mark_analyze_completed(
            item["image_id"],
            ocr_text=ocr_text,
            vision_text=vision_text,
            analysis_json=analysis_json,
            tool_output_id=tool_output_id,
        )
        stored["analyze_status"] = "completed"
        stored["ok"] = True
    except Exception as exc:
        logger.warning("mark analyze failed image_id=%s err=%s", item["image_id"], exc)
        stored["ok"] = False
        stored["error"] = str(exc)
    return stored


def discover_and_store_for_task(
    task_id: str,
    *,
    task_type: Optional[str] = None,
    profiles: Optional[List[Dict[str, Any]]] = None,
    posts: Optional[List[Dict[str, Any]]] = None,
    max_images: int = 40,
) -> Dict[str, int]:
    """从本批 profile/post 发现并下载入库。"""
    stats = {"pending": 0, "stored": 0, "failed": 0}
    candidates: List[Dict[str, Any]] = []
    seen: Set[str] = set()

    for p in profiles or []:
        for c in discover_from_profile(task_id, p, task_type=task_type):
            if c["image_id"] in seen:
                continue
            seen.add(c["image_id"])
            candidates.append(c)
    for p in posts or []:
        for c in discover_from_post(task_id, p, task_type=task_type):
            if c["image_id"] in seen:
                continue
            seen.add(c["image_id"])
            candidates.append(c)

    for item in candidates[: max(0, int(max_images))]:
        stats["pending"] += 1
        out = ensure_store_image(item)
        if out.get("storage_status") == "stored":
            stats["stored"] += 1
        else:
            stats["failed"] += 1
    return stats
