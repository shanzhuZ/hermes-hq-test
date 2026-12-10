# -*- coding: utf-8 -*-
"""从仓库 config.yaml 生成 Linux 部署用 config.yaml.linux（无 hq hooks）。"""
from pathlib import Path
import re

ROOT = "/opt/hermes-hq-test"
PYBIN = ROOT + "/.venv/bin/python"
NODE = "/opt/node-v22.1.0-linux-x64/bin/node"
NPX = "/opt/node-v22.1.0-linux-x64/bin/npx"

src_path = Path(__file__).resolve().parents[1] / "config.yaml"
text = src_path.read_text(encoding="utf-8")

repls = [
    ("D:/hermes-xw", ROOT),
    ("D:\\hermes-xw", ROOT),
    ("D:/environment/python/python.exe", PYBIN),
    ("D:/environment/python/Scripts/mcp-server-weibo.exe", PYBIN),
    ("D:/environment/python/Scripts/weixin_search_mcp.exe", PYBIN),
    ("D:/environment/python/Scripts/world-intel-mcp.exe", PYBIN),
    ("C:/nvm4w/nodejs/node.exe", NODE),
    ("C:/Users/zhr/.config/twitter-mcp/cookies.json", ROOT + "/.config/twitter-mcp/cookies.json"),
    ("C:/Program Files/Tesseract-OCR/tesseract.exe", "/usr/bin/tesseract"),
    ("C:/Users/zhr/.url-md/bin;${PATH}", "${PATH}"),
]
for a, b in repls:
    text = text.replace(a, b)

text = text.replace(
    "command: D:/environment/node/node_cache/firecrawl-mcp.cmd\n    args: []",
    "command: " + NPX + "\n    args:\n      - -y\n      - firecrawl-mcp",
)
text = text.replace(
    "command: D:/environment/node/node_cache/actors-mcp-server.cmd\n    args:\n"
    "      - --actors\n"
    "      - headlessagent/facebook-profile-post-scraper,clockworks/tiktok-scraper,"
    "apify/instagram-scraper,vujeen/telegram-channel-scraper,knotless_cadence/github-profile-scraper",
    "command: " + NPX + "\n    args:\n"
    "      - -y\n"
    "      - '@apify/actors-mcp-server'\n"
    "      - --actors\n"
    "      - headlessagent/facebook-profile-post-scraper,clockworks/tiktok-scraper,"
    "apify/instagram-scraper,vujeen/telegram-channel-scraper,knotless_cadence/github-profile-scraper,"
    "harvestapi/linkedin-profile-scraper,harvestapi/linkedin-profile-posts",
)
text = text.replace(
    "command: D:/environment/node/node_cache/mcp-trends-hub.cmd\n    args: []",
    "command: " + NPX + "\n    args:\n      - -y\n      - mcp-trends-hub",
)
text = text.replace(
    "command: D:/environment/node/node_cache/reddit-mcp-buddy.cmd\n    args: []",
    "command: " + NPX + "\n    args:\n      - -y\n      - reddit-mcp-buddy",
)
text = text.replace(
    "command: D:/environment/node/node_cache/playwright-mcp.cmd\n    args:\n"
    "      - --timeout-navigation\n"
    "      - '300000'\n"
    "      - --timeout-action\n"
    "      - '120000'",
    "command: " + NPX + "\n    args:\n"
    "      - -y\n"
    "      - '@playwright/mcp'\n"
    "      - --timeout-navigation\n"
    "      - '300000'\n"
    "      - --timeout-action\n"
    "      - '120000'",
)

# Windows 专用 / 暂不在 Linux 启用
for name in ("weibo", "weixin_search", "weixin_read", "walmart", "world_intel"):
    text = re.sub(
        r"(  " + name + r":\n    enabled: )true",
        r"\1false",
        text,
        count=1,
    )

# twitter 用 data_only（服务端已验证可跑）
text = text.replace(
    ROOT + "/mcp/servers/twitter-mcp-server/run_twitter_mcp.py",
    ROOT + "/mcp/servers/twitter-mcp-server/run_twitter_mcp_data_only.py",
)

# twitter 代理写死：gateway 未加载 .env 时 ${HTTPS_PROXY} 为空会直连超时
text = text.replace(
    "      TWITTER_PROXY: ${HTTPS_PROXY}\n"
    "      TWITTER_PERSONA_TOOLS: '0'\n"
    "      HTTP_PROXY: ${HTTP_PROXY}\n"
    "      HTTPS_PROXY: ${HTTPS_PROXY}\n",
    "      TWITTER_PROXY: http://127.0.0.1:7897\n"
    "      TWITTER_PERSONA_TOOLS: '0'\n"
    "      HTTP_PROXY: http://127.0.0.1:7897\n"
    "      HTTPS_PROXY: http://127.0.0.1:7897\n",
)

# firecrawl 注释改为 3015
text = text.replace(
    "http://127.0.0.1:3010（见 scripts/firecrawl-proxy）",
    "http://127.0.0.1:3015（hq-test Key 轮换代理）",
)

# 去掉 hooks（若仓库以后加了）
text = re.sub(r"(?m)^hooks:\n(?:(?:[ \t]+.*\n)|(?:\n))*", "", text)

header = (
    "# hermes-hq-test Linux 运行配置（由仓库 config.yaml 转换，无 hq hooks/db_sink）\n"
    "# 部署路径: " + ROOT + "/var/hermes/config.yaml\n"
    "# FIRECRAWL_API_URL=http://127.0.0.1:3015\n"
    "# TWITTER_COOKIES=" + ROOT + "/.config/twitter-mcp/cookies.json\n"
    "# plugins: 仅 xw-ingest（勿从 hq 拷贝 hooks）\n"
    "\n"
)

out = src_path.parent / "config.yaml.linux"
out.write_text(header + text, encoding="utf-8")
print("wrote", out, "bytes", out.stat().st_size)
body = out.read_text(encoding="utf-8")
for pat in ("hooks:", "db_sink", "user_scanner", "pdl_person", "D:/", "C:/", ".cmd", ".exe"):
    print("  remain %r: %d" % (pat, body.count(pat)))
