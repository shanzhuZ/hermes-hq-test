# -*- coding: utf-8 -*-
"""自检：xw_add_phase_steps / 父子 phase_done 门禁。跑完清理测试任务。"""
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
            f"xw_ingest.{name}", PLUGIN / file, submodule_search_locations=[]
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"xw_ingest.{name}"] = mod
        setattr(pkg, name, mod)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    db = _load("db", "db.py")
    # store 使用 from . import db
    store_path = PLUGIN / "store.py"
    src = store_path.read_text(encoding="utf-8")
    src = src.replace("from . import db", "from xw_ingest import db")
    spec = importlib.util.spec_from_loader("xw_ingest.store", loader=None)
    store = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    sys.modules["xw_ingest.store"] = store
    pkg.store = store
    exec(compile(src, str(store_path), "exec"), store.__dict__)
    return db, store


def _phase_map(store, task_id: str):
    return {p["phase_code"]: p for p in store.list_phases(task_id)}


def main() -> int:
    db, store = _load_plugin_modules()
    assert db.fetch_one(
        "SHOW COLUMNS FROM xw_task_phase LIKE %s", ("parent_code",)
    ), "缺少 parent_code 列"

    hermes = "selfcheck_add_phase_" + uuid.uuid4().hex[:12]
    task = store.ensure_active_task_for_session(
        hermes,
        skill_name="person-public-profile",
        user_message="selfcheck add_phase_steps",
        title="selfcheck-add-phase",
    )
    assert task and task.get("task_id"), "建任务失败"
    task_id = str(task["task_id"])
    print("task_id=", task_id)

    try:
        out = store.submit_plan(
            task_id,
            [
                {"phase_code": "identity", "phase_name": "身份认定", "seq": 1},
                {"phase_code": "posts", "phase_name": "发文采集", "seq": 2},
                {"phase_code": "report", "phase_name": "撰写成报", "seq": 3},
            ],
        )
        assert out.get("ok"), out
        assert out.get("current_phase") == "identity", out

        add1 = store.add_phase_steps(
            task_id,
            [
                {"phase_code": "posts_twitter", "phase_name": "X发文"},
                {"phase_code": "posts_youtube", "phase_name": "YT发文"},
            ],
            parent_code="posts",
        )
        assert add1.get("ok"), add1
        assert set(add1.get("inserted") or []) == {"posts_twitter", "posts_youtube"}, add1
        assert add1.get("activated") is None, add1
        pm = _phase_map(store, task_id)
        assert pm["posts_twitter"]["parent_code"] == "posts"
        assert pm["posts_youtube"]["status"] == "pending"

        d1 = store.phase_done(task_id, "identity")
        assert d1.get("ok"), d1
        assert d1.get("current_phase") == "posts_twitter", d1
        pm = _phase_map(store, task_id)
        assert pm["posts"]["status"] == "running"
        assert pm["posts_twitter"]["status"] == "running"

        bad = store.phase_done(task_id, "posts")
        assert not bad.get("ok") and bad.get("error") == "children_not_finished", bad

        d2 = store.phase_done(task_id, "posts_twitter")
        assert d2.get("ok") and d2.get("current_phase") == "posts_youtube", d2
        d3 = store.phase_done(task_id, "posts_youtube")
        assert d3.get("ok") and d3.get("current_phase") == "posts", d3

        add2 = store.add_phase_steps(
            task_id,
            [{"phase_code": "posts_linkedin", "phase_name": "LinkedIn发文"}],
            parent_code="posts",
        )
        assert add2.get("ok") and add2.get("activated") == "posts_linkedin", add2
        assert (store.get_task(task_id) or {}).get("current_phase") == "posts_linkedin"

        d4 = store.phase_done(task_id, "posts_linkedin")
        assert d4.get("ok") and d4.get("current_phase") == "posts", d4

        d5 = store.phase_done(task_id, "posts")
        assert d5.get("ok") and d5.get("current_phase") == "report", d5

        d6 = store.phase_done(task_id, "report")
        assert d6.get("ok") and d6.get("current_phase") == "finishing", d6

        src = (PLUGIN / "__init__.py").read_text(encoding="utf-8")
        assert "xw_add_phase_steps" in src
        assert "_handle_add_phase_steps" in src
        skill = (
            ROOT / "skills" / "research" / "person-public-profile" / "SKILL.md"
        ).read_text(encoding="utf-8")
        assert "xw_add_phase_steps" in skill

        print("SELFCHECK_OK")
        return 0
    finally:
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
