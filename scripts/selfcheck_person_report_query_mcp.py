# -*- coding: utf-8 -*-
"""冒烟：person-report-query MCP 查询逻辑（不启 FastMCP 进程）。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCP = ROOT / "mcp" / "servers" / "person-report-query-mcp"
sys.path.insert(0, str(MCP))

import query_client  # noqa: E402


def main() -> int:
    dims = query_client.list_dimensions()
    assert dims.get("ok"), dims
    assert dims.get("count", 0) >= 10, dims
    print("ok list_tag_dimensions count=", dims["count"])

    # 无 filters 应报错
    bad = query_client.search_by_tags(filters=[])
    assert not bad.get("ok"), bad
    print("ok search empty filters rejected")

    # 合法查询（库可能为空）
    out = query_client.search_by_tags(
        filters=[{"dimension_code": "personality_extrovert", "value": "yes"}],
        match="all",
        min_confidence="medium",
        limit=5,
    )
    assert out.get("ok"), out
    print("ok search_persons_by_tags count=", out.get("count"))

    if out.get("items"):
        tid = out["items"][0]["task_id"]
        rep = query_client.get_person_report(tid, max_chars=500)
        assert rep.get("ok"), rep
        print("ok get_person_report task=", tid, "answer_len=", rep.get("answer_full_len"))
    else:
        print("skip get_person_report (no tagged done reports yet)")

    print("ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
