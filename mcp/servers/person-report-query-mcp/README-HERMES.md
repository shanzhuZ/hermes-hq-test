# Person Report Query MCP

供 **问答 Agent** 检索本库写报结果：`xw_tag_person_profile` 人物画像 + `xw_chat_task.answer_markdown` 成报正文。

## 工具

1. `list_tag_dimensions` — 列出可筛字段（test.json）
2. `search_persons_by_tags(filters=[{field,value}], match="all")` — 按画像字段筛人
3. `get_person_report(task_id)` — 读成报 + profile
4. `search_reports_by_keyword(keyword)` — 姓名/正文兜底

## 示例

```json
{"field": "industry", "value": "法律"}
{"field": "age_generation", "value": "80后"}
{"field": "research_evidence.confidence", "value": "high"}
```

兼容旧参数名 `dimension_code`（等同 `field`）。
