# -*- coding: utf-8 -*-
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "xw-ingest"
sys.path.insert(0, str(PLUGIN))
import db  # noqa: E402

row = db.fetch_one(
    """
    SELECT task_id, status, skill_name, current_phase,
           CHAR_LENGTH(IFNULL(answer_markdown,'')) AS ans_len,
           LEFT(user_message,100) um, created_at
    FROM xw_chat_task
    WHERE skill_name=%s OR user_message LIKE %s
    ORDER BY created_at DESC LIMIT 1
    """,
    ("account-intelligence-collect", "%账号信息采集%"),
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
      AND (
        tool_name LIKE 'xw_%%'
        OR tool_name LIKE 'mcp__twitter%%'
        OR tool_name LIKE 'mcp__maigret%%'
        OR tool_name LIKE 'mcp__weibo%%'
        OR tool_name LIKE 'mcp__youtube%%'
      )
    ORDER BY id ASC
    """,
    (tid,),
):
    print("TOOL", t)
print("---DISPLAY---")
for d in db.fetch_all(
    """
    SELECT step_key, data_type, source_table, COUNT(*) n
    FROM collect_display_records WHERE task_id=%s
    GROUP BY step_key, data_type, source_table
    ORDER BY step_key, data_type
    """,
    (tid,),
):
    print("DISP", d)
if row.get("ans_len"):
    head = db.fetch_one(
        "SELECT LEFT(answer_markdown,80) h FROM xw_chat_task WHERE task_id=%s",
        (tid,),
    )
    print("ANS_HEAD", head)
