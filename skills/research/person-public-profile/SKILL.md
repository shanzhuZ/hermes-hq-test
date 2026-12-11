---
name: person-public-profile
description: "RULES for person public-materials verification report. Core: model autonomously plans phases (xw_submit_plan), updates phase status (xw_phase_done), then xw_submit_tags(profile=test.json) BEFORE the Chinese final report (v3.1) via assistant message—no .md/.docx file. Search social links if missing; if none found skip social pipeline to public_web. Triggers: 人物公开资料, 公开资料核查, 人物核查报告, person-public-profile."
version: 1.3.6
author: hermes-hq
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [person, public-profile, osint, 人物公开资料, 公开资料核查, 未核实, 原文链接, maigret, 自主规划, 目标人物图片, LinkedIn, Crustdata, 多平台发文]
    related_skills: [person-report-qa, person-relation-tag-query, entity-library-query, org-relation-query, avatar-identity-comparison]
---

# 人物公开资料核查写报（person-public-profile）

## 核心目标（人物公开资料写报）

让模型：

1. **自主规划节点** → `xw_submit_plan(steps=...)`（计划不写死在代码）  
2. **自主修改节点状态** → 每阶段 `xw_phase_done(phase_code=...)`（进度写入 MySQL `xw_task_phase`）  
3. **完成成报** → 按最终成报模板 v3.1 输出中文报告正文（助手消息入库；**不**另存 `.md` / `.docx`）

用户输入**人物姓名**（及可选社媒链接）。无社交链接则自行搜索；搜不到则跳过社媒管线，走公开网页检索后仍须成报。

成报格式：[references/report-template.md](references/report-template.md)（对齐 hermes-hq 最终成报 v3.1）。  
采集降级与工具优先级：[references/osint-tactics.md](references/osint-tactics.md)。  
打标维度（成报前）：[references/tag-dimensions.md](references/tag-dimensions.md)。

## 采集工具优先级（全流程强制 · 除 analyze 白名单外）

对**已识别平台**的主页/发文采集，必须按下列顺序，**禁止**一上来就用 firecrawl 硬刮有 MCP 的平台：

1. **平台专用 MCP（最高优先）**  
   例：X/Twitter → `twitter` MCP；YouTube → `youtube` MCP；微博 → `weibo` MCP；B 站 → `bilibili` MCP；Reddit → `reddit` MCP；跨平台发现 → `maigret` MCP；**LinkedIn 简历/人脉结构化** → `crustdata` MCP（`linkedin_resume` 阶段）。  
   调用前可用 `tool_search` / `tool_describe` **确认工具名**；不得因搜了一轮没找到就断言「无 twitter MCP」。
2. **Apify（无专用 MCP 或 MCP 明确失败时）**  
   例：Instagram / TikTok / Facebook / Telegram / GitHub 等本机 Apify Actor。
3. **Firecrawl**（search / scrape；含内置 `web_search`/`web_extract` 与 `mcp__firecrawl__*`）  
   仅当 1、2 均不可用、报错或返回空，或目标是**普通网页**（官网、新闻、讲者页）时使用。  
   内置层若报 `Payment Required` / 402 / 额度不足 → **立刻**改调 `mcp__firecrawl__firecrawl_search` / `firecrawl_scrape`，禁止连打、禁止因此改走 browser。
4. **terminal**（末位；**禁止 browser**）  
   `analyze` 阶段禁止 terminal；短链 `curl -sI -L` 仅 `main_account` 及之后允许。  
   **全流程禁止** `browser_*` / `browser_exec` / `browser_navigate` 等浏览器工具（部署环境通常无桌面 Chrome，不得依赖远程调试授权）。

**硬约束：**

- 用户已给 `x.com` / `twitter.com` / YouTube / 微博等链接时：`main_account` / `posts` **必须先调对应 MCP**，不得直接 `firecrawl_scrape` 该主页。  
- MCP 失败（超时、鉴权、空结果）→ 在阶段备注写明原因 → 再降级 Apify → 再 firecrawl。  
- `public_web` 采非社媒网页时，firecrawl / `web_extract` 为首选；失败标「未核实」，**不要**降级 browser。一旦落到社媒主页/发文 URL，仍回到本优先级。

## 粗进度规划（必须先做 · 模型自主）

1. **立刻**调用 `xw_submit_plan`，**必须传 `steps`**（`phase_code` / `phase_name` / 可选 `parent_code` / `seq`）。  
2. **禁止** `use_default` 或空 `steps`。代码**不预插**任何业务节点，树长什么样完全由本次计划决定。  
3. **父子嵌套（推荐）**：先规划粗阶段**父节点**（不传 `parent_code`），细步带 `parent_code=父的 phase_code` 挂在父下，前端才会套壳、层次更清晰。同一批 `steps` 里父须先于子出现。运行中再拆用 `xw_add_phase_steps(parent_code=...)`。  
4. 可按任务增删/改名/合并步骤；有社交线索时建议覆盖下方能力；**无社交时可在提交计划时省略** `main_account` / `maigret` / `account_confirm` / `posts`，或提交后快速 `phase_done` 带过（状态记 `done` 即可，备注写 skipped 原因）。节点仍由模型自拟，**代码不预插、不校验**下列相位是否存在。  
   - **多平台双采（强烈建议）**：凡已确认属本人的主流平台链接（X/Twitter、YouTube、LinkedIn、Facebook、微博、Instagram、TikTok 等），规划时宜覆盖 **账号信息**（`main_account` 或按平台拆子步）+ **发文/动态**（挂在 `posts` 下按平台拆，如 `posts_twitter` / `posts_youtube` / `posts_linkedin` / `posts_facebook`）。**避免**只采其中一个平台的发文、对其余本人平台只记链接不采。工具失败可降级并备注，不必为凑节点硬编内容。  
   - **建议**规划 `person_image`（目标人物图片：研判 + 成报选图）；有认定账号时建议排在 `account_confirm` 后，无社交时建议排在 `public_web` 后。无任何候选图 URL 时可省略或快速 `phase_done`（备注写明原因）。  
   - **有本人 LinkedIn**（`linkedin.com/in/...`）：**强烈建议**规划 `linkedin_resume`（简历 enrich / Crustdata）**以及** `posts_linkedin`（领英动态，同样优先 Crustdata social posts）；无 LinkedIn 则两者都省略，勿硬搜。运行中才发现领英时可用 `xw_add_phase_steps` 追加。  
5. 每完成一阶段 → `xw_phase_done(phase_code=...)`；父节点下仍有未完成子节点时禁止收口父节点。  
6. **运行中追加节点（可选）**：发现新平台账号、亲友线索、本人领英等需要拆分子任务时，调用 `xw_add_phase_steps` 写入子节点（仅入库；**何时加、加什么由模型决定**）。多平台发文优先在此拆子步，而不是把所有平台挤进一个笼统的「发文」名却只采 X。  
7. **结构化打标（必做，若计划含 `tag`；须在成报之前）**：采集结束后、成报正文之前，调用 `xw_submit_tags(profile=...)`（test.json 画像对象，见 tag-dimensions），再 `xw_phase_done(tag)`。  
   - 依据：**已采公开证据**（及拟写入成报的事实）；此阶段**禁止新检索**、禁止输出成报正文。  
   - 无依据字段填 `[]` / `""`，禁止硬猜。  
8. **撰写**：打标完成后再单独 `xw_phase_done(report)`（**不夹带终稿**）；工具返回后再输出完整中文成报正文；成报回合**不要**再调工具。  

若任务仍为 `auto`：先 `xw_set_skill(skill_name=person-public-profile)`，再执行规划。

### 成报前打标（`tag` / `xw_submit_tags`）

基于**已采公开证据**提交完整 `profile` 对象，写入 `xw_tag_person_profile`。  
必填 `person_name`（调研目标主名称）。  
数组字段每条必须是 `{value, source_urls|note}`（有取值必带佐证）；空字段填 `[]`。  
`social_links` 每键为 `{url, source_urls|note}`，未认定 `url=""`。  
**顺序强制：`tag` → `report`（先打标，后成报）**，避免成报 `text_response(stop)` 后会话结束导致 tag 被跳过。  
详情见 [references/tag-dimensions.md](references/tag-dimensions.md)。禁止硬猜。

### 运行中追加子节点（`xw_add_phase_steps`）

工具只做 MySQL `xw_task_phase` 插入；**不**替你决定业务时机。可挂在已有父节点下（`parent_code`），也可追加顶层步骤。

示例（发文按平台拆分）——认定后发现 X + YouTube + LinkedIn（**强烈建议**有几个本人平台就拆几路，不要只采 X）：

```json
{
  "parent_code": "posts",
  "steps": [
    {"phase_code": "posts_twitter", "phase_name": "X平台发文采集"},
    {"phase_code": "posts_youtube", "phase_name": "YouTube发文采集"},
    {"phase_code": "posts_linkedin", "phase_name": "领英动态采集（Crustdata）"}
  ]
}
```

然后分别 `xw_phase_done(posts_twitter)` / …，子节点都完成后才能 `xw_phase_done(posts)`。Facebook 等同理可加 `posts_facebook`（Apify → firecrawl）。

示例（以后深度画像·亲友，同样工具）：

```json
{
  "parent_code": "kin_analysis",
  "steps": [
    {"phase_code": "kin_alice", "phase_name": "亲友Alice资料采集"},
    {"phase_code": "kin_bob", "phase_name": "亲友Bob资料采集"}
  ]
}
```

约定：`phase_code` 全局唯一；已存在则跳过；父节点下仍有未完成子节点时禁止收口父节点。

### 规划示例（可改写；可因无社交而缩短）

扁平写法仍可用；**推荐父子套壳**（父无 `parent_code`，子挂父）：

```json
{
  "steps": [
    {"phase_code": "intake", "phase_name": "信息采集", "seq": 1},
    {"phase_code": "analyze", "phase_name": "分析（判断是否有/能否搜到社交链接）", "parent_code": "intake", "seq": 2},
    {"phase_code": "main_account", "phase_name": "主账号采集", "parent_code": "intake", "seq": 3},
    {"phase_code": "maigret", "phase_name": "maigret跨平台发现", "parent_code": "intake", "seq": 4},
    {"phase_code": "account_confirm", "phase_name": "账号认定", "parent_code": "intake", "seq": 5},
    {"phase_code": "linkedin_resume", "phase_name": "领英简历（Crustdata）", "parent_code": "intake", "seq": 6},
    {"phase_code": "person_image", "phase_name": "目标人物图片", "parent_code": "intake", "seq": 7},
    {"phase_code": "public_web", "phase_name": "公开网页检索", "parent_code": "intake", "seq": 8},
    {"phase_code": "posts", "phase_name": "认定发文采集", "parent_code": "intake", "seq": 9},
    {"phase_code": "output", "phase_name": "打标与成报", "seq": 10},
    {"phase_code": "tag", "phase_name": "结构化打标", "parent_code": "output", "seq": 11},
    {"phase_code": "report", "phase_name": "公开资料报告生成", "parent_code": "output", "seq": 12}
  ]
}
```

无社交示例（允许）：`analyze` → `public_web` → `person_image` → `tag` → `report`（可同样挂在自定父壳下；`person_image` 无候选图时可省略；无 LinkedIn 则不要规划 `linkedin_resume` / `posts_linkedin`）。

有 LinkedIn、无其它社媒时：**强烈建议** `linkedin_resume` + `posts_linkedin` + `person_image` + `public_web` → `tag` → `report`（简历与动态分开规划）。

### 社交链接分支

| 情况 | 做法 |
|------|------|
| 已提供社交链接 | 校验后走主账号 → maigret → 认定 → **有本人领英则 `linkedin_resume`** → **目标人物图片** → 公开网页 → **按本人平台拆分发文** → **打标 → 成报** |
| 未提供 | `analyze` **必须自行搜索**（工具白名单见下） |
| 搜到 | 冻结链接后走社媒管线（含 `person_image`；含本人领英则含 `linkedin_resume` + 建议 `posts_linkedin`；其它本人平台同样建议账号+发文） |
| 搜不到 | 省略/带过社媒相关步 → **`public_web` 为主路径** → **建议 `person_image`** → **打标 → 成报**；第七章账号认定写明未见可靠社交账号 |

禁止：无链接仍编造主页；搜不到社交就停止写报。

禁止在未 `xw_submit_plan` 成功前大规模检索或写终稿。

### `analyze` 阶段工具硬约束（强制）

本阶段只做一件事：判断任务是否已有社交链接；若无，则**搜索**能否找到可靠社交主页。

**仅允许（搜索类）：**

- 内置 `web_search`
- Firecrawl MCP 搜索：`mcp__firecrawl__firecrawl_search`（或本机已注册的 firecrawl search 同义名）

**通道切换（强制）：**

- 内置 `web_search` 返回 `Payment Required` / 402 / Insufficient credits / 额度不足 → **立即**改用 `mcp__firecrawl__firecrawl_search`，阶段备注写「内置 web 额度不足，改走 firecrawl MCP」。
- **禁止**因此改调 browser；**禁止**对同一内置通道连打多轮空额度请求。

**明确禁止（analyze 阶段）：**

- **一切 browser 工具**（`browser_exec` / `browser_*` / 远程调试 Chrome 等）
- `terminal` / shell / `curl` / 自写爬虫脚本
- `write_file` + 本地浏览器脚本绕道
- maigret / twitter MCP 深采 / identity-mcp（这些留给后续阶段）

用户已提供社交链接时：`analyze` 只做校验与冻结字段，**不要**为搜链接调用 `terminal`。  
搜不到：写明原因 → `phase_done(analyze)` → 按分支跳过社媒管线。

## When to Use

「人物公开资料 / 公开资料核查 / 人物核查报告 / person-public-profile」，或给出姓名要按模板写报。

## 分析阶段冻结字段

| 字段 | 说明 |
|------|------|
| `seed_name` | 用户姓名 |
| `social_links_from_user` | 任务是否自带社交链接 |
| `social_links_found` | 是否拿到可靠链接 |
| `seed_links` | 链接列表；没有则空 |
| `skip_social_pipeline` | true 时跳过社媒管线 |
| `aka_note` | 曾用名/异写；无则「未发现」 |

### 目标人物图片冻结字段（建议在 `person_image` 阶段产出）

技术环节见 `avatar-identity-comparison`（OCR→Vision 降级、选图口径）。**代码不强制**本阶段必须存在；成报照片**优先**消费下列冻结结果。

| 字段 | 说明 |
|------|------|
| `person_photo_url` | 拟作成报的本人图 http(s) URL；无可核验图则空 |
| `person_photo_source_url` | 来源页 URL |
| `person_photo_source_label` | 来源机构/页面简述 |
| `person_photo_kind` | `avatar` \| `web` \| `post` \| `none` |
| `likeness_verdict` | `likely_self` \| `unclear` \| `not_person` \| `other_person` \| `no_image` |
| `likeness_confidence` | `高` \| `中` \| `低` |

成报规则：仅当 `likeness_verdict=likely_self` 且 `person_photo_url` 为合法 http(s) 时输出文首照片；否则**整段省略**（禁止占位、「暂无照片」、同名他人图）。打标禁止凭照片推测年龄。

### 领英简历冻结字段（建议在 `linkedin_resume` 阶段产出）

**仅当**已有本人 LinkedIn 主页 URL（`linkedin.com/in/...`，含 `lnkd.in` 短链解析后）时规划本阶段；代码不强制。优先用 Crustdata MCP 拉简历结构化数据，**不要**对 LinkedIn 主页直接 firecrawl/browser。

| 字段 | 说明 |
|------|------|
| `linkedin_url` | 认定后的本人领英主页 http(s) |
| `linkedin_enrich_status` | `ok` \| `not_found` \| `error` \| `skipped` |
| `linkedin_headline` | 职位/headline；无则空 |
| `linkedin_summary` | about/summary 摘要；无则空 |
| `linkedin_experience_note` | 经历要点（公司/职称/时间）压缩说明；供成报教育/履历与打标 |
| `linkedin_education_note` | 教育要点；无则空 |

## 各阶段建议工具

| phase | 允许 / 建议工具 |
|-------|------------------|
| `analyze` | **仅** `web_search` 与/或 `mcp__firecrawl__firecrawl_search`；内置 402→立刻换 MCP；**禁止 browser / terminal**；不做平台深采 |
| `main_account` | **强烈建议覆盖所有已认定本人平台**的主页/账号字段。**先平台 MCP**（X→twitter，YT→youtube，微博→weibo…；领英账号侧可与 Crustdata enrich 互补）→ 失败再用 Apify（FB/IG/TikTok 等）→ 再 firecrawl；短链可用 terminal `curl -sI -L`；**禁止 browser** |
| `maigret` | maigret MCP（Claimed 须抽验）；抽验可用 terminal；**禁止 browser** |
| `account_confirm` | 交叉互指；补采仍遵守 MCP→Apify→firecrawl；**建议**对每条认定结论调用 `xw_submit_display_records`（无工具结果时前端才有卡片）；**禁止 browser** |
| `linkedin_resume` | **有本人领英 URL 才跑**（简历结构化，与发文分开）。先 `tool_search`/`tool_describe` 确认 Crustdata 工具名（常见：`mcp__crustdata__crustdata_people_enrich_v2`）。用该 URL 调用 enrich，`fields` 至少含 `experience`、`education`、`skills`、`basic_profile`（需要网络元数据时可加 `professional_network`）。**查到数据后**调用 `xw_submit_linkedin_resume(linkedin_url=..., enrich_result=返回体)` 写入 ES（自动带 taskId）；无数据/失败则不要调用入库。**默认不要**调 contact enrich（邮箱/电话）。失败：备注原因 → 可降级 firecrawl 摘公开可见文本，仍**禁止 browser**。结束**建议** `xw_submit_display_records` + 冻结上方字段 |
| `person_image` | **有认定账号**：优先头像/封面 URL（平台高清变体见 avatar-identity-comparison）→ OCR + `mcp__image_analysis__analyze_image`（可降级 `vision_analyze`）；必要时再抽 1～2 张帖图。**无社交**：在 `public_web` 线索上选人像 URL，或缺图时本阶段 firecrawl/`web_search` 补搜。结束时**建议** `xw_submit_display_records` 写研判卡 + 是否选作成报照片；冻结上方图片字段；**禁止 browser** |
| `public_web` | 普通网页用 `web_extract` / firecrawl scrape\|search；内置 extract 失败→同 URL 改 `firecrawl_scrape`；可选 org-mcp / identity-mcp；碰到社媒 URL 仍优先 MCP；**禁止 browser** |
| `posts` | **强烈建议**：对每个已认定本人平台各采一程发文/动态（多平台时用 `xw_add_phase_steps` 拆 `posts_*`，避免只采 X）。工具：X→twitter MCP；YT→youtube MCP；**领英→Crustdata**（`tool_search` 确认 `crustdata_social_post*` / 按作者拉帖等实名）→ 失败再 Apify/firecrawl；Facebook/IG/TikTok→Apify→firecrawl。保留原文链接；空结果写明「未见公开动态」即可，**禁止 browser** |
| `tag` | 成报前 `xw_submit_tags(profile=test.json形状)` → `xw_phase_done(tag)`；无新检索 |
| `report` | 打标完成后：仅 `xw_phase_done(report)` → 输出成报正文（本回合尽量无工具） |

### 前端展示入库（后台钩子为主）

采集类工具返回后，`xw-ingest` 的 `post_tool_call` 会按当前 `current_phase` 自动写入 `collect_display_records`（能映射则业务表+展示双写；不能映射则仅展示）。**模型无需为采集结果再调入库工具。**

纯判断节点（如 `account_confirm`、`person_image`、`linkedin_resume`）若本阶段没有采集工具结果或还需写研判结论，**建议**显式 `xw_submit_display_records`：

```json
{
  "step_key": "account_confirm",
  "records": [
    {
      "record_title": "X @example",
      "data_type": "verdict",
      "platform": "twitter",
      "account_id": "example",
      "fields": [
        {"label": "认定结果", "value": "confirmed"},
        {"label": "依据", "value": "主页署名与任务姓名一致"},
        {"label": "主页", "value": "https://x.com/example"}
      ]
    }
  ]
}
```

`person_image` 研判卡示例（OCR/Vision 工具结果仍由钩子自动入库；本卡写结论）：

```json
{
  "step_key": "person_image",
  "records": [
    {
      "record_title": "目标人物图片研判",
      "data_type": "verdict",
      "stream_type": "image",
      "fields": [
        {"label": "图片", "value": "https://example.com/avatar.jpg"},
        {"label": "是否真人脸", "value": "是"},
        {"label": "是否像本人", "value": "likely_self"},
        {"label": "置信度", "value": "中"},
        {"label": "选作成报照片", "value": "是"},
        {"label": "来源", "value": "X 主页头像｜https://x.com/example"}
      ]
    }
  ]
}
```

`linkedin_resume` 展示卡示例（Crustdata enrich 结果钩子可能已入库；本卡写摘要）：

```json
{
  "step_key": "linkedin_resume",
  "records": [
    {
      "record_title": "领英简历（Crustdata）",
      "data_type": "verdict",
      "platform": "linkedin",
      "fields": [
        {"label": "领英URL", "value": "https://www.linkedin.com/in/example/"},
        {"label": "enrich状态", "value": "ok"},
        {"label": "headline", "value": "CEO at Example"},
        {"label": "经历要点", "value": "Example Inc · CEO · 2015–今"},
        {"label": "教育要点", "value": "Stanford · BS"}
      ]
    }
  ]
}
```

`step_key` 可省略（默认当前 `current_phase`）。查询前端节点数据：`task_id + step_key(=phase_code)`。

无结果写「未核实」或「未获取可核实信息」，不编造。

## 硬规则（最终成报 v3.1）

1. 第一行：`# {姓名} 公开资料核查报告`；八章 `##`；小节 `### （一）`；并列用 `1.` `2.`。  
2. 固定项不可删并；缺源写「未核实」/「未获取可核实信息」。  
3. 禁止编造账号、同名拼家庭、估算经济、无据推断政治立场。  
4. 事实与推断分开。  
5. 照片：优先用 `person_image` 冻结的 `person_photo_url`（且 `likeness_verdict=likely_self`）；有合法 http(s) 才输出；否则整段省略。  
6. 第七章三点：身份核验 / 账号认定 / 综合结论。  
7. 第六章：关注点 = 归纳 + 发文/公开表达作证（含链接）。  
8. 成报只经助手消息 → MySQL（`answer_markdown` 字段存正文）；**禁止另存文件**；禁止管线元叙述。  
9. 节点状态以 MySQL `xw_task_phase` 为准（`xw_submit_plan` / `xw_add_phase_steps` / `xw_phase_done`），不依赖其它本地 DB 流程表；**不**在代码侧强制插入 `person_image` / `linkedin_resume`。  
10. 成报前须 `xw_submit_tags(profile=...)` 写入 `xw_tag_person_profile`，再 `phase_done(tag)`；然后才 `phase_done(report)` 并输出成报。  
11. 有本人领英时优先 Crustdata enrich，禁止未尝试 MCP 就对 LinkedIn 主页 firecrawl/browser。

## 建议执行顺序

```
- [ ] analyze（无链接则仅用 web_search / firecrawl_search；内置 402→换 MCP；禁止 browser/terminal；仍无则 skip_social）
- [ ] main_account / maigret / account_confirm（强烈建议覆盖所有本人平台账号信息；可省略或快速 phase_done）
- [ ] linkedin_resume（仅本人 LinkedIn：Crustdata people enrich；无领英则省略）
- [ ] person_image（有账号：认定后做头像研判+选图；无社交：public_web 后做；无候选图可省略）
- [ ] public_web（必做；firecrawl/web_extract；禁止 browser）
- [ ] posts（强烈建议按本人平台拆分：posts_twitter / posts_youtube / posts_linkedin / posts_facebook…；工具失败可降级备注）
- [ ] tag：xw_submit_tags → phase_done(tag)
- [ ] report：phase_done → 输出成报正文 → 结束
```

## Verification Checklist

- [ ] 已自主 `xw_submit_plan`（含 `tag` 且 **tag 排在 report 之前**；推荐父壳+`parent_code` 细步）；各步已 `xw_phase_done`；需要时已用 `xw_add_phase_steps` 拆子节点
- [ ] `analyze` 未使用 `terminal` / **browser**；搜社交仅用 `web_search` 与/或 firecrawl MCP search；内置额度不足已改 MCP 而非 browser
- [ ] 全程未调用 `browser_*` / `browser_exec`
- [ ] 已认定本人平台：账号信息与发文采样均已尝试（多平台时已拆 `posts_*` 或等价自拟步；未采的平台有备注原因）
- [ ] 有 MCP 的平台（X/YouTube/微博等）主页与发文已**优先 MCP**，未无故直接 firecrawl；领英动态优先 Crustdata
- [ ] MCP 失败时备注原因后再降级 Apify / firecrawl
- [ ] 无社交时已搜索或已走 public_web 主路径
- [ ] 有本人 LinkedIn 时已规划/执行 `linkedin_resume`（Crustdata enrich）；有数据已 `xw_submit_linkedin_resume`；并宜尝试 `posts_linkedin`；无领英未硬凑这些节点
- [ ] 有候选图时已规划/执行 `person_image`（或等价自拟相位）：OCR+Vision 至少一级，并冻结 likeness / 成报选图字段；无候选图已备注 skipped
- [ ] 文首照片仅在 `likely_self` + 合法 URL 时输出；否则整段省略
- [ ] 先 `xw_submit_tags` + `phase_done(tag)`，再 `phase_done(report)` 并输出成报
- [ ] 已提交完整 profile（test.json 字段）；无依据为 `[]` / `""`
- [ ] 成报符合 v3.1：标题、八章、七章三点、照片规则、缺源口径
- [ ] 未另存 `.md` / `.docx`；节点进度在 MySQL `xw_task_phase`；画像标签在 `xw_tag_person_profile`
