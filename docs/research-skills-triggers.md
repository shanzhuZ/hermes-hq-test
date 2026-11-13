# Research Skill：触发与核心目标

本仓库业务写报仅 **`person-public-profile`（人物公开资料核查）**。

## 核心目标

1. 模型**自主规划节点**（`xw_submit_plan`）  
2. 模型**自主修改节点状态**（`xw_phase_done` → MySQL `xw_task_phase`）  
3. 按最终成报模板 v3.1 **完成成报**（助手消息入库；不另存 `.md` / `.docx`）

单聊：`.\scripts\init-hermes-runtime.ps1` 后 `.\chat.ps1 chat`（`HERMES_HOME=var\hermes`）。  
任务若为 `auto`：先 `xw_set_skill(person-public-profile)`。

---

## `person-public-profile`

| 项 | 内容 |
|----|------|
| **何时用** | 人物公开资料核查写报 |
| **触发词** | 人物公开资料、公开资料核查、人物核查报告、person-public-profile |
| **提问例** | `人物公开资料核查，Isabel Jorge，职位 Técnica Superior Assessora Principal` |
| | `公开资料核查：姓名 ……（未提供社交链接请自行搜索）` |

粗进度示例：`analyze` → `main_account` → `maigret` → `account_confirm` → `public_web` → `posts` → `report`。  
无社交链接可缩短为：`analyze` → `public_web` → `report`。跳过步 `phase_done` 记 done 即可。

成报：先 `phase_done(report)`，再输出 v3.1 中文正文。

进度与终稿落在 MySQL（`HERMES_DB_*` → 库 `hermes-hq-test`：`xw_task_phase` / `xw_chat_task` 等），不是 Hermes 本地 kanban/state 流程表。

---

## 辅助 Skill（非业务白名单）

| Skill | 用途 |
|-------|------|
| `person-relation-tag-query` | 离线人员库 |
| `org-relation-query` | 离线组织库 |
| `entity-library-query` | 弱标签离线库口径 |

写报场景下辅助技能**可不落盘**；不得替代 `xw_submit_plan` 业务绑定。
