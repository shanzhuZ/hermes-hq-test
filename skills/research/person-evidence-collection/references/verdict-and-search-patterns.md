# 判读口径与检索式补充（2026-11 名人核查实测）

配套 SKILL.md「取证三件套 / 账号认定口径」。以下均在埃隆·马斯克核查任务中实际跑通。

## 1. 批量拿帖文 id 再回抓原件

`web_search("site:x.com/<handle>/status <关键词或年份>")` 一次可返回一批 status 链接，
摘要里常已带 `Posted: <ISO 时间>`、原文摘录、`Likes/Retweets`。流程：

1. 用上面检索式一次收 5–10 条候选（覆盖不同主题，便于按「关注点」分组）。
2. 挑 1–2 条用 `firecrawl_scrape(url="https://x.com/<handle>/status/<id>", formats=["markdown"])` 抓原件，
   返回 `text` / `created_at` / `like_count` / `repost_count` / `reply_count`，可作首证。
3. 其余条目按搜索摘要口径引用，同样保留可点击链接，并在成报中不抬高证据强度（摘要是二手，原件是一手）。

> 主页 `https://x.com/<handle>` 只返回档案字段（id/handle/name/followers_count/bio），
> 时间线用 `formats=["json"]` + 抽 `posts` 也只会回 bio 链接 —— 不要靠重抓主页凑帖文。

## 2. 「平台不服务该 URL」→ unconfirmed / 不纳入，不是 excluded

Firecrawl 对个别站点返回：

- `The third-party data provider for this site does not serve this URL.`
- `Website Not Supported: Failed to scrape...`

这是**采集能力限制**，不是账号证据。结论只能落到：

| 情形 | 结论 | 报告写法 |
|------|------|----------|
| 主页抓取被站点服务拒绝 / 需登录 / 需人工放行浏览器 | unconfirmed | 「采集受限，本次不纳入」+ 写明站点与原因 |
| 抓到主页但新建、0 内容、订阅极少 | excluded | 「同名或占位账号，已排除」+ 建号时间/内容数 |
| 简介自述「粉丝页/非本人代表」 | excluded | 引简介原句即可定案 |

**禁止**把「没抓到」写成「非本人」；也禁止因此断言平台工具不可用（换站点/换级别的降级路径仍然有效）。

## 3. 认证标识优先于粉丝数

Instagram 这类平台的主页经 `web_extract` 可能只回极简字段：
`# elonmusk ✓` / `271,683 followers · 0 following` / `Links: <外链>`。

- 有平台认证徽章 + 简介外链 + 与 X/百科/官网互指 → **confirmed**；
- 粉丝数与人物量级不符时，把它作为「观察值」如实写进报告并注明平台计数口径差异，
  **不要**因数字偏低推翻身份，也不要替平台解释原因。

## 4. 百科整篇落盘后的定点定位

`web_extract(urls=[...])` 对长条目会 head+tail 截断并把全文存到本地 `.md`（footer 给路径与总字符数）。定位方式：

1. `search_files(pattern="^#{2,3} ", path=<cached .md>, context=1)` → 章节索引与行号；
2. `search_files(pattern="(China|Taiwan|Legal affairs|Wealth)", path=..., limit=30)` → 关键行；
3. `read_file(path=<cached .md>, offset=<行号>, limit=120)` → 只读需要的那几段。

比顺序通读 50 万字符条目省一个数量级的上下文，且不依赖跑本地脚本。

## 5. 名人核查的账号期望值

- maigret `top_sites=25` 对全球级 handle 常命中 8–12 个 Claimed 站点（YouTube/TikTok/Telegram/Pinterest/Spotify/SoundCloud/Tumblr/WordPress 等），**绝大多数是抢注或粉丝页**。
- 抽验优先级：YouTube（`mcp__youtube__get_channel_stats` 给 `createdAt`/`subscriberCount`/`videoCount`）→ Telegram（`t.me/<handle>` 简介常自曝「fan page」）→ 其余站点按需。
- 报告第七章「账号认定」必须点明：已认定哪几个、已排除哪几个（含依据）、哪些「采集受限未纳入」——三档齐全，不要只写已认定的。
