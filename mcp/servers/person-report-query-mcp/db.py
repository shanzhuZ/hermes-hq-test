# -*- coding: utf-8 -*-
"""MySQL 连接（HERMES_DB_* / XW_MYSQL_*；可读本目录或 HERMES_HOME/.env）。"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

_ENV_LOADED = False
_ENV_KEYS = (
    "HERMES_DB_HOST",
    "HERMES_DB_PORT",
    "HERMES_DB_USER",
    "HERMES_DB_PASSWORD",
    "HERMES_DB_NAME",
    "XW_MYSQL_HOST",
    "XW_MYSQL_PORT",
    "XW_MYSQL_USER",
    "XW_MYSQL_PASSWORD",
    "XW_MYSQL_DB",
)


def _load_dotenv_once() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    candidates = []
    home = (os.environ.get("HERMES_HOME") or "").strip()
    if home:
        candidates.append(Path(home) / ".env")
    here = Path(__file__).resolve().parent
    candidates.append(here / ".env")
    # mcp/servers/person-report-query-mcp → repo root
    candidates.append(here.parents[2] / ".env")
    candidates.append(here.parents[2] / "var" / "hermes" / ".env")
    for p in candidates:
        try:
            if not p.is_file():
                continue
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, _, v = s.partition("=")
                k = k.strip()
                if k not in _ENV_KEYS:
                    continue
                if k in os.environ and str(os.environ.get(k) or "").strip():
                    continue
                os.environ[k] = v.strip().strip('"').strip("'")
            return
        except Exception:
            continue


def _env(*names: str, default: str = "") -> str:
    for name in names:
        val = os.environ.get(name)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return default


def cfg() -> Dict[str, Any]:
    _load_dotenv_once()
    return {
        "host": _env("HERMES_DB_HOST", "XW_MYSQL_HOST", default="127.0.0.1"),
        "port": int(_env("HERMES_DB_PORT", "XW_MYSQL_PORT", default="3306") or "3306"),
        "user": _env("HERMES_DB_USER", "XW_MYSQL_USER", default="root"),
        "password": _env("HERMES_DB_PASSWORD", "XW_MYSQL_PASSWORD", default=""),
        "database": _env("HERMES_DB_NAME", "XW_MYSQL_DB", default="hermes-hq-test"),
        "charset": "utf8mb4",
    }


@contextmanager
def connect() -> Generator[Any, None, None]:
    try:
        import pymysql
    except ImportError as exc:
        raise RuntimeError("未安装 pymysql，请: pip install pymysql") from exc
    c = cfg()
    conn = pymysql.connect(
        host=c["host"],
        port=c["port"],
        user=c["user"],
        password=c["password"],
        database=c["database"],
        charset=c["charset"],
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        yield conn
    finally:
        conn.close()


def fetch_all(sql: str, params: Optional[Tuple | List | Dict] = None) -> List[Dict[str, Any]]:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            rows = cur.fetchall() or []
            return list(rows)


def fetch_one(sql: str, params: Optional[Tuple | List | Dict] = None) -> Optional[Dict[str, Any]]:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None
