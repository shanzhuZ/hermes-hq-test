# -*- coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "xw-ingest"))
import db  # noqa: E402

tid = "task_8481c0fc504f41ea8af1e9e62ea82115"

print("=== PHASES (posts*) ===")
for p in db.fetch_all(
    """
    SELECT phase_code, phase_name, parent_code, status, message
    FROM xw_task_phase
    WHERE task_id=%s AND (phase_code LIKE 'posts%%' OR parent_code='posts')
    ORDER BY seq, id
    """,
    (tid,),
):
    print(p)

print("\n=== TOOLS around posts (13:39-13:42) ===")
for t in db.fetch_all(
    """
    SELECT tool_name, LEFT(IFNULL(tool_args,''),200) args, created_at
    FROM xw_tool_event
    WHERE task_id=%s
      AND created_at >= '2026-11-16 13:37:00'
      AND created_at <= '2026-11-16 13:42:00'
    ORDER BY id
    """,
    (tid,),
):
    print(t)

print("\n=== POSTS ingested ===")
try:
    for r in db.fetch_all(
        """
        SELECT platform, LEFT(IFNULL(content,''),80) c, LEFT(IFNULL(url,''),100) u, created_at
        FROM collect_posts WHERE task_id=%s ORDER BY id DESC LIMIT 15
        """,
        (tid,),
    ):
        print(r)
except Exception as e:
    print("collect_posts err", e)
