# -*- coding: utf-8 -*-
"""应用 sql/023_collect_display_records.sql"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"
SQL = ROOT / "sql" / "023_collect_display_records.sql"


def main() -> int:
    pkg = types.ModuleType("xw_ingest")
    pkg.__path__ = [str(PLUGIN)]
    sys.modules["xw_ingest"] = pkg
    spec = importlib.util.spec_from_file_location("xw_ingest.db", PLUGIN / "db.py")
    db = importlib.util.module_from_spec(spec)
    sys.modules["xw_ingest.db"] = db
    assert spec.loader is not None
    spec.loader.exec_module(db)

    sql = SQL.read_text(encoding="utf-8")
    # 去掉 USE 行；按分号拆语句
    stmts = []
    buf = []
    for line in sql.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        if s.upper().startswith("USE "):
            continue
        buf.append(line)
        if s.endswith(";"):
            stmts.append("\n".join(buf))
            buf = []
    if buf:
        stmts.append("\n".join(buf))

    for st in stmts:
        st = st.strip()
        if not st:
            continue
        print("EXEC:", st[:80].replace("\n", " "), "...")
        db.execute(st)

    row = db.fetch_one("SHOW TABLES LIKE %s", ("collect_display_records",))
    print("table=", row)
    cols = db.fetch_all("SHOW COLUMNS FROM collect_display_records")
    print("cols=", [c.get("Field") for c in cols])
    return 0 if row else 1


if __name__ == "__main__":
    raise SystemExit(main())
