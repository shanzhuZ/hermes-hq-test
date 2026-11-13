# Etsy Crawler MCP Server (Etsy 原生爬虫采集 MCP)

本项目为 `hermes-xw` 的独立 Etsy 爬虫采集 MCP 服务。**无需等待官方 Etsy API 审核通过**，通过底层双模引擎（Playwright 浏览器自动化 + curl_cffi）直接实现 Etsy 平台商品搜索、商品详情提取、多款式超清大图批量下载及卖家店铺信息采集。

> **注**：原基于官方 OpenAPI v3 的 `mcp/servers/etsy-mcp-server` 依然保留在项目中。待官方审核通过后，可随时无缝切换。

---

## 提供的 MCP 工具

### 1. `search_etsy_crawler`
- **功能**：关键词搜索商品列表。
- **参数**：
  - `query` (str): 关键词，如 `"vintage cat t-shirt"`, `"handmade jewelry"`。
  - `page` (int): 页码。
  - `sort_on` (str): 排序方式（`score` / `created` / `price_asc` / `price_desc`）。
  - `save_json` (bool): 是否将搜索结果结构化保存为本地 JSON。
  - `download_images` (bool): 是否自动下载商品预览图。
  - `max_download_images` (int): 下载图片最大数。
  - `save_dir` (str): 自定义数据落盘目录。

### 2. `get_etsy_product_details_crawler`
- **功能**：获取单个商品的完整详情、全量描述、价格及全套多角度超清大图。
- **参数**：
  - `listing_url_or_id` (str): 商品链接或 Listing ID。
  - `save_json` (bool): 是否保存为本地 JSON。
  - `download_images` (bool): 是否自动下载该商品所有高清款式细节图。
  - `max_download_images` (int): 最大下载数。

### 3. `get_etsy_shop_info_crawler`
- **功能**：获取卖家/店铺主页信息（头像、横幅、店铺链接）及在售作品列表。
- **参数**：
  - `shop_name_or_url` (str): 店铺名称或 URL。
  - `page` (int): 页码。
  - `save_json` (bool): 是否保存为本地 JSON。
  - `download_images` (bool): 是否下载作品图片。

---

## Hermes 配置接入

### 1. 环境变量 (.env)
```bash
ETSY_DATA_DIR=D:/hermes-xw/mcp/data/etsy
HTTP_PROXY=http://127.0.0.1:7897
HTTPS_PROXY=http://127.0.0.1:7897
```

### 2. `config.yaml` / `mcp/mcp_servers.yaml`
```yaml
  etsy-crawler:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-xw/mcp/servers/etsy-crawler-mcp/server.py
    env:
      ETSY_DATA_DIR: D:/hermes-xw/mcp/data/etsy
      HTTP_PROXY: ${HTTP_PROXY}
      HTTPS_PROXY: ${HTTPS_PROXY}
      ALL_PROXY: ${HTTPS_PROXY}
      PYTHONUTF8: '1'
      PYTHONIOENCODING: utf-8
      FASTMCP_SHOW_SERVER_BANNER: 'false'
    supports_parallel_tool_calls: true
    timeout: 180
    connect_timeout: 60
    tools:
      include:
        - search_etsy_crawler
        - get_etsy_product_details_crawler
        - get_etsy_shop_info_crawler
```
