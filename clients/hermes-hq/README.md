# hermes-hq（Java 任务 API）

对接库 `hermes-hq-test` 的 `xw_*` 表，参考 hermes-xa 的创建 / 结束 / 树 / 历史模式。

## 技术栈

- JDK 8、Spring Boot 2.6.13、MyBatis
- 默认端口 **4378**（与 xa 的 4377 错开）

## 启动

```bash
# 1) 可选：扩展 cancelled 状态注释
mysql -h192.168.3.124 -uroot -p < ../../sql/024_xw_chat_task_cancelled.sql

# 2) 确保本机 Hermes Gateway 在 8642（与 application.yml 中 api-key 一致）
# 3) 启动
cd clients/hermes-hq
mvn spring-boot:run
```

环境变量可覆盖：`HERMES_GATEWAY_BASE_URL`、`HERMES_GATEWAY_API_KEY`。

## API

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/login` | **账密登录**（对齐 xa；查 ES `hermes_xa_login_info`） |
| POST | `/api/conversations` | **新建会话**（201；对齐 xa；返回 Gateway `sessionId`） |
| POST | `/api/tasks/start` | 新建任务（202） |
| POST | `/api/collect/start` | 同上，默认 skill=collect |
| GET | `/api/tasks/{taskId}` | 任务概要 |
| GET | `/api/tasks/{taskId}/tree` | **节点进度树**（轮询；成报仅 preview） |
| GET | `/api/tasks/{taskId}/nodes/{nodeId}` | **节点元数据**（phase / user_query / summary） |
| GET | `/api/tasks/{taskId}/steps/{stepKey}/data` | **节点展示数据**（display records） |
| GET | `/api/tasks/{taskId}/final-answer` | **成报全文**（对齐 xa；ready/content） |
| POST | `/api/tasks/{taskId}/end` | **停止任务** → cancelled |
| GET | `/api/history/tasks` | **历史列表**（page/pageSize/taskType/status；字段对齐 xa） |
| GET | `/api/history/tasks/{taskId}` | 历史详情（含 `report`=final-answer 与 phases） |
| DELETE | `/api/history/tasks/{taskId}` | **删除历史任务 / Excel 批次**（进行中先停再删；batchId 整批清） |
| POST | `/api/qa/sessions` | **新建对话**（向 Hermes 申请 session） |
| POST | `/api/qa/chat` | **唯一问答接口**（SSE 多轮流式；必填 sessionId） |
| GET | `/api/qa/sessions/{sessionId}` | **会话详情**（按 sessionId，含多轮 turns） |
| POST | `/api/report/batch/parse` | **Excel 解析**（multipart `file`；对齐 xa） |
| POST | `/api/report/batch/start` | **Excel 批量下发**写报（202；对齐 xa） |
| POST | `/api/report/batch/status` | **Excel 批次状态**轮询（对齐 xa；`done`→`completed`） |
| POST | `/api/report/export/word` | **批量导出 Word**（ZIP；对齐 xa） |

### 登录（对齐 xa）

查 ES 索引 `hermes_xa_login_info`（默认 `https://192.168.3.226:9201`，可用 `ES_LOGIN_*` 覆盖）。

```bash
curl -s -X POST http://127.0.0.1:4378/api/login \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"xxx\",\"password\":\"yyy\"}"
# 成功：{ "code":200, "message":"登录成功", "totalCount":1, "totalPage":1, "records":{"user_id":"..."} }
# 失败：code=400，message 为错误说明
```

### 新建会话（可选，对齐 xa）

```bash
curl -s -X POST http://127.0.0.1:4378/api/conversations
# → 201 { "sessionId": "<Hermes Gateway session>" }
# 可原样作为 start 的 sessionId / hermesSessionId；不调此接口时 start 也会自动建
```

### 新建任务示例

```bash
curl -s -X POST http://127.0.0.1:4378/api/tasks/start \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"账号信息采集：Twitter @elonmusk，需要跨平台\",\"skillName\":\"collect\",\"userId\":\"登录返回的user_id\",\"payload\":{\"platform\":\"twitter\",\"handle\":\"elonmusk\"}}"
# userId 可选：登录 POST /api/login 返回的 records.user_id，写入 xw_chat_task.user_id

# 02 账号扩建
curl -s -X POST http://127.0.0.1:4378/api/tasks/start \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"账号扩建：Twitter @elonmusk\",\"skillName\":\"expand\"}"
```

响应含 `taskId`、`pollTreeUrl`。进度由 xw-ingest Hook 写 `xw_task_phase`；前端轮询 `/tree`。  
`skillName`：`collect`/`01`、`expand`/`02`、`verify`/`03`、`person`。  
可选 `payload` / `payloadJson` / `extra`：原样写入 `xw_chat_message.payload_json`；历史列表 `payload`、节点 `GET .../nodes/user_query` 的 `payload`、历史详情 `question.payload` 回显（对齐 xa）。

### 节点详情 / 步骤数据

```bash
# 元数据（树节点 id = phase_code，如 seed / profiles / streams）
curl -s "http://127.0.0.1:4378/api/tasks/{taskId}/nodes/seed"

# 该步骤展示卡片（collect_display_records）
curl -s "http://127.0.0.1:4378/api/tasks/{taskId}/steps/seed/data"
```

### 成报全文

```bash
curl -s "http://127.0.0.1:4378/api/tasks/{taskId}/final-answer"
# ready=true 且 type=summary 时 content 为 Markdown 成报
```

### 停止

```bash
curl -s -X POST http://127.0.0.1:4378/api/tasks/{taskId}/end
```

### 历史

列表项含 `taskType`（中文）/`taskTypeCode`（collect|expand|verify|report）、`status`（`done`→`completed`）、`statusLabel`（已完成/失败…）。  
筛选用 `taskType=report`、`status=completed` 即可（内部映射到 skill / `done`）。

```bash
curl -s "http://127.0.0.1:4378/api/history/tasks?page=1&pageSize=20&taskType=report&status=completed"
curl -s "http://127.0.0.1:4378/api/history/tasks/{taskId}"   # 含 report 全文
curl -s -X DELETE "http://127.0.0.1:4378/api/history/tasks/{taskId}"
# → { ok, taskId, kind:task|excel, stopped, deleted:{...}, videoFilesDeleted:false }
# 普通任务 / Excel batchId 均可；pending/running 会先停止再删
# Excel：DELETE /api/history/tasks/{batchId} → 停批内全部进行中子任务并删批次+人员+子任务
```

### 问答（多轮 + 流式）

表：`xw_qa_turn`（一轮一 `task_id`；同 `session_id` 追问）。  
先执行：`sql/027_xw_qa_turn.sql`。

```bash
# 1) 前端点「新加对话」→ 向 Hermes 申请 session
curl -s -X POST http://127.0.0.1:4378/api/qa/sessions \
  -H "Content-Type: application/json" \
  -d "{\"title\":\"人物库问答\"}"
# → { sessionId, hermesSessionId, ... }

# 2) 唯一问答接口（必填 sessionId）；每轮带 person-report-qa 的 system_message
# SSE：meta / delta / done。模型应走 person-report-query MCP
curl -N -X POST http://127.0.0.1:4378/api/qa/chat \
  -H "Content-Type: application/json" \
  -d "{\"sessionId\":\"sess_xxx\",\"message\":\"简介一下最近写报库里偏外向的人\"}"

# 追问：仍调同一 /chat，带同一 sessionId
curl -N -X POST http://127.0.0.1:4378/api/qa/chat \
  -H "Content-Type: application/json" \
  -d "{\"sessionId\":\"sess_xxx\",\"message\":\"其中学历偏高的呢？\"}"

# 3) 详情按 sessionId
curl -s "http://127.0.0.1:4378/api/qa/sessions/sess_xxx"
```

### Excel 批量公开资料核查（契约对齐 xa，前端可零改动）

先执行：`sql/028_xw_batch_excel.sql`（表名与 xa 一致：`report_batch_excel`）。

```bash
# 1) 解析
curl -s -X POST http://127.0.0.1:4378/api/report/batch/parse \
  -F "file=@guest_list.xlsx"
# → { fileName, total, headers, persons:[{rowId,selected,headers,fields,name,...}], message }

# 2) 确认后下发（可删改 persons；selected=false 跳过）
curl -s -X POST http://127.0.0.1:4378/api/report/batch/start \
  -H "Content-Type: application/json" \
  -d "{\"fileName\":\"guest_list.xlsx\",\"persons\":[{\"rowId\":\"1\",\"selected\":true,\"name\":\"张三\",\"headers\":[\"姓名\",\"职位\"],\"fields\":{\"姓名\":\"张三\",\"职位\":\"工程师\"}}]}"
# → 202 { batchId, fileName, total, success, failed, status, tasks:[{ok,taskId,sessionId,...}] }

# 3) 轮询（allDone/allstatus=true 可停）
curl -s -X POST http://127.0.0.1:4378/api/report/batch/status \
  -H "Content-Type: application/json" \
  -d "{\"batchId\":\"guest_list_xxx\",\"taskIds\":[\"task_xxx\"]}"
```

单批上限 50 人；子任务 skill=`person-public-profile`；进度仍用 `/api/tasks/{taskId}/tree`。

### 批量导出 Word（ZIP，对齐 xa）

```bash
# taskIds / batchIds 至少一个；也可传单个 batchId
curl -s -X POST http://127.0.0.1:4378/api/report/export/word \
  -H "Content-Type: application/json" \
  -d "{\"batchIds\":[\"guest_list_xxx\"]}" \
  -o reports.zip
# 成功：application/zip；响应头 X-Export-Count / X-Skip-Count
# 无终稿或参数错误：JSON 400
```

每人一个 `姓名_task前8位.docx`，仅导出已有 summary 成报的任务。

## 与 xa / CLI 的差异

| | hermes-xa | hermes-hq（本模块） |
|--|-----------|---------------------|
| 任务表 | `hermes_tasks` | `xw_chat_task` |
| 步骤表 | `collect_phase_steps` | `xw_task_phase`（模型 `xw_submit_plan`） |
| 会话 | Gateway session ≈ session_id | `xw_chat_session.hermes_session_id` + 业务 `session_id` |
