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
| POST | `/api/tasks/start` | 新建任务（202） |
| POST | `/api/collect/start` | 同上，默认 skill=collect |
| GET | `/api/tasks/{taskId}` | 任务概要 |
| GET | `/api/tasks/{taskId}/tree` | **节点进度树**（轮询） |
| POST | `/api/tasks/{taskId}/end` | **停止任务** → cancelled |
| GET | `/api/history/tasks` | **历史列表**（page/pageSize/skillName/status） |
| GET | `/api/history/tasks/{taskId}` | 历史详情（含成报与 phases） |

### 新建任务示例

```bash
curl -s -X POST http://127.0.0.1:4378/api/tasks/start \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"账号信息采集：Twitter @elonmusk，需要跨平台\",\"skillName\":\"collect\"}"

# 02 账号扩建
curl -s -X POST http://127.0.0.1:4378/api/tasks/start \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"账号扩建：Twitter @elonmusk\",\"skillName\":\"expand\"}"
```

响应含 `taskId`、`pollTreeUrl`。进度由 xw-ingest Hook 写 `xw_task_phase`；前端轮询 `/tree`。  
`skillName`：`collect`/`01`、`expand`/`02`、`person`。

### 停止

```bash
curl -s -X POST http://127.0.0.1:4378/api/tasks/{taskId}/end
```

### 历史

```bash
curl -s "http://127.0.0.1:4378/api/history/tasks?page=1&pageSize=20&skillName=collect"
```

## 与 xa / CLI 的差异

| | hermes-xa | hermes-hq（本模块） |
|--|-----------|---------------------|
| 任务表 | `hermes_tasks` | `xw_chat_task` |
| 步骤表 | `collect_phase_steps` | `xw_task_phase`（模型 `xw_submit_plan`） |
| 会话 | Gateway session ≈ session_id | `xw_chat_session.hermes_session_id` + 业务 `session_id` |
