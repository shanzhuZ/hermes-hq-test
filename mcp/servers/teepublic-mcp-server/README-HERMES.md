# TeePublic MCP Server for Hermes

TeePublic 平台商品搜索、详情深度解析与卖家/艺术家数据采集 MCP 服务。采用 TLS/HTTP2 指纹抗反爬技术绕过 Cloudflare 盾，并内置自动图片下载与格式化 JSON 本地存储功能。

## 问答示例
帮我在 TeePublic 搜索 retro cat 的衣服，获取前5个商品详细信息与卖家详细信息,并存储为本地json，图片下载到本地

## 工具列表

1. `search_teepublic`
   - 搜索 TeePublic 上的商品（T恤、贴纸、马克杯、卫衣、海报等）。
   - 支持关键词、品类筛选、分页与排序。
   - 支持一键将搜索结果保存为结构化 JSON 和自动批量下载预览图片。

2. `get_teepublic_product_details`
   - 获取单个商品详情，包含商品标题、设计ID、定价、详细描述、品类标签、设计师信息。
   - 解析商品全套高清款式预览图与多角度图片（Mockup & Preview）。
   - 支持一键保存详情 JSON 及自动下载商品图片。

3. `get_teepublic_artist_info`
   - 查询艺术家/卖家店铺主页、头像、Banner 及所有在售设计作品列表。
   - 支持分页获取与批量作品图下载。

## 配置与集成

已在 `config.yaml` 与 `mcp/mcp_servers.yaml` 中注册：

```yaml
  teepublic:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-xw/mcp/servers/teepublic-mcp-server/server.py
    env:
      TEEPUBLIC_DATA_DIR: D:/hermes-xw/mcp/data/teepublic
      HTTP_PROXY: ${HTTP_PROXY}
      HTTPS_PROXY: ${HTTPS_PROXY}
      ALL_PROXY: ${HTTPS_PROXY}
      PYTHONUTF8: "1"
      PYTHONIOENCODING: "utf-8"
      FASTMCP_SHOW_SERVER_BANNER: "false"
    supports_parallel_tool_calls: true
    timeout: 180
    connect_timeout: 60
    tools:
      include:
        - search_teepublic
        - get_teepublic_product_details
        - get_teepublic_artist_info
```
