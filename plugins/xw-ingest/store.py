# -*- coding: utf-8 -*-
"""人物公开资料写报写库门面（仿 xa task_store）。"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List, Optional

from . import db

logger = logging.getLogger(__name__)


PERSON_SKILL = "person-public-profile"
# 历史路由态残留：仍识别，但须先 xw_set_skill 绑到业务 Skill
ROUTER_SKILL = "research-router"

# 唯一业务 Skill
BUSINESS_SKILLS = (PERSON_SKILL,)

# 业务 Skill + 历史路由态（路由态可 set_skill；计划仅业务 Skill）
RESEARCH_SKILLS = BUSINESS_SKILLS + (ROUTER_SKILL,)


def normalize_business_skill(skill_name: str) -> Optional[str]:
    """别名 → 业务 Skill 规范名；无法识别返回 None。"""
    s = (skill_name or "").strip().lower()
    if not s:
        return None
    if s in BUSINESS_SKILLS:
        return s
    aliases = {
        "person": PERSON_SKILL,
        "person-dossier": PERSON_SKILL,
        "person-public-profile": PERSON_SKILL,
        "人物公开资料": PERSON_SKILL,
        "公开资料核查": PERSON_SKILL,
    }
    return aliases.get(s)


def is_business_skill(skill_name: str) -> bool:
    return normalize_business_skill(skill_name) is not None


def is_router_skill(skill_name: str) -> bool:
    s = (skill_name or "").strip().lower()
    return s in (ROUTER_SKILL, "auto", "router")


def is_research_skill(skill_name: str) -> bool:
    s = (skill_name or "").strip().lower()
    if s in RESEARCH_SKILLS:
        return True
    return is_business_skill(s) or is_router_skill(s)


def set_task_skill(task_id: str, skill_name: str) -> Dict[str, Any]:
    """模型选定业务 Skill 后写回 xw_chat_task.skill_name。"""
    if not task_id:
        return {"ok": False, "error": "task_id_empty"}
    canon = normalize_business_skill(skill_name)
    if not canon:
        return {
            "ok": False,
            "error": "invalid_skill",
            "hint": "skill_name 必须是 person-public-profile",
            "got": skill_name,
        }
    row = get_task(task_id)
    if not row:
        return {"ok": False, "error": "task_not_found"}
    db.execute(
        """
        UPDATE xw_chat_task
        SET skill_name=%s, updated_at=NOW()
        WHERE task_id=%s
        """,
        (canon, task_id),
    )
    logger.info("xw-ingest set_skill task=%s skill=%s", task_id, canon)
    return {
        "ok": True,
        "task_id": task_id,
        "skill_name": canon,
        "previous_skill": row.get("skill_name"),
    }


def get_active_task_by_hermes_session(hermes_session_id: str) -> Optional[Dict[str, Any]]:
    """Hermes session_id → 业务会话下最新 pending/running 任务。"""
    if not hermes_session_id:
        return None
    return db.fetch_one(
        """
        SELECT t.task_id, t.session_id, t.skill_name, t.status, t.answer_markdown, t.current_phase
        FROM xw_chat_session s
        INNER JOIN xw_chat_task t ON t.session_id = s.session_id
        WHERE s.hermes_session_id = %s
          AND t.status IN ('pending', 'running')
        ORDER BY t.created_at DESC
        LIMIT 1
        """,
        (hermes_session_id,),
    )


def ensure_active_task_for_session(
    hermes_session_id: str,
    *,
    skill_name: str = PERSON_SKILL,
    user_message: str = "",
    title: str = "",
) -> Optional[Dict[str, Any]]:
    """
    CLI 无外部预建时：为当前 Hermes session 自动建一条业务任务壳。
    节点计划仍由模型 xw_submit_plan 写入；此处只保证有可写的 task 行。
    """
    sid = (hermes_session_id or "").strip()
    if not sid:
        return None
    existing = get_active_task_by_hermes_session(sid)
    if existing:
        return existing

    canon = normalize_business_skill(skill_name) or PERSON_SKILL
    session_id = "sess_" + uuid.uuid4().hex
    task_id = "task_" + uuid.uuid4().hex
    msg = (user_message or "").strip() or "(cli)"
    ttl = (title or "").strip() or msg[:80]

    db.execute(
        """
        INSERT INTO xw_chat_session (session_id, hermes_session_id, title)
        VALUES (%s, %s, %s)
        """,
        (session_id, sid, ttl[:256]),
    )
    db.execute(
        """
        INSERT INTO xw_chat_task (task_id, session_id, skill_name, status, user_message)
        VALUES (%s, %s, %s, 'pending', %s)
        """,
        (task_id, session_id, canon, msg[:65535]),
    )
    db.execute(
        """
        INSERT INTO xw_chat_message (session_id, task_id, role, content, msg_type)
        VALUES (%s, %s, 'user', %s, 'user_input')
        """,
        (session_id, task_id, msg[:65535]),
    )
    logger.info(
        "xw-ingest auto task shell task=%s hermes=%s skill=%s",
        task_id,
        sid,
        canon,
    )
    return get_task(task_id)


def get_task(task_id: str) -> Optional[Dict[str, Any]]:
    if not task_id:
        return None
    return db.fetch_one(
        """
        SELECT task_id, session_id, skill_name, status, answer_markdown, error_message, current_phase
        FROM xw_chat_task WHERE task_id=%s LIMIT 1
        """,
        (task_id,),
    )


def set_current_phase(task_id: str, phase_code: str) -> None:
    if not task_id:
        return
    db.execute(
        """
        UPDATE xw_chat_task
        SET current_phase=%s, updated_at=NOW()
        WHERE task_id=%s
        """,
        ((phase_code or "")[:64] or None, task_id),
    )


def list_phases(task_id: str) -> List[Dict[str, Any]]:
    if not task_id:
        return []
    return db.fetch_all(
        """
        SELECT id, task_id, phase_code, phase_name, seq, status, message,
               started_at, finished_at, created_at, updated_at
        FROM xw_task_phase
        WHERE task_id=%s
        ORDER BY seq ASC, id ASC
        """,
        (task_id,),
    )


def submit_plan(task_id: str, steps: List[Dict[str, Any]], replace: bool = False) -> Dict[str, Any]:
    """
    规划入库：写入多行 pending；第 0 步 planning 立刻 done；激活第一步 running。
    steps 由调用方传入（法案主路径为模型自主规划）；不得在此静默套默认模板。
    """
    if not task_id:
        raise ValueError("task_id 为空")
    existing = list_phases(task_id)
    if existing and not replace:
        return {
            "ok": False,
            "error": "plan_already_exists",
            "phases": existing,
            "current_phase": (get_task(task_id) or {}).get("current_phase"),
        }

    norm: List[Dict[str, Any]] = []
    if not steps:
        raise ValueError("steps 为空：须由模型传入规划步骤")
    for i, raw in enumerate(steps):
        if not isinstance(raw, dict):
            continue
        code = str(raw.get("phase_code") or raw.get("code") or "").strip()
        if not code:
            continue
        name = str(raw.get("phase_name") or raw.get("name") or code).strip()
        try:
            seq = int(raw.get("seq") if raw.get("seq") is not None else (i + 1))
        except Exception:
            seq = i + 1
        norm.append({"phase_code": code[:64], "phase_name": name[:128], "seq": seq})

    if not norm:
        raise ValueError("steps 为空或无效")

    # 前插规划步（立刻 done）
    plan_step = {"phase_code": "planning", "phase_name": "提交执行计划", "seq": 0}
    all_steps = [plan_step] + norm

    if replace and existing:
        db.execute("DELETE FROM xw_task_phase WHERE task_id=%s", (task_id,))

    for st in all_steps:
        status = "done" if st["phase_code"] == "planning" else "pending"
        db.execute(
            """
            INSERT INTO xw_task_phase
                (task_id, phase_code, phase_name, seq, status, started_at, finished_at)
            VALUES (%s, %s, %s, %s, %s,
                    IF(%s='done', NOW(), NULL),
                    IF(%s='done', NOW(), NULL))
            ON DUPLICATE KEY UPDATE
                phase_name=VALUES(phase_name),
                seq=VALUES(seq),
                status=VALUES(status),
                updated_at=NOW()
            """,
            (
                task_id,
                st["phase_code"],
                st["phase_name"],
                st["seq"],
                status,
                status,
                status,
            ),
        )

    # 激活第一个业务步
    first = norm[0]
    db.execute(
        """
        UPDATE xw_task_phase
        SET status='running', started_at=IFNULL(started_at, NOW()), updated_at=NOW()
        WHERE task_id=%s AND phase_code=%s
        """,
        (task_id, first["phase_code"]),
    )
    set_current_phase(task_id, first["phase_code"])
    mark_running(task_id)

    phases = list_phases(task_id)
    logger.info(
        "submit_plan task=%s steps=%d current=%s",
        task_id,
        len(norm),
        first["phase_code"],
    )
    return {
        "ok": True,
        "task_id": task_id,
        "current_phase": first["phase_code"],
        "phases": phases,
    }


def phase_done(task_id: str, phase_code: str, message: str = "") -> Dict[str, Any]:
    """当前步 done → 自动激活下一步 running；无下一步则 current_phase=finishing，等待成报正文。"""
    if not task_id or not phase_code:
        raise ValueError("task_id/phase_code 为空")
    code = phase_code.strip()[:64]
    row = db.fetch_one(
        """
        SELECT id, status, seq FROM xw_task_phase
        WHERE task_id=%s AND phase_code=%s LIMIT 1
        """,
        (task_id, code),
    )
    if not row:
        return {"ok": False, "error": "phase_not_found", "phase_code": code}

    msg = (message or "")[:512] or None
    db.execute(
        """
        UPDATE xw_task_phase
        SET status='done',
            message=IFNULL(%s, message),
            finished_at=NOW(),
            updated_at=NOW()
        WHERE task_id=%s AND phase_code=%s
        """,
        (msg, task_id, code),
    )

    nxt = db.fetch_one(
        """
        SELECT phase_code, phase_name, seq FROM xw_task_phase
        WHERE task_id=%s AND status='pending'
        ORDER BY seq ASC, id ASC
        LIMIT 1
        """,
        (task_id,),
    )
    if nxt:
        db.execute(
            """
            UPDATE xw_task_phase
            SET status='running', started_at=IFNULL(started_at, NOW()), updated_at=NOW()
            WHERE task_id=%s AND phase_code=%s
            """,
            (task_id, nxt["phase_code"]),
        )
        set_current_phase(task_id, str(nxt["phase_code"]))
        return {
            "ok": True,
            "done_phase": code,
            "current_phase": nxt["phase_code"],
            "next_phase_name": nxt.get("phase_name"),
            "phases": list_phases(task_id),
        }

    set_current_phase(task_id, "finishing")
    return {
        "ok": True,
        "done_phase": code,
        "current_phase": "finishing",
        "message": "全部步骤已完成，请按最终成报模板输出中文报告正文（经助手消息入库，勿另存文件）",
        "phases": list_phases(task_id),
    }


def skip_open_phases_on_done(task_id: str) -> None:
    """终稿落库时：未完成步骤标 skipped。"""
    if not task_id:
        return
    db.execute(
        """
        UPDATE xw_task_phase
        SET status='skipped', finished_at=IFNULL(finished_at, NOW()), updated_at=NOW()
        WHERE task_id=%s AND status IN ('pending', 'running')
        """,
        (task_id,),
    )
    set_current_phase(task_id, "done")


def mark_running(task_id: str) -> None:
    if not task_id:
        return
    db.execute(
        """
        UPDATE xw_chat_task
        SET status='running',
            started_at=IFNULL(started_at, NOW()),
            updated_at=NOW()
        WHERE task_id=%s AND status IN ('pending', 'running')
        """,
        (task_id,),
    )


def mark_done(task_id: str, answer_markdown: str) -> None:
    if not task_id:
        return
    db.execute(
        """
        UPDATE xw_chat_task
        SET status='done',
            answer_markdown=%s,
            finished_at=NOW(),
            updated_at=NOW()
        WHERE task_id=%s
        """,
        (answer_markdown or "", task_id),
    )


def mark_failed(task_id: str, error_message: str) -> None:
    if not task_id:
        return
    err = (error_message or "")[:2000]
    db.execute(
        """
        UPDATE xw_chat_task
        SET status='failed',
            error_message=%s,
            finished_at=NOW(),
            updated_at=NOW()
        WHERE task_id=%s AND status NOT IN ('done')
        """,
        (err, task_id),
    )


def save_answer_message(session_id: str, task_id: str, content: str) -> bool:
    """写入 assistant answer；同内容不重复插。"""
    text = (content or "").strip()
    if not text or not task_id or not session_id or text == "(empty)":
        return False
    clipped = text[:65535]
    dup = db.fetch_one(
        """
        SELECT id FROM xw_chat_message
        WHERE task_id=%s AND role='assistant' AND msg_type='answer' AND content=%s
        LIMIT 1
        """,
        (task_id, clipped),
    )
    if dup:
        return False
    # 已有 answer 则更新为最新终稿
    existing = db.fetch_one(
        """
        SELECT id FROM xw_chat_message
        WHERE task_id=%s AND role='assistant' AND msg_type='answer'
        ORDER BY id DESC LIMIT 1
        """,
        (task_id,),
    )
    if existing:
        db.execute(
            "UPDATE xw_chat_message SET content=%s WHERE id=%s",
            (clipped, existing["id"]),
        )
        return True
    db.execute(
        """
        INSERT INTO xw_chat_message (session_id, task_id, role, content, msg_type)
        VALUES (%s, %s, 'assistant', %s, 'answer')
        """,
        (session_id, task_id, clipped),
    )
    return True


def save_answer(task_id: str, content: str) -> bool:
    """终稿：写 message + task.answer + done。短回复不标 done（避免误收尾）。"""
    text = (content or "").strip()
    if not text or text == "(empty)":
        return False
    row = get_task(task_id)
    if not row:
        return False
    session_id = str(row.get("session_id") or "")
    if not session_id:
        return False

    save_answer_message(session_id, task_id, text)

    # 较长或含 Markdown 标题视为报告终稿
    looks_final = len(text) >= 200 or ("\n#" in text) or text.startswith("#")
    if looks_final or str(row.get("status") or "") in ("pending", "running"):
        if looks_final:
            mark_done(task_id, text)
            if is_research_skill(str(row.get("skill_name") or "")):
                skip_open_phases_on_done(task_id)
            logger.info("xw-ingest 终稿已落库 task=%s len=%d", task_id, len(text))
            return True
        # 短回复：只更新 answer 字段，不改 status（留给更长终稿）
        db.execute(
            """
            UPDATE xw_chat_task
            SET answer_markdown=%s, updated_at=NOW()
            WHERE task_id=%s AND status IN ('pending', 'running')
            """,
            (text[:65535], task_id),
        )
    return True


def save_tool_event(
    *,
    task_id: str,
    tool_call_id: str,
    tool_name: str,
    mcp_server: str = "",
    tool_args: Any = None,
    tool_output: Any = None,
    status: str = "success",
    duration_ms: Optional[int] = None,
) -> Optional[int]:
    """写入工具审计；返回 xw_tool_event.id（便于业务表关联）。"""
    if not task_id or not tool_call_id or not tool_name:
        return None
    args_s = _as_text(tool_args, 20000)
    out_s = _as_text(tool_output, 50000)
    tcid = tool_call_id[:64]
    row_id = db.execute_returning_id(
        """
        INSERT INTO xw_tool_event
            (task_id, tool_call_id, tool_name, mcp_server, tool_args, tool_output, status, duration_ms)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            tool_name=VALUES(tool_name),
            mcp_server=IFNULL(VALUES(mcp_server), mcp_server),
            tool_args=IFNULL(VALUES(tool_args), tool_args),
            tool_output=IFNULL(VALUES(tool_output), tool_output),
            status=VALUES(status),
            duration_ms=IFNULL(VALUES(duration_ms), duration_ms),
            updated_at=NOW()
        """,
        (
            task_id,
            tcid,
            tool_name[:128],
            (mcp_server or "")[:128] or None,
            args_s,
            out_s,
            status or "success",
            duration_ms,
        ),
    )
    if row_id:
        return row_id
    found = db.fetch_one(
        "SELECT id FROM xw_tool_event WHERE tool_call_id=%s LIMIT 1",
        (tcid,),
    )
    return int(found["id"]) if found and found.get("id") is not None else None


def _conf_to_decimal(conf: Any) -> Optional[float]:
    if conf is None:
        return None
    if isinstance(conf, (int, float)):
        return float(conf)
    if isinstance(conf, str):
        m = {"high": 0.9, "medium": 0.6, "low": 0.3}
        if conf.lower() in m:
            return m[conf.lower()]
        try:
            return float(conf)
        except ValueError:
            return None
    return None


def save_profile_row(row: Dict[str, Any]) -> None:
    db.execute(
        """
        INSERT INTO collect_profiles
          (task_id, platform, account_id, account_handle, display_name, bio, avatar_url,
           profile_url, follower_count, following_count, content_count, verified,
           visibility, collect_status, tool_output_id, tool_call_id, raw_json)
        VALUES
          (%(task_id)s, %(platform)s, %(account_id)s, %(account_handle)s, %(display_name)s,
           %(bio)s, %(avatar_url)s, %(profile_url)s, %(follower_count)s, %(following_count)s,
           %(content_count)s, %(verified)s, %(visibility)s, %(collect_status)s,
           %(tool_output_id)s, %(tool_call_id)s, %(raw_json)s)
        ON DUPLICATE KEY UPDATE
          display_name=VALUES(display_name), bio=VALUES(bio), avatar_url=VALUES(avatar_url),
          profile_url=VALUES(profile_url), follower_count=VALUES(follower_count),
          following_count=VALUES(following_count), content_count=VALUES(content_count),
          verified=VALUES(verified), collect_status=VALUES(collect_status),
          tool_output_id=COALESCE(VALUES(tool_output_id), tool_output_id),
          tool_call_id=COALESCE(VALUES(tool_call_id), tool_call_id),
          raw_json=VALUES(raw_json),
          collected_at=NOW(3)
        """,
        row,
    )


def save_post_rows(rows: List[Dict[str, Any]]) -> int:
    n = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        db.execute(
            """
            INSERT INTO collect_posts
              (task_id, platform, account_id, content_id, content_type, parent_content_id,
               title, content_text, content_url, published_at, view_count, like_count,
               comment_count, repost_count, media_json, text_truncated,
               tool_output_id, tool_call_id, raw_json)
            VALUES
              (%(task_id)s,%(platform)s,%(account_id)s,%(content_id)s,%(content_type)s,
               %(parent_content_id)s,%(title)s,%(content_text)s,%(content_url)s,%(published_at)s,
               %(view_count)s,%(like_count)s,%(comment_count)s,%(repost_count)s,
               %(media_json)s,%(text_truncated)s,%(tool_output_id)s,%(tool_call_id)s,%(raw_json)s)
            ON DUPLICATE KEY UPDATE
              content_text=VALUES(content_text), view_count=VALUES(view_count),
              like_count=VALUES(like_count), comment_count=VALUES(comment_count),
              repost_count=VALUES(repost_count), media_json=VALUES(media_json),
              raw_json=VALUES(raw_json),
              tool_output_id=COALESCE(VALUES(tool_output_id), tool_output_id),
              tool_call_id=COALESCE(VALUES(tool_call_id), tool_call_id),
              published_at=COALESCE(VALUES(published_at), published_at)
            """,
            row,
        )
        n += 1
    return n


def save_candidate_rows(rows: List[Dict[str, Any]]) -> int:
    n = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        evidence = row.get("evidence_json")
        raw = row.get("raw_json")
        db.execute(
            """
            INSERT INTO cross_platform_candidates
              (task_id, platform, account_id, account_handle, confidence, evidence_json,
               match_strategy, status, raw_json, tool_output_id, tool_call_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON DUPLICATE KEY UPDATE
              account_handle=COALESCE(VALUES(account_handle), account_handle),
              confidence=COALESCE(VALUES(confidence), confidence),
              evidence_json=VALUES(evidence_json),
              match_strategy=COALESCE(VALUES(match_strategy), match_strategy),
              status=VALUES(status),
              raw_json=VALUES(raw_json),
              tool_output_id=COALESCE(VALUES(tool_output_id), tool_output_id),
              tool_call_id=COALESCE(VALUES(tool_call_id), tool_call_id)
            """,
            (
                row["task_id"],
                row["platform"],
                str(row["account_id"])[:128],
                row.get("account_handle"),
                _conf_to_decimal(row.get("confidence")),
                db.json_dumps(evidence) if evidence is not None else None,
                row.get("match_strategy", "unknown"),
                row.get("status", "candidate"),
                db.json_dumps(raw) if raw is not None else None,
                row.get("tool_output_id"),
                row.get("tool_call_id"),
            ),
        )
        n += 1
    return n


def persist_normalized(task_id: str, result_data: Dict[str, Any]) -> Dict[str, int]:
    """把 normalizer 输出写入业务表。"""
    stats = {"profiles": 0, "posts": 0, "candidates": 0}
    if not task_id or not isinstance(result_data, dict):
        return stats
    for row in result_data.get("profiles") or []:
        if isinstance(row, dict) and row.get("account_id"):
            row = {**row, "task_id": task_id}
            save_profile_row(row)
            stats["profiles"] += 1
    posts = result_data.get("posts") or []
    if posts:
        fixed = []
        for row in posts:
            if isinstance(row, dict) and row.get("content_id"):
                fixed.append({**row, "task_id": task_id})
        stats["posts"] = save_post_rows(fixed)
    cands = result_data.get("candidates") or []
    if cands:
        fixed = []
        for row in cands:
            if isinstance(row, dict) and row.get("platform") and row.get("account_id"):
                fixed.append({**row, "task_id": task_id})
        stats["candidates"] = save_candidate_rows(fixed)
    return stats


def upsert_hits(task_id: str, skill_name: str, hits: List[Dict[str, Any]]) -> int:
    if not task_id or not hits:
        return 0
    # 延迟导入，避免循环依赖时可用
    try:
        from .normalize import to_label_value_list
    except Exception:
        to_label_value_list = None  # type: ignore
    n = 0
    for h in hits:
        if not isinstance(h, dict):
            continue
        dedupe = str(h.get("dedupeKey") or h.get("dedupe_key") or "").strip()
        if not dedupe:
            continue
        if len(dedupe) > 191:
            dedupe = dedupe[:191]
        hit_type = str(h.get("hitType") or h.get("hit_type") or h.get("type") or "other")
        hit_type = _norm_hit_type(hit_type)

        # 优先 fields；统一落成 [{label,value},...]
        payload = h.get("fields")
        if payload is None:
            payload = h.get("payload")
        if to_label_value_list is not None:
            payload = to_label_value_list(payload)
        elif not isinstance(payload, list):
            payload = [{"label": "内容", "value": _as_text(payload, 2000) or ""}]

        db.execute(
            """
            INSERT INTO xw_task_hit
                (task_id, skill_name, hit_type, platform, title, summary,
                 dedupe_key, payload_json, source_tool, tool_event_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                skill_name=IFNULL(VALUES(skill_name), skill_name),
                hit_type=VALUES(hit_type),
                platform=VALUES(platform),
                title=VALUES(title),
                summary=VALUES(summary),
                payload_json=VALUES(payload_json),
                source_tool=VALUES(source_tool),
                tool_event_id=IFNULL(VALUES(tool_event_id), tool_event_id),
                updated_at=NOW()
            """,
            (
                task_id,
                (skill_name or "")[:64] or None,
                hit_type,
                (str(h.get("platform") or "")[:64] or None),
                _clip(h.get("title"), 512),
                _clip(h.get("summary"), 1024),
                dedupe,
                _as_text(payload, 50000) or "[]",
                _clip(h.get("sourceTool") or h.get("source_tool"), 128),
                _clip(h.get("toolEventId") or h.get("tool_event_id"), 64),
            ),
        )
        n += 1
    return n


def _norm_hit_type(raw: str) -> str:
    t = (raw or "other").strip().lower()
    if t in ("account", "profile", "user"):
        return "profile"
    if t in ("post", "tweet", "video"):
        return "post"
    if t == "candidate":
        return "candidate"
    if t == "search":
        return "search"
    if t in ("document", "doc", "bill", "org", "event"):
        return "document"
    return "other"


def _clip(v: Any, n: int) -> Optional[str]:
    if v is None:
        return None
    s = str(v)
    return s if len(s) <= n else s[:n]


def _as_text(obj: Any, max_len: int) -> Optional[str]:
    if obj is None:
        return None
    if isinstance(obj, str):
        return obj if len(obj) <= max_len else obj[:max_len]
    s = db.json_dumps(obj)
    return s if len(s) <= max_len else s[:max_len]
