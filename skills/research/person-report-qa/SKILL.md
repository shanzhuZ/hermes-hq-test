---
name: person-report-qa
description: "人物成报库问答。只读查询已写报并打标的人物：按受控标签筛选、读成报正文、关键词兜底。触发词：成报问答、人物库问答、按标签找人、外向的人、涉美学历、80后、层次较高、person-report-qa。"
version: 1.0.0
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [qa, person-report, tags, 成报问答, 人物库]
    related_skills: [person-public-profile]
---

# 人物成报库问答（person-report-qa）

只回答**本库已完成写报**（`person-public-profile`，`xw_person_tag` + `answer_markdown`）里能查到的内容。  
不采集、不写报、不打标、不联网编造。

## 何时使用

- 按性格、学历、涉美、层次、年龄段等标签找人
- 追问「其中再筛…」
- 按姓名或成报里的词查找
- 问「现在能按哪些条件筛」

不要用于：新采集、账号扩建/核查、离线领英库（`person-relation-tag-query`）、组织库。

## 工具（必须用 person-report-query MCP）

调用前若不确定名字，用 `tool_search` 搜 `person-report-query`，**禁止**改走 `web_search` / `terminal` / 采集 MCP。

| 用途 | 工具 |
|------|------|
| 维度列表 | `mcp__person-report-query__list_tag_dimensions` |
| 按标签筛人（主路径） | `mcp__person-report-query__search_persons_by_tags` |
| 读成报 | `mcp__person-report-query__get_person_report` |
| 姓名/原文兜底 | `mcp__person-report-query__search_reports_by_keyword` |

## 受控维度（filters.dimension_code）

| dimension_code | 用户口语 |
|----------------|----------|
| `ethnicity_foreign_non_chinese` | 外籍非华人 |
| `personality_extrovert` | 性格外向 |
| `platform_consulting_trade_law_media` | 咨询/贸易/律所/媒体 |
| `motive_political` | 政治动机线索 |
| `motive_economic` | 经济动机线索 |
| `motive_emotional` | 情感/婚恋异常线索 |
| `link_a_social_or_travel_or_edu` | 涉美（社交、出行或学历） |
| `link_a_travel_5y` | 近 5 年赴美 |
| `link_a_edu_sais` | Johns Hopkins SAIS |
| `link_a_edu_kennedy` | Harvard Kennedy |
| `link_a_edu_gwu` | George Washington University |
| `link_a_edu_american` | American University |
| `status_high` | 层次较高 |
| `age_80s` | 80 后 |

`value` 只用 `yes` / `no` / `unknown`。用户说「是/有/属于」→ `yes`；「不是」→ `no`；「不确定/未知」→ `unknown`。未说明时默认 `yes`。

## 检索顺序

1. 只问有哪些筛选条件 → 只调 `list_tag_dimensions`，不要空跑搜索。
2. 能映射到上表 → `search_persons_by_tags`：
   - `match=all`（并且）、`match=any`（或者）
   - `min_confidence=medium`（含 high）
   - `only_done=true`
   - `skill_name=person-public-profile`
   - `limit` 默认 20
3. 需要依据或详情 → 对命中 `task_id` 调 `get_person_report`。列表问答最多展开前 **5** 份成报。
4. 姓名、机构、成报原句，且对不上维度 → `search_reports_by_keyword`，再 `get_person_report`。
5. `count=0` 或工具失败 → 明确说库中暂无，**禁止编造人物或经历**。

## 多轮

- 同一 Hermes session 追问。上一轮 `task_id` 留在对话里。
- 「把第一个展开」→ 直接 `get_person_report`，不要重搜。
- 「其中再筛层次高」→ 用上一轮条件再加维度，`match=all` 重新 `search_persons_by_tags`（结果即交集）。
- 不要调用 `xw_submit_plan` / `xw_phase_done` / `xw_submit_tags`。

## 回答格式

1. 先写人数和口径（维度、value、最低置信度）。
2. 列表：提问摘要、命中标签、一句依据（来自 tag.evidence 或成报摘录）。
3. 用户要详情时再给成报摘录，并说明是否截断（`answer_truncated`）。
4. 用中文。不要输出采集节点树。
