# 网页取证的多通道与返回结构（Firecrawl / maigret / LinkedIn / 软 200）

本文件记录「内置 web 层抓不到时如何换通道」以及几种常见返回结构的正确解析方式。适用于没有 browser 授权、或内置 web_search 额度耗尽的环境。

## 1. 内置 web 层与 MCP 层是两套凭证

| 通道 | 典型报错 | 处置 |
|------|----------|------|
| `web_search` / `web_extract`（内置，Firecrawl 后端） | `Payment Required: Failed to search. Insufficient credits…` | 换 `mcp__firecrawl__firecrawl_search` / `firecrawl_scrape`，通常直接可用 |
| `web_extract` | `Blocked: URL targets a private or internal network address`（公网百科页也出现，多为代理/DNS 侧误判） | 同一 URL 走 `mcp__firecrawl__firecrawl_scrape` |
| `mcp__firecrawl__*` | 该 MCP 自己的额度/超时 | 反向换回内置层，或直接用 `terminal curl` |

要点：**不要因为一侧报额度错就断言「网页抓不了」**。两侧额度独立，换过去往往是秒过；阶段备注只写「内置层额度不足，改走 firecrawl MCP」，不写「工具不可用」。

调用形态（firecrawl MCP）：

```json
{"query": "…", "limit": 5, "formats": ["markdown"]}          // firecrawl_search
{"url": "https://…", "formats": ["markdown"], "onlyMainContent": true}  // firecrawl_scrape
```

`firecrawl_scrape` 返回里的 `metadata` 很有用：`statusCode`、`proxyUsed`（`stealth` / `basic`）、`provider`、`creditsUsed`。状态码 200 只说明拿到页面，**不说明内容有效**。

## 2. firecrawl 抓百科：双层 JSON，必须解两遍

`firecrawl_scrape` 抓 `en.wikipedia.org` 常返回 100KB+ 的单行 JSON（`{"result": "<escaped json string>"}`），直接 `read_file` 只能看到一行。

正确处理（terminal + python，落盘后再分段读）：

```bash
python -c "
import json
p=r'<saved result .txt path>'
d=json.load(open(p,encoding='utf-8'))
md=json.loads(d['result'])['markdown']   # 内层是字符串化的 JSON
open(r'<workspace>/wiki_<name>.md','w',encoding='utf-8').write(md)
print(len(md))
"
```

之后用 `read_file(path, limit=200)` 正常分段读。Infobox（出生日期、国籍、配偶、子女数、奖项）通常在前 40 行，`## Personal life` 之前就是履历主体，参考文献从 `## References` 起可整段跳过。

替代方案：MediaWiki API 逐节取更省 token（见 `x-and-wiki-recipes.md`），但 firecrawl 一次拿全篇便于抓 infobox + 争议段落，二者按需选。

## 3. LinkedIn 档案：最好的「履历锚点」

`mcp__firecrawl__firecrawl_scrape("https://www.linkedin.com/in/<slug>")` 常能返回结构化 markdown：`Title`、`Company`、`About`、`Employment History`（起止年月 + 任期月数）、`Education`（学校 + 学位 + 起止 + school URL）、`Contact details`（LinkedIn ID）。不需要登录、不消耗 credits 的情况也存在（`creditsUsed: 0`，provider 为 datalegeion 之类的数据供应商）。

用途：
- 与百科/官网/监管文件做**四方互指**：职位起算月、任期月数、三所学校的学位与年份。
- 抓出来的 `LinkedIn ID` 可作为账号认定依据（同一 ID 出现在不同引用里即同一人）。

**slug 分歧不要当身份冲突**：机构官网（如微软高管页）常链到 `/in/satya-nadella-3145136` 这类旧/复制档，而搜索命中的是 `/in/<name>`（粉丝量大、数据构建日期新）。两者履历完全一致时，写成「同一人的不同版本档案，建议以机构官网链接为权威入口」，不要判成两个人，也不要静默只留一个。

## 4. maigret：先限站，再谈全量

`mcp__maigret__search_username(username=..., top_sites=50~60)` 在 MCP 360s 上限下**经常整体超时**，超时后不要原样重试。

有效降级：显式传站点列表，通常数秒返回，且足以支撑「有没有该平台账号」的判断：

```json
{"username": "satyanadella",
 "sites": ["GitHub","Instagram","Facebook","Medium","Telegram","Reddit","TikTok","Pinterest"]}
```

返回里 `status: "Claimed"` 只是「页面返回 200」，必须逐条抽验（见下）。

## 5. 软 200 判读：三种典型结果

| 页面 | 观察 | 结论 |
|------|------|------|
| Medium `medium.com/@<user>` | 正文含 `CEO of Microsoft Corporation`（或其他机构自述）+ 关注者数 + 头像 + `profile:username` 元数据 | 可作**中高置信**认定依据（即使 0 文章，也可能是本人占位账号） |
| TikTok `tiktok.com/@<user>` | `<title>TikTok - Make Your Day</title>`，无用户数据（反爬页面） | **软 200，未核实**；不得当本人账号纳入 |
| GitHub Gist `gist.github.com/<user>` | `<title><user>'s gists · GitHub</title>`，无简介、无 gist | 仅证明该用户名被注册，**与本人无关联则不纳入** |

抽验命令（terminal，`maigret` / 认定阶段允许）：

```bash
curl -s -L --max-time 20 "https://gist.github.com/<user>" | grep -oiE "<title>[^<]*</title>" | head -3
curl -s -L --max-time 25 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" "https://www.tiktok.com/@<user>" | grep -oiE "<title>[^<]*</title>"
curl -s -L --max-time 20 "https://medium.com/@<user>" | grep -oiE "<title>[^<]*</title>"   # 常被 Cloudflare 拦成 Attention Required!
```

Medium 被 Cloudflare 挡时用 `firecrawl_scrape`（`onlyMainContent: true`）拿 meta 与正文；GitHub `api.github.com/users/<user>` 在共享出口 IP 上常直接 `API rate limit exceeded`，此时以 gist 页面标题 + 是否有简介/内容为准，不要因 API 限流就写「账号不存在」。

## 6. 一句话备查

- 额度错 → 换通道，不换任务。
- 200 ≠ 有效内容；看 title / 元数据 / 是否含机构自述。
- 履历锚点优先 LinkedIn 结构化字段 + 官网人物页 + 监管披露文件，百科做交叉。
- 机构官网给的社媒链接与搜索命中的 slug 不一致时，并列写、说明采信，不判冲突。
