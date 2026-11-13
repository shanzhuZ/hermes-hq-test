# TeePublic MCP 响应字段清单（实测 2026-08）

## search_teepublic 响应（items[]）
每条商品重复出现 2 次：第 1 次有完整字段，第 2 次仅 design_id + currency 其余为 null。
字段：design_id, designer_id, title, designer_name, price, currency, url,
image_url, primary_tag, artist_store_url（⚠️ 可能是含空格的显示名，不可直接用于店铺请求）
顶层：query, category, page, returned, saved_json_path

## get_teepublic_product_details 响应
顶层：design_id, designer_id, title, description, designer_name,
**artist_slug（唯一可信的店铺 slug）**, artist_store_url, price, currency,
category, primary_tag, url, main_image, total_images_found, saved_json_path
images[]：url, type（main_mockup / mockup / preview）, is_default, local_path
- mockup = 不同服装款式的效果图；preview = 不同颜色底的设计预览
- 前 ~10 张有 local_path（已下载），其余仅 url

## get_teepublic_artist_info 响应
顶层：username, store_url, avatar_url, banner_url, page, has_next_page,
returned_designs, saved_json_path
designs[]：design_id, title, price, currency, url, image_url（前 max_download_images 条含 local_image_path）

## 生成汇总 JSON 时的建议结构
{
  "query": ..., "category": ..., "generated_at": ...,
  "total_search_results": N,
  "topN_products": [{
    "rank": i, "design_id": ..., "title": ..., "designer": ...,
    "price": ..., "currency": ..., "category": ..., "primary_tag": ...,
    "description": ..., "url": ..., "artist_store_url": ...,
    "artist": {username, display_name, avatar_url, banner_url, store_url, sample_designs[]},
    "local_images_dir": ..., "detail_json": ...
  }]
}
