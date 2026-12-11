# -*- coding: utf-8 -*-
"""自检：先打标后成报；xw_submit_tags 写入 xw_tag_person_profile。"""
from __future__ import annotations

import importlib.util
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"


def _load_plugin_modules():
    pkg = types.ModuleType("xw_ingest")
    pkg.__path__ = [str(PLUGIN)]
    sys.modules["xw_ingest"] = pkg

    def _load(name: str, file: str):
        spec = importlib.util.spec_from_file_location(
            f"xw_ingest.{name}", PLUGIN / file
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"xw_ingest.{name}"] = mod
        setattr(pkg, name, mod)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    db = _load("db", "db.py")
    _load("tag_dimensions", "tag_dimensions.py")
    store_path = PLUGIN / "store.py"
    src = store_path.read_text(encoding="utf-8")
    src = src.replace("from . import db", "from xw_ingest import db")
    src = src.replace(
        "from .tag_dimensions import", "from xw_ingest.tag_dimensions import"
    )
    store = types.ModuleType("xw_ingest.store")
    sys.modules["xw_ingest.store"] = store
    pkg.store = store
    exec(compile(src, str(store_path), "exec"), store.__dict__)
    return db, store


def main() -> int:
    db, store = _load_plugin_modules()
    assert db.fetch_one(
        "SHOW TABLES LIKE %s", ("xw_tag_person_profile",)
    ), "缺少 xw_tag_person_profile 表，请先执行 sql/030_xw_tag_person_profile.sql"

    hermes = "selfcheck_tags_" + uuid.uuid4().hex[:12]
    task = store.ensure_active_task_for_session(
        hermes,
        skill_name="person-public-profile",
        user_message="selfcheck submit_tags",
        title="selfcheck-tags",
    )
    assert task and task.get("task_id"), "建任务失败"
    task_id = str(task["task_id"])
    print("task_id=", task_id)

    try:
        # 计划顺序：tag 在 report 之前
        out = store.submit_plan(
            task_id,
            [
                {"phase_code": "tag", "phase_name": "打标", "seq": 1},
                {"phase_code": "report", "phase_name": "成报", "seq": 2},
            ],
        )
        assert out.get("ok"), out
        assert out.get("current_phase") == "tag", out

        # 未打标时禁止收口 report
        blocked_report = store.phase_done(task_id, "report", "误先成报")
        assert blocked_report.get("ok") is False, blocked_report
        assert blocked_report.get("error") == "tag_required_before_report", blocked_report

        profile = {
            "status": ["活跃"],
            "country_region": ["葡萄牙"],
            "industry": ["法律"],
            "work_skills": ["法律服务"],
            "education_experience": [],
            "education_level": ["未知"],
            "age_generation": ["70后"],
            "public_expression": ["未知"],
            "personality_traits": [],
            "social_interaction_style": ["互动较少"],
            "social_activity": ["未知"],
            "interests": [],
            "career_background": ["专业人士"],
            "business_resources": [],
            "public_needs": [],
            "business_intent": ["暂无明确需求"],
            "network_experience": [],
            "social_professional_level": ["专业人士"],
            "social_links": {
                "instagram": "",
                "facebook": "",
                "linkedin": "",
                "tiktok": "",
                "youtube": "",
                "x": "",
            },
            "research_evidence": {
                "source_urls": ["https://example.com/a"],
                "last_verified": "2026-12-10",
                "confidence": "medium",
            },
        }
        tags = store.submit_tags(task_id, profile)
        assert tags.get("ok"), tags
        assert (tags.get("profile") or {}).get("industry") == ["法律"], tags

        d_tag = store.phase_done(task_id, "tag", "打标完成")
        assert d_tag.get("ok"), d_tag
        assert d_tag.get("current_phase") == "report", d_tag

        d_report = store.phase_done(task_id, "report", "成报阶段完成")
        assert d_report.get("ok"), d_report

        report = "# 测试人物 公开资料核查报告\n\n" + ("正文。" * 80)
        ok = store.save_answer(task_id, report)
        assert ok, "save_answer 失败"
        row = store.get_task(task_id)
        assert row and str(row.get("status")) == "done", row
        assert not store.has_open_tag_phase(task_id)

        # 若误先成报且 tag 仍开放：成报落库但不 done
        task2 = store.ensure_active_task_for_session(
            hermes + "_early",
            skill_name="person-public-profile",
            user_message="selfcheck early report",
            title="selfcheck-early",
        )
        tid2 = str(task2["task_id"])
        store.submit_plan(
            tid2,
            [
                {"phase_code": "tag", "phase_name": "打标", "seq": 1},
                {"phase_code": "report", "phase_name": "成报", "seq": 2},
            ],
        )
        assert store.save_answer(tid2, report)
        row2 = store.get_task(tid2)
        assert str(row2.get("status")) == "running", row2
        assert store.has_open_tag_phase(tid2)

        skill = (
            ROOT / "skills" / "research" / "person-public-profile" / "SKILL.md"
        ).read_text(encoding="utf-8")
        assert "先打标" in skill or "tag` → `report" in skill or "tag → report" in skill
        assert "xw_submit_tags" in skill

        print("SELFCHECK_OK")
        return 0
    finally:
        for tid in {task_id, locals().get("tid2")}:
            if not tid:
                continue
            db.execute("DELETE FROM xw_tag_person_profile WHERE task_id=%s", (tid,))
            db.execute("DELETE FROM xw_task_phase WHERE task_id=%s", (tid,))
            db.execute("DELETE FROM xw_chat_message WHERE task_id=%s", (tid,))
            row = store.get_task(tid)
            sid = (row or {}).get("session_id")
            db.execute("DELETE FROM xw_chat_task WHERE task_id=%s", (tid,))
            if sid:
                db.execute("DELETE FROM xw_chat_session WHERE session_id=%s", (sid,))
            print("cleaned", tid)


if __name__ == "__main__":
    raise SystemExit(main())
