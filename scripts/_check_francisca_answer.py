# -*- coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins" / "xw-ingest"))
import db  # noqa: E402
from store import is_v31_report  # noqa: E402

tid = "task_8481c0fc504f41ea8af1e9e62ea82115"
print("TASK", db.fetch_one(
    "SELECT status, current_phase, CHAR_LENGTH(IFNULL(answer_markdown,'')) n, LEFT(IFNULL(answer_markdown,''),100) head FROM xw_chat_task WHERE task_id=%s",
    (tid,),
))
print("MSGS", db.fetch_all(
    "SELECT id, msg_type, CHAR_LENGTH(content) n, LEFT(content,80) head FROM xw_chat_message WHERE task_id=%s ORDER BY id",
    (tid,),
))
print("TAGS", db.fetch_one("SELECT COUNT(*) c FROM xw_person_tag WHERE task_id=%s", (tid,)))

# sample title from plan
s = "# Arq.ª Francisca Beja 公开资料核查报告\n\nbody"
print("is_v31_sample", is_v31_report(s))
