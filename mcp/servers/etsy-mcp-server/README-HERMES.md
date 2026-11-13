# Etsy MCP（Hermes 接入说明）

上游：[administrativetrick/etsy-mcp-server](https://github.com/administrativetrick/etsy-mcp-server)

通过 Etsy **Open API v3** 提供全网商品搜索、商品详情（关联店铺/图片/用户/变体）、店铺查询、店铺商品与店铺买家评价。stdio 接入 Hermes。

## 前置

1. 访问 [Etsy Developers](https://www.etsy.com/developers/your-apps) 登录并注册应用创建 App
2. 复制生成的 **Keystring**（即 API Key）
3. 在根目录 `D:\hermes-xw\.env` 填写：

```env
ETSY_API_KEY=your_keystring_here
```

无需 OAuth 2.0 授权即可进行全网公开商品与店铺的只读检索。

## 构建与运行

已安装依赖并编译生成 `build/index.js`。若修改代码需重新编译：

```powershell
cd D:\hermes-xw\mcp\servers\etsy-mcp-server
npm run build
```

## Hermes 配置

`config.yaml` → `mcp_servers.etsy`（已写入）。改配置后重启 Gateway，或会话内 `/reload-mcp`。

## Hermes 工具名

| MCP tool | Hermes 工具名 | 说明 |
|----------|----------------|------|
| `search_listings` | `mcp_etsy_search_listings` | 关键词搜索商品列表（支持价格过滤、分页、排序） |
| `get_listing_details` | `mcp_etsy_get_listing_details` | 详情查询（`includes: ["Shop", "Images", "User", "Inventory"]` 可级联获取卖家与店铺信息） |
| `get_shop_by_name` | `mcp_etsy_get_shop_by_name` | 通过店铺名称查询店铺基本信息 |
| `get_shop_listings` | `mcp_etsy_get_shop_listings` | 获取指定店铺下的所有在售商品 |
| `search_shops` | `mcp_etsy_search_shops` | 搜索 Etsy 店铺 |
| `get_trending_listings` | `mcp_etsy_get_trending_listings` | 获取 Etsy 当前热门商品 |
| `get_shop_reviews` | `mcp_etsy_get_shop_reviews` | 获取指定店铺的买家评价与打分 |

## 测试运行

在 PowerShell 中验证启动（缺少 Key 时会有提示）：

```powershell
$env:ETSY_API_KEY="test"
& "C:/nvm4w/nodejs/node.exe" "D:/hermes-xw/mcp/servers/etsy-mcp-server/build/index.js"
```
