# -*- coding: utf-8 -*-
"""自检：display 兜底过滤 + maigret/vision 映射路径（尽量不依赖 MySQL）。"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"


def _load():
    pkg = types.ModuleType("xw_ingest")
    pkg.__path__ = [str(PLUGIN)]
    sys.modules["xw_ingest"] = pkg

    def _load_mod(name: str, file: str, package: str = "xw_ingest"):
        path = PLUGIN / file
        spec = importlib.util.spec_from_file_location(f"{package}.{name}", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{package}.{name}"] = mod
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    display = _load_mod("display", "display.py")
    setattr(pkg, "display", display)

    norm_pkg = types.ModuleType("xw_ingest.normalizers")
    norm_pkg.__path__ = [str(PLUGIN / "normalizers")]
    sys.modules["xw_ingest.normalizers"] = norm_pkg
    pkg.normalizers = norm_pkg

    for name, file in [
        ("base", "normalizers/base.py"),
        ("vision", "normalizers/vision.py"),
        ("twitter", "normalizers/twitter.py"),
        ("youtube", "normalizers/youtube.py"),
        ("weibo", "normalizers/weibo.py"),
        ("maigret", "normalizers/maigret.py"),
        ("web_search", "normalizers/web_search.py"),
        ("firecrawl", "normalizers/firecrawl.py"),
        ("sites", "normalizers/sites.py"),
        ("registry", "normalizers/registry.py"),
    ]:
        mod = _load_mod(name, file, package="xw_ingest.normalizers")
        setattr(norm_pkg, name, mod)
        mod.__package__ = "xw_ingest.normalizers"

    return display, sys.modules["xw_ingest.normalizers.registry"], sys.modules[
        "xw_ingest.normalizers.maigret"
    ], sys.modules["xw_ingest.normalizers.vision"], sys.modules["xw_ingest.normalizers.base"]


def main() -> int:
    display, registry, maigret, vision, base = _load()
    failed = 0

    def check(cond: bool, msg: str) -> None:
        nonlocal failed
        if cond:
            print("ok", msg)
        else:
            failed += 1
            print("FAIL", msg)

    # 1) 噪声工具禁止兜底
    for tn in (
        "tool_search",
        "tool_describe",
        "skill_view",
        "xw_set_skill",
        "xw_submit_plan",
        "xw_submit_display_records",
        "terminal",
        "read_file",
    ):
        check(
            display.should_write_display_fallback(tn) is False,
            f"skip fallback: {tn}",
        )
        recs = display.build_tool_fallback_records(
            tn,
            {},
            {"name": tn, "description": "Args: foo — 说明书"},
            tool_call_id="tc1",
        )
        check(recs == [], f"fallback empty for {tn}")

    # 2) schema 结果过滤（即使工具名看起来像业务）
    schema = {
        "name": "mcp__ocr__perform_ocr",
        "description": "Perform OCR on the provided input.\n\nArgs:\n    input_data: File path",
        "source": "mcp",
    }
    check(display.looks_like_tool_schema(schema) is True, "looks_like_tool_schema ocr doc")
    # 允许兜底的未知工具 + schema → 仍应空
    recs = display.build_tool_fallback_records(
        "some_unknown_helper", {}, schema, tool_call_id="tc2"
    )
    check(recs == [], "schema blocked even for unknown tool")

    # 3) tool_search 信封
    search = {
        "query": "apify",
        "total_available": 10,
        "matches": [{"name": "mcp__apify__x", "description": "x"}],
    }
    check(display.looks_like_tool_schema(search) is True, "tool_search envelope")

    # 4) 已注册工具：resolve 命中，钩子侧应禁兜底
    for tn in (
        "mcp__ocr__perform_ocr",
        "mcp__image_analysis__analyze_image",
        "mcp__maigret__collect_accounts",
        "vision_analyze",
        "mcp_twitter_get_user_info",
    ):
        check(registry.resolve(tn) is not None, f"resolve {tn}")

    # 5) OCR schema → empty；真实 OCR → 有卡
    ctx = {"task_id": "t1", "tool_call_id": "tc", "tool_args": {}}
    empty = vision.normalize_ocr(schema, ctx)
    check(not empty.get("display_records"), "ocr schema → no display")

    good_ocr = vision.normalize_ocr(
        {"ocr_text": "HELLO"},
        {**ctx, "tool_args": {"input_data": "https://example.com/a.jpg", "language": "eng"}},
    )
    check(len(good_ocr.get("display_records") or []) == 1, "ocr real text → display")

    # 6) vision_analyze 原生信封跳过；真实 analysis 写入
    native = [
        {
            "type": "text",
            "text": "Image loaded into your context — you can see it natively now. Use your built-in vision to answer the user.\n\nQuestion: 描述头像",
        }
    ]
    out_n = vision.normalize_vision_analyze(
        native, {**ctx, "tool_args": {"image_url": "https://example.com/a.jpg"}}
    )
    check(not out_n.get("display_records"), "vision_analyze native envelope skip")

    out_a = vision.normalize_vision_analyze(
        {"success": True, "analysis": "男性，短发，侧脸"},
        {**ctx, "tool_args": {"image_url": "https://example.com/a.jpg"}},
    )
    check(len(out_a.get("display_records") or []) == 1, "vision_analyze analysis → display")

    # 7) maigret accounts → candidates；双层 result unwrap
    payload = {
        "username": "elonmusk",
        "summary": {
            "found_count": 2,
            "accounts": [
                {"sitename": "Twitter", "url": "https://twitter.com/elonmusk"},
                {"sitename": "GitHub", "url": "https://github.com/elonmusk", "username": "elonmusk"},
            ],
        },
    }
    wrapped = {"result": json_dumps(payload)}
    unwrapped = base.unwrap_tool_payload(wrapped)
    check(isinstance(unwrapped, dict) and "summary" in unwrapped, "unwrap one level")

    double = {"result": json_dumps({"result": json_dumps(payload)})}
    unwrapped2 = base.unwrap_tool_payload(double)
    check(isinstance(unwrapped2, dict) and "summary" in unwrapped2, "unwrap nested result")

    mapped = maigret.normalize_candidates(unwrapped2, {"task_id": "t1", "tool_call_id": "tc"})
    check(len(mapped.get("candidates") or []) >= 2, "maigret → candidates")

    # 8) 合法兜底仍可用（未知工具 + 正常网页结果）
    check(display.should_write_display_fallback("custom_scraper") is True, "allow unknown tool")
    ok_recs = display.build_tool_fallback_records(
        "custom_scraper",
        {"url": "https://example.com/x"},
        {"title": "Hello", "markdown": "world body"},
        tool_call_id="tc3",
    )
    check(len(ok_recs) >= 1, "legitimate fallback still works")

    if failed:
        print(f"FAILED {failed}")
        return 1
    print("ALL PASSED")
    return 0


def json_dumps(obj) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False)


if __name__ == "__main__":
    raise SystemExit(main())
