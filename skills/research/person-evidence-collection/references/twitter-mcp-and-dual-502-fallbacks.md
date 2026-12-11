# Twitter MCP 失效模式与双通道 502 降级实测

本文件记录人物取证过程中遇到的两种真实故障场景及实测可用的替代路径。

## 1. Twitter MCP：ON_DEMAND_FILE_REGEX 匹配失败

**现象**：调用 `mcp__twitter__get_user_info` 或 `mcp__twitter__get_user_tweets` 均返回：
```
Error executing tool get_user_info: Failed to match ON_DEMAND_FILE_REGEX in the home page response
```

**原因**：X.com 首页的 SSR（服务端渲染）输出结构变更，MCP 的正则不再匹配。不是网络问题、不是鉴权问题，是 MCP 未适配 X.com 最新页面结构。

**处理口径**：
- 阶段备注写「Twitter MCP 未适配当前 X.com 页面结构，返回 ON_DEMAND_FILE_REGEX 匹配失败」。
- 不重复重试——MCP 是解析层故障，不是瞬时网络抖动。
- 替代路径：

| 目标 | 替代手段 | 说明 |
|------|----------|------|
| 主页字段（bio、粉丝数、关注数、头像、验证状态） | `curl -sL https://x.com/<handle>` → grep 内联 JSON（`__INITIAL_STATE__` 或 dehydrated state） | 从 SSR 数据块里提取 `legacy.followers_count`、`legacy.description`、`verification.is_blue_verified`、`profile_image_shape` 等字段。grep 模式：`grep -oP '"followers_count":[0-9]+'`、`grep -oP '"description":"[^"]+"'` |
| 验证状态 | 同上 JSON 里找 `verification_info.reason.text` 和 `is_blue_verified` | Business Label 在 `user_label_type` 字段 |
| 单条帖文 | `curl -sL https://x.com/<handle>/status/<id>` → grep `"text":"..."` 或 `og:description` | 纯文本摘录，不包含互动计数 |
| 帖文列表（时间线） | 目前无可靠自动手段。可搜索媒体引用的 status URL，逐条按单帖 URL 抓 | 见 person-evidence-collection 取证三件套 |

**不做的事**：
- 不要因为 Twitter MCP 不可用就跳到 firecrawl 硬刮 X.com 主页——firecrawl 同样被 X.com 的 JS 渲染和反爬限制，返回空或摘要片段。
- 不要因为拿不到时间线就断言「该账号无公开动态」——只写「Twitter MCP 不可用，帖文列表未获取」。

## 2. Firecrawl 双通道同时 502

**现象**：内置 `web_search`/`web_extract` 与 `mcp__firecrawl__*`（search + scrape）同时返回 HTTP 502，且报错一致：
```
Server returned empty response with status 502 - No additional details available
```

**判断**：502 是网关/代理层故障，不是配额问题。此时「换通道」策略（内置→MCP 或 MCP→内置）无效，因为两个通道走同一 Firecrawl 后端。

**处理口径**：
- 阶段备注写「Firecrawl 双通道均 502，降级 terminal curl + 站点自有 API」。
- 直接跳到采集阶梯第 5 级（terminal curl + 站点自有 API），不要交替重试。

**可用直连 API 列表（实测有效）**：

| 来源 | 命令/API | 示例 |
|------|----------|------|
| Wikipedia 摘要 | `curl "https://en.wikipedia.org/api/rest_v1/page/summary/<Title>"` | 返回 `extract`（简介）、`thumbnail`、`originalimage`、`description` |
| Wikipedia 全文（按章节） | `curl "https://en.wikipedia.org/w/api.php?action=parse&page=<Title>&prop=sections&format=json"` 列章节 → `section=N` 逐节取 | 先用 `prop=sections` 拿目录，再 `prop=text&section=N` 拿正文 |
| Wikipedia 批量 | `curl "https://en.wikipedia.org/w/api.php?action=parse&page=<Title>&prop=text&section=0&format=json&utf8=1"` | section=0 取导语+infobox |
| Forbes 快照 | 用 `curl` + `grep -oP` 提取 | 常可拿到最新净资估值与排名 |
| NVIDIA/机构官方人物页 | `curl -sL "https://nvidianews.nvidia.com/bios/jensen-huang"` → grep meta tags | `twitter:title`、`twitter:description`、`og:image` 含职务和头像 |

**不做的事**：
- 不要在阶段备注里写 502 具体错误码——只写降级原因，不暴露后端错误细节。
- 不要因为两个通道都 502 就放弃搜索——Wikipedia REST API 不受 Firecrawl 影响，always available。

## 3. Crustdata LinkedIn 动态采集（social_post_search 参数）

`mcp__crustdata__crustdata_social_post_search` 可按 `actor.professional_network_url` 过滤 LinkedIn 动态，返回帖文正文、日期、互动数和链接。

**正确参数**：
```json
{
  "params": {
    "fields": ["share_url", "text", "date_posted", "post_type", "engagement", "actor"],
    "filters": [
      {"field": "actor.professional_network_url", "type": "=", "value": "https://www.linkedin.com/in/<slug>"}
    ],
    "format": "json",
    "limit": 10,
    "sorts": [{"field": "date_posted", "order": "desc"}]
  }
}
```

**注意**：
- 同一帖文可能返回多次（不同 timezone/重发版本），在 JSON 结果里以不同 `date_posted` 出现。去重以 `share_url` 为准。
- `total_count` 反映该账号的公开动态总数（如 2000+），但单次调用只返回 `limit` 条。
- 不消耗 LinkedIn 登录态——Crustdata 使用其索引数据。
- 动态的 `share_url` 可直接在报告中引用为来源链接。