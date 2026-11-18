# -*- coding: utf-8 -*-
"""MySQL 连接（优先 HERMES_DB_*，兼容 XW_MYSQL_*；缺省时从 HERMES_HOME/.env 读取）。"""

from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

logger = logging.getLogger(__name__)

_ENV_LOADED = False

# 允许从 .env 注入的键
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
    "XW_PERSIST_ENABLED",
    # 图片 HBase / 本地回退（与 hermes-xa image_pipeline 对齐）
    "HERMES_HBASE_ENABLED",
    "HERMES_HBASE_INSERT_URL",
    "HERMES_HBASE_IMAGE_TABLE",
    "HERMES_HBASE_COLUMN_FAMILY",
    "HERMES_HBASE_TIMEOUT_MS",
    "HERMES_HBASE_CONNECT_TIMEOUT_SEC",
    "HERMES_HBASE_FAIL_COOLDOWN_SEC",
    "HERMES_HBASE_ZK",
    "HERMES_HBASE_ZK_PORT",
    "HERMES_IMAGE_LOCAL_DIR",
    "HERMES_IMAGE_CONNECT_TIMEOUT",
    "HERMES_IMAGE_READ_TIMEOUT",
    "HERMES_IMAGE_MAX_BYTES",
    "HERMES_IMAGE_MAX_RETRIES",
    "HERMES_IMAGE_USER_AGENT",
)


class DbError(RuntimeError):
    pass


def _load_dotenv_once() -> None:
    """Hermes 通常已注入环境变量；本地/缺省时补读 .env（不覆盖已有非空键）。"""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    candidates = []
    home = (os.environ.get("HERMES_HOME") or "").strip()
    if home:
        candidates.append(Path(home) / ".env")
    here = Path(__file__).resolve()
    # plugins/xw-ingest -> repo root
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
                v = v.strip().strip('"').strip("'")
                os.environ[k] = v
            return
        except Exception:
            continue


def _env(*names: str, default: str = "") -> str:
    for name in names:
        val = os.environ.get(name)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return default


def _cfg() -> Dict[str, Any]:
    _load_dotenv_once()
    return {
        "host": _env("HERMES_DB_HOST", "XW_MYSQL_HOST", default="127.0.0.1"),
        "port": int(_env("HERMES_DB_PORT", "XW_MYSQL_PORT", default="3306") or "3306"),
        "user": _env("HERMES_DB_USER", "XW_MYSQL_USER", default="root"),
        "password": _env("HERMES_DB_PASSWORD", "XW_MYSQL_PASSWORD", default=""),
        "database": _env("HERMES_DB_NAME", "XW_MYSQL_DB", default="hermes-hq-test"),
        "charset": "utf8mb4",
    }


def enabled() -> bool:
    _load_dotenv_once()
    flag = (os.environ.get("XW_PERSIST_ENABLED") or "1").strip()
    if flag in ("0", "false", "False", "no"):
        return False
    return bool(_cfg()["database"])


def _connect():
    if not enabled():
        raise DbError("XW_PERSIST_ENABLED=0 或未配置库，跳过入库")
    try:
        import pymysql
    except ImportError as exc:
        raise DbError("未安装 pymysql，请: pip install pymysql") from exc
    cfg = _cfg()
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        charset=cfg["charset"],
        autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
    )


@contextmanager
def transaction() -> Generator[Any, None, None]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def execute(sql: str, params: Optional[Tuple | Dict] = None) -> int:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return int(cur.rowcount)


def execute_returning_id(sql: str, params: Optional[Tuple | Dict] = None) -> int:
    """INSERT 后返回 lastrowid；ON DUPLICATE 时可能为 0。"""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return int(cur.lastrowid or 0)


def fetch_one(sql: str, params: Optional[Tuple | Dict] = None) -> Optional[Dict[str, Any]]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            row = cur.fetchone()
            return dict(row) if row else None


def fetch_all(sql: str, params: Optional[Tuple | Dict] = None) -> List[Dict[str, Any]]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return [dict(r) for r in cur.fetchall()]


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)
