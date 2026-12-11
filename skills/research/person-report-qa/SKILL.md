---
name: person-report-qa
description: "人物成报库问答。只读查询已写报并打标的人物：按画像字段筛选、读成报正文、关键词兜底。触发词：成报问答、人物库问答、按标签找人、法律行业、80后、澳门、person-report-qa。"
version: 1.1.0
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [qa, person-report, tags, 成报问答, 人物库]
    related_skills: [person-public-profile]
---

# 人物成报库问答（person-report-qa）

只回答**本库已完成写报**（`person-public-profile`，`xw_tag_person_profile` + `answer_markdown`）里能查到的内容。  
不采集、不写报、不打标、不联网编造。

## 何时使用

- 按行业、地区、学历、活跃度、职业层级等画像字段找人
- 追问「其中再筛…」
- 按姓名或成报里的词查找
- 问「现在能按哪些条件筛」

不要用于：新采集、账号扩建/核查、离线领英库（`person-relation-tag-query`）、组织库。

## 工具（必须用 person-report-query MCP）

调用前若不确定名字，用 `tool_search` 搜 `person-report-query`，**禁止**改走 `web_search` / `terminal` / 采集 MCP。

| 用途 | 工具 |
|------|------|
| 字段列表 | `mcp__person-report-query__list_tag_dimensions` |
| 按画像筛人（主路径） | `mcp__person-report-query__search_persons_by_tags` |
| 读成报 | `mcp__person-report-query__get_person_report` |
| 姓名/原文兜底 | `mcp__person-report-query__search_reports_by_keyword` |

## 筛人字段（filters.field）

常用：`status`、`country_region`、`industry`、`work_skills`、`education_level`、`age_generation`、`public_expression`、`social_activity`、`career_background`、`business_intent`、`social_professional_level`、`research_evidence.confidence`。

完整列表以 `list_tag_dimensions` 为准。数组字段入库为 TaggedValue（含 `value`+佐证）；筛人时 `value` 仍填要匹配的单个中文值（如 `法律`、`80后`、`高`），匹配 `$[*].value`。

## 检索顺序

1. 只问有哪些筛选条件 → 只调 `list_tag_dimensions`，不要空跑搜索。
2. 能映射到字段 → `search_persons_by_tags`：
   - `filters=[{field,value}]`
   - `match=all`（并且）、`match=any`（或者）
   - `min_confidence=medium`
   - `only_done=true`
   - `skill_name=person-public-profile`
   - `limit` 默认 20
3. 需要依据或详情 → 对命中 `task_id` 调 `get_person_report`。列表问答最多展开前 **5** 份成报。
4. 姓名、机构、成报原句，且对不上字段 → `search_reports_by_keyword`，再 `get_person_report`。
5. `count=0` 或工具失败 → 明确说库中暂无，**禁止编造人物或经历**。

## 多轮

- 同一 Hermes session 追问。上一轮 `task_id` 留在对话里。
- 「把第一个展开」→ 直接 `get_person_report`，不要重搜。
- 「其中再筛澳门」→ 用上一轮条件再加字段，`match=all` 重新 `search_persons_by_tags`。
- 不要调用 `xw_submit_plan` / `xw_phase_done` / `xw_submit_tags`。

## 回答格式

先给命中人数与简表（姓名/行业/地区/task_id），再按需展开成报要点；依据来自 `profile` 与成报正文，标明不确定处。
