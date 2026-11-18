# -*- coding: utf-8 -*-
"""自检：03 account-intelligence-verification 路由 + 三节成报识别。"""
from __future__ import annotations

import importlib.util
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"
SKILL = (
    ROOT / "skills" / "research" / "account-intelligence-verification" / "SKILL.md"
)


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
    _load("display", "display.py")
    try:
        _load("tag_dimensions", "tag_dimensions.py")
    except Exception:
        pass
    store_path = PLUGIN / "store.py"
    src = store_path.read_text(encoding="utf-8")
    src = src.replace("from . import db", "from xw_ingest import db")
    src = src.replace("from . import display", "from xw_ingest import display")
    src = src.replace(
        "from .tag_dimensions import", "from xw_ingest.tag_dimensions import"
    )
    store = types.ModuleType("xw_ingest.store")
    sys.modules["xw_ingest.store"] = store
    pkg.store = store
    exec(compile(src, str(store_path), "exec"), store.__dict__)
    return db, store


def main() -> int:
    assert SKILL.is_file(), f"缺少 Skill: {SKILL}"
    db, store = _load_plugin_modules()

    assert store.normalize_business_skill("账号核查") == store.VERIFY_SKILL
    assert store.normalize_business_skill("account-verification") == store.VERIFY_SKILL
    assert store.normalize_business_skill("03") == store.VERIFY_SKILL
    assert (
        store.normalize_business_skill("account-intelligence-verification")
        == store.VERIFY_SKILL
    )

    sample = (
        "## 一、账号基础信息\n\n【X·@a】昵称 A\n【YouTube·b】昵称 B\n\n"
        "## 二、各个平台账号发言及发言观点\n\n账号【X·@a】发言：\n"
        "- 发言内容：hello\n- 发言时间：2026-01-01\n\n观点：科技\n\n"
        "## 三、账号核验结果及依据\n\n### 3.1 文本流分析结果\n一致\n\n"
        "### 3.2 图片流分析结果\n头像相似\n\n"
        "### 3.3 账号核验结果\n高度相似\n\n"
        "### 3.4 账号核验结果的原因\n文本+图片支持\n"
    )
    assert store.is_verify_report(sample), "三节核验成报应识别"
    assert store.is_final_answer(sample)
    assert not store.is_verify_report(
        "## 一、个人信息\n\n## 二、账号核验依据\n\n## 三、发文信息\n"
    )
    assert not store.is_collect_report(sample)
    assert not store.is_expand_report(sample)
    print("ok report detectors")

    hermes = "selfcheck_verify_" + uuid.uuid4().hex[:12]
    task = store.ensure_active_task_for_session(
        hermes,
        skill_name="research-router",
        user_message="selfcheck 03 verify",
        title="selfcheck-verify",
    )
    assert task and task.get("task_id")
    task_id = str(task["task_id"])
    print("task_id=", task_id)

    try:
        out = store.set_task_skill(task_id, "account-intelligence-verification")
        assert out.get("ok") and out.get("skill_name") == store.VERIFY_SKILL, out

        plan = store.submit_plan(
            task_id,
            [
                {"phase_code": "seed", "phase_name": "种子", "seq": 1},
                {"phase_code": "report", "phase_name": "三节", "seq": 2},
            ],
        )
        assert plan.get("ok"), plan
        assert plan.get("current_phase") == "seed", plan

        d1 = store.phase_done(task_id, "seed", "ok")
        assert d1.get("ok") and d1.get("current_phase") == "report", d1
        d2 = store.phase_done(task_id, "report", "ready")
        assert d2.get("ok"), d2

        saved = store.save_answer(task_id, sample)
        assert saved, "save_answer 应接受三节核验成报"
        row = store.get_task(task_id)
        assert row and store.is_verify_report(str(row.get("answer_markdown") or ""))
        assert str(row.get("status")) == "done", row
        print("ok set_skill / plan / save_answer → done")
        print("ALL PASSED")
        return 0
    finally:
        for table in (
            "collect_display_records",
            "xw_task_phase",
            "xw_tool_event",
            "xw_chat_message",
        ):
            try:
                db.execute(f"DELETE FROM {table} WHERE task_id=%s", (task_id,))
            except Exception:
                pass
        try:
            db.execute("DELETE FROM xw_chat_task WHERE task_id=%s", (task_id,))
        except Exception:
            pass
        try:
            db.execute(
                "DELETE FROM xw_chat_session WHERE hermes_session_id=%s", (hermes,)
            )
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
