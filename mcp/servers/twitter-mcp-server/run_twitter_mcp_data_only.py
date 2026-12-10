#!/usr/bin/env python3
"""Linux 部署入口：与 run_twitter_mcp.py 相同（cookie + 代理，无 persona 工具）。"""
from __future__ import annotations

import sys
from pathlib import Path

# 保证同目录 run_twitter_mcp.py 可被 import
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_twitter_mcp import main  # noqa: E402

if __name__ == "__main__":
    main()
