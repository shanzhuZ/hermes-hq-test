# Etsy 数据采集 firecrawl 兜底配方

## 触发场景
etsy-crawler MCP 静默返回 0（良性词探活也 0）、官方 API key 无效、直连浏览器被 DataDome CAPTCHA 拦截。
本链路于 2026-08 验证：搜索 `xijinping` 成功提取 41 个结果、5 商品详情 + 5 店铺信息。

## 步骤 0：诊断（30 秒）
先用良性词 `vintage cat` 调 `search_etsy_crawler`：
- 良性词有结果 ⇒ 原关键词真无货，换关键词即可。
- 良性词也为 0 ⇒ 爬虫工具被反爬拦截，走下面兜底链路。**不要向用户报告"平台无此商品"**。

## 步骤 1：搜索页提取商品列表
`firecrawl_scrape`，**jsonOptions 必须是顶层参数**（塞进 url 参数会报 -32602 validation error）：
- url: `https://www.etsy.com/search?q={query}`
- formats: `["json"]`
- jsonOptions.prompt: 提取商品列表（title/url/price/seller/rating/reviews）
- jsonOptions.schema: `{products:[{title,url,price,seller,rating,reviews}], total_results_shown}`
- 注意：一页约返回 10 条且**可能重复**（同一商品出现两次），按 url 去重后取前 N。

## 步骤 2：商品详情批量提取
`firecrawl_extract`（支持一次传多个 URL，省 token 省时间）：
- urls: 前 N 个 listing URL（如 `https://www.etsy.com/listing/{id}/...`）
- schema: `{listings:[{listing_id,title,description,price,currency,image_urls,tags,seller_name,shop_url,rating,reviews}]}`
- shop_url 直接从详情页拿到（带 `?ref=` 参数，可去掉），用于步骤 3。

## 步骤 3：店铺信息批量提取
`firecrawl_extract`：
- urls: N 个 `https://www.etsy.com/shop/{name}` URL
- schema: `{shops:[{shop_name,shop_url,location,created,active_listings,sales_count,rating,reviews_count,favorites_count,description,avatar_url,banner_url}]}`
- avatar/banner 为 `i.etsystatic.com` 直链，可下载做 pplx 视觉审查。

## 坑与口径
- 详情页提取的 reviews 常为空或显示 1；搜索页的 rating(N) 是**店铺级**统计（N=店铺总评论数），与 shop 页 reviews_count 一致。报告里用店铺级数据。
- `firecrawl_extract` 会返回 /v2/extract 弃用 warning，可忽略；若被限流，退回逐个 `firecrawl_scrape`（formats=["json"]）。
- 图片 URL 均为 i.etsystatic.com 直链，可直接本地下载或直接喂给 `audit_china_sensitivity(image_path_or_url=...)` 做视觉流审查。
- 商品与卖家交叉引用：用商品 seller_name ↔ 店铺 shop_name 校验数据完整性。
