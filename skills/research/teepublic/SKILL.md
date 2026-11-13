---
name: teepublic
description: TeePublic 平台商品/卖家调研：搜索商品、抓商品详情与卖家（艺术家）详情、图片批量下载、JSON 落盘。基于 MCP teepublic 工具集。
---

# TeePublic 平台调研（MCP 工具）

## 触发条件
用户要求搜索 TeePublic 商品/衣服/T 恤/卫衣等、获取前 N 个商品的详细信息、卖家（艺术家）店铺信息、把图片下载到本地、存为本地 JSON。

## 工具链
- `mcp_teepublic_search_teepublic` — 搜索商品。参数：query、category（如 "t-shirts"）、sort_order（popular/trending/relevant/newest）、save_json、save_dir、download_images、max_download_images
- `mcp_teepublic_get_teepublic_product_details` — 商品详情（含描述、价格、品类、全部 mockup/preview 图 URL）。参数：product_url_or_id、save_json、download_images、save_dir
- `mcp_teepublic_get_teepublic_artist_info` — 卖家/艺术家店铺详情（头像、横幅、店铺 URL、作品列表）。参数：artist_name_or_url、save_json、download_images、max_download_images、save_dir

## 标准流程
1. 搜索：`search_teepublic(query=<关键词>, category="t-shirts", sort_order="popular", save_json=true, save_dir="D:\hermes-xw\data\teepublic_<query>")`
2. 去重取前 N：**搜索响应中每条商品记录出现 2 次**（第 2 次的 title/url/image_url 等字段全为 null），必须按 design_id 去重后再取前 N 个
3. 并行抓商品详情：对前 N 个商品并行调 `get_teepublic_product_details(download_images=true, save_json=true)`（每个商品默认下载 10 张 mockup/preview 图）
4. 抓卖家详情：**从商品详情响应的 `artist_slug` 字段构造店铺 URL**（`https://www.teepublic.com/user/<slug>`），并行调 `get_teepublic_artist_info(download_images=true, max_download_images=3~5)`
5. 验证落盘：用 `find` 检查 json/ 与 images/ 目录文件数
6. 生成汇总 JSON：写 `summary_topN_<query>.json`，把商品 + 卖家（头像/横幅/店铺链接/代表作）关联起来，每项标注 local_images_dir 与 detail_json 路径，方便用户一键查看

## 关键陷阱
1. **搜索结果的 artist_store_url 不可信**：搜索接口返回的 artist_store_url 有时是显示名（含空格，如 `https://www.teepublic.com/user/meowster catana by vincent trinidad art `），不是有效 slug，直接传给 get_teepublic_artist_info 会失败或取错店铺。**必须用商品详情页的 `artist_slug`**。实测映射例：
   - 显示名 "Meowster Catana by Vincent Trinidad Art" → slug `vincent021`
   - 显示名 "Hillary White Rabbit" → slug `wytrab8`
   - 显示名 "Steven Rhodes" → slug `stevenrhodes`
   - 显示名 "Snazzy Seagull" → slug `snazzy-seagull`
2. **搜索响应去重是必须步骤**：每条商品出现两次（第二次字段全 null），不去重会污染前 N 的选取。
3. **商品详情响应巨大**：total_images_found 可达 200+（不同颜色/款式 mockup 的 URL 全量返回），工具输出会被截断。不要依赖完整返回体——用返回的 `saved_json_path` 读本地 JSON。
4. **图片目录带时间戳**：`images/product_<id>_<timestamp>/`、`images/artist_<slug>_<timestamp>/`，每次运行生成新目录，不会覆盖旧数据。
5. save_dir 下 MCP 工具自动建 `json/` 与 `images/` 两个子目录，勿手动重建。
6. 商品价格在搜索页与详情页可能不一致（搜索 23.0 vs 详情 24.0），以详情页为准。

## 验证
- `json/` 应有 1 个 search + N 个 product + N 个 artist JSON 文件
- `images/` 下每个 `product_<id>_*/` 约 10 张图、每个 `artist_<slug>_*/` 有 max_download_images 张
- 汇总 JSON 每项含 local_images_dir 与 detail_json 绝对路径

## 参考
- `references/response-fields.md` — 搜索/商品详情/卖家详情三类响应的字段清单与 JSON 结构要点
