# -*- coding: utf-8 -*-
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "xw-ingest"
sys.path.insert(0, str(PLUGIN))
import db  # noqa: E402

row = db.fetch_one(
    """
    SELECT task_id, status, current_phase,
           CHAR_LENGTH(IFNULL(answer_markdown,'')) AS ans_len,
           LEFT(user_message,120) um, created_at
    FROM xw_chat_task
    WHERE user_message LIKE %s
    ORDER BY created_at DESC LIMIT 1
    """,
    ("%Francisca Beja%",),
)
print("TASK", row)
if not row:
    raise SystemExit(0)
tid = row["task_id"]
for p in db.fetch_all(
    """
    SELECT phase_code, parent_code, status, seq, LEFT(IFNULL(message,''),80) msg
    FROM xw_task_phase WHERE task_id=%s ORDER BY seq, id
    """,
    (tid,),
):
    print("PHASE", p)
print("---TOOLS---")
for t in db.fetch_all(
    """
    SELECT tool_name, created_at FROM xw_tool_event
    WHERE task_id=%s
    ORDER BY id DESC LIMIT 25
    """,
    (tid,),
):
    print("TOOL", t)
print("---TAGS---")
for t in db.fetch_all(
    """
    SELECT dimension_code, value, confidence, LEFT(IFNULL(evidence,''),50) evidence
    FROM xw_person_tag WHERE task_id=%s ORDER BY dimension_code
    """,
    (tid,),
):
    print("TAG", t)
