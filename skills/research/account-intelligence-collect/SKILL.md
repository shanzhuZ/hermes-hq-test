---
name: account-intelligence-collect
description: "01账号信息采集。种子账号→可选Maigret跨平台→主页采集→认定→发文→一次输出三节（个人信息/核验依据/发文）。禁画像、禁web_search、禁terminal。Triggers: 账号采集, 账号信息采集, account-intelligence-collect, 01采集。"
version: 1.0.2
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [account-intelligence, collect, 账号采集, 01, maigret]
    related_skills: [account-intelligence-expand, account-intelligence-verification, person-public-profile]
---

# 01 · 账号信息采集（account-intelligence-collect）

**定位**：数据采集任务，**不是**人物公开资料写报、**不是**画像。  
**语言**：用户中文输入时，进度与三节报告均用简体中文。

## 核心目标

1. **自主规划节点** → `xw_submit_plan(steps=...)`  
2. **自主改状态** → 每阶段 `xw_phase_done(phase_code=...)`  
3. **一次输出三节采集报告**（助手消息入库；**不**另存文件）

输入：**平台 + 账号**（如 Twitter `@elonmusk` / 链接）。  
可选：用户声明「不要跨平台 / 仅当前平台」。

终稿模板：[references/report-template.md](references/report-template.md)。  
工具与降级：[references/collect-rules.md](references/collect-rules.md)。

若任务仍为 `auto`：先 `xw_set_skill(skill_name=account-intelligence-collect)`。

## 与 person-public-profile 的区别

| | 本 Skill（01） | person-public-profile |
|--|----------------|------------------------|
| 输入 | 种子**账号** | 人物**姓名**（可选链接） |
| 检索 | **禁止** web_search / browser | analyze/public_web 可用搜索 |
| 产出 | 三节采集报告 | 八章公开资料核查 v3.1 |
| 打标 | 无 `tag` / 不调 `xw_submit_tags` | 成报后打标 |

## 粗进度（必须先做 · 模型自主）

1. 立刻 `xw_submit_plan`，**必须传 `steps`**；禁止 `use_default`。代码不预插节点。  
2. **推荐父子嵌套**：粗阶段作父（不传 `parent_code`），细步带 `parent_code`；运行中再用 `xw_add_phase_steps(parent_code=...)` 拆子。  
3. 每完成一阶段 → `xw_phase_done`（父下有未完成子节点时不可收口父）。  
4. 多平台发文可用 `xw_add_phase_steps` 拆子节点。  
5. 认定结论建议 `xw_submit_display_records`（label-value）。  
6. 先 `xw_phase_done(report)`，**再**单独一轮输出三节正文（本轮尽量**不要**再挂工具，以免成报进不了 MySQL）。

### 规划示例（跨平台 · 推荐套壳）

```json
{
  "steps": [
    {"phase_code": "discovery", "phase_name": "发现与采集", "seq": 1},
    {"phase_code": "seed", "phase_name": "种子主页采集", "parent_code": "discovery", "seq": 2},
    {"phase_code": "maigret", "phase_name": "跨平台发现", "parent_code": "discovery", "seq": 3},
    {"phase_code": "profiles", "phase_name": "候选主页采集", "parent_code": "discovery", "seq": 4},
    {"phase_code": "account_confirm", "phase_name": "账号认定", "parent_code": "discovery", "seq": 5},
    {"phase_code": "posts", "phase_name": "可信账号发文", "parent_code": "discovery", "seq": 6},
    {"phase_code": "report", "phase_name": "三节采集报告", "seq": 7}
  ]
}
```

### 单平台（用户明确不要跨平台）

可省略 `maigret` / `profiles`，或快速 `phase_done` 带过：

`seed` → `account_confirm`（仅种子）→ `posts` → `report`。

## 采集工具优先级

1. **平台 MCP**（X→twitter，微博→weibo，YouTube→youtube…）；调用前可用 `tool_search` 确认工具名。  
2. **Apify**（无 MCP 或 MCP 失败时）。  
3. **禁止**本任务使用：`terminal` / shell、`web_search` / `web_extract` / `browser_*`、firecrawl 搜网页补候选。  
4. **禁止**用 `write_file` + `terminal` 自写爬虫/twikit 脚本旁路 MCP（否则数据进不了 `collect_profiles` / `collect_posts`）。

种子 Twitter：必须优先 `mcp__twitter__get_user_info` / `mcp__twitter__get_user_tweets`（参数名以 schema 为准）。  
若 `tool_search` 暂时搜不到 twitter：再搜一轮或 `tool_describe`；仍不可用则在阶段备注写明「twitter MCP 不可用」后降级 Apify，**禁止 terminal**。

## 各阶段要点

| phase | 做什么 |
|-------|--------|
| `seed` | 只采种子主页；禁止发文、禁止写三节 |
| `maigret` | 跨平台时 `maigret` MCP；单平台禁止 |
| `profiles` | 对候选 + 种子 bio 互链采主页；失败跳过；禁止发文 |
| `account_confirm` | 种子 + 相似候选纳入可信；其余排除；建议 `xw_submit_display_records`；**有头像须先做图片流**（见下） |
| `posts` | **仅**可信账号发文；可 `add_phase_steps` 按平台拆 |
| `report` | `phase_done(report)` 后输出三节；首行必须是 `## 一、个人信息` |

### 图片流（认定前硬要求）

对种子及拟纳入/重点候选的 `avatar_url`，**必须**尝试：

1. `mcp__ocr__perform_ocr`（或等价 OCR）  
2. `mcp__image_analysis__analyze_image`（头像 URL；对比是否同一人）

结果由钩子写入 `collect_display_records`（`data_type=image_analysis`）与 `collect_images`（原图 HBase/本地 + OCR/Vision）。  
仅当工具不可用或调用失败时，才可在 2.2 写 URL + 失败原因；**禁止**未调用就写「未做图片流比对」。不得因图片流失败停住问用户。

## 硬规则

1. 终稿第一行：`## 一、个人信息`（允许仅前导空白）。  
2. 必须含 `## 二、账号核验依据`、`## 三、发文信息`。  
3. 禁止输出画像/传记/「如果你想进一步了解」。  
4. 步骤完成前禁止输出「一、」「二、」「三、」正文。  
5. 节点进度以 MySQL `xw_task_phase` 为准；展示数据由钩子按 `current_phase` 写入 `collect_display_records`。  
6. 成报只经助手消息 → `answer_markdown`；禁止另存 `.md`/`.docx`。  
7. **全程禁止 `terminal`**（含 curl/python 自采）；采集只走 MCP → Apify。

## Verification Checklist

- [ ] 已 `xw_set_skill(account-intelligence-collect)`（若曾为 auto）  
- [ ] 已 `xw_submit_plan`；各步已 `xw_phase_done`  
- [ ] 全程未用 `terminal` / web_search / browser 补候选或旁路采集  
- [ ] X 主页/发文优先 twitter MCP（失败备注后 Apify，未用 terminal）  
- [ ] 有 avatar_url 已调 OCR + image_analysis（失败才可降级备注）  
- [ ] 先 `phase_done(report)` 再输出三节；成报轮尽量无工具  
- [ ] 正文以 `## 一、个人信息` 开头，三节齐全  
