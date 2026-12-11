# -*- coding: utf-8 -*-
"""xw-ingest：直连 MySQL 写 tool/hit/状态/终稿；人物公开资料写报粗进度工具。"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import db
from . import normalize as hit_builder
from . import store

logger = logging.getLogger(__name__)

_lock_cache: Dict[str, str] = {}


def _resolve_task(session_id: str = "", **kwargs: Any) -> Optional[Dict[str, Any]]:
    """用 Hermes session_id 找活跃任务；没有则自动建任务壳（节点仍由模型 submit_plan）。"""
    sid = (session_id or "").strip()
    if not sid:
        return None
    if sid in _lock_cache:
        row = store.get_task(_lock_cache[sid])
        if row and str(row.get("status") or "") in ("pending", "running"):
            return row
    try:
        row = store.get_active_task_by_hermes_session(sid)
        if not row:
            user_message = str(
                kwargs.get("user_message")
                or kwargs.get("user_task")
                or kwargs.get("message")
                or kwargs.get("prompt")
                or ""
            )
            row = store.ensure_active_task_for_session(
                sid,
                skill_name=store.PERSON_SKILL,
                user_message=user_message,
            )
    except db.DbError as e:
        logger.debug("xw-ingest resolve skip: %s", e)
        return None
    except Exception as e:
        logger.warning("xw-ingest resolve failed: %s", e)
        return None
    if row and row.get("task_id"):
        _lock_cache[sid] = str(row["task_id"])
    return row


def _require_plan_task(session_id: str = "", **kwargs: Any) -> Dict[str, Any]:
    """粗进度工具：必须已绑定业务 Skill（路由态须先 xw_set_skill）。"""
    row = _resolve_task(session_id, **kwargs)
    if not row:
        return {"ok": False, "error": "no_active_task"}
    skill = str(row.get("skill_name") or "")
    if store.is_router_skill(skill):
        return {
            "ok": False,
            "error": "skill_not_bound",
            "message": (
                "当前仍为 research-router/auto，请先调用 xw_set_skill"
                "（person-public-profile / account-intelligence-collect / "
                "account-intelligence-expand / account-intelligence-verification），"
                "再 submit_plan / phase_done"
            ),
            "skill": skill,
        }
    if not store.is_business_skill(skill):
        return {
            "ok": False,
            "error": "skill_not_supported",
            "message": (
                "粗进度规划仅支持 person-public-profile（人物公开资料写报）、"
                "account-intelligence-collect（01账号采集）、"
                "account-intelligence-expand（02账号扩建）"
                "或 account-intelligence-verification（03账号核查）"
            ),
            "skill": skill,
        }
    return {"ok": True, "task": row}


def _require_set_skill_task(session_id: str = "", **kwargs: Any) -> Dict[str, Any]:
    """xw_set_skill：路由态或已是 research 任务均可写回。"""
    row = _resolve_task(session_id, **kwargs)
    if not row:
        return {"ok": False, "error": "no_active_task"}
    if not store.is_research_skill(str(row.get("skill_name") or "")):
        return {
            "ok": False,
            "error": "skill_not_supported",
            "message": "仅 research 任务可调用 xw_set_skill",
            "skill": row.get("skill_name"),
        }
    return {"ok": True, "task": row}


def on_pre_llm_call(session_id: str = "", **kwargs: Any) -> None:
    try:
        row = _resolve_task(session_id, **kwargs)
        if not row:
            return
        store.mark_running(str(row["task_id"]))
        # research Skill 且尚无计划：标记 current_phase=planning
        if store.is_research_skill(str(row.get("skill_name") or "")):
            phases = store.list_phases(str(row["task_id"]))
            if not phases and not row.get("current_phase"):
                store.set_current_phase(str(row["task_id"]), "planning")
        logger.info("xw-ingest running task=%s session=%s", row["task_id"], session_id)
    except db.DbError as e:
        logger.debug("xw-ingest pre_llm skip: %s", e)
    except Exception as e:
        logger.warning("xw-ingest pre_llm_call: %s", e)


def on_post_tool_call(
    tool_name: str = "",
    args: Any = None,
    result: Any = None,
    task_id: str = "",
    session_id: str = "",
    tool_call_id: str = "",
    duration_ms: int = 0,
    status: str = "",
    error_message: str = "",
    mcp_server: str = "",
    **_: Any,
) -> None:
    try:
        row = _resolve_task(session_id)
        if not row:
            return
        xw_task = str(row["task_id"])
        skill = str(row.get("skill_name") or "")

        # 规划工具本身已写库，这里仍记一条 tool_event 便于审计
        tcid = tool_call_id or ("tc_" + hashlib.sha1(
            (tool_name + str(time.time())).encode("utf-8")
        ).hexdigest()[:24])
        failed = (status or "").lower() in ("error", "failed", "blocked") or bool(error_message)

        event_id = store.save_tool_event(
            task_id=xw_task,
            tool_call_id=tcid,
            tool_name=tool_name,
            mcp_server=mcp_server or "",
            tool_args=args,
            tool_output=error_message or result,
            status="error" if failed else "success",
            duration_ms=duration_ms or None,
        )
        if failed:
            return
        # xw_* 编排工具：已在各自 handler 写库，禁止再走 normalizer/兜底
        if (tool_name or "").startswith("xw_"):
            return

        # 工具返回 → 字段映射 → collect_* 业务表 + display 双写（step_key=current_phase）
        mapped_any = False
        try:
            from .normalizers import dispatch as norm_dispatch
            from .normalizers.base import infer_mcp_server, normalize_mcp_tool_name

            ctx = {
                "task_id": xw_task,
                "person_name": str(row.get("person_name") or "").strip()[:128],
                "tool_output_id": event_id,
                "tool_call_id": tcid,
                "tool_name": normalize_mcp_tool_name(tool_name),
                "tool_args": args if isinstance(args, dict) else {},
                "mcp_server": mcp_server or infer_mcp_server(tool_name) or "",
            }
            mapped = norm_dispatch(tool_name, result, ctx)
            stats = store.persist_normalized(xw_task, mapped)
            mapped_any = bool(
                stats.get("profiles")
                or stats.get("posts")
                or stats.get("candidates")
                or stats.get("display")
                or stats.get("images")
                or stats.get("images_stored")
            )
            if mapped_any or stats.get("display"):
                logger.info(
                    "xw-ingest mapped tool=%s profiles=%s posts=%s candidates=%s display=%s images=%s phase=%s",
                    tool_name,
                    stats.get("profiles"),
                    stats.get("posts"),
                    stats.get("candidates"),
                    stats.get("display"),
                    stats.get("images"),
                    (row.get("current_phase") or ""),
                )
        except Exception as e:
            logger.warning("xw-ingest normalize/persist skip: %s", e)

        # 无业务映射：仅对「允许兜底」的工具写展示层；已注册 normalizer / 噪声工具一律跳过
        if not mapped_any:
            try:
                from . import display as disp
                from .normalizers.registry import resolve as norm_resolve

                allow_fb = disp.should_write_display_fallback(tool_name)
                has_handler = norm_resolve(tool_name) is not None
                if allow_fb and not has_handler:
                    n_disp = store.persist_display_fallback(
                        xw_task,
                        tool_name=tool_name,
                        args=args,
                        result=result,
                        tool_call_id=tcid,
                        tool_output_id=event_id,
                    )
                    if n_disp:
                        logger.info(
                            "xw-ingest display-only tool=%s n=%s phase=%s",
                            tool_name,
                            n_disp,
                            (row.get("current_phase") or ""),
                        )
                elif not allow_fb or has_handler:
                    logger.debug(
                        "xw-ingest display fallback blocked tool=%s allow=%s handler=%s",
                        tool_name,
                        allow_fb,
                        has_handler,
                    )
            except Exception as e:
                logger.warning("xw-ingest display fallback skip: %s", e)

        hits = hit_builder.build_hits(tool_name, args, result, tcid)
        if hits:
            store.upsert_hits(xw_task, skill, hits)
    except db.DbError as e:
        logger.debug("xw-ingest post_tool skip: %s", e)
    except Exception as e:
        logger.warning("xw-ingest post_tool_call: %s", e)


def on_post_llm_call(
    session_id: str = "",
    assistant_response: str = "",
    user_message: str = "",
    **_: Any,
) -> None:
    try:
        text = (assistant_response or "").strip()
        if not text or text == "(empty)":
            return
        row = _resolve_task(session_id)
        if not row:
            return
        store.save_answer(str(row["task_id"]), text)
    except db.DbError as e:
        logger.debug("xw-ingest post_llm skip: %s", e)
    except Exception as e:
        logger.warning("xw-ingest post_llm_call: %s", e)


def _load_assistant_from_state(session_id: str) -> Optional[str]:
    if not session_id:
        return None
    home = (os.environ.get("HERMES_HOME") or "").strip()
    if not home:
        home = str(Path.home() / ".hermes")
    db_path = Path(home) / "state.db"
    if not db_path.is_file():
        return None
    import sqlite3

    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            """
            SELECT content FROM messages
            WHERE session_id=? AND role='assistant'
              AND content IS NOT NULL AND TRIM(content) != ''
              AND TRIM(content) != '(empty)'
            ORDER BY id DESC
            LIMIT 20
            """,
            (session_id,),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return None
    for row in rows:
        text = str(row[0] or "").strip()
        # 优先认业务终稿标题；否则长度 ≥5000（避免收尾摘要抢先）
        if store.is_final_answer(text):
            return text
        if len(text) >= 5000:
            return text
    return None


def on_session_end(session_id: str = "", **_: Any) -> None:
    """
    会话收尾：只处理已有任务，禁止 _resolve_task 自动建壳。
    （此前主任务 done 后会再插一条 user_message='(cli)' 的脏任务。）
    """
    try:
        sid = (session_id or "").strip()
        if not sid:
            return
        # 优先未完成任务；否则取本 Hermes 会话最新一条（不新建）
        row = store.get_active_task_by_hermes_session(sid)
        if not row:
            row = store.get_latest_task_by_hermes_session(sid)
        if not row:
            return
        tid = str(row["task_id"])
        st = str(row.get("status") or "")
        if st in ("done", "cancelled") and row.get("answer_markdown"):
            return
        if st in ("done", "cancelled") and not row.get("answer_markdown"):
            # 已终态但无成报：仍可尝试兜底写答案
            pass
        assistant = _load_assistant_from_state(session_id)
        if assistant:
            store.save_answer(tid, assistant)
            logger.info("xw-ingest on_session_end 兜底 task=%s len=%d", tid, len(assistant))
        # 会话结束仍有未完成 tag：有成报则强制收尾，避免任务挂起
        row2 = store.get_task(tid)
        if row2 and str(row2.get("status") or "") not in ("done", "cancelled") and row2.get(
            "answer_markdown"
        ):
            if store.finalize_task_if_answered(tid):
                logger.info("xw-ingest on_session_end finalize task=%s", tid)
    except db.DbError as e:
        logger.debug("xw-ingest session_end skip: %s", e)
    except Exception as e:
        logger.warning("xw-ingest on_session_end: %s", e)


def _handle_set_skill(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_set_skill_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        skill = str(
            params.get("skill_name") or params.get("skill") or params.get("name") or ""
        ).strip()
        out = store.set_task_skill(str(task["task_id"]), skill)
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_set_skill failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_submit_plan(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        steps = params.get("steps")
        if isinstance(steps, str):
            try:
                steps = json.loads(steps)
            except Exception:
                steps = None
        if not isinstance(steps, list):
            steps = None
        replace = bool(params.get("replace") or False)
        # 必须由模型自主传入 steps；拒绝 use_default / 空 steps
        if bool(params.get("use_default") or False) and not steps:
            return json.dumps(
                {
                    "ok": False,
                    "error": "steps_required",
                    "hint": "禁止 use_default；请按当前业务 Skill 自行规划并传入 steps=[{phase_code,phase_name,seq},...]",
                },
                ensure_ascii=False,
            )
        if not steps:
            return json.dumps(
                {
                    "ok": False,
                    "error": "steps_required",
                    "hint": "请按当前业务 Skill 自行规划并传入 steps=[{phase_code,phase_name,seq},...]；勿依赖默认模板",
                },
                ensure_ascii=False,
            )
        out = store.submit_plan(str(task["task_id"]), steps, replace=replace)
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_submit_plan failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_phase_done(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        code = str(params.get("phase_code") or params.get("code") or "").strip()
        if not code:
            return json.dumps({"ok": False, "error": "phase_code_required"}, ensure_ascii=False)
        msg = str(params.get("message") or "")
        out = store.phase_done(str(task["task_id"]), code, msg)
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_phase_done failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_add_phase_steps(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        steps = params.get("steps")
        if isinstance(steps, str):
            try:
                steps = json.loads(steps)
            except Exception:
                steps = None
        if not isinstance(steps, list) or not steps:
            return json.dumps(
                {
                    "ok": False,
                    "error": "steps_required",
                    "hint": "传入 steps=[{phase_code,phase_name,parent_code?,seq?},...]；何时追加、追加什么由模型决定",
                },
                ensure_ascii=False,
            )
        parent = str(params.get("parent_code") or params.get("parent") or "").strip() or None
        out = store.add_phase_steps(str(task["task_id"]), steps, parent_code=parent)
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_add_phase_steps failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_submit_tags(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        profile = params.get("profile")
        if profile is None and isinstance(params, dict):
            # 兼容：直接把 test.json 顶层字段摊在 params 上
            from .tag_dimensions import ARRAY_FIELDS

            keys = set(ARRAY_FIELDS) | {"person_name", "social_links", "research_evidence"}
            if keys.intersection(params.keys()):
                profile = {k: params.get(k) for k in keys if k in params}
        if isinstance(profile, str):
            try:
                profile = json.loads(profile)
            except Exception:
                profile = None
        if not isinstance(profile, dict) or not profile:
            from .tag_dimensions import dimensions_payload, empty_profile

            return json.dumps(
                {
                    "ok": False,
                    "error": "profile_required",
                    "hint": (
                        "传入 profile={...}；数组字段为 "
                        "[{value, source_urls|note}]；无依据填 []；"
                        "social_links 键为 {url, source_urls|note}"
                    ),
                    "empty_profile": empty_profile(),
                    "fields": dimensions_payload(),
                },
                ensure_ascii=False,
            )
        out = store.submit_tags(str(task["task_id"]), profile)
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_submit_tags failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_submit_display_records(params: Dict[str, Any], **kwargs: Any) -> str:
    try:
        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        records = params.get("records")
        if isinstance(records, str):
            try:
                records = json.loads(records)
            except Exception:
                records = None
        if not isinstance(records, list) or not records:
            return json.dumps(
                {
                    "ok": False,
                    "error": "records_required",
                    "hint": (
                        "传入 records=[{record_title, data_type?, platform?, account_id?, "
                        "fields:[{label,value},...]},...]；step_key 可省略（默认 current_phase）"
                    ),
                },
                ensure_ascii=False,
            )
        step_key = str(params.get("step_key") or params.get("phase_code") or "").strip() or None
        out = store.submit_display_records(
            str(task["task_id"]),
            records,
            step_key=step_key,
        )
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_submit_display_records failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def _handle_submit_linkedin_resume(params: Dict[str, Any], **kwargs: Any) -> str:
    """Crustdata 查到领英简历后，写入 ES hq_crustdata_linkedin_resume（带 taskId）。"""
    try:
        from . import linkedin_resume as lr

        check = _require_plan_task(**kwargs)
        if not check.get("ok"):
            return json.dumps(check, ensure_ascii=False)
        task = check["task"]
        linkedin_url = str(
            params.get("linkedin_url")
            or params.get("linkedinUrl")
            or params.get("url")
            or ""
        ).strip()
        enrich_result = params.get("enrich_result")
        if enrich_result is None:
            enrich_result = params.get("data") or params.get("payload") or params.get("result")
        if isinstance(enrich_result, str):
            try:
                enrich_result = json.loads(enrich_result)
            except Exception:
                pass
        seed_name = str(params.get("seed_name") or params.get("name") or "").strip()
        source = str(params.get("source") or "crustdata_people_enrich_v2").strip()
        out = lr.submit_linkedin_resume(
            str(task["task_id"]),
            linkedin_url,
            enrich_result,
            seed_name=seed_name,
            hermes_session_id=str(
                kwargs.get("session_id") or task.get("hermes_session_id") or ""
            ),
            source=source,
        )
        return json.dumps(out, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning("xw_submit_linkedin_resume failed: %s", e)
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", on_pre_llm_call)
    ctx.register_hook("post_tool_call", on_post_tool_call)
    ctx.register_hook("post_llm_call", on_post_llm_call)
    ctx.register_hook("on_session_end", on_session_end)

    ctx.register_tool(
        name="xw_set_skill",
        toolset="xw_ingest",
        schema={
            "name": "xw_set_skill",
            "description": (
                "将当前任务绑定到业务 Skill 并写回 MySQL skill_name。"
                "任务若仍为 auto/research-router，须先调用本工具，再 skill_view / xw_submit_plan。"
                "可选值：person-public-profile（人物公开资料写报）、"
                "account-intelligence-collect（01账号采集）、"
                "account-intelligence-expand（02账号扩建）、"
                "account-intelligence-verification（03账号核查）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "description": (
                            "业务 Skill：person-public-profile / "
                            "account-intelligence-collect / account-intelligence-expand / "
                            "account-intelligence-verification"
                        ),
                    },
                },
                "required": ["skill_name"],
            },
        },
        handler=_handle_set_skill,
        description="Bind task to a business research skill",
    )

    ctx.register_tool(
        name="xw_submit_plan",
        toolset="xw_ingest",
        schema={
            "name": "xw_submit_plan",
            "description": (
                "业务粗进度：提交执行计划并入库（模型自主规划，代码不预插节点）。"
                "仅当任务已绑定 person-public-profile / account-intelligence-collect / "
                "account-intelligence-expand / account-intelligence-verification 时可调用"
                "（路由态须先 xw_set_skill）。必须传入 steps；禁止 use_default。"
                "建议先写粗阶段父节点，细步用 parent_code 挂父，前端树才会套壳嵌套；"
                "运行中再拆子步用 xw_add_phase_steps。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "steps": {
                        "type": "array",
                        "description": (
                            "必填：自主规划的步骤列表。"
                            "可含父子：父节点不传 parent_code；子节点 parent_code=父的 phase_code。"
                            "同一批 steps 里须先出现父再出现子（或父已在库中）。"
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "phase_code": {
                                    "type": "string",
                                    "description": "阶段码，任务内全局唯一",
                                },
                                "phase_name": {
                                    "type": "string",
                                    "description": "阶段中文名（树上展示）",
                                },
                                "parent_code": {
                                    "type": "string",
                                    "description": (
                                        "可选：父阶段 phase_code。"
                                        "有则挂到该父下形成嵌套；空/省略则为顶层节点。"
                                    ),
                                },
                                "seq": {"type": "integer"},
                            },
                            "required": ["phase_code", "phase_name"],
                        },
                    },
                    "replace": {
                        "type": "boolean",
                        "description": "已有计划时是否覆盖",
                    },
                },
                "required": ["steps"],
            },
        },
        handler=_handle_submit_plan,
        description="Submit autonomous phase plan (optional parent_code nesting) to MySQL",
    )

    ctx.register_tool(
        name="xw_phase_done",
        toolset="xw_ingest",
        schema={
            "name": "xw_phase_done",
            "description": (
                "research Skill 粗进度：标记当前粗阶段完成，并自动激活下一步。"
                "每完成一个计划步骤后调用一次；phase_code 须与 xw_submit_plan / xw_add_phase_steps 中一致。"
                "若该节点下仍有 pending/running 子节点，会拒绝收口父节点。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "phase_code": {
                        "type": "string",
                        "description": "刚完成的阶段码（与计划中 phase_code 一致）",
                    },
                    "message": {
                        "type": "string",
                        "description": "可选备注",
                    },
                },
                "required": ["phase_code"],
            },
        },
        handler=_handle_phase_done,
        description="Mark a research skill phase done",
    )

    ctx.register_tool(
        name="xw_add_phase_steps",
        toolset="xw_ingest",
        schema={
            "name": "xw_add_phase_steps",
            "description": (
                "运行中向 MySQL xw_task_phase 追加阶段节点（含子节点）。"
                "仅负责入库；何时追加、追加什么由模型根据任务进展自行决定。"
                "须先有 xw_submit_plan。可用于发文分平台、亲友分析等任意子步骤。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "parent_code": {
                        "type": "string",
                        "description": "可选：本批步骤默认挂到的父阶段 phase_code",
                    },
                    "steps": {
                        "type": "array",
                        "description": "要追加的步骤列表",
                        "items": {
                            "type": "object",
                            "properties": {
                                "phase_code": {"type": "string"},
                                "phase_name": {"type": "string"},
                                "parent_code": {
                                    "type": "string",
                                    "description": "可选；覆盖外层 parent_code",
                                },
                                "seq": {"type": "integer"},
                            },
                            "required": ["phase_code", "phase_name"],
                        },
                    },
                },
                "required": ["steps"],
            },
        },
        handler=_handle_add_phase_steps,
        description="Append phase steps (including child nodes) to MySQL",
    )

    ctx.register_tool(
        name="xw_submit_display_records",
        toolset="xw_ingest",
        schema={
            "name": "xw_submit_display_records",
            "description": (
                "向前端展示层 collect_display_records 显式提交卡片（认定结论等无采集工具结果的节点建议调用）。"
                "采集类工具一般由后台钩子自动双写，无需本工具。"
                "step_key 默认为当前 current_phase；也可显式传入本任务已有 phase_code。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "step_key": {
                        "type": "string",
                        "description": "可选；默认 current_phase（即当前 phase_code）",
                    },
                    "records": {
                        "type": "array",
                        "description": "展示卡片列表",
                        "items": {
                            "type": "object",
                            "properties": {
                                "record_title": {"type": "string"},
                                "data_type": {
                                    "type": "string",
                                    "description": "如 verdict / profile / other",
                                },
                                "platform": {"type": "string"},
                                "account_id": {"type": "string"},
                                "fields": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "label": {"type": "string"},
                                            "value": {"type": "string"},
                                        },
                                        "required": ["label", "value"],
                                    },
                                },
                            },
                            "required": ["fields"],
                        },
                    },
                },
                "required": ["records"],
            },
        },
        handler=_handle_submit_display_records,
        description="Submit frontend display cards for judgment phases",
    )

    ctx.register_tool(
        name="xw_submit_tags",
        toolset="xw_ingest",
        schema={
            "name": "xw_submit_tags",
            "description": (
                "成报前人物画像打标：整份 upsert 到 MySQL xw_tag_person_profile。"
                "须在输出成报正文之前调用。传入 profile 对象。"
                "须含 person_name（调研目标主名称）。"
                "数组字段每条必须是对象 {value, source_urls, note}，禁止纯字符串数组；"
                "行为/表达类须≥2条具体发文/报道链接+充分note，禁止只贴主页或短句空话；"
                "空字段填 []。social_links 每键为 {url, source_urls/note}，未认定 url 填空串。"
                "固定选项见 Skill references/tag-dimensions.md。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "profile": {
                        "type": "object",
                        "description": (
                            "人物画像对象。必填 person_name。"
                            "数组字段为 TaggedValue[]："
                            "[{value, source_urls?, note?, confidence?}]，有值必须带佐证。"
                            "另含 status、country_region、industry、…、social_links、research_evidence。"
                        ),
                    },
                },
                "required": ["profile"],
            },
        },
        handler=_handle_submit_tags,
        description="Upsert person profile tags with per-value evidence",
    )

    ctx.register_tool(
        name="xw_submit_linkedin_resume",
        toolset="xw_ingest",
        schema={
            "name": "xw_submit_linkedin_resume",
            "description": (
                "linkedin_resume 阶段：当 Crustdata MCP（如 crustdata_people_enrich_v2）"
                "已查到本人领英简历数据后调用，写入 Elasticsearch 索引 "
                "hq_crustdata_linkedin_resume。文档自动带上当前任务 taskId。"
                "无数据 / enrich 失败不要调用。ES 地址见环境变量 CRUSTDATA_ES_HOST（可回退 ES_HOST）。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "linkedin_url": {
                        "type": "string",
                        "description": "本人 LinkedIn 主页 URL（linkedin.com/in/...）",
                    },
                    "enrich_result": {
                        "type": "object",
                        "description": (
                            "Crustdata enrich 返回体（JSON 对象）。"
                            "也可传 data / payload / result 同义字段。"
                        ),
                    },
                    "seed_name": {
                        "type": "string",
                        "description": "任务人物姓名（可选，便于检索）",
                    },
                    "source": {
                        "type": "string",
                        "description": "数据来源工具名，默认 crustdata_people_enrich_v2",
                    },
                },
                "required": ["linkedin_url", "enrich_result"],
            },
        },
        handler=_handle_submit_linkedin_resume,
        description="Index Crustdata LinkedIn resume into ES with taskId",
    )

    cfg = db._cfg()
    logger.info(
        "xw-ingest registered (mysql=%s@%s:%s/%s) tools=xw_set_skill,xw_submit_plan,xw_phase_done,"
        "xw_add_phase_steps,xw_submit_display_records,xw_submit_tags,xw_submit_linkedin_resume",
        cfg["user"],
        cfg["host"],
        cfg["port"],
        cfg["database"],
    )
