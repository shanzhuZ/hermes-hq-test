# -*- coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "xw-ingest"))
import db  # noqa: E402

tid = "task_8481c0fc504f41ea8af1e9e62ea82115"

print("=== TABLE COUNTS ===")
for sql in [
    "SELECT COUNT(*) c FROM collect_profiles WHERE task_id=%s",
    "SELECT COUNT(*) c FROM collect_posts WHERE task_id=%s",
    "SELECT COUNT(*) c FROM cross_platform_candidates WHERE task_id=%s",
    "SELECT COUNT(*) c FROM xw_task_hit WHERE task_id=%s",
    "SELECT COUNT(*) c FROM xw_tool_event WHERE task_id=%s",
    "SELECT COUNT(*) c FROM xw_person_tag WHERE task_id=%s",
]:
    try:
        print(sql.split("FROM")[1].split("WHERE")[0].strip(), db.fetch_one(sql, (tid,)))
    except Exception as e:
        print("ERR", sql, e)

print("\n=== collect_profiles ===")
try:
    for r in db.fetch_all(
        "SELECT platform, account_handle, LEFT(IFNULL(display_name,''),40) n, LEFT(IFNULL(profile_url,''),80) u FROM collect_profiles WHERE task_id=%s",
        (tid,),
    ):
        print(r)
except Exception as e:
    print(e)

print("\n=== collect_posts sample ===")
try:
    cols = db.fetch_all("SHOW COLUMNS FROM collect_posts")
    print("cols", [c["Field"] for c in cols])
    for r in db.fetch_all(
        "SELECT * FROM collect_posts WHERE task_id=%s LIMIT 5",
        (tid,),
    ):
        # trim long fields
        out = {}
        for k, v in r.items():
            if isinstance(v, str) and len(v) > 80:
                out[k] = v[:80] + "…"
            else:
                out[k] = v
        print(out)
except Exception as e:
    print(e)

print("\n=== xw_task_hit by type ===")
try:
    for r in db.fetch_all(
        "SELECT hit_type, platform, COUNT(*) c FROM xw_task_hit WHERE task_id=%s GROUP BY hit_type, platform",
        (tid,),
    ):
        print(r)
except Exception as e:
    print(e)

print("\n=== firecrawl tool events ===")
for r in db.fetch_all(
    """
    SELECT tool_name, LEFT(IFNULL(tool_args,''),160) args, created_at
    FROM xw_tool_event
    WHERE task_id=%s AND tool_name LIKE '%%firecrawl%%'
    ORDER BY id
    """,
    (tid,),
):
    print(r)
