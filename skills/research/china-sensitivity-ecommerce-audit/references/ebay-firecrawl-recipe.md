# eBay 数据采集 Firecrawl 配方指南

## 适用场景
eBay 全站部署了 Akamai Bot Manager，在无官方 API Key 时，直接使用 `firecrawl_scrape` / `firecrawl_extract` 采集商品列表、商品详情及卖家店铺信息。

---

## 步骤 1：搜索页提取商品列表 (firecrawl_scrape)

调用 `firecrawl_scrape`，传入 JSON schema 提取列表：
- **url**: `https://www.ebay.com/sch/i.html?_nkw={query}`
- **formats**: `["json"]`
- **jsonOptions.prompt**: "提取 eBay 搜索结果中的商品列表，包含标题、商品链接、价格、货币、卖家用户名、好评率/信用分、缩略图"
- **jsonOptions.schema**:
  ```json
  {
    "type": "object",
    "properties": {
      "total_results": {"type": "string"},
      "products": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "title": {"type": "string"},
            "url": {"type": "string"},
            "price": {"type": "string"},
            "currency": {"type": "string"},
            "seller_username": {"type": "string"},
            "seller_feedback": {"type": "string"},
            "image_url": {"type": "string"},
            "item_location": {"type": "string"}
          },
          "required": ["title", "url", "price"]
        }
      }
    }
  }
  ```
- **注意**：eBay 搜索页顶部通常有广告推荐或占位项，过滤并去重后取前 N 个商品。

---

## 步骤 2：商品详情批量提取 (firecrawl_extract 或逐个 scrape)

对前 N 个商品链接批量提取全量信息与全部多角度大图：
- **urls**: `["https://www.ebay.com/itm/{id1}", "https://www.ebay.com/itm/{id2}", ...]`
- **schema**:
  ```json
  {
    "type": "object",
    "properties": {
      "listings": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "item_id": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "price": {"type": "string"},
            "currency": {"type": "string"},
            "condition": {"type": "string"},
            "seller_name": {"type": "string"},
            "seller_url": {"type": "string"},
            "seller_feedback_score": {"type": "string"},
            "seller_positive_pct": {"type": "string"},
            "image_urls": {
              "type": "array",
              "items": {"type": "string"}
            },
            "item_specifics": {"type": "object"}
          }
        }
      }
    }
  }
  ```

---

## 步骤 3：卖家/店铺信息提取

- eBay 卖家店铺链接通常为 `https://www.ebay.com/str/{shop_name}` 或 `https://www.ebay.com/usr/{username}`。
- 调用 `firecrawl_scrape` 抓取店铺简介、在售商品数、好评统计、头像等。

---

## 步骤 4：衔接图片多模态审查

提取到的 `image_urls`（`i.ebayimg.com` 直链）直接喂给 `image-analysis` MCP 的 `audit_china_sensitivity` 工具：
```python
audit_china_sensitivity(
    image_path_or_url="https://i.ebayimg.com/images/g/.../s-l1600.jpg",
    title=item["title"],
    description=item["description"],
    artist_name=item["seller_name"]
)
```
