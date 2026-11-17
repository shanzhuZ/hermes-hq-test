# -*- coding: utf-8 -*-
"""自检：collect_display_records 双写 / 仅展示兜底 / 显式 submit；按 step_key 可查。"""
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
    _load("display", "display.py")
    store_path = PLUGIN / "store.py"
    src = store_path.read_text(encoding="utf-8")
    src = src.replace("from . import db", "from xw_ingest import db")
    src = src.replace("from . import display", "from xw_ingest import display")
    src = src.replace(
        "from .tag_dimensions import", "from xw_ingest.tag_dimensions import"
    )
    # store 可能 lazy import display as from . import display as disp
    store = types.ModuleType("xw_ingest.store")
    sys.modules["xw_ingest.store"] = store
    pkg.store = store
    exec(compile(src, str(store_path), "exec"), store.__dict__)
    return db, store


def main() -> int:
    db, store = _load_plugin_modules()
    assert db.fetch_one(
        "SHOW TABLES LIKE %s", ("collect_display_records",)
    ), "缺少 collect_display_records，请先执行 sql/023_collect_display_records.sql"

    hermes = "selfcheck_disp_" + uuid.uuid4().hex[:12]
    task = store.ensure_active_task_for_session(
        hermes,
        skill_name="person-public-profile",
        user_message="selfcheck display_records",
        title="selfcheck-display",
    )
    assert task and task.get("task_id"), "建任务失败"
    task_id = str(task["task_id"])
    print("task_id=", task_id)

    try:
        out = store.submit_plan(
            task_id,
            [
                {"phase_code": "main_account", "phase_name": "主账号", "seq": 1},
                {"phase_code": "account_confirm", "phase_name": "认定", "seq": 2},
                {"phase_code": "posts_demo", "phase_name": "演示发文节点", "seq": 3},
            ],
        )
        assert out.get("ok"), out
        assert out.get("current_phase") == "main_account", out

        # 1) 业务双写：profile → display.step_key=main_account
        mapped = {
            "profiles": [
                {
                    "platform": "twitter",
                    "account_id": "demo_user",
                    "account_handle": "demo_user",
                    "display_name": "Demo User",
                    "bio": "selfcheck",
                    "avatar_url": None,
                    "profile_url": "https://x.com/demo_user",
                    "follower_count": 12,
                    "following_count": None,
                    "content_count": None,
                    "verified": None,
                    "visibility": None,
                    "collect_status": "success",
                    "tool_output_id": None,
                    "tool_call_id": None,
                    "raw_json": None,
                }
            ],
            "posts": [],
            "candidates": [],
        }
        stats = store.persist_normalized(task_id, mapped)
        assert stats.get("profiles") == 1, stats
        assert stats.get("display") >= 1, stats

        rows = db.fetch_all(
            """
            SELECT step_key, data_type, source_table, record_title, display_fields
            FROM collect_display_records
            WHERE task_id=%s AND step_key=%s
            """,
            (task_id, "main_account"),
        )
        assert rows, "main_account 应有 display"
        assert rows[0]["source_table"] == "collect_profiles", rows[0]
        print("ok dual-write profiles → display step_key=main_account n=", len(rows))

        # 2) 无映射仅展示：挂到 posts_demo
        store.phase_done(task_id, "main_account", "ok")
        # 跳过认定，手动激活 posts_demo
        store.set_current_phase(task_id, "posts_demo")
        db.execute(
            "UPDATE xw_task_phase SET status='running' WHERE task_id=%s AND phase_code=%s",
            (task_id, "posts_demo"),
        )
        n_fb = store.persist_display_fallback(
            task_id,
            tool_name="firecrawl_scrape",
            args={"url": "https://example.com/news/abc"},
            result={
                "title": "Example News",
                "markdown": "正文关于 Demo User 的公开报道。",
                "metadata": {"description": "摘要一行"},
            },
            tool_call_id="tc_selfcheck_fb_1",
        )
        assert n_fb >= 1, n_fb
        fb_rows = db.fetch_all(
            """
            SELECT step_key, data_type, source_table, record_title
            FROM collect_display_records
            WHERE task_id=%s AND step_key=%s
            """,
            (task_id, "posts_demo"),
        )
        assert fb_rows, "posts_demo 应有 display-only"
        assert fb_rows[0]["source_table"] == "tool_event", fb_rows[0]
        print("ok display-only fallback step_key=posts_demo n=", len(fb_rows))

        # 3) 显式认定提交
        store.set_current_phase(task_id, "account_confirm")
        sub = store.submit_display_records(
            task_id,
            [
                {
                    "record_title": "X @demo_user",
                    "data_type": "verdict",
                    "platform": "twitter",
                    "account_id": "demo_user",
                    "fields": [
                        {"label": "认定结果", "value": "confirmed"},
                        {"label": "依据", "value": "selfcheck"},
                    ],
                }
            ],
            step_key="account_confirm",
        )
        assert sub.get("ok") and sub.get("written") == 1, sub
        vrows = db.fetch_all(
            """
            SELECT step_key, data_type, source_table, record_title
            FROM collect_display_records
            WHERE task_id=%s AND step_key=%s AND source_table='manual'
            """,
            (task_id, "account_confirm"),
        )
        assert vrows, "account_confirm 应有 manual display"
        print("ok submit_display_records step_key=account_confirm n=", len(vrows))

        # 4) 非法 step_key 拒绝
        bad = store.submit_display_records(
            task_id,
            [{"fields": [{"label": "x", "value": "y"}]}],
            step_key="not_a_real_phase",
        )
        assert not bad.get("ok") and bad.get("error") == "unknown_phase", bad
        print("ok reject unknown_phase")

        print("ALL PASSED")
        return 0
    finally:
        # 清理本自检数据
        for table in (
            "collect_display_records",
            "collect_profiles",
            "collect_posts",
            "cross_platform_candidates",
            "xw_task_phase",
            "xw_tool_event",
            "xw_task_hit",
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
