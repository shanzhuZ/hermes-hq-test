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

        def tv(value, urls=None, note=None):
            item = {
                "value": value,
                "source_urls": list(urls or []),
                "note": note or "",
                "confidence": "medium",
            }
            return item

        empty_link = {"url": "", "source_urls": [], "note": "", "confidence": ""}
        fact_note = (
            "公开报道与人物页均将其描述为执业律师，并提及在澳门/葡语区相关法律服务语境中的公开活动，"
            "未见与该身份相冲突的其它职业表述。"
        )
        profile = {
            "person_name": "Selfcheck Lawyer",
            "status": [
                tv(
                    "活跃",
                    [
                        "https://example.com/news/a",
                        "https://example.com/news/b",
                    ],
                    "近90天内两篇公开报道（news/a、news/b）均提到其持续执业与公开露面，"
                    "报道时间线连续，未见停更、退隐或长期失联表述，故判为活跃。",
                )
            ],
            "country_region": [
                tv(
                    "葡萄牙",
                    ["https://example.com/a"],
                    "人物公开报道与机构页写明与葡萄牙/葡语法律背景相关，"
                    "正文出现葡语区执业语境，未见其它常住国的明确表述。",
                )
            ],
            "industry": [
                tv(
                    "法律",
                    ["https://example.com/a"],
                    "报道标题与正文将其身份写为律师，并围绕出庭、咨询等法律服务活动展开，"
                    "未将其归入其它行业。",
                )
            ],
            "work_skills": [
                tv(
                    "法律服务",
                    ["https://example.com/a"],
                    "同一公开报道将其工作内容描述为法律服务与相关咨询，"
                    "与律师身份一致，可作为工作技能依据。",
                )
            ],
            "education_experience": [],
            "education_level": [
                tv(
                    "未知",
                    note=(
                        "检索已采公开网页、机构介绍与新闻报道后，均未见可核验的院校、学位或毕业年份信息。"
                    ),
                )
            ],
            "age_generation": [
                tv(
                    "70后",
                    ["https://example.com/a"],
                    "公开人物介绍写明出生年代属七十年代，与报道活动时间线一致，"
                    "未见给出冲突出生年的其它来源。",
                )
            ],
            "public_expression": [
                tv(
                    "未知",
                    note=(
                        "已查看已采发文、新闻转述与机构介绍，均未见关于中国或涉华议题的明确立场表态，"
                        "因此无法归入积极正面、中立客观或批评性。"
                    ),
                )
            ],
            "personality_traits": [],
            "social_interaction_style": [
                tv(
                    "未知",
                    note=(
                        "公开账号可核验样本不足，缺少足够评论、转发与互动记录，"
                        "暂无法判断其是否经常分享或主动互动。"
                    ),
                )
            ],
            "social_activity": [
                tv(
                    "未知",
                    note=(
                        "已采材料中未见近九十天可统计的公开动态时间线或发帖频率，"
                        "活跃度无法按高、中、低分级判定。"
                    ),
                )
            ],
            "interests": [],
            "career_background": [
                tv("专业人士", ["https://example.com/a"], fact_note)
            ],
            "business_resources": [],
            "public_needs": [],
            "business_intent": [
                tv(
                    "暂无明确需求",
                    note=(
                        "已查看已采新闻、社交发文与机构介绍，未见面向外部的明确合作招募、"
                        "商务对接或招商意向表述。"
                    ),
                )
            ],
            "network_experience": [],
            "social_professional_level": [
                tv("专业人士", ["https://example.com/a"], fact_note)
            ],
            "social_links": {
                "instagram": empty_link,
                "facebook": empty_link,
                "linkedin": empty_link,
                "tiktok": empty_link,
                "youtube": empty_link,
                "x": empty_link,
            },
            "research_evidence": {
                "source_urls": ["https://example.com/a"],
                "last_verified": "2026-12-10",
                "confidence": "medium",
            },
        }
        tags = store.submit_tags(task_id, profile)
        assert tags.get("ok"), tags
        assert (tags.get("profile") or {}).get("person_name") == "Selfcheck Lawyer", tags
        industry = (tags.get("profile") or {}).get("industry") or []
        assert industry and industry[0].get("value") == "法律", tags
        assert industry[0].get("source_urls"), tags
        task_row = store.get_task(task_id) or {}
        assert str(task_row.get("person_name") or "") == "Selfcheck Lawyer", task_row

        # 缺少 person_name 必须拒绝
        bad_name = store.submit_tags(
            task_id, {k: v for k, v in profile.items() if k != "person_name"}
        )
        assert bad_name.get("ok") is False, bad_name
        assert bad_name.get("error") == "profile_invalid", bad_name

        # 纯字符串数组必须拒绝
        bad = store.submit_tags(
            task_id,
            {"person_name": "X", "industry": ["法律"], "status": ["活跃"]},
        )
        assert bad.get("ok") is False, bad
        assert bad.get("error") == "profile_invalid", bad

        # 行为类短 note + 仅主页必须拒绝
        bad2 = store.submit_tags(
            task_id,
            {
                **profile,
                "personality_traits": [
                    {
                        "value": "产品导向",
                        "source_urls": ["https://x.com/sundarpichai"],
                        "note": "发文多次强调产品与用户体验",
                        "confidence": "medium",
                    }
                ],
            },
        )
        assert bad2.get("ok") is False, bad2
        assert bad2.get("error") == "profile_invalid", bad2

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
