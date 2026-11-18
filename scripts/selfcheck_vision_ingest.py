# -*- coding: utf-8 -*-
"""自检：OCR / image-analysis → display_records + collect_images（本地原图）。"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"

# 自检用 1x1 PNG
_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f"
    b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _load():
    pkg = types.ModuleType("xw_ingest")
    pkg.__path__ = [str(PLUGIN)]
    sys.modules["xw_ingest"] = pkg

    def _load_mod(name: str, file: str, package: str = "xw_ingest"):
        spec = importlib.util.spec_from_file_location(f"{package}.{name}", PLUGIN / file)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{package}.{name}"] = mod
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    db = _load_mod("db", "db.py")
    setattr(pkg, "db", db)
    _load_mod("display", "display.py")
    setattr(pkg, "display", sys.modules["xw_ingest.display"])

    img_pkg = types.ModuleType("xw_ingest.image")
    img_pkg.__path__ = [str(PLUGIN / "image")]
    sys.modules["xw_ingest.image"] = img_pkg
    pkg.image = img_pkg
    for name, file in [
        ("config", "image/config.py"),
        ("downloader", "image/downloader.py"),
        ("hbase_store", "image/hbase_store.py"),
        ("ingest", "image/ingest.py"),
    ]:
        spec = importlib.util.spec_from_file_location(
            f"xw_ingest.image.{name}", PLUGIN / file
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"xw_ingest.image.{name}"] = mod
        setattr(img_pkg, name, mod)
        mod.__package__ = "xw_ingest.image"
        assert spec.loader is not None
        spec.loader.exec_module(mod)

    # normalizers package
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
        spec = importlib.util.spec_from_file_location(
            f"xw_ingest.normalizers.{name}", PLUGIN / file
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"xw_ingest.normalizers.{name}"] = mod
        setattr(norm_pkg, name, mod)
        mod.__package__ = "xw_ingest.normalizers"
        assert spec.loader is not None
        spec.loader.exec_module(mod)

    store_path = PLUGIN / "store.py"
    src = store_path.read_text(encoding="utf-8")
    src = src.replace("from . import db", "from xw_ingest import db")
    src = src.replace("from . import display", "from xw_ingest import display")
    src = src.replace("from .image import", "from xw_ingest.image import")
    src = src.replace(
        "from .tag_dimensions import", "from xw_ingest.tag_dimensions import"
    )
    store = types.ModuleType("xw_ingest.store")
    sys.modules["xw_ingest.store"] = store
    pkg.store = store
    exec(compile(src, str(store_path), "exec"), store.__dict__)
    return db, store, norm_pkg, img_pkg


def main() -> int:
    db, store, norm, img = _load()
    registry = norm.registry
    vision = norm.vision

    # unit: analyze_image → display + images
    ctx = {
        "task_id": "t_demo",
        "tool_call_id": "tc_vision_1",
        "tool_output_id": 1,
        "tool_args": {
            "image_path_or_url": "https://pbs.twimg.com/profile_images/demo.jpg",
            "prompt": "compare avatar",
        },
    }
    out = vision.normalize_analyze_image(
        {"success": True, "content": "同一人，星舰发射图"}, ctx
    )
    assert out.get("display_records"), out
    assert out.get("images"), out
    rec = out["display_records"][0]
    assert rec["data_type"] == "image_analysis"
    assert rec["stream_type"] == "image"
    assert any(f.get("label") == "分析结果" for f in rec["fields"])
    assert out["images"][0].get("vision_text")

    hit = registry.resolve("mcp__image_analysis__analyze_image")
    assert hit is not None, "registry 应识别 image_analysis"
    hit2 = registry.resolve("mcp__ocr__perform_ocr")
    assert hit2 is not None, "registry 应识别 ocr"
    print("ok unit normalizer/registry")

    hermes = "selfcheck_vision_" + uuid.uuid4().hex[:12]
    task = store.ensure_active_task_for_session(
        hermes,
        skill_name="account-intelligence-expand",
        user_message="selfcheck vision ingest",
        title="selfcheck-vision",
    )
    assert task and task.get("task_id")
    tid = str(task["task_id"])
    store.submit_plan(
        tid,
        [
            {"phase_code": "streams", "phase_name": "图片流", "seq": 1},
            {"phase_code": "report", "phase_name": "成报", "seq": 2},
        ],
    )
    print("task_id=", tid)

    # 强制本地回退目录，避免污染默认路径；HBase 关闭
    import os

    local_dir = ROOT / "data" / "image_bytes_selfcheck"
    local_dir.mkdir(parents=True, exist_ok=True)
    os.environ["HERMES_HBASE_ENABLED"] = "0"
    os.environ["HERMES_IMAGE_LOCAL_DIR"] = str(local_dir)

    demo_url = "https://example.com/selfcheck_avatar.png"
    try:
        mapped = registry.dispatch(
            "mcp__image_analysis__analyze_image",
            {"success": True, "content": "头像与种子一致"},
            {
                "task_id": tid,
                "tool_call_id": "tc_v_" + uuid.uuid4().hex[:8],
                "tool_output_id": 99,
                "tool_args": {"image_path_or_url": demo_url},
            },
        )
        # 注入本地字节，避免外网下载
        assert mapped.get("images"), mapped
        mapped["images"][0]["content_bytes"] = _PNG_1X1
        mapped["images"][0]["mime_type"] = "image/png"

        stats = store.persist_normalized(tid, mapped, step_key="streams")
        assert stats.get("display", 0) >= 1, stats
        assert stats.get("images", 0) >= 1, stats
        assert stats.get("images_stored", 0) >= 1, stats

        row = db.fetch_one(
            """
            SELECT data_type, stream_type, record_title,
                   JSON_LENGTH(display_fields) AS nfields
            FROM collect_display_records
            WHERE task_id=%s AND data_type='image_analysis'
            ORDER BY id DESC LIMIT 1
            """,
            (tid,),
        )
        assert row and row.get("data_type") == "image_analysis", row
        assert row.get("stream_type") == "image", row
        print("ok persist display", row)

        img_row = db.fetch_one(
            """
            SELECT image_id, storage_status, analyze_status, hbase_row_key,
                   content_sha256, mime_type, vision_text, origin_url
            FROM collect_images
            WHERE task_id=%s
            ORDER BY created_at DESC LIMIT 1
            """,
            (tid,),
        )
        assert img_row, "collect_images 应有行"
        assert img_row.get("storage_status") == "stored", img_row
        assert img_row.get("analyze_status") == "completed", img_row
        assert img_row.get("hbase_row_key"), img_row
        assert img_row.get("vision_text"), img_row
        sha = hashlib.sha256(_PNG_1X1).hexdigest()
        assert img_row.get("content_sha256") == sha, img_row
        local_bin = local_dir / (str(img_row["hbase_row_key"]).replace(":", "_") + ".bin")
        assert local_bin.is_file(), f"本地原图缺失: {local_bin}"
        print("ok persist collect_images", img_row.get("image_id"), img_row.get("hbase_row_key"))
        print("ALL PASSED")
        return 0
    finally:
        for table in (
            "collect_display_records",
            "collect_images",
            "xw_task_phase",
            "xw_chat_message",
        ):
            try:
                db.execute(f"DELETE FROM {table} WHERE task_id=%s", (tid,))
            except Exception:
                pass
        try:
            db.execute("DELETE FROM xw_chat_task WHERE task_id=%s", (tid,))
        except Exception:
            pass
        try:
            db.execute(
                "DELETE FROM xw_chat_session WHERE hermes_session_id=%s", (hermes,)
            )
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
