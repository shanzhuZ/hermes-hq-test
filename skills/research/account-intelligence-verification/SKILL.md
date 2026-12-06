---
name: account-intelligence-verification
description: "03账号核查。多种子账号→主页→发文→文本/头像双流比对→一次输出三节核验报告。禁Maigret扩建、禁画像、禁web_search、禁terminal。Triggers: 账号核查, 03核查, account-intelligence-verification, account-verification。"
version: 1.0.0
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [account-intelligence, verification, 账号核查, 03]
    related_skills: [account-intelligence-collect, account-intelligence-expand, person-public-profile]
---

# 03 · 账号核查（account-intelligence-verification）

**定位**：对用户给出的**多个种子账号**做主页+发文采集与双流比对核验，**不是** 01 采集、**不是** 02 扩建、**不是**人物画像。  
**语言**：用户中文输入时，进度与三节报告均用简体中文。

## 核心目标

1. **自主规划节点** → `xw_submit_plan(steps=...)`  
2. **自主改状态** → 每阶段 `xw_phase_done(phase_code=...)`  
3. **一次输出三节核验报告**（助手消息入库；**不**另存文件）

输入：**多个「平台 + 账号」**（如 Twitter `@a` + YouTube `b`）。  
种子 = 用户点名的账号；**禁止**把 Maigret/简介互链里发现的 handle 当新种子（本 Skill **不做**跨平台扩建）。

终稿模板：[references/report-template.md](references/report-template.md)。  
规则：[references/verify-rules.md](references/verify-rules.md)。

若任务仍为 `auto`：先 `xw_set_skill(skill_name=account-intelligence-verification)`。

## 与 01 / 02 的区别

| | 本 Skill（03 核查） | 01 采集 | 02 扩建 |
|--|---------------------|---------|---------|
| 输入 | **多种子**账号互相比对 | 单种子 + 可选跨平台候选 | 单种子 + Maigret 扩建 |
| Maigret | **禁止** | 可选 | 默认要 |
| 产出 | **三节**（基础信息 / 发言观点 / 核验结果） | 三节（个人信息…） | **四节** |
| 图片流 | 每种子有头像必调 OCR+Vision | 认定前 | streams |

## 粗进度（必须先做 · 模型自主）

1. 立刻 `xw_submit_plan`，**必须传 `steps`**；禁止 `use_default`。代码不预插节点。  
2. **推荐父子嵌套**：粗阶段作父（不传 `parent_code`），细步带 `parent_code`；多平台再用 `xw_add_phase_steps(parent_code=...)` 拆子。  
3. 每完成一阶段 → `xw_phase_done`（父下有未完成子节点时不可收口父）。  
4. 核验结论建议 `xw_submit_display_records`（label-value）。  
5. 先 `xw_phase_done(report)`，**再**单独一轮输出三节正文（本轮尽量**不要**再挂工具）。

### 规划示例（推荐套壳）

```json
{
  "steps": [
    {"phase_code": "verify_flow", "phase_name": "核验采集与比对", "seq": 1},
    {"phase_code": "seed", "phase_name": "确认种子账号列表", "parent_code": "verify_flow", "seq": 2},
    {"phase_code": "profiles", "phase_name": "多种子主页采集", "parent_code": "verify_flow", "seq": 3},
    {"phase_code": "posts", "phase_name": "多种子近31天发文", "parent_code": "verify_flow", "seq": 4},
    {"phase_code": "streams", "phase_name": "文本流与头像图片流比对", "parent_code": "verify_flow", "seq": 5},
    {"phase_code": "match", "phase_name": "核验匹配结论", "parent_code": "verify_flow", "seq": 6},
    {"phase_code": "report", "phase_name": "三节核验报告", "seq": 7}
  ]
}
```

发文风格/领域归纳可并入 `streams` 或 `match`，不必单独 phase。

## 采集工具优先级

1. **平台 MCP**（X→twitter，微博→weibo，YouTube→youtube，bilibili…）。  
2. **Apify**（无 MCP 或 MCP 失败；Instagram/TikTok/Telegram/Facebook/GitHub 等）。  
3. **禁止**：`terminal` / shell、`web_search` / `web_extract` / `browser_*`、firecrawl、`maigret`（本 Skill 不做扩建发现）。  
4. **禁止** `write_file` + `terminal` 自写爬虫旁路 MCP。

YouTube：`channelId` 可直接传账号名 / `@handle` / `UC…`，由 MCP 解析；**禁止**编造伪 UC。

## 各阶段要点

| phase | 做什么 |
|-------|--------|
| `seed` | 列出全部用户种子；禁止采集、禁止写三节 |
| `profiles` | **仅**对种子采主页；失败跳过；禁止发文、禁止 maigret |
| `posts` | **仅**对种子采近 31 天（北京时间）发文；失败跳过 |
| `streams` | 文本流（昵称/简介/风格等）+ **头像图片流（必调 MCP）**；见下 |
| `match` | 种子两两/相对比对匹配结论；建议 `xw_submit_display_records` |
| `report` | `phase_done(report)` 后输出三节；首行必须是 `## 一、账号基础信息` |

### 图片流（`streams` 硬要求）

对**每个**有 `avatar_url` 的种子账号，**必须**调用：

1. `mcp__ocr__perform_ocr`（或等价 OCR；头像 URL）  
2. `mcp__image_analysis__analyze_image`（头像 URL；prompt 侧重多种子是否同一人/高度相似）

结果由 xw-ingest 写入 `collect_display_records`（`image_analysis`）与 `collect_images`（HBase/本地 + OCR/Vision）。  
**禁止**以「图片已入库」跳过工具调用；**禁止**用名人常识编造图片比对。工具失败才可记 URL + 原因并继续。

## 硬规则

1. 终稿第一行：`## 一、账号基础信息`（允许仅前导空白）。  
2. 必须含 `## 二、各个平台账号发言及发言观点`、`## 三、账号核验结果及依据`。  
3. 禁止画像/传记/「如果你想进一步了解」；禁止输出「四、」。  
4. 步骤完成前禁止输出「一、」「二、」「三、」正文。  
5. 成报只经助手消息 → `answer_markdown`；禁止另存文件。  
6. **全程禁止 `terminal`**；采集只走 MCP → Apify。  
7. 禁止把非用户点名的账号当种子扩进来。

## Verification Checklist

- [ ] 已 `xw_set_skill(account-intelligence-verification)`（若曾为 auto）  
- [ ] 已 `xw_submit_plan`；各步已 `xw_phase_done`  
- [ ] 全程未用 terminal / web_search / browser / maigret  
- [ ] 仅对用户种子采主页+发文  
- [ ] 有 avatar_url 的种子已调 OCR + image_analysis  
- [ ] 先 `phase_done(report)` 再输出三节；成报轮尽量无工具  
- [ ] 正文以 `## 一、账号基础信息` 开头，三节齐全  
