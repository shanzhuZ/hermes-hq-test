# -*- coding: utf-8 -*-
"""人物成报库查询：xw_tag_person_profile + xw_chat_task.answer_markdown。"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from db import fetch_all, fetch_one
from tag_dimensions import (
    ARRAY_FIELDS,
    CONFIDENCE_VALUES,
    FILTERABLE_FIELDS,
    confidences_at_least,
    dimensions_payload,
    is_known_field,
)

DEFAULT_SKILLS = ("person-public-profile",)

SOCIAL_KEYS = ("instagram", "facebook", "linkedin", "tiktok", "youtube", "x")


def _clip(text: Any, n: int) -> str:
    s = "" if text is None else str(text)
    if len(s) <= n:
        return s
    return s[: n - 1] + "…"


def _parse_json(v: Any, default: Any) -> Any:
    if v is None:
        return default
    if isinstance(v, (dict, list)):
        return v
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("utf-8", errors="replace")
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return default
        try:
            return json.loads(s)
        except Exception:
            return default
    return default


def _row_to_profile(row: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "person_name": str(row.get("person_name") or "").strip(),
    }
    for f in ARRAY_FIELDS:
        val = _parse_json(row.get(f), [])
        out[f] = val if isinstance(val, list) else []
    links = _parse_json(row.get("social_links"), {})
    if not isinstance(links, dict):
        links = {}
    out["social_links"] = {k: str(links.get(k) or "") for k in SOCIAL_KEYS}
    ev = _parse_json(row.get("research_evidence"), {})
    if not isinstance(ev, dict):
        ev = {}
    urls = ev.get("source_urls")
    if not isinstance(urls, list):
        urls = []
    out["research_evidence"] = {
        "source_urls": [str(u) for u in urls if u],
        "last_verified": str(ev.get("last_verified") or ""),
        "confidence": str(ev.get("confidence") or ""),
    }
    return out


def _normalize_filters(filters: Any) -> Tuple[List[Dict[str, str]], Optional[str]]:
    if filters is None:
        return [], None
    if isinstance(filters, dict):
        filters = [filters]
    if not isinstance(filters, list):
        return [], "filters 须为数组，如 [{field,value}] 或 [{dimension_code,value}]"
    out: List[Dict[str, str]] = []
    for item in filters:
        if not isinstance(item, dict):
            return [], "filters 每项须为对象 {field,value}"
        code = str(
            item.get("field") or item.get("dimension_code") or item.get("code") or ""
        ).strip()
        value = str(item.get("value") or "").strip()
        if not code:
            return [], "filters 缺少 field/dimension_code"
        if not is_known_field(code) or code not in FILTERABLE_FIELDS:
            return [], f"未知或不可筛字段: {code}（请先 list_tag_dimensions）"
        if not value:
            return [], f"{code} 缺少 value"
        if code == "research_evidence.confidence":
            value = value.lower()
            if value not in CONFIDENCE_VALUES:
                return [], "research_evidence.confidence 须为 high/medium/low"
        out.append({"field": code, "value": value})
    return out, None


def list_dimensions() -> Dict[str, Any]:
    return {
        "ok": True,
        "count": len(dimensions_payload()),
        "dimensions": dimensions_payload(),
        "hint": (
            "筛人传 filters=[{field,value}]，数组字段用 JSON 包含匹配；"
            "例：[{field:'industry',value:'法律'}]。"
            "可信度用 field=research_evidence.confidence。"
        ),
    }


def _load_profiles_for_tasks(task_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    if not task_ids:
        return {}
    placeholders = ",".join(["%s"] * len(task_ids))
    rows = fetch_all(
        f"""
        SELECT task_id, person_name, status, country_region, industry, work_skills,
               education_experience, education_level, age_generation,
               public_expression, personality_traits, social_interaction_style,
               social_activity, interests, career_background, business_resources,
               public_needs, business_intent, network_experience,
               social_professional_level, social_links, research_evidence,
               created_at, updated_at
        FROM xw_tag_person_profile
        WHERE task_id IN ({placeholders})
        """,
        tuple(task_ids),
    )
    by_task: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        tid = str(r.get("task_id") or "")
        profile = _row_to_profile(r)
        profile["task_id"] = tid
        profile["created_at"] = str(r.get("created_at") or "")
        profile["updated_at"] = str(r.get("updated_at") or "")
        by_task[tid] = profile
    return by_task


def search_by_tags(
    filters: Any = None,
    match: str = "all",
    min_confidence: str = "medium",
    skill_name: str = "person-public-profile",
    only_done: bool = True,
    limit: int = 20,
) -> Dict[str, Any]:
    """
    按画像字段筛写报任务。
    match=all：所有条件都满足（AND）；match=any：任一满足（OR）。
    min_confidence：作用于 research_evidence.confidence（另有显式 confidence 条件时仍叠加）。
    """
    norms, err = _normalize_filters(filters)
    if err:
        return {"ok": False, "error": err}
    if not norms:
        return {
            "ok": False,
            "error": "filters_required",
            "hint": "至少传一个 {field,value}，可先 list_tag_dimensions",
        }

    match_mode = (match or "all").strip().lower()
    if match_mode not in ("all", "any"):
        return {"ok": False, "error": "match 须为 all 或 any"}

    confs = confidences_at_least(min_confidence)
    if not confs:
        confs = ["high", "medium"]

    try:
        lim = int(limit)
    except Exception:
        lim = 20
    if lim < 1:
        lim = 1
    if lim > 50:
        lim = 50

    skill = (skill_name or "person-public-profile").strip() or "person-public-profile"

    conds: List[str] = []
    params: List[Any] = []
    has_explicit_conf = any(f["field"] == "research_evidence.confidence" for f in norms)

    for f in norms:
        field = f["field"]
        value = f["value"]
        if field == "research_evidence.confidence":
            conds.append(
                "JSON_UNQUOTE(JSON_EXTRACT(p.research_evidence, '$.confidence')) = %s"
            )
            params.append(value)
        else:
            # TaggedValue[]：匹配 $[*].value
            conds.append(
                f"JSON_CONTAINS(JSON_EXTRACT(p.`{field}`, '$[*].value'), %s)"
            )
            params.append(json.dumps(value, ensure_ascii=False))

    if not has_explicit_conf and confs:
        # 未填 confidence 的画像仍可被行业等字段命中；已填则须达到 min_confidence
        conf_ph = ",".join(["%s"] * len(confs))
        conds.append(
            f"""(
              JSON_UNQUOTE(JSON_EXTRACT(p.research_evidence, '$.confidence')) IN ({conf_ph})
              OR IFNULL(JSON_UNQUOTE(JSON_EXTRACT(p.research_evidence, '$.confidence')), '') = ''
            )"""
        )
        params.extend(confs)

    joiner = " AND " if match_mode == "all" else " OR "
    tag_clause = "(" + joiner.join(conds) + ")"
    status_clause = "AND t.status = 'done'" if only_done else ""

    sql = f"""
        SELECT t.task_id, t.session_id, t.skill_name, t.status,
               t.user_message, t.finished_at, t.created_at,
               CHAR_LENGTH(IFNULL(t.answer_markdown, '')) AS answer_len
        FROM xw_chat_task t
        INNER JOIN xw_tag_person_profile p ON p.task_id = t.task_id
        WHERE t.skill_name = %s
          {status_clause}
          AND {tag_clause}
        ORDER BY t.finished_at DESC, t.created_at DESC
        LIMIT %s
    """
    params_full: List[Any] = [skill] + params + [lim]

    try:
        rows = fetch_all(sql, tuple(params_full))
    except Exception as exc:
        return {"ok": False, "error": "query_failed", "detail": str(exc)}

    task_ids = [str(r["task_id"]) for r in rows if r.get("task_id")]
    profiles = _load_profiles_for_tasks(task_ids)

    items: List[Dict[str, Any]] = []
    for r in rows:
        tid = str(r.get("task_id") or "")
        items.append(
            {
                "task_id": tid,
                "session_id": r.get("session_id"),
                "skill_name": r.get("skill_name"),
                "status": r.get("status"),
                "user_message": _clip(r.get("user_message"), 200),
                "answer_len": int(r.get("answer_len") or 0),
                "finished_at": str(r.get("finished_at") or ""),
                "profile": profiles.get(tid, {}),
                "tags": profiles.get(tid, {}),  # 兼容旧字段名
            }
        )

    return {
        "ok": True,
        "match": match_mode,
        "min_confidence": (min_confidence or "medium").strip().lower(),
        "filters": norms,
        "skill_name": skill,
        "count": len(items),
        "items": items,
        "hint": "拿 task_id 调 get_person_report 取成报正文；追问可叠加 filters。",
    }


def get_person_report(
    task_id: str,
    max_chars: int = 4000,
    include_tags: bool = True,
) -> Dict[str, Any]:
    tid = (task_id or "").strip()
    if not tid:
        return {"ok": False, "error": "task_id_required"}
    try:
        max_n = int(max_chars)
    except Exception:
        max_n = 4000
    if max_n < 200:
        max_n = 200
    if max_n > 20000:
        max_n = 20000

    try:
        row = fetch_one(
            """
            SELECT task_id, session_id, skill_name, status, user_message,
                   answer_markdown, finished_at, created_at
            FROM xw_chat_task
            WHERE task_id = %s
            LIMIT 1
            """,
            (tid,),
        )
    except Exception as exc:
        return {"ok": False, "error": "query_failed", "detail": str(exc)}

    if not row:
        return {"ok": False, "error": "task_not_found", "task_id": tid}

    answer = row.get("answer_markdown") or ""
    truncated = len(str(answer)) > max_n
    out: Dict[str, Any] = {
        "ok": True,
        "task_id": tid,
        "session_id": row.get("session_id"),
        "skill_name": row.get("skill_name"),
        "status": row.get("status"),
        "user_message": row.get("user_message"),
        "finished_at": str(row.get("finished_at") or ""),
        "answer_markdown": _clip(answer, max_n),
        "answer_truncated": truncated,
        "answer_full_len": len(str(answer)),
    }
    if include_tags:
        profile = _load_profiles_for_tasks([tid]).get(tid, {})
        out["profile"] = profile
        out["tags"] = profile
    return out


def search_by_keyword(
    keyword: str,
    skill_name: str = "person-public-profile",
    only_done: bool = True,
    limit: int = 10,
) -> Dict[str, Any]:
    """在 user_message / answer_markdown 中模糊搜（辅助，优先用字段检索）。"""
    kw = (keyword or "").strip()
    if not kw:
        return {"ok": False, "error": "keyword_required"}
    if len(kw) > 100:
        kw = kw[:100]
    try:
        lim = int(limit)
    except Exception:
        lim = 10
    if lim < 1:
        lim = 1
    if lim > 30:
        lim = 30

    skill = (skill_name or "person-public-profile").strip()
    status_clause = "AND t.status = 'done'" if only_done else ""
    like = f"%{kw}%"
    try:
        rows = fetch_all(
            f"""
            SELECT t.task_id, t.session_id, t.skill_name, t.status,
                   t.user_message, t.finished_at,
                   CHAR_LENGTH(IFNULL(t.answer_markdown, '')) AS answer_len
            FROM xw_chat_task t
            WHERE t.skill_name = %s
              {status_clause}
              AND (
                t.user_message LIKE %s
                OR t.answer_markdown LIKE %s
              )
            ORDER BY t.finished_at DESC, t.created_at DESC
            LIMIT %s
            """,
            (skill, like, like, lim),
        )
    except Exception as exc:
        return {"ok": False, "error": "query_failed", "detail": str(exc)}

    task_ids = [str(r["task_id"]) for r in rows if r.get("task_id")]
    profiles = _load_profiles_for_tasks(task_ids)
    items = []
    for r in rows:
        tid = str(r.get("task_id") or "")
        items.append(
            {
                "task_id": tid,
                "session_id": r.get("session_id"),
                "status": r.get("status"),
                "user_message": _clip(r.get("user_message"), 200),
                "answer_len": int(r.get("answer_len") or 0),
                "finished_at": str(r.get("finished_at") or ""),
                "profile": profiles.get(tid, {}),
                "tags": profiles.get(tid, {}),
            }
        )
    return {
        "ok": True,
        "keyword": kw,
        "count": len(items),
        "items": items,
        "hint": "精确筛选请用 search_persons_by_tags；本工具仅关键词兜底。",
    }
