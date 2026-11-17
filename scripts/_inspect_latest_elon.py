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
    ("%Elon Musk%",),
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
      AND tool_name IN (
        'xw_submit_plan','xw_phase_done','xw_add_phase_steps','xw_submit_tags',
        'xw_submit_display_records',
        'mcp__twitter__get_user_info','mcp__twitter__get_user_tweets',
        'mcp__youtube__get_channel_stats','mcp__maigret__collect_accounts'
      )
    ORDER BY id ASC
    """,
    (tid,),
):
    print("TOOL", t)
print("---DISPLAY by step_key---")
for d in db.fetch_all(
    """
    SELECT step_key, data_type, source_table, COUNT(*) AS n,
           MAX(record_title) AS sample_title
    FROM collect_display_records
    WHERE task_id=%s
    GROUP BY step_key, data_type, source_table
    ORDER BY step_key, data_type
    """,
    (tid,),
):
    print("DISP", d)
print("---TAGS---")
for t in db.fetch_all(
    """
    SELECT dimension_code, value, confidence, LEFT(IFNULL(evidence,''),60) evidence
    FROM xw_person_tag WHERE task_id=%s ORDER BY dimension_code
    """,
    (tid,),
):
    print("TAG", t)
