# -*- coding: utf-8 -*-
"""图片下载 / HBase 配置（读 HERMES_*，缺省时由 db._load_dotenv_once 补齐）。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

from .. import db


def _hermes_home() -> Path:
    val = (os.environ.get("HERMES_HOME") or "").strip()
    if val:
        return Path(val).resolve()
    # plugins/xw-ingest/image → 仓库根
    return Path(__file__).resolve().parents[3]


def hbase_config() -> Dict[str, Any]:
    """
    Python 写：HTTP insertHbaseData；失败或关闭时落本地。
    Java 读：ZK（本模块不连 ZK）。
    """
    db._load_dotenv_once()
    enabled = (os.environ.get("HERMES_HBASE_ENABLED") or "0").strip().lower()
    return {
        "enabled": enabled not in {"0", "false", "no", "off"},
        "insert_url": (
            os.environ.get("HERMES_HBASE_INSERT_URL")
            or "http://47.110.83.229:6666/insertHbaseData"
        ).strip(),
        "table": (
            os.environ.get("HERMES_HBASE_IMAGE_TABLE") or "collect_image_bytes"
        ).strip()
        or "collect_image_bytes",
        "column_family": (
            os.environ.get("HERMES_HBASE_COLUMN_FAMILY") or "info"
        ).strip()
        or "info",
        "timeout_ms": int(os.environ.get("HERMES_HBASE_TIMEOUT_MS") or "8000"),
        "connect_timeout_sec": float(
            os.environ.get("HERMES_HBASE_CONNECT_TIMEOUT_SEC") or "3"
        ),
        "zk": (os.environ.get("HERMES_HBASE_ZK") or "192.168.3.171").strip(),
        "zk_port": int(os.environ.get("HERMES_HBASE_ZK_PORT") or "2181"),
        "local_fallback_dir": os.environ.get(
            "HERMES_IMAGE_LOCAL_DIR",
            str(_hermes_home() / "data" / "image_bytes"),
        ),
    }


def download_config() -> Dict[str, Any]:
    db._load_dotenv_once()
    return {
        "connect_timeout": float(os.environ.get("HERMES_IMAGE_CONNECT_TIMEOUT") or "10"),
        "read_timeout": float(os.environ.get("HERMES_IMAGE_READ_TIMEOUT") or "60"),
        "max_bytes": int(
            os.environ.get("HERMES_IMAGE_MAX_BYTES") or str(20 * 1024 * 1024)
        ),
        "max_retries": int(os.environ.get("HERMES_IMAGE_MAX_RETRIES") or "3"),
        "user_agent": os.environ.get(
            "HERMES_IMAGE_USER_AGENT",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        ),
    }
