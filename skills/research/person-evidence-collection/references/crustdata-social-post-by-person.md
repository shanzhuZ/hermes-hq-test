# Crustdata 领英动态（Social Post）取证

用 Crustdata social_post_search 按人物 ID 获取其领英帖文，作为报告第六章"公开表达与专业关注点"的素材。

## 前置条件

已完成 Crustdata people_enrich_v2，获取到该人物的 `crustdata_person_id`（在 enrich 返回体的 `matches[0].crustdata_person_id` 中）。

## 工具与参数

**工具**：`mcp__crustdata__crustdata_social_post_search`

**核心过滤条件**：

```json
{
  "filters": [
    {"field": "actor.crustdata_entity_id", "type": "=", "value": "<crustdata_person_id>"},
    {"field": "actor.actor_type", "type": "=", "value": "person"}
  ]
}
```

**建议字段**（节省额度）：
```json
{
  "fields": ["share_url", "text", "date_posted", "engagement", "actor"],
  "format": "json",
  "limit": 10,
  "sorts": [{"field": "date_posted", "order": "desc"}]
}
```

## 返回值解读

| 字段 | 说明 |
|------|------|
| `posts[].share_url` | 领英帖文链接，可直接用作第六章作证链接 |
| `posts[].text` | 帖文全文 |
| `posts[].date_posted` | ISO 时间戳 |
| `posts[].engagement.total_reactions` | 总反应数 |
| `posts[].engagement.total_comments` | 评论数 |
| `posts[].engagement.num_shares` | 分享数 |
| `posts[].actor.profile_picture_url` | 作者头像（领英 CDN，可做备选照片来源） |
| `total_count` | 该人物的总帖文数 |
| `next_cursor` | 分页游标 |

## 数据流向 → 报告

- 选 2-3 条代表性高互动帖文 → 报告第六章（每个关注点下 "相关发文/公开表达作证" 小节）
- 每条帖文写为：`平台｜日期｜原文摘录或内容摘要｜share_url`
- 互动量可辅助判断 social_activity / social_interaction_style 标签
- 帖文主题分布 → 关注点归纳

## 注意事项

- **Crustdata 索引滞后**：social_post_search 数据集比实时领英晚数天至数周。如需最新帖文，用 `crustdata_social_posts_v2`（按作者或帖文 URL 抓取）。
- **非 X 帖文**：本工具只覆盖领英等专业社交网络的帖文。X/Twitter 帖文用 `crustdata_get_twitter_posts`。
- **额度**：按返回帖文条数计费（不是按搜索次数）。`limit=0` 可免费查 total_count。
- **分页**：超过 limit 的用 `next_cursor` 传入下一轮 `cursor` 参数继续翻页。
- **重复帖文**：同一帖文可能因不同排序/版本多次返回，去重以 `share_url` 为准。