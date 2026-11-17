---
name: account-intelligence-expand
description: "02账号扩建。种子账号→Maigret跨平台→按平台主页+发文同批采集→文本/头像核查→仅HIGH入第四节→一次输出四节。禁画像、禁web_search、禁terminal。Triggers: 账号扩建, 02扩建, account-intelligence-expand, account-expansion。"
version: 1.0.0
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [account-intelligence, expand, 账号扩建, 02, maigret]
    related_skills: [account-intelligence-collect, person-public-profile]
---

# 02 · 账号扩建（account-intelligence-expand）

**定位**：从种子账号做**跨平台扩建**与核查，**不是** 01 采集三节、**不是**人物画像写报。  
**语言**：用户中文输入时，进度与四节报告均用简体中文。

## 核心目标

1. **自主规划节点** → `xw_submit_plan(steps=...)`  
2. **自主改状态** → 每阶段 `xw_phase_done(phase_code=...)`  
3. **一次输出四节扩建报告**（助手消息入库；**不**另存文件）

输入：**平台 + 账号**（如 Twitter `@elonmusk`）。  
默认**跨平台**（与 xa 02 一致）；仅当用户明确「不要跨平台」时可缩短。

终稿模板：[references/report-template.md](references/report-template.md)。  
规则：[references/expand-rules.md](references/expand-rules.md)。

若任务仍为 `auto`：先 `xw_set_skill(skill_name=account-intelligence-expand)`。

## 与 01 采集的区别

| | 本 Skill（02 扩建） | 01 采集 |
|--|---------------------|---------|
| 步骤 3 | **主页 + 发文同批**（按平台做完再核查） | 先主页 → 认定 → **再**发文 |
| 产出 | **四节**（扩建收集 / 多平台采集 / 核查 / 账号） | **三节**（个人信息 / 核验依据 / 发文） |
| 第四节 | **仅 HIGH + 种子** | 无第四节 |
| 默认 | 跨平台 | 可单平台 |

## 粗进度（必须先做 · 模型自主）

1. 立刻 `xw_submit_plan`，**必须传 `steps`**；禁止 `use_default`。  
2. 每完成一阶段 → `xw_phase_done`。  
3. `profiles_posts` 可按平台 `xw_add_phase_steps` 拆子节点。  
4. 核查结论建议 `xw_submit_display_records`（label-value，含判定等级）。  
5. 先 `xw_phase_done(report)`，**再**单独一轮输出四节正文（本轮尽量**不要**再挂工具）。

### 规划示例（默认跨平台）

```json
{
  "steps": [
    {"phase_code": "seed", "phase_name": "种子主页采集", "seq": 1},
    {"phase_code": "maigret", "phase_name": "跨平台发现", "seq": 2},
    {"phase_code": "profiles_posts", "phase_name": "按平台主页与发文", "seq": 3},
    {"phase_code": "streams", "phase_name": "文本流与头像图片流核查", "seq": 4},
    {"phase_code": "account_verify", "phase_name": "可信账号判定", "seq": 5},
    {"phase_code": "report", "phase_name": "四节扩建报告", "seq": 6}
  ]
}
```

## 采集工具优先级

1. **平台 MCP**（X→twitter，微博→weibo，YouTube→youtube…）。  
2. **Apify**（无 MCP 或 MCP 失败；Instagram/TikTok/Telegram/Facebook/GitHub 等优先 Apify）。  
3. **禁止**：`terminal` / shell、`web_search` / `web_extract` / `browser_*`、firecrawl 搜网页补候选。  
4. **禁止** `write_file` + `terminal` 自写爬虫旁路 MCP。

种子 Twitter：优先 `mcp__twitter__get_user_info` / `mcp__twitter__get_user_tweets`。  
MCP 暂不可用：备注后 Apify，**禁止 terminal**。

## 各阶段要点

| phase | 做什么 |
|-------|--------|
| `seed` | 只采种子**主页**；禁止写四节 |
| `maigret` | 跨平台发现候选；结果进「一、账号扩建收集」原料 |
| `profiles_posts` | 按 maigret 平台清单**逐平台**采主页**与**发文；禁止只采种子发文后跳核查；可用 `add_phase_steps` |
| `streams` | 文本流（昵称/handle/简介/互链/邮箱/发文）+ 头像图片流 vs 种子；无 OCR/vision 则记 URL 并标「未做图片流比对」，**不得**停住问用户 |
| `account_verify` | 打 HIGH/MEDIUM/LOW；**仅 HIGH + 种子**进第四节；建议 `xw_submit_display_records` |
| `report` | `phase_done(report)` 后输出四节；首行必须是 `## 一、账号扩建收集` |

本仓库暂缓：HBase `image_pipeline`、视频子节点（与 01 一致，有则用、无则登记 URL 继续）。

## 硬规则

1. 终稿第一行：`## 一、账号扩建收集`（允许仅前导空白）。  
2. 必须含 `## 二、多平台信息采集`、`## 三、账号核查`、`## 四、账号`。  
3. 禁止画像/传记/「如果你想进一步了解」。  
4. 步骤完成前禁止输出「一、」「二、」「三、」「四、」正文。  
5. 第四节**不写** MEDIUM/LOW（可在第三节保留判定）。  
6. 成报只经助手消息 → `answer_markdown`；禁止另存文件。  
7. **全程禁止 `terminal`**；采集只走 MCP → Apify。

## Verification Checklist

- [ ] 已 `xw_set_skill(account-intelligence-expand)`（若曾为 auto）  
- [ ] 已 `xw_submit_plan`；各步已 `xw_phase_done`  
- [ ] 全程未用 terminal / web_search / browser  
- [ ] `profiles_posts` 按平台主页+发文同批，未提前只采种子发文  
- [ ] 先 `phase_done(report)` 再输出四节；成报轮尽量无工具  
- [ ] 正文以 `## 一、账号扩建收集` 开头，四节齐全；第四节仅 HIGH+种子  
