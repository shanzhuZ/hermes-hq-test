---
name: person-evidence-collection
description: "Person evidence: cited posts, bios, Wikipedia facts."
version: 1.0.0
author: hermes-curator
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [osint, person, wikipedia, x-twitter, firecrawl, evidence, 人物核查, 取证]
    category: research
    related_skills: [person-public-profile, account-intelligence-collect, account-intelligence-verification, avatar-identity-comparison, grounded-citations]
---

# 人物公开证据采集（person-evidence-collection）

**定位**：写人物核查/画像类交付物之前的**取证技术层**——怎么从平台主页与帖文、从百科与官方人物页拿到**可直接引用**的事实，以及账号「认定/排除/未认定」的判读口径。

不负责：报告章节结构、阶段进度入库（归 `person-public-profile` / `account-intelligence-*`）；图片流比对（归 `avatar-identity-comparison`）；引用编号机制（归 `grounded-citations`）。

触发词：人物取证、公开资料采集、主页与发文怎么抓、账号认定、Wikipedia 抓章节、人物履历引用。

## 何时用

- 要写带来源的人物核查报告、尽调人物页、演讲者/高管背景页。
- 需要「主页字段 + 帖文原文 + 履历/家庭/财富/政治立场」三类证据，且每条都要能落到 URL。
- 需要判定同名账号是否本人（尤其名人），并把判定口径写进报告。

## 采集阶梯（逐级降级，记录用了哪一级）

1. **平台专用 MCP**（有就用，最高优先）：YouTube→`mcp__youtube__*`，跨平台用户名→`mcp__maigret__*`，图片文字→`mcp__ocr__*`。
2. **Apify**（本机已配置 Actor 时）。
3. **Firecrawl**：`mcp__firecrawl__firecrawl_scrape(url=..., formats=[...])`。普通网页、官网人物页、新闻、百科、X 主页与单帖都走这一级。
4. **web_extract / web_search**：摘要与正文粗读，`web_extract` 有 char_limit 头尾截断，中段要靠定点重取（见 Pitfalls）。
5. **browser / terminal**：末位。

**每级失败都写原因**（超时、鉴权、空结果），不要只说「拿不到」；也不要因为某一级慢就断言工具不可用。

## 取证三件套

### 1) 平台主页与帖文（以 X 为例）

- 主页抓取拿的是**档案字段**：`display_name`、`handle`、`id`(user_id)、`followers_count`、`description`(bio)。**不返回时间线**——别反复重抓主页等帖文列表。
- 帖文必须按**单帖 URL** 抓：`https://x.com/<handle>/status/<id>` → 返回 `text`（原文）、`created_at`（ISO 时间）、`like_count`/`repost_count`/`reply_count`。这才够格在报告「公开表达作证」里写「平台｜日期｜原文摘录｜链接」。
- 帖文 id 的来源：先 `web_search` 找该人物近期讨论/媒体引用的 status 链接，再逐条抓原文；比硬猜 id 可靠。
- 旧 `twitter.com/.../status/<id>` 有时抓不到，换 **`x.com` 同路径**重试即可（主机别名重试，不是平台不可用）。
- 主页与帖文分两次调用；阶段备注里写明「主页仅返回档案字段、时间线未取到，帖文按单帖 URL 采」，报告才不会被质疑缺项。

### 2) 百科/官方人物页（可引用履历）

用 MediaWiki API **逐节取**，不要整篇抓：先列章节目录，再按需取正文。命令、参数、清洗正则、照片 URL 规范化都放在
[references/x-and-wiki-recipes.md](references/x-and-wiki-recipes.md)。

要点：
- 章节文本落盘成一个 JSON（`~/osint/<name>_wiki.json`），再用脚本打印指定节，避免上下文被整篇条目淹没。
- 官方人物页（如 `tesla.com/elon-musk`）给的是**机构自述职务**，是最好的「在职情况」一手来源。
- 大英百科全书 `/money/<Name>` 条目更新快，经常已有当年事实（IPO、政治捐款、纪录片争议），可补 Wikipedia 滞后。
- 引用前把 `?utm_source=...` 之类追踪参数删掉，照片用 `upload.wikimedia.org` 正规路径。

### 3) 时间线压缩写法

履历按「年份 + 机构 + 职位 + 一句关键事件」并列成序列表，每条都能回溯到上面两类来源；不要把三段经历挤成一整段散文。

## 账号认定口径（可复用判读）

| 观察 | 结论 | 写法 |
|------|------|------|
| 显示名与任务姓名一致 + 粉丝量级与身份匹配 + 百科/媒体长期引用该 handle | confirmed | 「已认定」+ 三项依据 |
| handle 完全一致，但频道/账号新建、订阅极少、0 内容 | **excluded** | 「同名或占位账号，已排除」+ 建号时间/内容数 |
| 账号存在但 0 发文 / 0 关注 / 无互动 | unconfirmed | 「无法确认本人活跃使用」 |
| 只有二手讨论说「某人不维护某平台账号」 | not_found | 「未发现活跃主页」，**不要**断言「该人没有账号」 |
| 关键平台批量用户名检索超时/0 条 | 降级 | 阶段备注写清尝试与耗时，转官方页 + 网页搜索交叉核验 |

认定强度固定三档：**高**（平台原始字段 + 多源互指）、**中**（同名 + 弱图像/文本证据）、**低**（仅用户名巧合）。

## 跨源冲突处理

同一事实两个来源不一致时：**两个读数都写出来 + 说明采信哪个及理由**，不要静默选一个。常见冲突：
- 里程碑时点（某公司 IPO 完成月份、某称号生效时间）——以公司披露文件/通讯社为准，百科作对照。
- 本人自述 vs 机构记录（学位授予年份、任职起算）——以机构记录为准并标注差异。
- 财富数字——给来源与日期（如「Forbes 2026-11-08 估计」），**不自己估算**。

## Pitfalls

- **抓主页等帖文**：主页只出档案字段；帖文走 `/status/<id>`。
- **把搜索摘要当帖文原文**：摘要只能支撑它字面写的内容；原文必须抓单帖。
- **`web_extract` 的 char_limit 头尾截断**：中段缺失时定点重取（百科用章节 API、新闻用一次性大 char_limit 后按 `## 标题` 定位切片），而不是盲目加倍 limit。
- **`thumb.wikimedia.org` 直链**：发布前换成 `upload.wikimedia.org` 并去掉 `utm_*`，否则可能被判失效/带追踪。
- **账号搜索不设预算**：跨平台用户名扫描单次给 ~120–180s，超时两次即停、转官方页交叉核验，并把耗时与原因写进阶段备注；不要连续重跑同一个用户名。
- **同名即认定**：名人 handle 被抢注很常见，必须同时看建号时间、内容量、官方互指。
- **把「未命中」写成「不存在」**：报告里限定为「本次公开检索未命中」。
- **一手/二手混用**：百科与新闻是二手汇编，公司/机构官网与监管披露文件是一手；结论句优先引一手，背景简述可用百科。

## 辅助参考文件

| 文件 | 内容 |
|------|------|
| `references/instagram-evidence.md` | Instagram 作为公开表达证据来源——web_extract 返回结构与报告引用格式 |
| `references/tag-dimension-enums.md` | xw_submit_tags 固定枚举值及常见拒因（education_level、social_links 等） |

## Verification Checklist

- [ ] 每个平台主页都有：显示名 / handle / id / 粉丝数 / 抓取时间
- [ ] 每条帖文证据都有：原文、日期、可点击 status 链接、互动量
- [ ] 履历、家庭、财富、政治立场各有至少一个可回溯 URL，且区分一手/二手
- [ ] 账号结论逐条落在 confirmed / excluded / unconfirmed / not_found 四档之一
- [ ] 跨源冲突已并列呈现并说明采信理由
- [ ] 无 `utm_*` 残留链接、无占位图/无来源图
