# -*- coding: utf-8 -*-
"""
补跑任务图片资产：从 collect_profiles / collect_posts 发现 → 下载 → HBase/本地 → collect_images。

用法:
  python scripts/run_image_pipeline.py --task-id <taskId>
  python scripts/run_image_pipeline.py --task-id <taskId> --discover-only
  python scripts/run_image_pipeline.py --task-id <taskId> --retry-failed
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "xw-ingest"


def _load_store():
    pkg = types.ModuleType("xw_ingest")
    pkg.__path__ = [str(PLUGIN)]
    sys.modules["xw_ingest"] = pkg

    def load(name: str, rel: str):
        spec = importlib.util.spec_from_file_location(f"xw_ingest.{name}", PLUGIN / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"xw_ingest.{name}"] = mod
        setattr(pkg, name, mod)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    load("db", "db.py")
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
    return pkg


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="补跑 collect_images / HBase")
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--discover-only", action="store_true")
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--max-images", type=int, default=80)
    args = parser.parse_args(argv)

    pkg = _load_store()
    db = pkg.db
    ingest = pkg.image.ingest

    task = db.fetch_one(
        "SELECT task_id, skill_name FROM xw_chat_task WHERE task_id=%s LIMIT 1",
        (args.task_id,),
    )
    if not task:
        print("task not found:", args.task_id)
        return 1
    task_type = str(task.get("skill_name") or "")[:32] or None

    profiles = db.fetch_all(
        """
        SELECT platform, account_id, avatar_url, raw_json, extra_json
        FROM collect_profiles WHERE task_id=%s
        """,
        (args.task_id,),
    )
    posts = db.fetch_all(
        """
        SELECT platform, account_id, content_id, media_json, raw_json
        FROM collect_posts WHERE task_id=%s
        """,
        (args.task_id,),
    )

    candidates = []
    seen = set()
    for p in profiles:
        for c in ingest.discover_from_profile(args.task_id, p, task_type=task_type):
            if c["image_id"] not in seen:
                seen.add(c["image_id"])
                candidates.append(c)
    for p in posts:
        for c in ingest.discover_from_post(args.task_id, p, task_type=task_type):
            if c["image_id"] not in seen:
                seen.add(c["image_id"])
                candidates.append(c)

    print(
        "discovered=",
        len(candidates),
        "profiles=",
        len(profiles),
        "posts=",
        len(posts),
    )
    for item in candidates[: max(0, args.max_images)]:
        ingest.upsert_image_pending(item)

    if args.discover_only:
        print("discover-only done")
        return 0

    stored = failed = skipped = 0
    for item in candidates[: max(0, args.max_images)]:
        res = ingest.ensure_store_image(item, retry_failed=args.retry_failed)
        st = res.get("storage_status")
        if st == "stored":
            stored += 1
        elif st == "failed":
            failed += 1
        else:
            skipped += 1
    print("stored=", stored, "failed=", failed, "skipped=", skipped)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
