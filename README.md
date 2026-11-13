# hermes-hq-test

人物**公开资料核查写报**试验仓。核心目标：

1. 模型**自主规划节点**（`xw_submit_plan`）  
2. 模型**自主修改节点状态**（`xw_phase_done` → MySQL `xw_task_phase`）  
3. 按最终成报模板 v3.1 **完成成报**（助手消息入库，不另存 `.md` / `.docx`）

业务 Skill：`skills/research/person-public-profile/`  
过程入库：`plugins/xw-ingest/`（`HERMES_DB_*` → 库 `hermes-hq-test`）  
成报契约：`skills/research/person-public-profile/references/report-template.md`

本仓**不**采用 hermes-hq 现网 `report_04` / `account-intelligence` 写死门闩编排；计划与阶段由模型自主决定。

## 启动

```powershell
cd D:\hermes-hq-test
.\scripts\init-hermes-runtime.ps1
.\chat.ps1 chat
```

`HERMES_HOME` 指向 `var\hermes`（由 init 从仓库根同步 config / .env，skills 与 xw-ingest 用联接）。

## MySQL

见 `.env`：`HERMES_DB_HOST` 等 → 库 `hermes-hq-test`。  
表结构：`sql/schema.sql`（`xw_chat_*` / `xw_task_phase` / `xw_tool_event` / `xw_task_hit` …）。

## 触发例

```text
人物公开资料核查，Isabel Jorge，职位 Técnica Superior Assessora Principal
```

更多说明：`docs/research-skills-triggers.md`。
