# Instagram 作为公开表达证据来源

当 Instagram 无专用 MCP 时，`web_extract` 可直接抓取公开主页并返回个人档案字段 + 近期帖文列表。本文件记录其返回结构与可引用字段。

## 主页 URL 形态

```
https://www.instagram.com/<handle>/
```

## web_extract 返回结构

### 档案字段

| 字段 | 说明 |
|------|------|
| 页面标题 | `{显示名} (@{handle})` — 含 ✓ 认证标记 |
| 简介 | 与 Twitter/LinkedIn 一致的 bio 文本 |
| 粉丝数 | 形如 `11,957,550 followers` |
| 关注数 | 形如 `320 following` |
| 外部链接 | 主页 bio 中的 URL 链接（形如 `https://www.gatesnot.es/AI-Letter`） |

### 近期帖文列表

每帖返回：

| 字段 | 说明 | 示例 |
|------|------|------|
| 标题摘要 | 帖文首句/标题 | "Addressing AI should be the highest priority of Congress..." |
| 链接 | 可点击的 Instagram post URL | `https://instagram.com/p/Dgk1lQWvd00` |
| 日期 | ISO 日期（UTC+8 可换算） | `2026-12-05` |
| 点赞数 | 形如 `14,080 likes` | |
| 评论数 | 形如 `0 comments` | |
| 播放量 | 视频帖另有播放量 | `449,330 views` |

## 在报告中的用途

| 章节 | 用法 |
|------|------|
| 六、公开表达与专业关注点 | 帖文原文摘录 + 日期 + 链接，按「平台｜日期｜原文摘要｜链接」格式写入 |
| 一、基本情况·社交媒体 | 主页 URL 列入已认定社交平台 |
| 七、账号认定 | 认证标记 + 简介一致性作为交叉认定依据 |

## 注意事项

- `web_extract` 返回的是摘要文本（帖文首段），**不是**帖文全文。如需精确原文，应找到对应 X/Twitter 或 Gates Notes 等全文来源。
- Instagram 链接在报告中可列为 `https://instagram.com/p/<shortcode>`，无需特殊处理。
- 帖文列表有长度限制（约 12 条左右），超出部分不返回。
- 主页设为私密账号时无法抓取（返回内容为空）。
- Instagram 无验证机制时（非名人账号），简介中的自述内容不宜单独作为身份认定依据。