# Research Skill：触发与核心目标

本仓库业务 Skill：

| Skill | 用途 |
|-------|------|
| **`person-public-profile`** | 人物公开资料核查写报（八章 v3.1） |
| **`account-intelligence-collect`** | **01 账号信息采集**（三节：个人信息 / 核验依据 / 发文） |
| **`account-intelligence-expand`** | **02 账号扩建**（四节：扩建收集 / 多平台采集 / 核查 / 账号） |
| **`account-intelligence-verification`** | **03 账号核查**（多种子三节：基础信息 / 发言观点 / 核验结果） |

## 共同机制

1. 模型**自主规划节点**（`xw_submit_plan`）  
2. 模型**自主修改节点状态**（`xw_phase_done` → MySQL `xw_task_phase`）  
3. **终稿经助手消息入库**（不另存 `.md` / `.docx`）  
4. 采集工具结果由 `xw-ingest` 钩子写入业务表 + `collect_display_records`（`step_key=current_phase`）；图片另写 `collect_images`（HBase/本地原图）

单聊：`.\scripts\init-hermes-runtime.ps1` 后 `.\chat.ps1 chat`（`HERMES_HOME=var\hermes`）。  
任务若为 `auto`：先 `xw_set_skill(...)` 绑到对应业务 Skill。

进度与终稿落在 MySQL（`HERMES_DB_*` → 库 `hermes-hq-test`）。

---

## `person-public-profile`

| 项 | 内容 |
|----|------|
| **何时用** | 人物公开资料核查写报 |
| **触发词** | 人物公开资料、公开资料核查、人物核查报告、person-public-profile |
| **提问例** | `人物公开资料核查，Isabel Jorge，职位 …` |
| | `公开资料核查：姓名 ……（未提供社交链接请自行搜索）` |

粗进度示例：`analyze` → `main_account` → `maigret` → `account_confirm` → `public_web` → `posts` → `report` → `tag`。  
无社交可缩短为：`analyze` → `public_web` → `report` → `tag`。

成报：先 `phase_done(report)`，再输出 v3.1 中文正文（首行 `# {姓名} 公开资料核查报告`），再 `xw_submit_tags`。

---

## `account-intelligence-collect`（01）

| 项 | 内容 |
|----|------|
| **何时用** | 已有种子账号，做跨平台/单平台信息采集 |
| **触发词** | 账号采集、账号信息采集、01采集、account-intelligence-collect |
| **提问例** | `账号信息采集：Twitter @elonmusk，需要跨平台` |
| | `01采集 微博某某，不要跨平台` |

粗进度示例：`seed` → `maigret` → `profiles` → `account_confirm` → `posts` → `report`。  
单平台：`seed` → `account_confirm` → `posts` → `report`。

**禁止** web_search/browser 补候选。  
成报：先 `phase_done(report)`，再输出三节（首行 `## 一、个人信息`）；**无** `xw_submit_tags`。

---

## `account-intelligence-expand`（02）

| 项 | 内容 |
|----|------|
| **何时用** | 已有种子账号，做跨平台扩建与核查（默认跨平台） |
| **触发词** | 账号扩建、02扩建、account-intelligence-expand、account-expansion |
| **提问例** | `账号扩建：Twitter @elonmusk` |
| | `02扩建 微博某某` |

粗进度示例：`seed` → `maigret` → `profiles_posts` → `streams` → `account_verify` → `report`。  

与 01 差异：步骤 3 **主页+发文同批**；成报**四节**；第四节**仅 HIGH+种子**。  
**禁止** web_search/browser/terminal。  
有 `avatar_url` 时须调 OCR + `image-analysis`；钩子写入 `collect_display_records`（`image_analysis`）与 `collect_images`（HBase/本地原图）。  
成报：先 `phase_done(report)`，再输出四节（首行 `## 一、账号扩建收集`）；**无** `xw_submit_tags`。

---

## `account-intelligence-verification`（03）

| 项 | 内容 |
|----|------|
| **何时用** | 用户给出**多个种子账号**，做主页+发文+双流比对核验（不做 Maigret 扩建） |
| **触发词** | 账号核查、03核查、account-intelligence-verification、account-verification |
| **提问例** | `账号核查：Twitter @a 与 YouTube b 是否同一人` |
| | `03核查 Twitter @elonmusk 微博某某` |

粗进度示例：`seed` → `profiles` → `posts` → `streams` → `match` → `report`。  

与 01/02 差异：**多种子**互相比对；**禁止 maigret**；成报三节首行 `## 一、账号基础信息`。  
**禁止** web_search/browser/terminal。  
有 `avatar_url` 时须调 OCR + `image-analysis`；钩子写入 display + `collect_images`。  
成报：先 `phase_done(report)`，再输出三节；**无** `xw_submit_tags`。

---

## 辅助 Skill（非业务白名单）

| Skill | 用途 |
|-------|------|
| `person-relation-tag-query` | 离线人员库 |
| `org-relation-query` | 离线组织库 |
| `entity-library-query` | 弱标签离线库口径 |

不得替代 `xw_set_skill` / `xw_submit_plan` 业务绑定。
