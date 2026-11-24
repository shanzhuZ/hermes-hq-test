# Person Report Query MCP（人物成报库查询）

供 **问答 Agent** 检索本库写报结果：`xw_person_tag` 结构化标签 + `xw_chat_task.answer_markdown` 成报正文。

**只读查询**，不做写报、不改标签。

---

## 工具

| 工具 | 作用 |
|------|------|
| `list_tag_dimensions` | 列出受控维度码 |
| `search_persons_by_tags` | 按标签筛写报任务（主检索） |
| `get_person_report` | 按 `task_id` 取成报正文 + 标签 |
| `search_reports_by_keyword` | 关键词模糊搜（兜底） |

### 典型调用链

1. `list_tag_dimensions`（可选，确认码）  
2. `search_persons_by_tags(filters=[{dimension_code,value:"yes"}], match="all")`  
3. 对命中 `task_id` 调 `get_person_report`  
4. 基于成报回答用户；无命中须说明库中暂无  

---

## 环境变量

复制 `.env.example` → `.env`，填写与 Java / xw-ingest 同一库：

```bash
HERMES_DB_HOST=192.168.3.124
HERMES_DB_PORT=3306
HERMES_DB_USER=root
HERMES_DB_PASSWORD=***
HERMES_DB_NAME=hermes-hq-test
```

依赖：

```bash
pip install -r requirements.txt
```

本地冒烟：

```bash
python -c "from query_client import list_dimensions; print(list_dimensions())"
```

---

## Hermes 配置（`config.yaml` / `mcp/mcp_servers.yaml`）

```yaml
  person-report-query:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-hq-test/mcp/servers/person-report-query-mcp/server.py
    env:
      HERMES_DB_HOST: ${HERMES_DB_HOST}
      HERMES_DB_PORT: ${HERMES_DB_PORT}
      HERMES_DB_USER: ${HERMES_DB_USER}
      HERMES_DB_PASSWORD: ${HERMES_DB_PASSWORD}
      HERMES_DB_NAME: hermes-hq-test
      PYTHONUTF8: '1'
      PYTHONIOENCODING: utf-8
      FASTMCP_SHOW_SERVER_BANNER: 'false'
    supports_parallel_tool_calls: true
    timeout: 60
    connect_timeout: 30
    tools:
      include:
        - list_tag_dimensions
        - search_persons_by_tags
        - get_person_report
        - search_reports_by_keyword
```

配置后需 **重启 Gateway** 才会加载新 MCP。
