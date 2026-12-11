# -*- coding: utf-8 -*-
"""xw-ingest 用 ES HTTP 客户端（stdlib，不走代理）。

对齐 hermes-hq 登录 ES：HTTPS + Basic Auth + 信任自签证书。
优先读 CRUSTDATA_ES_*，未配置时回退到 ES_HOST / ES_USERNAME / ES_PASSWORD。
"""

from __future__ import annotations

import base64
import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Any, Dict, Optional
from urllib.parse import urljoin


def _truthy(v: str) -> bool:
    return (v or "").strip().lower() in ("1", "true", "yes", "y", "on")


def _cfg() -> Dict[str, Any]:
    host = (
        os.environ.get("CRUSTDATA_ES_HOST")
        or os.environ.get("ES_HOST")
        or ""
    ).strip()
    user = (
        os.environ.get("CRUSTDATA_ES_USERNAME")
        or os.environ.get("ES_USERNAME")
        or ""
    ).strip()
    password = (
        os.environ.get("CRUSTDATA_ES_PASSWORD")
        or os.environ.get("ES_PASSWORD")
        or ""
    ).strip()
    index = (
        os.environ.get("CRUSTDATA_LINKEDIN_RESUME_INDEX")
        or "hq_crustdata_linkedin_resume"
    ).strip()
    # 默认与 Java ElasticsearchConfig 一致：信任自签
    insecure = _truthy(
        os.environ.get("CRUSTDATA_ES_INSECURE_SSL")
        or os.environ.get("ES_INSECURE_SSL")
        or "1"
    )
    connect_timeout = int(
        os.environ.get("CRUSTDATA_ES_CONNECT_TIMEOUT")
        or os.environ.get("ES_CONNECT_TIMEOUT")
        or "10"
    )
    socket_timeout = int(
        os.environ.get("CRUSTDATA_ES_SOCKET_TIMEOUT")
        or os.environ.get("ES_SOCKET_TIMEOUT")
        or "60"
    )
    return {
        "host": host.rstrip("/"),
        "username": user,
        "password": password,
        "index": index,
        "insecure_ssl": insecure,
        "connect_timeout": connect_timeout,
        "socket_timeout": socket_timeout,
    }


def _build_opener(insecure_ssl: bool):
    """内网 ES 禁止走系统代理；HTTPS 自签证书可跳过校验。"""
    handlers = [urllib.request.ProxyHandler({})]
    if insecure_ssl:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def es_configured() -> bool:
    return bool(_cfg()["host"])


def _auth_header(cfg: Dict[str, Any]) -> Optional[str]:
    if cfg["username"] and cfg["password"]:
        token = base64.b64encode(
            f"{cfg['username']}:{cfg['password']}".encode("utf-8")
        ).decode("ascii")
        return f"Basic {token}"
    return None


def es_request(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    timeout: Optional[int] = None,
) -> Dict[str, Any]:
    """发送 ES HTTP 请求，返回 JSON。"""
    cfg = _cfg()
    if not cfg["host"]:
        raise RuntimeError(
            "未配置 ES：请设置 CRUSTDATA_ES_HOST（或 ES_HOST）后再入库"
        )
    url = urljoin(cfg["host"] + "/", path.lstrip("/"))
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    auth = _auth_header(cfg)
    if auth:
        headers["Authorization"] = auth
    req = urllib.request.Request(url, data=data, method=method.upper(), headers=headers)
    to = timeout if timeout is not None else max(cfg["connect_timeout"], cfg["socket_timeout"])
    opener = _build_opener(bool(cfg["insecure_ssl"]))
    try:
        with opener.open(req, timeout=to) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ES HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"ES 连接失败: {e.reason}") from e
    except OSError as e:
        raise RuntimeError(f"ES 网络错误: {e}") from e


def ping() -> Dict[str, Any]:
    """连通性探测：GET /"""
    return es_request("GET", "/", timeout=_cfg()["connect_timeout"])


def index_exists(index: Optional[str] = None) -> bool:
    cfg = _cfg()
    idx = (index or cfg["index"] or "hq_crustdata_linkedin_resume").strip()
    try:
        es_request("HEAD", idx, timeout=cfg["connect_timeout"])
        return True
    except RuntimeError as e:
        msg = str(e)
        if "HTTP 404" in msg:
            return False
        # HEAD 在部分环境下被包成其它错误时再 GET
        try:
            es_request("GET", idx, timeout=cfg["connect_timeout"])
            return True
        except RuntimeError as e2:
            if "HTTP 404" in str(e2):
                return False
            raise


def index_document(
    doc_id: str,
    document: Dict[str, Any],
    index: Optional[str] = None,
) -> Dict[str, Any]:
    """按 id upsert 文档（PUT /{index}/_doc/{id}）。"""
    cfg = _cfg()
    idx = (index or cfg["index"] or "hq_crustdata_linkedin_resume").strip()
    if not doc_id:
        raise ValueError("doc_id 为空")
    path = f"{idx}/_doc/{doc_id}"
    result = es_request("PUT", path, body=document)
    return {
        "index": idx,
        "id": doc_id,
        "result": result.get("result"),
        "shards": result.get("_shards"),
        "raw": result,
    }
