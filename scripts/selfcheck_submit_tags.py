# -*- coding: utf-8 -*-
"""自检：xw_submit_tags 写入 xw_tag_person_profile / 成报后 tag 不跳过。"""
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
        out = store.submit_plan(
            task_id,
            [
                {"phase_code": "report", "phase_name": "成报", "seq": 1},
                {"phase_code": "tag", "phase_name": "打标", "seq": 2},
            ],
        )
        assert out.get("ok"), out
        assert out.get("current_phase") == "report", out

        d1 = store.phase_done(task_id, "report", "成报阶段完成")
        assert d1.get("ok"), d1
        assert d1.get("current_phase") == "tag", d1

        report = "# 测试人物 公开资料核查报告\n\n" + ("正文。" * 80)
        ok = store.save_answer(task_id, report)
        assert ok, "save_answer 失败"
        row = store.get_task(task_id)
        assert row and str(row.get("status")) == "running", row
        assert str(row.get("current_phase")) == "tag", row
        assert store.has_open_tag_phase(task_id)

        closing = "核查流程已全部完成。" + ("说明。" * 100)
        assert not store.is_v31_report(closing)
        blocked = store.save_answer(task_id, closing)
        assert blocked is False, "短/收尾说明不应写入"

        # 旧格式应被拒绝
        bad_old = store.submit_tags(
            task_id,
            [{"dimension_code": "ethnicity_foreign_non_chinese", "value": "yes"}],
        )
        assert bad_old.get("ok") is False, bad_old

        # 非法枚举拒绝
        bad_enum = store.submit_tags(
            task_id,
            {
                "status": ["超级活跃"],
                "country_region": ["葡萄牙"],
            },
        )
        assert bad_enum.get("ok") is False, bad_enum

        profile = {
            "status": ["活跃"],
            "country_region": ["葡萄牙", "中国澳门"],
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
        saved = tags.get("profile") or {}
        assert saved.get("industry") == ["法律"], saved
        assert saved.get("country_region") == ["葡萄牙", "中国澳门"], saved
        assert (saved.get("research_evidence") or {}).get("confidence") == "medium"

        hit = db.fetch_one(
            """
            SELECT task_id
            FROM xw_tag_person_profile
            WHERE task_id=%s
              AND JSON_CONTAINS(industry, %s)
            """,
            (task_id, '"法律"'),
        )
        assert hit and hit["task_id"] == task_id, hit

        d2 = store.phase_done(task_id, "tag", "打标完成")
        assert d2.get("ok"), d2
        assert d2.get("current_phase") == "done", d2
        row2 = store.get_task(task_id)
        assert str(row2.get("status")) == "done", row2

        src = (PLUGIN / "__init__.py").read_text(encoding="utf-8")
        assert "xw_submit_tags" in src
        assert "xw_tag_person_profile" in src or "profile" in src
        skill = (
            ROOT / "skills" / "research" / "person-public-profile" / "SKILL.md"
        ).read_text(encoding="utf-8")
        assert "xw_submit_tags" in skill
        assert "xw_tag_person_profile" in skill

        print("SELFCHECK_OK")
        return 0
    finally:
        db.execute("DELETE FROM xw_tag_person_profile WHERE task_id=%s", (task_id,))
        db.execute("DELETE FROM xw_task_phase WHERE task_id=%s", (task_id,))
        db.execute("DELETE FROM xw_chat_message WHERE task_id=%s", (task_id,))
        row = store.get_task(task_id)
        sid = (row or {}).get("session_id")
        db.execute("DELETE FROM xw_chat_task WHERE task_id=%s", (task_id,))
        if sid:
            db.execute("DELETE FROM xw_chat_session WHERE session_id=%s", (sid,))
        print("cleaned", task_id)


if __name__ == "__main__":
    raise SystemExit(main())
