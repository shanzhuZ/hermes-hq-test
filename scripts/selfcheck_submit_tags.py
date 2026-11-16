# -*- coding: utf-8 -*-
"""自检：xw_submit_tags / 成报后 tag 不跳过 / 按维度可查出。"""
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
        "SHOW TABLES LIKE %s", ("xw_person_tag",)
    ), "缺少 xw_person_tag 表，请先执行 sql/022_xw_person_tag.sql"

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
        # 激活 report
        assert out.get("current_phase") == "report", out

        d1 = store.phase_done(task_id, "report", "成报阶段完成")
        assert d1.get("ok"), d1
        assert d1.get("current_phase") == "tag", d1

        # 成报落库：有未完成 tag → 不 mark_done
        report = "# 测试人物 公开资料核查报告\n\n" + ("正文。" * 80)
        ok = store.save_answer(task_id, report)
        assert ok, "save_answer 失败"
        row = store.get_task(task_id)
        assert row and str(row.get("status")) == "running", row
        assert str(row.get("current_phase")) == "tag", row
        assert store.has_open_tag_phase(task_id)

        # 收尾说明（即使很长）不得覆盖成报——按文首特征锁定，不按长度
        closing = "核查流程已全部完成。" + ("说明。" * 100)
        assert not store.is_v31_report(closing)
        blocked = store.save_answer(task_id, closing)
        assert blocked is False, "短/收尾说明不应写入"
        row_locked = store.get_task(task_id)
        assert str(row_locked.get("answer_markdown") or "").startswith(
            "# 测试人物 公开资料核查报告"
        ), row_locked

        # 非法维度跳过
        bad = store.submit_tags(
            task_id,
            [{"dimension_code": "not_a_real_dim", "value": "yes"}],
        )
        assert bad.get("ok") and bad.get("upserted") == [] and bad.get("skipped"), bad

        tags = store.submit_tags(
            task_id,
            [
                {
                    "dimension_code": "ethnicity_foreign_non_chinese",
                    "value": "yes",
                    "confidence": "high",
                    "evidence": "自检：外籍非华人",
                    "source_url": "https://example.com",
                },
                {
                    "dimension_code": "age_80s",
                    "value": "unknown",
                    "confidence": "low",
                    "evidence": "公开资料未见",
                },
                {
                    "dimension_code": "status_high",
                    "value": "yes",
                    "confidence": "medium",
                    "evidence": "自检：层次较高",
                },
            ],
        )
        assert tags.get("ok"), tags
        assert set(tags.get("upserted") or []) == {
            "ethnicity_foreign_non_chinese",
            "age_80s",
            "status_high",
        }, tags

        # 按维度查出
        hit = db.fetch_all(
            """
            SELECT t.task_id
            FROM xw_person_tag pt
            INNER JOIN xw_chat_task t ON t.task_id = pt.task_id
            WHERE pt.dimension_code=%s AND pt.value='yes'
              AND t.task_id=%s
            """,
            ("ethnicity_foreign_non_chinese", task_id),
        )
        assert hit and hit[0]["task_id"] == task_id, hit

        d2 = store.phase_done(task_id, "tag", "打标完成")
        assert d2.get("ok"), d2
        assert d2.get("current_phase") == "done", d2
        row2 = store.get_task(task_id)
        assert str(row2.get("status")) == "done", row2
        assert row2.get("answer_markdown"), row2

        src = (PLUGIN / "__init__.py").read_text(encoding="utf-8")
        assert "xw_submit_tags" in src
        skill = (
            ROOT / "skills" / "research" / "person-public-profile" / "SKILL.md"
        ).read_text(encoding="utf-8")
        assert "xw_submit_tags" in skill
        assert "tag" in skill

        print("SELFCHECK_OK")
        return 0
    finally:
        db.execute("DELETE FROM xw_person_tag WHERE task_id=%s", (task_id,))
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
