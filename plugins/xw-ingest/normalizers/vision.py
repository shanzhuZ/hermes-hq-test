# -*- coding: utf-8 -*-
"""OCR / image-analysis MCP → collect_display_records（图片流分析结果）。"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional

from .base import empty_result, first_str


def _clip(text: Optional[str], n: int = 4000) -> str:
    s = (text or "").strip()
    if len(s) <= n:
        return s
    return s[: n - 1] + "…"


def _image_url(args: Dict[str, Any], raw: Any) -> str:
    input_data = args.get("input_data")
    input_url = (
        input_data
        if isinstance(input_data, str) and input_data.startswith("http")
        else None
    )
    url = first_str(
        args.get("image_path_or_url"),
        args.get("image_url"),
        args.get("url"),
        input_url,
        args.get("path"),
    )
    if url:
        return url
    if isinstance(raw, dict):
        return first_str(raw.get("image_url"), raw.get("url"), raw.get("source")) or ""
    return ""


def _looks_like_schema_or_envelope(text: str) -> bool:
    """工具说明书 / 原生视觉「仅塞图」信封，不当作分析结果。"""
    t = (text or "").strip()
    if not t:
        return True
    markers = (
        "Image loaded into your context",
        "you can see it natively",
        "Use your built-in vision",
        "Args:",
        "Perform OCR on the provided input",
        "input_data: File path",
        "通用单图多模态视觉分析工具",
    )
    return any(m in t for m in markers)


def _analysis_text(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        text = raw.strip()
        return "" if _looks_like_schema_or_envelope(text) else text
    # Hermes vision_analyze 原生信封：[{type:text,...},{type:image,...}]
    if isinstance(raw, list):
        parts = []
        for item in raw:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
            elif isinstance(item, str):
                parts.append(item)
        text = "\n".join(p for p in parts if p).strip()
        return "" if _looks_like_schema_or_envelope(text) else text
    if not isinstance(raw, dict):
        text = str(raw).strip()
        return "" if _looks_like_schema_or_envelope(text) else text
    # image-analysis analyze_image / vision_analyze JSON
    content = first_str(raw.get("content"), raw.get("analysis"), raw.get("text"))
    if content:
        return "" if _looks_like_schema_or_envelope(content) else content
    jd = raw.get("json_data")
    if isinstance(jd, dict):
        got = first_str(jd.get("summary"), jd.get("description"), jd.get("analysis")) or _clip(
            str(jd), 2000
        )
        return "" if _looks_like_schema_or_envelope(got) else got
    if isinstance(jd, str):
        return "" if _looks_like_schema_or_envelope(jd) else jd
    # OCR
    ocr = first_str(raw.get("ocr_text"), raw.get("data"), raw.get("result"))
    if ocr and not _looks_like_schema_or_envelope(ocr):
        return ocr
    # audit_china_sensitivity
    if raw.get("analysis_reason") or raw.get("visual_findings"):
        parts = []
        for k, lab in (
            ("risk_level", "风险"),
            ("sentiment", "情感"),
            ("is_china_related", "涉华"),
            ("is_leader_related", "涉领导人"),
            ("visual_findings", "视觉发现"),
            ("analysis_reason", "理由"),
        ):
            if k in raw and raw.get(k) is not None and raw.get(k) != "":
                parts.append(f"{lab}: {raw.get(k)}")
        if parts:
            return "\n".join(parts)
    if raw.get("success") is False:
        return first_str(raw.get("error"), raw.get("message")) or "分析失败"
    # 工具说明书 dict（name+description）直接丢弃
    if raw.get("description") and (
        raw.get("parameters") is not None
        or str(raw.get("name") or "").startswith("mcp__")
        or "Args:" in str(raw.get("description") or "")
    ):
        return ""
    clipped = _clip(str(raw), 2000)
    return "" if _looks_like_schema_or_envelope(clipped) else clipped


def _source_ref(ctx: Dict[str, Any], kind: str, url: str) -> str:
    tcid = first_str(ctx.get("tool_call_id"), ctx.get("tool_output_id")) or ""
    if tcid:
        return f"vision:{kind}:{tcid}"[:128]
    base = f"vision:{kind}:{url or 'nouurl'}"
    if len(base) <= 128:
        return base
    h = hashlib.sha1(base.encode("utf-8", errors="replace")).hexdigest()[:16]
    return (base[:100] + ":" + h)[:128]


def _one_record(
    ctx: Dict[str, Any],
    *,
    kind: str,
    kind_label: str,
    url: str,
    text: str,
    extra_fields: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    fields: List[Dict[str, str]] = []
    if url:
        fields.append({"label": "图片", "value": url})
    fields.append({"label": "分析类型", "value": kind_label})
    if text:
        fields.append({"label": "分析结果", "value": _clip(text, 4000)})
    if extra_fields:
        fields.extend(extra_fields)
    title_url = url if len(url) <= 48 else url[:48] + "…"
    return {
        "data_type": "image_analysis",
        "source_table": "tool_event",
        "source_ref": _source_ref(ctx, kind, url),
        "stream_type": "image",
        "record_title": f"{kind_label} · {title_url}" if title_url else kind_label,
        "fields": fields,
        "display_fields": fields,
        "platform": first_str((ctx.get("tool_args") or {}).get("platform")),
        "account_id": first_str(
            (ctx.get("tool_args") or {}).get("account_id"),
            (ctx.get("tool_args") or {}).get("account_handle"),
            ctx.get("account_id"),
        ),
    }


def _one_image_asset(
    ctx: Dict[str, Any],
    *,
    kind: str,
    url: str,
    text: str,
    raw: Any,
) -> Optional[Dict[str, Any]]:
    """供 persist 写入 collect_images + HBase。"""
    if not url and not text:
        return None
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    tid = ctx.get("tool_output_id")
    try:
        tool_output_id = int(tid) if tid is not None and str(tid).isdigit() else None
    except Exception:
        tool_output_id = None
    asset: Dict[str, Any] = {
        "origin_url": url or "",
        "source_type": first_str(args.get("source_type")) or "profile_avatar",
        "platform": first_str(args.get("platform")),
        "account_id": first_str(
            args.get("account_id"), args.get("account_handle"), ctx.get("account_id")
        ),
        "post_id": first_str(args.get("post_id"), args.get("content_id")),
        "tool_output_id": tool_output_id,
        "analysis_json": raw if isinstance(raw, (dict, list)) else {"text": text},
    }
    if kind.startswith("ocr"):
        asset["ocr_text"] = text
    else:
        asset["vision_text"] = text
    return asset


def normalize_analyze_image(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """mcp__image_analysis__analyze_image"""
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    url = _image_url(args, raw)
    text = _analysis_text(raw)
    # 说明书兜底：无分析文本且无图片 URL → 空；仅有 URL 也可记卡（等待人工看图）
    if not text and not url:
        return empty_result()
    if not text:
        # 无有效分析且疑似 schema 调用：不落空卡
        return empty_result()
    rec = _one_record(ctx, kind="vision", kind_label="Vision", url=url, text=text)
    out = empty_result()
    out["display_records"] = [rec]
    img = _one_image_asset(ctx, kind="vision", url=url, text=text, raw=raw)
    if img:
        out["images"] = [img]
    return out


def normalize_batch_analyze(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """mcp__image_analysis__batch_analyze_images"""
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    urls = args.get("image_paths_or_urls") or args.get("urls") or []
    if not isinstance(urls, list):
        urls = []
    items = raw if isinstance(raw, list) else (raw.get("results") if isinstance(raw, dict) else None)
    if not isinstance(items, list):
        items = []
    records: List[Dict[str, Any]] = []
    images: List[Dict[str, Any]] = []
    for i, item in enumerate(items):
        url = ""
        if i < len(urls):
            url = first_str(urls[i]) or ""
        if isinstance(item, dict):
            url = first_str(item.get("image_path_or_url"), item.get("url"), url) or url
            text = _analysis_text(item)
        else:
            text = str(item) if item is not None else ""
        if not text and not url:
            continue
        records.append(
            _one_record(ctx, kind=f"vision_batch_{i}", kind_label="Vision批量", url=url, text=text)
        )
        img = _one_image_asset(ctx, kind=f"vision_batch_{i}", url=url, text=text, raw=item)
        if img:
            images.append(img)
    out = empty_result()
    out["display_records"] = records
    out["images"] = images
    return out


def normalize_audit(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """mcp__image_analysis__audit_china_sensitivity"""
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    url = _image_url(args, raw)
    text = _analysis_text(raw)
    if not text:
        return empty_result()
    rec = _one_record(ctx, kind="audit", kind_label="Vision合规", url=url, text=text)
    out = empty_result()
    out["display_records"] = [rec]
    img = _one_image_asset(ctx, kind="audit", url=url, text=text, raw=raw)
    if img:
        out["images"] = [img]
    return out


def normalize_ocr(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """mcp__ocr__perform_ocr / image_to_data 等"""
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    url = _image_url(args, raw)
    # OCR 常见：input_data 为路径或 URL；结果为 text / data 结构
    text = _analysis_text(raw)
    if isinstance(raw, dict) and not text:
        data = raw.get("data")
        if isinstance(data, list):
            # pytesseract image_to_data 风格：拼文字
            parts = []
            for row in data:
                if isinstance(row, dict) and row.get("text"):
                    parts.append(str(row.get("text")))
                elif isinstance(row, str):
                    parts.append(row)
            text = " ".join(parts).strip()
        elif isinstance(data, str):
            text = data
        if text and _looks_like_schema_or_envelope(text):
            text = ""
    # 无有效 OCR 文本则不落卡（避免说明书/空结果污染；有真实文本才展示）
    if not text:
        return empty_result()
    lang = first_str(args.get("language"), args.get("lang"))
    extra = [{"label": "语言", "value": lang}] if lang else None
    rec = _one_record(
        ctx, kind="ocr", kind_label="OCR", url=url, text=text, extra_fields=extra
    )
    out = empty_result()
    out["display_records"] = [rec]
    img = _one_image_asset(ctx, kind="ocr", url=url, text=text, raw=raw)
    if img:
        out["images"] = [img]
    return out


def normalize_vision_analyze(raw: Any, ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Hermes 内置 vision_analyze：有真实分析文本才写 image_analysis；原生塞图信封跳过。"""
    args = ctx.get("tool_args") if isinstance(ctx.get("tool_args"), dict) else {}
    url = first_str(
        args.get("image_url"),
        args.get("image_path_or_url"),
        args.get("url"),
        _image_url(args, raw),
    )
    text = _analysis_text(raw)
    if not text:
        return empty_result()
    rec = _one_record(ctx, kind="vision_analyze", kind_label="Vision", url=url or "", text=text)
    out = empty_result()
    out["display_records"] = [rec]
    img = _one_image_asset(ctx, kind="vision_analyze", url=url or "", text=text, raw=raw)
    if img:
        out["images"] = [img]
    return out
