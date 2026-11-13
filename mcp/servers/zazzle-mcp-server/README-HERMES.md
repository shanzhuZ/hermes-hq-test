# Zazzle MCP Server for Hermes

Zazzle 平台商品搜索、详情深度解析与卖家店铺数据采集 MCP 服务。基于 curl_cffi Chrome TLS/HTTP2 指纹模拟绕过 Zazzle CDN 的 403 拦截与 "Robot or human?" 校验，内置自动图片下载与格式化 JSON 本地存储功能，无需任何 API Key。

## 问答示例
帮我在 Zazzle 搜索 xi jinping 的商品，获取前 5 个商品详细信息与卖家详细信息，并存储为本地 json，图片下载到本地

## 工具列表

1. `search_zazzle`
   - 关键词搜索 Zazzle 商品（T恤、马克杯、贴纸、海报、卡片等全品类）。
   - 优先从页面内嵌的 `products` JSON 数组提取结构化数据，单页可拿到 60 条完整记录（含产品ID、标题、品类、价格、折扣信息、店铺 Handle 与店铺主页），解析失败时自动降级为 DOM 解析。
   - 支持分页（`pg` 参数）、排序、品类筛选，以及一键保存 JSON 与批量下载预览图。

2. `get_zazzle_product_details`
   - 获取单个商品详情，从 JSON-LD（Product + BreadcrumbList）解析标题、描述、价格、货币、分类面包屑与卖家品牌信息。
   - 从内嵌 JS 数据补充款式名、部门、创建时间、浏览量、可选款式、颜色与尺寸列表，并从 `attributeDescription` 抽取卖点条目。
   - 采集全部高清渲染图（rlv.zcache.com），下载时自动附加 Referer 并过滤 1KB 以下的占位图。

3. `get_zazzle_store_info`
   - 查询卖家店铺主页、Profile ID、店铺简介、Banner 与头像图，以及在售商品列表。
   - 优先请求 `/store/{handle}/products` 子页（商品数量最全），页面无内嵌数组时走 DOM 解析兜底。
   - 支持分页与批量商品图下载。

## 本地存储

JSON 与图片默认落在 `ZAZZLE_DATA_DIR`（默认 `D:/hermes-xw/mcp/data/zazzle`）下：

- `json/search_{关键词}_p{页码}_{时间戳}.json`
- `json/product_{产品ID}_{时间戳}.json`
- `json/artist_{店铺Handle}_p{页码}_{时间戳}.json`
- `images/...` 对应同名子目录

调用工具时也可通过 `save_dir` 参数指定自定义目录。

## 配置与集成

已在 `config.yaml` 与 `mcp/mcp_servers.yaml` 中注册：

```yaml
  zazzle:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-xw/mcp/servers/zazzle-mcp-server/server.py
    env:
      ZAZZLE_DATA_DIR: D:/hermes-xw/mcp/data/zazzle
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
        - search_zazzle
        - get_zazzle_product_details
        - get_zazzle_store_info
```

## 依赖安装

```bash
pip install -r requirements.txt
```
