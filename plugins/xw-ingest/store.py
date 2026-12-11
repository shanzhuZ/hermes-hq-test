# -*- coding: utf-8 -*-
"""人物公开资料写报写库门面（仿 xa task_store）。"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, List, Optional

from . import db

logger = logging.getLogger(__name__)


PERSON_SKILL = "person-public-profile"
COLLECT_SKILL = "account-intelligence-collect"
EXPAND_SKILL = "account-intelligence-expand"
VERIFY_SKILL = "account-intelligence-verification"
# 历史路由态残留：仍识别，但须先 xw_set_skill 绑到业务 Skill
ROUTER_SKILL = "research-router"

# 业务 Skill（人物写报 + 01 采集 + 02 扩建 + 03 核查）
BUSINESS_SKILLS = (PERSON_SKILL, COLLECT_SKILL, EXPAND_SKILL, VERIFY_SKILL)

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
        "account-intelligence-collect": COLLECT_SKILL,
        "collect": COLLECT_SKILL,
        "01": COLLECT_SKILL,
        "01采集": COLLECT_SKILL,
        "账号采集": COLLECT_SKILL,
        "账号信息采集": COLLECT_SKILL,
        "account-intelligence-expand": EXPAND_SKILL,
        "account-expansion": EXPAND_SKILL,
        "expand": EXPAND_SKILL,
        "02": EXPAND_SKILL,
        "02扩建": EXPAND_SKILL,
        "账号扩建": EXPAND_SKILL,
        "account-intelligence-verification": VERIFY_SKILL,
        "account-verification": VERIFY_SKILL,
        "verification": VERIFY_SKILL,
        "verify": VERIFY_SKILL,
        "03": VERIFY_SKILL,
        "03核查": VERIFY_SKILL,
        "账号核查": VERIFY_SKILL,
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
            "hint": (
                "skill_name 必须是 person-public-profile / "
                "account-intelligence-collect / account-intelligence-expand / "
                "account-intelligence-verification"
            ),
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
        SELECT t.task_id, t.session_id, t.skill_name, t.person_name, t.status,
               t.answer_markdown, t.current_phase
        FROM xw_chat_session s
        INNER JOIN xw_chat_task t ON t.session_id = s.session_id
        WHERE s.hermes_session_id = %s
          AND t.status IN ('pending', 'running')
        ORDER BY t.created_at DESC
        LIMIT 1
        """,
        (hermes_session_id,),
    )


def get_latest_task_by_hermes_session(hermes_session_id: str) -> Optional[Dict[str, Any]]:
    """Hermes session 下最新一条任务（任意状态，不新建）。"""
    if not hermes_session_id:
        return None
    return db.fetch_one(
        """
        SELECT t.task_id, t.session_id, t.skill_name, t.person_name, t.status,
               t.answer_markdown, t.current_phase
        FROM xw_chat_session s
        INNER JOIN xw_chat_task t ON t.session_id = s.session_id
        WHERE s.hermes_session_id = %s
        ORDER BY t.created_at DESC
        LIMIT 1
        """,
        (hermes_session_id,),
    )


def is_auto_shell_noise(user_message: str) -> bool:
    """
    系统收尾 / 技能回顾等不应建业务任务壳。
    典型脏数据：user_message='(cli)' 或 'Review the conversation above and update the skill library…'
    """
    msg = (user_message or "").strip()
    if not msg or msg == "(cli)":
        return True
    head = msg[:160].lower()
    if "review the conversation above and update the skill library" in head:
        return True
    if head.startswith("review the conversation above"):
        return True
    return False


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

    不建壳：空消息 / (cli) / 技能库回顾等系统提示（避免主任务 done 后刷脏行）。
    同一 hermes_session 复用已有 xw_chat_session；并用 GET_LOCK 防并发双插。
    """
    sid = (hermes_session_id or "").strip()
    if not sid:
        return None
    existing = get_active_task_by_hermes_session(sid)
    if existing:
        return existing

    if is_auto_shell_noise(user_message):
        logger.info(
            "xw-ingest skip auto task shell (noise message) hermes=%s msg=%s",
            sid,
            (user_message or "")[:60],
        )
        return None

    # 同一连接内 GET_LOCK + 插入，避免并发双插（分连接会立刻释放锁）
    lock_key = ("xw_shell_" + sid)[:64]
    canon = normalize_business_skill(skill_name) or PERSON_SKILL
    msg = (user_message or "").strip()
    ttl = (title or "").strip() or msg[:80]
    task_id = "task_" + uuid.uuid4().hex

    with db.transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 10) AS lk", (lock_key,))
            lk_row = cur.fetchone() or {}
            locked = int(lk_row.get("lk") or 0) == 1
            try:
                cur.execute(
                    """
                    SELECT t.task_id, t.session_id, t.skill_name, t.person_name, t.status,
                           t.answer_markdown, t.current_phase
                    FROM xw_chat_session s
                    INNER JOIN xw_chat_task t ON t.session_id = s.session_id
                    WHERE s.hermes_session_id = %s
                      AND t.status IN ('pending', 'running')
                    ORDER BY t.created_at DESC
                    LIMIT 1
                    """,
                    (sid,),
                )
                row = cur.fetchone()
                if row:
                    return dict(row)

                cur.execute(
                    """
                    SELECT session_id FROM xw_chat_session
                    WHERE hermes_session_id=%s
                    ORDER BY created_at ASC
                    LIMIT 1
                    """,
                    (sid,),
                )
                sess = cur.fetchone()
                if sess:
                    session_id = str(sess["session_id"])
                else:
                    session_id = "sess_" + uuid.uuid4().hex
                    cur.execute(
                        """
                        INSERT INTO xw_chat_session (session_id, hermes_session_id, title)
                        VALUES (%s, %s, %s)
                        """,
                        (session_id, sid, ttl[:256]),
                    )

                cur.execute(
                    """
                    INSERT INTO xw_chat_task (task_id, session_id, skill_name, status, user_message)
                    VALUES (%s, %s, %s, 'pending', %s)
                    """,
                    (task_id, session_id, canon, msg[:65535]),
                )
                cur.execute(
                    """
                    INSERT INTO xw_chat_message (session_id, task_id, role, content, msg_type)
                    VALUES (%s, %s, 'user', %s, 'user_input')
                    """,
                    (session_id, task_id, msg[:65535]),
                )
            finally:
                if locked:
                    try:
                        cur.execute("SELECT RELEASE_LOCK(%s)", (lock_key,))
                    except Exception:
                        pass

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
        SELECT task_id, session_id, skill_name, person_name, status, answer_markdown,
               error_message, current_phase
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
        SELECT id, task_id, phase_code, phase_name, parent_code, seq, status, message,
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
        parent = str(raw.get("parent_code") or raw.get("parent") or "").strip() or None
        try:
            seq = int(raw.get("seq") if raw.get("seq") is not None else (i + 1))
        except Exception:
            seq = i + 1
        norm.append(
            {
                "phase_code": code[:64],
                "phase_name": name[:128],
                "parent_code": (parent[:64] if parent else None),
                "seq": seq,
            }
        )

    if not norm:
        raise ValueError("steps 为空或无效")

    # 前插规划步（立刻 done）
    plan_step = {
        "phase_code": "planning",
        "phase_name": "提交执行计划",
        "parent_code": None,
        "seq": 0,
    }
    all_steps = [plan_step] + norm

    if replace and existing:
        db.execute("DELETE FROM xw_task_phase WHERE task_id=%s", (task_id,))

    for st in all_steps:
        status = "done" if st["phase_code"] == "planning" else "pending"
        db.execute(
            """
            INSERT INTO xw_task_phase
                (task_id, phase_code, phase_name, parent_code, seq, status, started_at, finished_at)
            VALUES (%s, %s, %s, %s, %s, %s,
                    IF(%s='done', NOW(), NULL),
                    IF(%s='done', NOW(), NULL))
            ON DUPLICATE KEY UPDATE
                phase_name=VALUES(phase_name),
                parent_code=VALUES(parent_code),
                seq=VALUES(seq),
                status=VALUES(status),
                updated_at=NOW()
            """,
            (
                task_id,
                st["phase_code"],
                st["phase_name"],
                st.get("parent_code"),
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


def _activate_phase(task_id: str, phase_code: str) -> None:
    """激活目标阶段；若其下已有 pending 子节点，则父标 running，current 指向首个子节点。"""
    db.execute(
        """
        UPDATE xw_task_phase
        SET status='running', started_at=IFNULL(started_at, NOW()), updated_at=NOW()
        WHERE task_id=%s AND phase_code=%s
        """,
        (task_id, phase_code),
    )
    first_child = db.fetch_one(
        """
        SELECT phase_code FROM xw_task_phase
        WHERE task_id=%s AND parent_code=%s AND status='pending'
        ORDER BY seq ASC, id ASC
        LIMIT 1
        """,
        (task_id, phase_code),
    )
    if first_child:
        child_code = str(first_child["phase_code"])
        db.execute(
            """
            UPDATE xw_task_phase
            SET status='running', started_at=IFNULL(started_at, NOW()), updated_at=NOW()
            WHERE task_id=%s AND phase_code=%s
            """,
            (task_id, child_code),
        )
        set_current_phase(task_id, child_code)
        return
    set_current_phase(task_id, phase_code)


def _pick_next_pending(task_id: str, done_code: str, done_parent: Optional[str]) -> Optional[Dict[str, Any]]:
    """优先：同父未完成子节点 → 当前节点下挂的子节点 → 全局 pending（按 seq）。"""
    # 1) 刚完成的是子节点：下一个同级兄弟
    if done_parent:
        sib = db.fetch_one(
            """
            SELECT phase_code, phase_name, seq, parent_code FROM xw_task_phase
            WHERE task_id=%s AND parent_code=%s AND status='pending'
            ORDER BY seq ASC, id ASC
            LIMIT 1
            """,
            (task_id, done_parent),
        )
        if sib:
            return sib
        # 同级已齐：若父仍 pending/running，保持/回到父由模型 phase_done(父)
        parent_row = db.fetch_one(
            """
            SELECT phase_code, phase_name, seq, parent_code, status FROM xw_task_phase
            WHERE task_id=%s AND phase_code=%s LIMIT 1
            """,
            (task_id, done_parent),
        )
        if parent_row and str(parent_row.get("status") or "") in ("pending", "running"):
            # 不自动把父标 done；若父还是 pending 则激活父，若已 running 则 current 指回父
            return {
                "phase_code": parent_row["phase_code"],
                "phase_name": parent_row.get("phase_name"),
                "seq": parent_row.get("seq"),
                "parent_code": parent_row.get("parent_code"),
                "_resume_parent": True,
                "_parent_status": parent_row.get("status"),
            }

    # 2) 刚完成的是父/顶层：先激活其下挂子节点
    child = db.fetch_one(
        """
        SELECT phase_code, phase_name, seq, parent_code FROM xw_task_phase
        WHERE task_id=%s AND parent_code=%s AND status='pending'
        ORDER BY seq ASC, id ASC
        LIMIT 1
        """,
        (task_id, done_code),
    )
    if child:
        return child

    # 3) 其它 pending
    return db.fetch_one(
        """
        SELECT phase_code, phase_name, seq, parent_code FROM xw_task_phase
        WHERE task_id=%s AND status='pending'
        ORDER BY seq ASC, id ASC
        LIMIT 1
        """,
        (task_id,),
    )


def phase_done(task_id: str, phase_code: str, message: str = "") -> Dict[str, Any]:
    """当前步 done → 自动激活下一步 running；无下一步则 current_phase=finishing，等待成报正文。"""
    if not task_id or not phase_code:
        raise ValueError("task_id/phase_code 为空")
    code = phase_code.strip()[:64]
    row = db.fetch_one(
        """
        SELECT id, status, seq, parent_code FROM xw_task_phase
        WHERE task_id=%s AND phase_code=%s LIMIT 1
        """,
        (task_id, code),
    )
    if not row:
        return {"ok": False, "error": "phase_not_found", "phase_code": code}

    # 父节点下仍有未终态子节点时，不允许直接 done 父节点
    open_children = db.fetch_all(
        """
        SELECT phase_code, status FROM xw_task_phase
        WHERE task_id=%s AND parent_code=%s AND status IN ('pending', 'running')
        ORDER BY seq ASC, id ASC
        """,
        (task_id, code),
    )
    if open_children:
        return {
            "ok": False,
            "error": "children_not_finished",
            "phase_code": code,
            "open_children": open_children,
            "hint": "请先 xw_phase_done 各子节点，或先完成/跳过子步骤后再收口父节点",
            "phases": list_phases(task_id),
        }

    # 人物写报：禁止在开放 tag 未完成时收口 report（强制先打标后成报；须在 UPDATE 之前拦截）
    if code == "report" and has_open_tag_phase(task_id):
        return {
            "ok": False,
            "error": "tag_required_before_report",
            "hint": "请先 xw_submit_tags(profile=...) + xw_phase_done(tag)，再 phase_done(report) 并输出成报",
            "current_phase": (get_task(task_id) or {}).get("current_phase"),
            "phases": list_phases(task_id),
        }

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

    done_parent = row.get("parent_code")
    nxt = _pick_next_pending(task_id, code, str(done_parent) if done_parent else None)
    if nxt:
        nxt_code = str(nxt["phase_code"])
        if nxt.get("_resume_parent") and str(nxt.get("_parent_status") or "") == "running":
            set_current_phase(task_id, nxt_code)
            return {
                "ok": True,
                "done_phase": code,
                "current_phase": nxt_code,
                "next_phase_name": nxt.get("phase_name"),
                "note": "同级子节点已齐，请 phase_done 父节点收口",
                "phases": list_phases(task_id),
            }
        _activate_phase(task_id, nxt_code)
        # _activate_phase 可能把 current 切到首个子节点
        cur = (get_task(task_id) or {}).get("current_phase") or nxt_code
        cur_row = next(
            (p for p in list_phases(task_id) if str(p.get("phase_code")) == str(cur)),
            None,
        )
        return {
            "ok": True,
            "done_phase": code,
            "current_phase": cur,
            "next_phase_name": (cur_row or {}).get("phase_name") or nxt.get("phase_name"),
            "phases": list_phases(task_id),
        }

    # 最后一阶段收口：若已有成报正文（常见于 tag→report，report 为末步），直接 mark_done
    task_row = get_task(task_id) or {}
    ans = str(task_row.get("answer_markdown") or "").strip()
    if ans and code == "report":
        mark_done(task_id, ans)
        set_current_phase(task_id, "done")
        return {
            "ok": True,
            "done_phase": code,
            "current_phase": "done",
            "message": "成报阶段完成，任务已收尾",
            "phases": list_phases(task_id),
        }

    set_current_phase(task_id, "finishing")
    msg = "全部步骤已完成，请按最终成报模板输出中文报告正文（经助手消息入库，勿另存文件）"
    if code == "tag":
        msg = (
            "打标已完成：请 xw_phase_done(report)（不夹带终稿），"
            "工具返回后再输出 v3.1 中文成报正文；成报回合勿再调工具"
        )
    elif code == "report":
        msg = "报告阶段已完成：请输出 v3.1 中文成报正文（经助手消息入库，勿另存文件）"
    return {
        "ok": True,
        "done_phase": code,
        "current_phase": "finishing",
        "message": msg,
        "phases": list_phases(task_id),
    }


def add_phase_steps(
    task_id: str,
    steps: List[Dict[str, Any]],
    parent_code: Optional[str] = None,
) -> Dict[str, Any]:
    """
    运行中追加阶段节点（仅入库，不替模型决定业务）。
    parent_code：可挂在已有父节点下；也可每步自带 parent_code。
    """
    if not task_id:
        raise ValueError("task_id 为空")
    if not steps or not isinstance(steps, list):
        raise ValueError("steps 为空")

    existing = list_phases(task_id)
    if not existing:
        return {
            "ok": False,
            "error": "plan_required",
            "hint": "请先 xw_submit_plan，再追加子步骤",
        }

    by_code = {str(p.get("phase_code")): p for p in existing}
    parent_global = (parent_code or "").strip()[:64] or None
    if parent_global and parent_global not in by_code:
        return {
            "ok": False,
            "error": "parent_not_found",
            "parent_code": parent_global,
            "phases": existing,
        }

    # 预计算默认 seq
    max_seq_row = db.fetch_one(
        "SELECT COALESCE(MAX(seq), 0) AS m FROM xw_task_phase WHERE task_id=%s",
        (task_id,),
    )
    max_seq = int((max_seq_row or {}).get("m") or 0)

    inserted: List[str] = []
    skipped: List[Dict[str, Any]] = []
    # 本批次内各 parent 下已分配的子序号（含库中已有）
    child_seq_cursor: Dict[str, int] = {}

    def _next_child_seq(parent: str) -> int:
        if parent not in child_seq_cursor:
            try:
                pseq = int((by_code.get(parent) or {}).get("seq") or 0)
            except Exception:
                pseq = 0
            cnt_row = db.fetch_one(
                """
                SELECT COUNT(*) AS c FROM xw_task_phase
                WHERE task_id=%s AND parent_code=%s
                """,
                (task_id, parent),
            )
            child_seq_cursor[parent] = pseq * 1000 + int((cnt_row or {}).get("c") or 0)
        child_seq_cursor[parent] += 1
        return child_seq_cursor[parent]

    for raw in steps:
        if not isinstance(raw, dict):
            continue
        code = str(raw.get("phase_code") or raw.get("code") or "").strip()
        if not code:
            continue
        code = code[:64]
        if code in by_code:
            skipped.append({"phase_code": code, "reason": "already_exists"})
            continue
        name = str(raw.get("phase_name") or raw.get("name") or code).strip()[:128]
        parent = str(raw.get("parent_code") or raw.get("parent") or parent_global or "").strip() or None
        if parent:
            parent = parent[:64]
            if parent not in by_code:
                return {
                    "ok": False,
                    "error": "parent_not_found",
                    "parent_code": parent,
                    "phase_code": code,
                    "phases": list_phases(task_id),
                }
        seq: Optional[int] = None
        if raw.get("seq") is not None:
            try:
                seq = int(raw.get("seq"))
            except Exception:
                seq = None
        if seq is None:
            if parent:
                seq = _next_child_seq(parent)
            else:
                max_seq += 1
                seq = max_seq

        db.execute(
            """
            INSERT INTO xw_task_phase
                (task_id, phase_code, phase_name, parent_code, seq, status)
            VALUES (%s, %s, %s, %s, %s, 'pending')
            """,
            (task_id, code, name, parent, seq),
        )
        inserted.append(code)
        by_code[code] = {
            "phase_code": code,
            "phase_name": name,
            "parent_code": parent,
            "seq": seq,
            "status": "pending",
        }
        if seq > max_seq:
            max_seq = seq

    # 若父节点正在 running，且其下尚无 running 子节点，则激活第一个新挂的 pending 子节点
    activated = None
    if parent_global:
        prow = by_code.get(parent_global) or {}
        # refresh parent status from DB
        prow = db.fetch_one(
            "SELECT status FROM xw_task_phase WHERE task_id=%s AND phase_code=%s",
            (task_id, parent_global),
        ) or {}
        if str(prow.get("status") or "") == "running":
            running_child = db.fetch_one(
                """
                SELECT phase_code FROM xw_task_phase
                WHERE task_id=%s AND parent_code=%s AND status='running'
                LIMIT 1
                """,
                (task_id, parent_global),
            )
            if not running_child and inserted:
                first_new = inserted[0]
                _activate_phase(task_id, first_new)
                activated = first_new

    phases = list_phases(task_id)
    logger.info(
        "add_phase_steps task=%s inserted=%s skipped=%s activated=%s",
        task_id,
        inserted,
        skipped,
        activated,
    )
    return {
        "ok": True,
        "task_id": task_id,
        "inserted": inserted,
        "skipped": skipped,
        "activated": activated,
        "current_phase": (get_task(task_id) or {}).get("current_phase"),
        "phases": phases,
    }


def has_open_tag_phase(task_id: str) -> bool:
    """计划中仍有未完成的 tag 打标阶段。"""
    if not task_id:
        return False
    row = db.fetch_one(
        """
        SELECT id FROM xw_task_phase
        WHERE task_id=%s AND phase_code='tag' AND status IN ('pending', 'running')
        LIMIT 1
        """,
        (task_id,),
    )
    return bool(row)


def list_person_tags(task_id: str) -> Dict[str, Any]:
    """返回该任务画像对象（test.json 形状）；无记录返回空模板。"""
    from .tag_dimensions import empty_profile, profile_from_row

    if not task_id:
        return empty_profile()
    row = db.fetch_one(
        """
        SELECT task_id, person_name, status, country_region, industry, work_skills,
               education_experience, education_level, age_generation,
               public_expression, personality_traits, social_interaction_style,
               social_activity, interests, career_background, business_resources,
               public_needs, business_intent, network_experience,
               social_professional_level, social_links, research_evidence,
               created_at, updated_at
        FROM xw_tag_person_profile
        WHERE task_id=%s
        LIMIT 1
        """,
        (task_id,),
    )
    profile = profile_from_row(row)
    if not profile:
        return empty_profile()
    return profile


def get_person_profile_row(task_id: str) -> Optional[Dict[str, Any]]:
    """含 task_id / 时间字段的完整行（画像已解析为 Python 对象）。"""
    from .tag_dimensions import profile_from_row

    if not task_id:
        return None
    row = db.fetch_one(
        """
        SELECT id, task_id, person_name, status, country_region, industry, work_skills,
               education_experience, education_level, age_generation,
               public_expression, personality_traits, social_interaction_style,
               social_activity, interests, career_background, business_resources,
               public_needs, business_intent, network_experience,
               social_professional_level, social_links, research_evidence,
               created_at, updated_at
        FROM xw_tag_person_profile
        WHERE task_id=%s
        LIMIT 1
        """,
        (task_id,),
    )
    if not row:
        return None
    profile = profile_from_row(row) or {}
    return {
        "task_id": row.get("task_id"),
        "profile": profile,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def submit_tags(task_id: str, profile: Any = None, **_: Any) -> Dict[str, Any]:
    """
    成报前人物画像打标：整份 upsert 到 xw_tag_person_profile。
    profile 须符合 test.json 字段；无依据字段填 [] 或空串。
    须在输出成报正文之前调用。
    """
    import json

    from .tag_dimensions import ARRAY_FIELDS, normalize_profile

    if not task_id:
        raise ValueError("task_id 为空")

    # 兼容旧调用：submit_tags(task_id, tags=list) → 报错提示改 profile
    if isinstance(profile, list):
        return {
            "ok": False,
            "error": "profile_required",
            "hint": "已改为 test.json 画像对象：传入 profile={...}，不再使用 tags=[{dimension_code,value}]",
        }

    normalized, errors = normalize_profile(profile)
    if errors or not normalized:
        return {
            "ok": False,
            "error": "profile_invalid",
            "errors": errors or ["profile_required"],
            "hint": "字段与取值须对齐 test.json；固定选项见 tag_dimensions.ENUM_OPTIONS",
        }

    def _j(v: Any) -> str:
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))

    cols = list(ARRAY_FIELDS) + ["social_links", "research_evidence"]
    placeholders = ", ".join(["%s"] * (2 + len(cols)))
    col_sql = ", ".join(["task_id", "person_name"] + cols)
    update_sql = ", ".join(
        ["person_name=VALUES(person_name)"]
        + [f"{c}=VALUES({c})" for c in cols]
        + ["updated_at=NOW()"]
    )
    person_name = str(normalized.get("person_name") or "").strip()[:128]
    values = [task_id, person_name] + [_j(normalized[c]) for c in cols]

    db.execute(
        f"""
        INSERT INTO xw_tag_person_profile ({col_sql})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {update_sql}
        """,
        tuple(values),
    )
    # 同步到任务表，供历史列表短标题
    if person_name:
        try:
            db.execute(
                "UPDATE xw_chat_task SET person_name=%s, updated_at=NOW() WHERE task_id=%s",
                (person_name, task_id),
            )
        except Exception as exc:
            logger.warning("submit_tags sync task person_name failed task=%s: %s", task_id, exc)

    logger.info(
        "submit_tags task=%s person_name=%s profile_keys=%s confidence=%s",
        task_id,
        person_name,
        list(normalized.keys()),
        (normalized.get("research_evidence") or {}).get("confidence"),
    )
    row = get_person_profile_row(task_id)
    return {
        "ok": True,
        "task_id": task_id,
        "profile": (row or {}).get("profile") or normalized,
        "created_at": (row or {}).get("created_at"),
        "updated_at": (row or {}).get("updated_at"),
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


def finalize_task_if_answered(task_id: str) -> bool:
    """会话结束兜底：已有成报则跳过残留阶段并 mark_done。"""
    row = get_task(task_id)
    if not row:
        return False
    ans = str(row.get("answer_markdown") or "").strip()
    if not ans:
        return False
    if str(row.get("status") or "") in ("done", "cancelled"):
        return False
    skip_open_phases_on_done(task_id)
    mark_done(task_id, ans)
    return True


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
        WHERE task_id=%s AND status NOT IN ('cancelled')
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
        WHERE task_id=%s AND status NOT IN ('done', 'cancelled')
        """,
        (err, task_id),
    )


def mark_cancelled(task_id: str, error_message: str = "用户结束") -> None:
    """Java / 外部 API 结束任务：pending/running → cancelled。"""
    if not task_id:
        return
    err = (error_message or "用户结束")[:2000]
    db.execute(
        """
        UPDATE xw_chat_task
        SET status='cancelled',
            error_message=%s,
            finished_at=NOW(),
            updated_at=NOW()
        WHERE task_id=%s AND status IN ('pending', 'running')
        """,
        (err, task_id),
    )
    skip_open_phases_on_done(task_id)


def extract_v31_report(text: str) -> str:
    """
    抽取 v3.1 成报正文：允许助手在标题前夹带一句收尾说明。
    从首个「# …公开资料核查报告」行起保留全文；找不到则返回空串。
    """
    t = (text or "").strip()
    if not t:
        return ""
    lines = t.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("#") and "公开资料核查报告" in s:
            return "\n".join(lines[i:]).strip()
    return ""


def is_v31_report(text: str) -> bool:
    """
    是否为最终成报 v3.1 正文（按标题特征判定，不用长度）。
    约定存在一行：# {姓名} 公开资料核查报告（允许标题前有短前言）。
    """
    return bool(extract_v31_report(text))


def is_collect_report(text: str) -> bool:
    """
    是否为 01 账号采集三节报告。
    约定第一行：## 一、个人信息
    """
    t = (text or "").strip()
    if not t:
        return False
    first = t.splitlines()[0].strip()
    if not (first.startswith("##") and ("一、个人信息" in first or "一、 个人信息" in first)):
        return False
    # 弱校验：后文应出现另外两节标题（避免误收进度短句）
    body = t[len(first) :]
    return ("## 二、账号核验依据" in body or "## 二、 账号核验依据" in body) and (
        "## 三、发文信息" in body or "## 三、 发文信息" in body
    )


def is_expand_report(text: str) -> bool:
    """
    是否为 02 账号扩建四节报告。
    约定第一行：## 一、账号扩建收集
    """
    t = (text or "").strip()
    if not t:
        return False
    first = t.splitlines()[0].strip()
    if not (
        first.startswith("##")
        and ("一、账号扩建收集" in first or "一、 账号扩建收集" in first)
    ):
        return False
    body = t[len(first) :]
    has_2 = "## 二、多平台信息采集" in body or "## 二、 多平台信息采集" in body
    has_3 = "## 三、账号核查" in body or "## 三、 账号核查" in body
    has_4 = "## 四、账号" in body or "## 四、 账号" in body
    return has_2 and has_3 and has_4


def is_verify_report(text: str) -> bool:
    """
    是否为 03 账号核查三节报告。
    约定第一行：## 一、账号基础信息
    """
    t = (text or "").strip()
    if not t:
        return False
    first = t.splitlines()[0].strip()
    if not (
        first.startswith("##")
        and ("一、账号基础信息" in first or "一、 账号基础信息" in first)
    ):
        return False
    body = t[len(first) :]
    has_2 = (
        "## 二、各个平台账号发言及发言观点" in body
        or "## 二、 各个平台账号发言及发言观点" in body
    )
    has_3 = (
        "## 三、账号核验结果及依据" in body
        or "## 三、 账号核验结果及依据" in body
    )
    return has_2 and has_3


def is_final_answer(text: str) -> bool:
    """任一业务终稿（人物写报 / 01 三节 / 02 四节 / 03 三节）。"""
    return (
        is_v31_report(text)
        or is_collect_report(text)
        or is_expand_report(text)
        or is_verify_report(text)
    )


def save_answer_message(session_id: str, task_id: str, content: str) -> bool:
    """
    写入 assistant answer（仅成报正文）。
    已有成报则禁止覆盖；非成报内容不写入 answer。
    """
    text = (content or "").strip()
    if not text or not task_id or not session_id or text == "(empty)":
        return False
    if not is_final_answer(text):
        return False
    clipped = text[:65535]
    existing = db.fetch_one(
        """
        SELECT id, content FROM xw_chat_message
        WHERE task_id=%s AND role='assistant' AND msg_type='answer'
        ORDER BY id DESC LIMIT 1
        """,
        (task_id,),
    )
    if existing:
        old = str(existing.get("content") or "")
        if is_final_answer(old):
            # 已锁定成报，禁止覆盖（同文则视为已写入）
            return old.strip() == clipped
        # 历史脏数据（非成报）允许被真正成报替换一次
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
    """
    仅当助手消息为业务终稿时写入 answer_markdown；已锁定成报禁止覆盖。
    收尾说明等非成报消息一律忽略（不按长度判断）。
    人物写报有未完成 tag 时不 mark_done；01/02 采集扩建无 tag 则直接 done。
    """
    raw = (content or "").strip()
    if not raw or raw == "(empty)":
        return False
    # 人物成报：去掉标题前的「所有阶段已完成…」之类前言，再判定/入库
    v31 = extract_v31_report(raw)
    text = v31 if v31 else raw
    row = get_task(task_id)
    if not row:
        return False
    session_id = str(row.get("session_id") or "")
    if not session_id:
        return False

    existing_ans = str(row.get("answer_markdown") or "").strip()
    if is_final_answer(existing_ans):
        # 已锁定：不覆盖 answer；非成报消息直接忽略
        if not is_final_answer(text) or text != existing_ans:
            logger.info(
                "xw-ingest 成报已锁定，忽略后续覆盖 task=%s incoming_is_report=%s",
                task_id,
                is_final_answer(text),
            )
            return False
        return True

    # 尚未锁定：只有业务终稿才落库
    if not is_final_answer(text):
        return False

    save_answer_message(session_id, task_id, text)
    db.execute(
        """
        UPDATE xw_chat_task
        SET answer_markdown=%s, updated_at=NOW()
        WHERE task_id=%s
        """,
        (text[:65535], task_id),
    )

    skill = str(row.get("skill_name") or "")
    # 人物写报：成报落库时若 tag 仍未完成，不 mark_done（强制先打标后成报；兜底防跳过）
    if (
        normalize_business_skill(skill) == PERSON_SKILL
        and has_open_tag_phase(task_id)
    ):
        mark_running(task_id)
        set_current_phase(task_id, "tag")
        logger.info(
            "xw-ingest 成报已落库但 tag 未完成，保持 running 等待打标 task=%s len=%d",
            task_id,
            len(text),
        )
        return True

    mark_done(task_id, text)
    if is_research_skill(skill):
        skip_open_phases_on_done(task_id)
    logger.info("xw-ingest 成报已落库并锁定 task=%s len=%d", task_id, len(text))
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


def resolve_display_step_key(task_id: str, step_key: Optional[str] = None) -> Optional[str]:
    """展示写入用的 step_key：显式传入优先，否则取 current_phase。"""
    sk = (step_key or "").strip()
    if sk:
        return sk[:64]
    row = get_task(task_id)
    cur = str((row or {}).get("current_phase") or "").strip()
    return cur[:64] if cur else None


def phase_code_exists(task_id: str, phase_code: str) -> bool:
    code = (phase_code or "").strip()
    if not task_id or not code:
        return False
    found = db.fetch_one(
        """
        SELECT id FROM xw_task_phase
        WHERE task_id=%s AND phase_code=%s
        LIMIT 1
        """,
        (task_id, code[:64]),
    )
    return bool(found)


def upsert_display_record(
    *,
    task_id: str,
    step_key: str,
    data_type: str,
    source_table: str,
    source_ref: str,
    display_fields: List[Dict[str, str]],
    record_title: Optional[str] = None,
    platform: Optional[str] = None,
    account_id: Optional[str] = None,
    stream_type: Optional[str] = None,
) -> bool:
    """写入/更新一条前端展示卡片。fields 为空则跳过。"""
    if not task_id or not step_key or not source_table or not source_ref:
        return False
    if not isinstance(display_fields, list) or not display_fields:
        return False
    # 规范化 fields
    fields: List[Dict[str, str]] = []
    for x in display_fields[:80]:
        if not isinstance(x, dict):
            continue
        lab = x.get("label") if "label" in x else x.get("Label")
        val = x.get("value") if "value" in x else x.get("Value")
        if val is None or val == "":
            continue
        fields.append({"label": str(lab or ""), "value": str(val)})
    if not fields:
        return False
    acct = account_id
    if acct is not None:
        acct = str(acct).strip()[:128] or None
    db.execute(
        """
        INSERT INTO collect_display_records
          (task_id, step_key, data_type, source_table, source_ref, platform, account_id,
           stream_type, record_title, display_fields)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
          data_type=VALUES(data_type),
          platform=VALUES(platform),
          account_id=VALUES(account_id),
          stream_type=VALUES(stream_type),
          record_title=VALUES(record_title),
          display_fields=VALUES(display_fields),
          updated_at=NOW(3)
        """,
        (
            task_id,
            step_key[:64],
            (data_type or "other")[:64],
            source_table[:64],
            str(source_ref)[:128],
            (str(platform)[:32] if platform else None),
            acct,
            (str(stream_type)[:16] if stream_type else None),
            _clip(record_title, 256),
            db.json_dumps(fields),
        ),
    )
    return True


def upsert_display_records_batch(
    task_id: str,
    step_key: str,
    records: List[Dict[str, Any]],
) -> int:
    n = 0
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        fields = rec.get("display_fields") or rec.get("fields") or []
        ok = upsert_display_record(
            task_id=task_id,
            step_key=step_key,
            data_type=str(rec.get("data_type") or "other"),
            source_table=str(rec.get("source_table") or "tool_event"),
            source_ref=str(rec.get("source_ref") or ""),
            display_fields=fields if isinstance(fields, list) else [],
            record_title=rec.get("record_title"),
            platform=rec.get("platform"),
            account_id=rec.get("account_id"),
            stream_type=rec.get("stream_type"),
        )
        if ok:
            n += 1
    return n


def _sync_profile_display(task_id: str, step_key: str, row: Dict[str, Any]) -> bool:
    from . import display as disp

    ref = db.fetch_one(
        """
        SELECT id, task_id, name, platform, account_id, account_handle, display_name, bio,
               avatar_url, profile_url, follower_count, following_count, content_count,
               verified, visibility, collect_status
        FROM collect_profiles
        WHERE task_id=%s AND platform=%s AND account_id=%s
        LIMIT 1
        """,
        (task_id, row.get("platform"), str(row.get("account_id") or "")[:128]),
    )
    if not ref:
        return False
    fields = disp.build_profile_fields(dict(ref))
    title = disp.build_record_title(disp.DT_COLLECT_PROFILES, dict(ref))
    return upsert_display_record(
        task_id=task_id,
        step_key=step_key,
        data_type=disp.DT_COLLECT_PROFILES,
        source_table="collect_profiles",
        source_ref=str(ref["id"]),
        display_fields=fields,
        record_title=title,
        platform=str(ref.get("platform") or "") or None,
        account_id=str(ref.get("account_id") or "") or None,
    )


def _sync_post_display(task_id: str, step_key: str, row: Dict[str, Any]) -> bool:
    from . import display as disp

    ref = db.fetch_one(
        """
        SELECT id, task_id, name, platform, account_id, content_id, content_type, title,
               content_text, content_url, published_at, view_count, like_count,
               comment_count, repost_count
        FROM collect_posts
        WHERE task_id=%s AND platform=%s AND content_id=%s
        LIMIT 1
        """,
        (task_id, row.get("platform"), str(row.get("content_id") or "")[:128]),
    )
    if not ref:
        return False
    fields = disp.build_post_fields(dict(ref))
    title = disp.build_record_title(disp.DT_COLLECT_POSTS, dict(ref))
    return upsert_display_record(
        task_id=task_id,
        step_key=step_key,
        data_type=disp.DT_COLLECT_POSTS,
        source_table="collect_posts",
        source_ref=str(ref["id"]),
        display_fields=fields,
        record_title=title,
        platform=str(ref.get("platform") or "") or None,
        account_id=str(ref.get("account_id") or "") or None,
    )


def _sync_candidate_display(task_id: str, step_key: str, row: Dict[str, Any]) -> bool:
    from . import display as disp

    ref = db.fetch_one(
        """
        SELECT id, task_id, platform, account_id, account_handle, confidence,
               match_strategy, status
        FROM cross_platform_candidates
        WHERE task_id=%s AND platform=%s AND account_id=%s
        LIMIT 1
        """,
        (task_id, row.get("platform"), str(row.get("account_id") or "")[:128]),
    )
    if not ref:
        return False
    fields = disp.build_candidate_fields(dict(ref))
    title = disp.build_record_title(disp.DT_CROSS_CANDIDATES, dict(ref))
    return upsert_display_record(
        task_id=task_id,
        step_key=step_key,
        data_type=disp.DT_CROSS_CANDIDATES,
        source_table="cross_platform_candidates",
        source_ref=str(ref["id"]),
        display_fields=fields,
        record_title=title,
        platform=str(ref.get("platform") or "") or None,
        account_id=str(ref.get("account_id") or "") or None,
    )


def save_profile_row(row: Dict[str, Any]) -> None:
    # name：调研目标人名；缺省时不覆盖已有值
    row = dict(row)
    row["name"] = str(row.get("name") or "").strip()[:128]
    db.execute(
        """
        INSERT INTO collect_profiles
          (task_id, name, platform, account_id, account_handle, display_name, bio, avatar_url,
           profile_url, follower_count, following_count, content_count, verified,
           visibility, collect_status, tool_output_id, tool_call_id, raw_json)
        VALUES
          (%(task_id)s, %(name)s, %(platform)s, %(account_id)s, %(account_handle)s, %(display_name)s,
           %(bio)s, %(avatar_url)s, %(profile_url)s, %(follower_count)s, %(following_count)s,
           %(content_count)s, %(verified)s, %(visibility)s, %(collect_status)s,
           %(tool_output_id)s, %(tool_call_id)s, %(raw_json)s)
        ON DUPLICATE KEY UPDATE
          name=IF(VALUES(name)<>'', VALUES(name), name),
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
        row = dict(row)
        row["name"] = str(row.get("name") or "").strip()[:128]
        db.execute(
            """
            INSERT INTO collect_posts
              (task_id, name, platform, account_id, content_id, content_type, parent_content_id,
               title, content_text, content_url, published_at, view_count, like_count,
               comment_count, repost_count, media_json, text_truncated,
               tool_output_id, tool_call_id, raw_json)
            VALUES
              (%(task_id)s,%(name)s,%(platform)s,%(account_id)s,%(content_id)s,%(content_type)s,
               %(parent_content_id)s,%(title)s,%(content_text)s,%(content_url)s,%(published_at)s,
               %(view_count)s,%(like_count)s,%(comment_count)s,%(repost_count)s,
               %(media_json)s,%(text_truncated)s,%(tool_output_id)s,%(tool_call_id)s,%(raw_json)s)
            ON DUPLICATE KEY UPDATE
              name=IF(VALUES(name)<>'', VALUES(name), name),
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


def persist_normalized(
    task_id: str,
    result_data: Dict[str, Any],
    *,
    step_key: Optional[str] = None,
) -> Dict[str, int]:
    """把 normalizer 输出写入业务表，并按 current_phase 双写展示层。"""
    stats = {
        "profiles": 0,
        "posts": 0,
        "candidates": 0,
        "display": 0,
        "images": 0,
        "images_stored": 0,
    }
    if not task_id or not isinstance(result_data, dict):
        return stats
    # 调研目标人名：优先行内 name，否则取任务 person_name
    task_name = ""
    try:
        task_name = str((get_task(task_id) or {}).get("person_name") or "").strip()[:128]
    except Exception:
        task_name = ""
    sk = resolve_display_step_key(task_id, step_key)
    saved_profiles: List[Dict[str, Any]] = []
    for row in result_data.get("profiles") or []:
        if isinstance(row, dict) and row.get("account_id"):
            pname = str(row.get("name") or task_name or "").strip()[:128]
            row = {**row, "task_id": task_id, "name": pname}
            save_profile_row(row)
            saved_profiles.append(row)
            stats["profiles"] += 1
            if sk and _sync_profile_display(task_id, sk, row):
                stats["display"] += 1
    posts = result_data.get("posts") or []
    fixed_posts: List[Dict[str, Any]] = []
    if posts:
        for row in posts:
            if isinstance(row, dict) and row.get("content_id"):
                pname = str(row.get("name") or task_name or "").strip()[:128]
                fixed_posts.append({**row, "task_id": task_id, "name": pname})
        stats["posts"] = save_post_rows(fixed_posts)
        if sk:
            # platform=web 的展示卡由 normalizer 的 display_records(data_type=web) 负责，避免重复
            for row in fixed_posts:
                if str(row.get("platform") or "").lower() == "web":
                    continue
                if _sync_post_display(task_id, sk, row):
                    stats["display"] += 1
    cands = result_data.get("candidates") or []
    if cands:
        fixed = []
        for row in cands:
            if isinstance(row, dict) and row.get("platform") and row.get("account_id"):
                fixed.append({**row, "task_id": task_id})
        stats["candidates"] = save_candidate_rows(fixed)
        if sk:
            for row in fixed:
                if _sync_candidate_display(task_id, sk, row):
                    stats["display"] += 1
    # Vision/OCR 等：normalizer 直接给出展示卡片
    disp_recs = result_data.get("display_records") or []
    if sk and disp_recs:
        stats["display"] += upsert_display_records_batch(task_id, sk, disp_recs)

    # 图片资产：主页/发文发现下载 + OCR/Vision 回填（collect_images + HBase/本地）
    try:
        img_stats = _persist_images(
            task_id,
            result_data,
            profiles=saved_profiles,
            posts=fixed_posts,
        )
        stats["images"] = int(img_stats.get("images") or 0)
        stats["images_stored"] = int(img_stats.get("stored") or 0)
    except Exception as exc:
        logger.warning("persist images failed task=%s err=%s", task_id, exc)
    return stats


def _persist_images(
    task_id: str,
    result_data: Dict[str, Any],
    *,
    profiles: Optional[List[Dict[str, Any]]] = None,
    posts: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, int]:
    """写入 collect_images；有 URL 则下载并 HBase/本地双写。"""
    from .image import ingest as image_ingest

    out = {"images": 0, "stored": 0, "failed": 0}
    task = get_task(task_id) or {}
    task_type = str(task.get("skill_name") or "")[:32] or None

    # 1) 本批 profile/post 发现入库
    if profiles or posts:
        ds = image_ingest.discover_and_store_for_task(
            task_id,
            task_type=task_type,
            profiles=profiles or [],
            posts=posts or [],
        )
        out["images"] += int(ds.get("pending") or 0)
        out["stored"] += int(ds.get("stored") or 0)
        out["failed"] += int(ds.get("failed") or 0)

    # 2) Vision/OCR normalizer 给出的 images[]
    for img in result_data.get("images") or []:
        if not isinstance(img, dict):
            continue
        url = str(img.get("origin_url") or "").strip()
        if not url:
            continue
        out["images"] += 1
        try:
            tool_oid = img.get("tool_output_id")
            try:
                tool_oid = int(tool_oid) if tool_oid is not None else None
            except Exception:
                tool_oid = None
            res = image_ingest.apply_analysis_for_url(
                task_id,
                url,
                source_type=str(img.get("source_type") or "profile_avatar"),
                platform=img.get("platform"),
                account_id=img.get("account_id"),
                post_id=img.get("post_id"),
                task_type=task_type,
                ocr_text=img.get("ocr_text"),
                vision_text=img.get("vision_text"),
                analysis_json=img.get("analysis_json"),
                tool_output_id=tool_oid,
                content=img.get("content_bytes"),
                mime_type=img.get("mime_type"),
            )
            if res.get("storage_status") == "stored":
                out["stored"] += 1
            elif res.get("storage_status") == "failed":
                out["failed"] += 1
        except Exception as exc:
            logger.warning("image analysis ingest fail url=%s err=%s", url[:80], exc)
            out["failed"] += 1
    return out


def persist_display_fallback(
    task_id: str,
    *,
    tool_name: str,
    args: Any,
    result: Any,
    tool_call_id: str = "",
    tool_output_id: Any = None,
    step_key: Optional[str] = None,
) -> int:
    """无业务映射时仅写展示层（噪声工具 / schema 结果在 display 层已过滤）。"""
    sk = resolve_display_step_key(task_id, step_key)
    if not sk:
        return 0
    from . import display as disp

    if not disp.should_write_display_fallback(tool_name):
        return 0
    records = disp.build_tool_fallback_records(
        tool_name,
        args,
        result,
        tool_call_id=tool_call_id,
        tool_output_id=tool_output_id,
    )
    return upsert_display_records_batch(task_id, sk, records)


def submit_display_records(
    task_id: str,
    records: List[Dict[str, Any]],
    *,
    step_key: Optional[str] = None,
) -> Dict[str, Any]:
    """模型显式提交展示卡片（认定等无工具结果节点）。"""
    if not task_id:
        return {"ok": False, "error": "task_id_required"}
    if not isinstance(records, list) or not records:
        return {"ok": False, "error": "records_required"}

    sk = resolve_display_step_key(task_id, step_key)
    if not sk:
        return {"ok": False, "error": "step_key_required", "hint": "无 current_phase 时请显式传 step_key"}

    # 有计划时校验 phase 存在；planning/finishing/tag/done 等特殊码也允许写
    phases = list_phases(task_id)
    if phases and not phase_code_exists(task_id, sk):
        special = {"planning", "finishing", "done", "tag"}
        if sk not in special:
            return {
                "ok": False,
                "error": "unknown_phase",
                "step_key": sk,
                "hint": "step_key 须为本任务已有 phase_code，或先 xw_add_phase_steps",
            }

    from . import display as disp

    written = 0
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            continue
        fields = disp.normalize_manual_fields(
            rec.get("fields") if "fields" in rec else rec.get("display_fields")
        )
        if not fields:
            continue
        platform = rec.get("platform")
        account_id = rec.get("account_id") or rec.get("account_handle")
        title = rec.get("record_title") or rec.get("title")
        if not title:
            title = disp.build_record_title(
                str(rec.get("data_type") or disp.DT_VERDICT),
                {
                    "platform": platform,
                    "account_id": account_id,
                    "account_handle": rec.get("account_handle"),
                    "record_title": title,
                },
            )
        data_type = str(rec.get("data_type") or disp.DT_VERDICT)
        source_ref = str(
            rec.get("source_ref")
            or disp.stable_source_ref(
                "manual",
                platform,
                account_id,
                title,
                i,
            )
        )
        if upsert_display_record(
            task_id=task_id,
            step_key=sk,
            data_type=data_type,
            source_table="manual",
            source_ref=source_ref,
            display_fields=fields,
            record_title=str(title) if title else None,
            platform=str(platform) if platform else None,
            account_id=str(account_id) if account_id else None,
        ):
            written += 1

    return {
        "ok": True,
        "task_id": task_id,
        "step_key": sk,
        "written": written,
        "current_phase": (get_task(task_id) or {}).get("current_phase"),
    }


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
