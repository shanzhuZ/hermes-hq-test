# Firecrawl Key 轮换代理

白嫖多把免费额度时用：本地反向代理遇到 **402 / 429**（额度用尽 / 限流）自动换下一把 Key 重试。  
**Hermes / firecrawl-mcp 不用改代码**，只改环境变量。

## 1. 准备 Key

任选其一：

```bash
# 方式 A：环境变量（逗号分隔）
set FIRECRAWL_API_KEYS=fc-key1,fc-key2,fc-key3

# 方式 B：文件
copy keys.example.txt keys.txt
# 编辑 keys.txt，每行一个 key
```

## 2. 启动代理

```bash
cd scripts/firecrawl-proxy
python proxy.py
# 默认监听 http://127.0.0.1:3010
```

健康检查：

```bash
curl http://127.0.0.1:3010/health
curl http://127.0.0.1:3010/status
```

## 3. 配置 Hermes（本仓库）

`.env`：

```env
FIRECRAWL_API_URL=http://127.0.0.1:3010
# 占位即可，真实 Key 由代理注入
FIRECRAWL_API_KEY=proxy
```

`config.yaml` / `mcp/mcp_servers.yaml` 的 firecrawl.env 需带上 `FIRECRAWL_API_URL`（已加）。

改完后**重启 Gateway / Hermes**，并保证代理进程常开。

## 4. 行为说明

| 上游状态 | 行为 |
|--|--|
| 402 | 当前 Key 冷却 1h（`FIRECRAWL_COOLDOWN_402`），换下一把重试 |
| 429 | 当前 Key 冷却 60s（`FIRECRAWL_COOLDOWN_429`），换下一把重试 |
| 其它 4xx/5xx | 原样返回，不轮换 |
| 全部 Key 冷却 | 用最早解禁的一把硬顶；仍失败则把最后一次上游响应返回 |

## 5. 可选环境变量

| 变量 | 默认 | 含义 |
|--|--|--|
| `FIRECRAWL_PROXY_PORT` | 3010 | 监听端口 |
| `FIRECRAWL_UPSTREAM` | `https://api.firecrawl.dev` | 官方 API |
| `FIRECRAWL_COOLDOWN_402` | 3600 | 402 冷却秒 |
| `FIRECRAWL_COOLDOWN_429` | 60 | 429 冷却秒 |
| `FIRECRAWL_KEYS_FILE` | 同目录 `keys.txt` | Key 文件 |

## 注意

- 代理只转发 HTTP API；MCP 进程仍由 Hermes 拉起，只是 API 指到本机。
- 公司代理环境：本脚本用 `requests`，会读系统 `HTTP_PROXY`/`HTTPS_PROXY` 访问上游。
- 不要把 `keys.txt` 提交进 git。
