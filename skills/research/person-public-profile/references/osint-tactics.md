# person-public-profile 实战技巧（采集降级与软命中甄别）

本文件沉淀人物公开资料写报可复用的采集/甄别技巧。模型按阶段自选工具；无社交链接时以公开网页检索为主路径。

## 0. 平台采集工具优先级（`main_account` / `posts` / 补采强制）

遇到推特、YouTube、微博等**有专用 MCP**的平台时：

| 顺序 | 手段 | 何时用 |
|------|------|--------|
| 1 | **平台 MCP** | 默认首选。先 `tool_search`/`tool_describe` 确认真实工具名再调 |
| 2 | **Apify** | 无专用 MCP，或 MCP 报错/空结果后 |
| 3 | **Firecrawl**（内置 web_* 或 `mcp__firecrawl__*`） | 1+2 都失败，或目标是普通网页；内置 402→立刻换 MCP firecrawl |
| 4 | **terminal** | 末位；analyze 禁止 terminal；**全流程禁止 browser** |

常见平台对照（本机启用时）：

| 平台 | 优先 MCP / 工具方向 |
|------|---------------------|
| X / Twitter | twitter MCP（主页 + 发文） |
| YouTube | youtube MCP |
| LinkedIn | **简历** → Crustdata `people_enrich_v2`（`linkedin_resume`）；**动态** → Crustdata `social_post*`（建议 `posts_linkedin`） |
| 微博 | weibo MCP |
| Bilibili | bilibili MCP |
| Reddit | reddit MCP |
| 跨平台用户名探测 | maigret MCP |
| Instagram / TikTok / Facebook / Telegram / GitHub | 通常无专用 MCP → **Apify** → firecrawl |

**多平台双采（强烈建议，代码不强制）**：用户给定或认定后的本人主页（X / YT / LinkedIn / Facebook 等），宜同时做 **账号信息**（`main_account`）与 **发文/动态**（`posts` 下按平台拆子步）。只采其中一个平台、其余本人平台只留链接，属于规划偏弱。

禁止模式（曾出错）：已给 `https://x.com/...`，却因「tool_search 一时没搜到」直接 `firecrawl_scrape`。正确做法：按 twitter / x / get_user 等关键词再搜工具，或 `tool_describe` 已知 MCP 名；确认不可用后再降级。

## 0.1 无社交链接时的搜索与降级（`analyze` 专用）

**工具白名单（强制）**：只允许内置 `web_search` 与/或 `mcp__firecrawl__firecrawl_search`（firecrawl search）。  
**禁止**：一切 **browser**（`browser_exec` / `browser_*`）、`terminal` / `curl` / 本地脚本、maigret、twitter/youtube 等平台深采、identity-mcp（均不属于 analyze）。  
**说明**：analyze 只用搜索定位链接；拿到链接后进入 `main_account` 再按 §0 走 MCP 优先。部署环境通常无桌面浏览器，**不得**依赖 Chrome 远程调试。

1. 任务未给社交主页：用姓名 + 职位/机构关键词，经 `web_search` 或直接 `mcp__firecrawl__firecrawl_search` 找候选。
2. 内置 `web_search` 若返回 `Payment Required` / 402 / Insufficient credits → **立刻**改 `mcp__firecrawl__firecrawl_search`，备注「内置额度不足，改走 firecrawl MCP」；禁止连打、禁止改走 browser。
3. 找到可互指的 X/LinkedIn 等 → 写入 `seed_links`，`phase_done(analyze)` 后进入主账号 / maigret / 认定 / 发文（主页采集按 §0）。
4. 搜不到可靠社交链接 → `skip_social_pipeline=true`，**不要**空跑主账号与发文；进入 `public_web` 用讲者页、官网、新闻等补信息后写报。

> 短链 `curl` 展开、maigret 抽验等 **terminal** 用法仅允许在 `main_account` / `maigret` 等后续阶段，不得出现在 `analyze`。

## 1. t.co 短链展开（发现跨平台入口 · 非 analyze）

推特主页 `url` 字段与简介中的 t.co 链接：

```bash
for u in "<t.co链接1>" "<t.co链接2>"; do echo "=== $u ==="; curl -sI -L --max-time 20 "$u" | grep -iE "^(location|HTTP/)" | head -5; done
```

- 读 `location:` 即可；比 Firecrawl / 整页抽取更快更稳。
- 常直接暴露官网、会议页、Telegram 等跨平台入口，可作身份互指依据。

## 2. maigret "Claimed" 软命中甄别

简单模式 `Claimed` 仅表示页面返回 200，大量为占位/软 200。抽验不过一律 low / 待核实，禁止写「同一人」。

```bash
# GitHub：404 / 空 = 不存在
curl -s --max-time 15 "https://api.github.com/users/<username>" | head -c 300
# Telegram：无 <title> = 无效或受限
curl -s --max-time 20 "https://t.me/<username>" | grep -oE "<title>[^<]*</title>"
```

同名 Facebook / 微博等：展示名相似不等于本人；粉丝量级与简介明显仿冒的只进待核实或不纳入。

## 3. 机构页 / 讲者页 / 教育页浅采

优先级建议：

1. 用户提供的社交主页：**先按 §0 走平台 MCP**（X→twitter MCP 等），不要先 firecrawl
2. 雇主研究院 / 公司官方人物或研究所介绍页（firecrawl）
3. 行业会议讲者页（常含公开肖像、学历一句话、外链 LinkedIn）
4. 公开会议 PDF / 校友名录（firecrawl 或直接下载文本）

约定：

- 只采公开可见字段；失败写原因，换下一来源，不编造。
- 讲者页与机构页互指（同名 + 同机构 + 链到同一 LinkedIn）可支撑 high 置信身份关联。
- 学位年份以学校/会议原始材料为准；材料不足则「仍建议以学校原始档案复核」。
- **禁止 browser 降级**。内置 `web_extract` 失败 → 同 URL 改 `mcp__firecrawl__firecrawl_scrape`；firecrawl 仍失败 → 该来源标「未核实 / 暂无」，换下一来源。

## 4. 多平台发文采样（立场与公开表达）

- **强烈建议**：每个已认定本人平台都尝试采样近期发文/动态；多平台时拆 `posts_twitter` / `posts_youtube` / `posts_linkedin` / `posts_facebook` 等，不要只做「X发文采集」。
- X：**优先** twitter MCP；失败再 Apify/firecrawl；每条保留原文链接。
- YouTube：优先 youtube MCP 列表/简介类公开内容。
- LinkedIn 动态：优先 Crustdata social posts（`tool_search` 确认 `crustdata_social_post*` 等）；与 `linkedin_resume`（简历）分开。
- Facebook / IG / TikTok：Apify → firecrawl。
- 工具失败或空结果：阶段备注写明即可（「未见公开动态 / MCP 不可用」），继续其它平台；**禁止 browser**。
- 「提及中国的行业研究」单独标注为研究议题，**不得**升格为对华政治立场。
- 粉丝/关注数为快照，终稿须注明会变化。

## 5. 人员库辅助（identity-mcp）

- 可用于姓名消歧或补公开履历线索；库无命中不代表人物不存在。
- 库字段与网页冲突时：以可核验公开网页为准，并在来源节并列。

## 5.1 领英简历 + 动态（Crustdata MCP）

- **触发**：已认定本人 `linkedin.com/in/...`（或短链解析后的同等 URL）。
- **强烈建议相位**：
  - `linkedin_resume`：简历 enrich（模型自拟；代码不强制）。无领英则省略。
  - `posts_linkedin`（或挂在 `posts` 下）：领英动态；与简历分开，避免「只 enrich 简历、不采动态」。
- **简历工具**：优先 `mcp__crustdata__crustdata_people_enrich_v2`（先 `tool_search` 确认实名）；入参用领英 URL；`fields` 含 `basic_profile` / `experience` / `education` / `skills`（可选 `professional_network`）。
- **入库**：enrich **有数据**后调用 `xw_submit_linkedin_resume(linkedin_url, enrich_result)` → ES `hq_crustdata_linkedin_resume`（文档带当前 `taskId`）；无数据不调。
- **动态工具**：优先 Crustdata social posts（按作者/领英 URL）；失败再降级，仍禁止 browser。
- **不要**：默认拉 contact enrich（邮箱/电话）；不要对领英主页直接 browser / 未试 MCP 就 firecrawl。
- **用途**：充实成报教育/履历、第六章公开表达与打标依据；来源章保留领英 URL。

## 6. 照片位（成报 v3.1）

- **优先**消费 `person_image`（或等价自拟相位）冻结的 `person_photo_url`：且 `likeness_verdict=likely_self`、URL 为可核验 **http(s)** 时，才在文首输出 Markdown 图 +「照片来源：…｜URL」（来源用 `person_photo_source_label`｜`person_photo_source_url`）。
- 未规划该相位、或冻结为空 / 非 `likely_self` → **整段省略**（禁止「暂无照片」、占位框、同名他人图）。
- 有认定账号时优先头像/封面（高清变体）再 OCR+Vision；无社交时在 `public_web` 之后从公开页选人像或补搜——技术口径见 `avatar-identity-comparison`。
- 人脉节：无公开照片写「未获取」，不嵌不相关图。

## 7. 家庭 / 经济 / 污点

- 家庭：无权威公开来源 → 整项「未核实」；禁止同名新闻拼接。
- 经济：无申报/可靠披露 → 「未核实」；禁止按职级估算收入。
- 污点：限定「本次公开检索范围」；无可靠判决/处罚则如实写未发现，并声明非全历史证明。
