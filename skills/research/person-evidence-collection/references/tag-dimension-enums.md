# xw_submit_tags 标签维度固定枚举值

`xw_submit_tags(profile=...)` 的部分数组字段有固定枚举约束，非法值会整份拒绝（`profile_invalid` 错误）。本文件记录常见拒因及正确值。

## 固定枚举字段

| 字段 | 合法 `value` | 常见踩坑 |
|------|--------|----------|
| `education_level` | `高中及以下`, `大专`, `本科`, `硕士`, `博士`, `未知` | 肄业/辍学/在读 → 不可用 `本科（肄业）`，应填 `未知` |
| `status` | `活跃`, `低活跃`, `不活跃`, `未知` | |
| `public_expression` | `积极正面`, `中立客观`, `批评性`, `未知` | |
| `social_activity` | `高`, `中`, `低`, `未知` | 近90天动态评估 |

## 取值必须带佐证

数组字段必须是对象数组，禁止 `"industry": ["法律"]` 这种纯字符串：

```json
"industry": [
  {
    "value": "法律",
    "source_urls": ["https://example.com/article"],
    "note": "可选说明",
    "confidence": "medium"
  }
]
```

`source_urls` 与 `note` **至少填其一**。空字段继续填 `[]`，不需要佐证。

## 备注字数硬门槛（高频拒因）

| 字段类别 | 最低字数 | 示例字段 |
|----------|----------|----------|
| 行为/表达类 | 60 字 | status, public_expression, personality_traits, social_interaction_style, social_activity, interests, public_needs, business_intent |
| 非行为类 | 40 字 | industry, work_skills, education_experience, education_level, age_generation, career_background, business_resources, country_region, network_experience, social_professional_level |

字数不足时整份 profile 被拒，错误提示如 `personality_traits[0].note 至少 60 字，当前 56 字`。note 必须概括链接中的具体内容（可含原文短摘），禁止只写几个字空话。

## source_urls 双链要求（高频拒因）

行为/表达类字段（status/public_expression/personality_traits 等）的 source_urls 必须至少 2 条具体内容链接：

| 可用的链接类型 | 示例 | 是否有效 |
|----------------|------|----------|
| 新闻文章 URL | https://www.bbc.co.uk/news/technology-12205173 | 有效 |
| Wikipedia 章节锚点 | https://en.wikipedia.org/wiki/Tim_Cook#Personal_life | 有效 |
| 单帖 permalink | https://x.com/handle/status/12345 | 有效 |
| 人物主页/概要页 | https://x.com/tim_cook | 无效（视为主页） |
| 文章摘要页 | https://edition.cnn.com/2013/04/30/us/tim-cook-fast-facts/index.html | 有效 |

Wikipedia 章节锚点 URL（`#Section_name`）会被系统识别为独立内容链，这是解决「无具体帖文」场景的首选方案。纯主页 URL（如 x.com/handle）不被视为具体内容链。

## 拒因定位

`xw_submit_tags` 返回 `ok: false, error: "profile_invalid", errors: [...]` 时，`errors` 数组逐条指明具体字段和非法值。按提示修正后重传即可，**不需要**重新采集。

## 常见修正模式

1. 字数不足：延长 note，加入具体原文摘要或链接描述，60+ / 40+ 字
2. 缺内容链：替换 source_urls 中的主页 URL 为具体文章或 Wikipedia 章节 URL
3. 纯字符串数组：改为 [{value, source_urls, note}] 对象数组

## 无依据字段

所有数组字段无依据时填 `[]`（空数组），不要填 `["无"]` 或 `["未核实"]`。  
`social_links` 未认定账号：

```json
{"url": "", "source_urls": [], "note": "", "confidence": ""}
```

`business_intent` 无明确公开合作意向时填 `[]`。

## social_links 固定键

不可增删：`instagram`, `facebook`, `linkedin`, `tiktok`, `youtube`, `x`。  
有 URL 时必须带 `source_urls` 或 `note`；禁止只传 URL 字符串。
