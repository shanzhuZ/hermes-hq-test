# -*- coding: utf-8 -*-
"""图片资产：下载 → HBase/本地 → collect_images（对齐 hermes-xa image_pipeline）。"""

from .ingest import (
    apply_analysis_for_url,
    discover_and_store_for_task,
    ensure_store_image,
    make_image_id,
)

__all__ = [
    "make_image_id",
    "ensure_store_image",
    "apply_analysis_for_url",
    "discover_and_store_for_task",
]
