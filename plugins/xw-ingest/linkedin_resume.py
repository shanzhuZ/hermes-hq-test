# -*- coding: utf-8 -*-
"""领英简历（Crustdata）写入 ES 索引 hq_crustdata_linkedin_resume。"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from . import es_client

logger = logging.getLogger(__name__)

_LINKEDIN_HOSTS = ("linkedin.com", "www.linkedin.com", "cn.linkedin.com")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def normalize_linkedin_url(url: str) -> str:
    """规范化领英主页 URL，便于稳定生成文档 id。"""
    raw = (url or "").strip()
    if not raw:
        return ""
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw.lstrip("/")
    try:
        p = urlparse(raw)
    except Exception:
        return raw.rstrip("/")
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (p.path or "").rstrip("/")
    # 只保留 /in/xxx 主干，去掉 query/fragment
    m = re.match(r"(?i)^(/in/[^/]+)", path)
    if m:
        path = m.group(1)
    if host in ("linkedin.com", "cn.linkedin.com") or host.endswith(".linkedin.com"):
        return f"https://www.linkedin.com{path}"
    return f"{p.scheme}://{p.netloc}{path}".rstrip("/")


def _looks_like_linkedin(url: str) -> bool:
    u = (url or "").lower()
    return "linkedin.com" in u or "lnkd.in" in u


def _doc_id(task_id: str, linkedin_url: str) -> str:
    digest = hashlib.sha1(linkedin_url.encode("utf-8")).hexdigest()[:16]
    safe_task = re.sub(r"[^a-zA-Z0-9_\-]", "_", task_id)[:64]
    return f"{safe_task}_{digest}"


def _as_obj(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except Exception:
            return value
    return value


def build_document(
    task_id: str,
    linkedin_url: str,
    enrich_result: Any,
    *,
    seed_name: str = "",
    hermes_session_id: str = "",
    source: str = "crustdata_people_enrich_v2",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """组装写入 ES 的文档（必含 taskId）。"""
    url = normalize_linkedin_url(linkedin_url)
    payload = _as_obj(enrich_result)
    now = _now_iso()
    doc: Dict[str, Any] = {
        "taskId": task_id,
        "task_id": task_id,
        "linkedin_url": url or linkedin_url,
        "seed_name": (seed_name or "").strip() or None,
        "hermes_session_id": (hermes_session_id or "").strip() or None,
        "source": source or "crustdata",
        "enrich_result": payload,
        "indexed_at": now,
        "updated_at": now,
    }
    # 便于检索的扁平字段（能从 enrich 里抠就抠，抠不到不硬猜）
    if isinstance(payload, dict):
        matches = payload.get("matches")
        person_data = None
        if isinstance(matches, list) and matches:
            first = matches[0]
            if isinstance(first, dict):
                person_data = first.get("person_data") or first
                if first.get("confidence_score") is not None:
                    doc["confidence_score"] = first.get("confidence_score")
        if person_data is None and isinstance(payload.get("person_data"), dict):
            person_data = payload.get("person_data")
        if isinstance(person_data, dict):
            doc["person_data"] = person_data
            basic = person_data.get("basic_profile")
            if isinstance(basic, dict):
                doc["name"] = basic.get("name") or basic.get("full_name")
                doc["headline"] = basic.get("headline") or basic.get("current_title")
                doc["summary"] = basic.get("summary")
                doc["location"] = basic.get("location")
            if person_data.get("crustdata_person_id") is not None:
                doc["crustdata_person_id"] = person_data.get("crustdata_person_id")
        if payload.get("match_status"):
            doc["match_status"] = payload.get("match_status")
        if payload.get("matched_on"):
            doc["matched_on"] = payload.get("matched_on")
    if extra and isinstance(extra, dict):
        for k, v in extra.items():
            if k in doc:
                continue
            doc[k] = v
    return doc


def submit_linkedin_resume(
    task_id: str,
    linkedin_url: str,
    enrich_result: Any,
    *,
    seed_name: str = "",
    hermes_session_id: str = "",
    source: str = "crustdata_people_enrich_v2",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    将 Crustdata 查到的领英简历写入 ES。
    索引默认 hq_crustdata_linkedin_resume；文档必带 taskId。
    """
    if not task_id:
        return {"ok": False, "error": "task_id_required"}
    url_raw = (linkedin_url or "").strip()
    if not url_raw:
        return {
            "ok": False,
            "error": "linkedin_url_required",
            "hint": "传入本人 LinkedIn 主页 URL（linkedin.com/in/...）",
        }
    if not _looks_like_linkedin(url_raw):
        return {
            "ok": False,
            "error": "linkedin_url_invalid",
            "hint": "URL 须为 linkedin.com / lnkd.in",
        }
    if enrich_result is None or enrich_result == "" or enrich_result == {}:
        return {
            "ok": False,
            "error": "enrich_result_required",
            "hint": "传入 Crustdata enrich 返回体（有数据才入库）",
        }
    if not es_client.es_configured():
        return {
            "ok": False,
            "error": "es_not_configured",
            "hint": "请配置 CRUSTDATA_ES_HOST（或 ES_HOST）等后再调用",
        }

    url = normalize_linkedin_url(url_raw) or url_raw
    doc = build_document(
        task_id,
        url,
        enrich_result,
        seed_name=seed_name,
        hermes_session_id=hermes_session_id,
        source=source,
        extra=extra,
    )
    doc_id = _doc_id(task_id, url)
    try:
        put = es_client.index_document(doc_id, doc)
    except Exception as e:
        logger.warning("submit_linkedin_resume es failed task=%s: %s", task_id, e)
        return {"ok": False, "error": "es_write_failed", "message": str(e), "taskId": task_id}

    logger.info(
        "submit_linkedin_resume ok task=%s id=%s index=%s",
        task_id,
        doc_id,
        put.get("index"),
    )
    return {
        "ok": True,
        "taskId": task_id,
        "task_id": task_id,
        "linkedin_url": url,
        "es_index": put.get("index"),
        "es_id": put.get("id"),
        "es_result": put.get("result"),
    }
