# eBay Browse MCP（Hermes 接入说明）

上游：[capitansuat/ebay-browse-mcp](https://github.com/capitansuat/ebay-browse-mcp)

通过 eBay **Browse API** 提供关键词搜索与商品详情（含卖家反馈信息）。stdio 接入 Hermes。

## 前置

1. 在 [eBay Developer](https://developer.ebay.com/my/keys) 创建 Application Keyset
2. 在 Keyset 上启用 OAuth（client credentials）
3. 根目录 `.env` 填写：

```env
EBAY_CLIENT_ID=...
EBAY_CLIENT_SECRET=...
EBAY_MARKETPLACE=EBAY_US
EBAY_ENV=production
```

说明：

- `sandbox`：假数据，仅验证 OAuth；生产 Keyset 前缀多为 `PRD-`，沙箱多为 `SBX-`，勿混用
- `production`：真实商品；需满足 eBay marketplace account deletion 通知要求，或申请豁免
- 常用 marketplace：`EBAY_US` / `EBAY_GB` / `EBAY_DE` 等

依赖已用本机 `D:/environment/python/python.exe` 安装（`mcp` / `requests` / `python-dotenv`）。

## Hermes 配置

`config.yaml` → `mcp_servers.ebay_browse`（已写入）。改配置后重启 Gateway，或会话内 `/reload-mcp`。

## Hermes 工具名

| MCP tool | Hermes 工具名 |
|----------|----------------|
| `search_ebay` | `mcp_ebay_browse_search_ebay` |
| `get_item_details` | `mcp_ebay_browse_get_item_details` |

典型链路：先 `search_ebay` 拿 `item_id`，再 `get_item_details` 拿完整描述 / 卖家 / 运费 / 退货政策。

## 本地冒烟（不经 Hermes）

```powershell
cd D:\hermes-xw\mcp\servers\ebay-browse-mcp
# 也可只填本目录 .env；Hermes 优先用根目录 .env 注入的环境变量
D:\environment\python\python.exe ebay_client.py "iphone 15"
```

## 直连测试 MCP server

```powershell
$env:EBAY_CLIENT_ID="..."
$env:EBAY_CLIENT_SECRET="..."
$env:EBAY_MARKETPLACE="EBAY_US"
$env:EBAY_ENV="production"
D:\environment\python\python.exe D:\hermes-xw\mcp\servers\ebay-browse-mcp\server.py
```
