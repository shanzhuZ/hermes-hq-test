# -*- coding: utf-8 -*-
"""从 mcp/mcp_servers.yaml 生成 Linux 用 mcp/mcp_servers.yaml.linux。"""
from pathlib import Path
import re

ROOT = "/opt/hermes-hq-test"
PYBIN = ROOT + "/.venv/bin/python"
NODE = "/opt/node-v22.1.0-linux-x64/bin/node"
NPX = "/opt/node-v22.1.0-linux-x64/bin/npx"

src_path = Path(__file__).resolve().parents[1] / "mcp" / "mcp_servers.yaml"
text = src_path.read_text(encoding="utf-8")

repls = [
    ("D:/hermes-xw", ROOT),
    ("D:\\hermes-xw", ROOT),
    ("D:/hermes-hq-test", ROOT),
    ("D:\\hermes-hq-test", ROOT),
    ("D:/environment/python/python.exe", PYBIN),
    ("D:/environment/python/Scripts/mcp-server-weibo.exe", PYBIN),
    ("D:/environment/python/Scripts/weixin_search_mcp.exe", PYBIN),
    ("D:/environment/python/Scripts/world-intel-mcp.exe", PYBIN),
    ("C:/nvm4w/nodejs/node.exe", NODE),
    (
        "C:/Users/zhr/.config/twitter-mcp/cookies.json",
        ROOT + "/.config/twitter-mcp/cookies.json",
    ),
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

for name in ("weibo", "weixin_search", "weixin_read", "walmart", "world_intel"):
    text = re.sub(
        r"(  " + name + r":\n    enabled: )true",
        r"\1false",
        text,
        count=1,
    )

header = "# Linux MCP fragment for hermes-hq-test（由 mcp_servers.yaml 转换）\n"
out = src_path.parent / "mcp_servers.yaml.linux"
out.write_text(header + text, encoding="utf-8")
body = out.read_text(encoding="utf-8")
print("wrote", out, "bytes", out.stat().st_size)
for pat in ("D:/", "C:/", ".cmd", ".exe", "supports_parallel_tool_calls: false"):
    print("  remain %r: %d" % (pat, body.count(pat)))
