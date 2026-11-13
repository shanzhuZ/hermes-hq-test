# Redbubble MCP（Hermes 接入说明）

基于 Python `requests` + `BeautifulSoup` + `FastMCP` 开发的 **Redbubble 原生商品采集 MCP Server**。

支持免 Key 采集商品列表、商品详情与卖家主页，并**原生支持自动下载图片至本地与格式化 JSON 存储**。

## 问答示例
请在 Redbubble 上搜索 xijinping ，获取前 10 个商品的详细信息和卖家店铺信息，并下载获取到的图片，导出json数据到本地

## 功能特性

- **免 Key 免审核**：直接通过 Next.js `__NEXT_DATA__` 与 `application/ld+json` 毫秒级提取。
- **自动下载图片**：可配置自动下载商品封面图、详情高清图或创作者代表作图片。
- **格式化 JSON 存储**：可直接将爬取的结果结构化写入本地 JSON 文件，便于后续二次分析。
- **路径可配置**：支持环境变量 `REDBUBBLE_DATA_DIR` 或每次调用时通过 `save_dir` 动态指定。

## Hermes 工具与参数

### 1. `mcp_redbubble_search_redbubble` (关键词搜索)
* `query` (string, 必填): 搜索关键词，例如 `"cyberpunk cat"`
* `page` (int, 选填): 页码，默认 `1`
* `sort_order` (string, 选填): `"trending"` / `"recent"` / `"most-relevant"`
* `category` (string, 选填): 品类过滤，例如 `"stickers"` / `"t-shirts"` / `"mugs"`
* `save_json` (bool, 选填): 是否存储为本地 JSON 文件（默认 `false`）
* `download_images` (bool, 选填): 是否自动下载商品预览图到本地（默认 `false`）
* `max_download_images` (int, 选填): 最大下载图片数量（默认 `10`，`0` 为全部）
* `save_dir` (string, 选填): 自定义存储路径（默认 `D:/hermes-xw/mcp/data/redbubble`）

### 2. `mcp_redbubble_get_product_details` (商品详情)
* `url_or_work_id` (string, 必填): 商品详情页 URL 或 workId
* `save_json` (bool, 选填): 是否存储详情 JSON（默认 `false`）
* `download_images` (bool, 选填): 是否下载高清商品图（默认 `false`）
* `save_dir` (string, 选填): 自定义存储路径

### 3. `mcp_redbubble_get_artist_info` (卖家/创作者信息)
* `artist_username` (string, 必填): 创作者用户名
* `save_json` (bool, 选填): 是否存储创作者数据 JSON（默认 `false`）
* `download_images` (bool, 选填): 是否下载代表作图片（默认 `false`）
* `save_dir` (string, 选填): 自定义存储路径

## 存储目录结构规范

```text
D:/hermes-xw/mcp/data/redbubble/
├── json/
│   ├── search_cyberpunk cat_p1_20260827_100149.json
│   ├── product_181674878_20260827_100152.json
│   └── artist_SETCreations_20260827_100154.json
└── images/
    ├── search_cyberpunk cat_20260827_100149/
    │   ├── 181674878_LILAC CYBERCAT.jpg
    │   └── ...
    ├── product_181674878_20260827_100152/
    │   └── product_181674878_1.jpg
    └── artist_SETCreations_20260827_100154/
        └── 172350328_INDIGENOUS WARRIOR.jpg
```

## 运行配置

在 `config.yaml` 中配置：

```yaml
  redbubble:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-xw/mcp/servers/redbubble-mcp-server/server.py
    env:
      REDBUBBLE_DATA_DIR: D:/hermes-xw/mcp/data/redbubble
      HTTP_PROXY: ${HTTP_PROXY}
      HTTPS_PROXY: ${HTTPS_PROXY}
      ALL_PROXY: ${HTTPS_PROXY}
      PYTHONUTF8: '1'
      PYTHONIOENCODING: utf-8
      FASTMCP_SHOW_SERVER_BANNER: 'false'
```
