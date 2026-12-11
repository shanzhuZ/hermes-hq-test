# X 主页/帖文 + MediaWiki 章节 + 官方页抓取配方

实测可用路径（2026-11，Windows/git-bash + firecrawl MCP）。所有片段均为可直接改参数复用的形态。

---

## 0. 平台专用 MCP 的已知失败模式

`mcp__twitter__get_user_info` 和 `mcp__twitter__get_user_tweets` 有时返回：
```
Error executing tool get_user_info: Failed to match ON_DEMAND_FILE_REGEX in the home page response
```
这是 MCP 服务端内部正则匹配失败，**不是**凭证/授权问题。重试通常无效。

降级路径：
- 主页字段：走 `firecrawl_scrape(url="https://x.com/<handle>", formats=["markdown"])` 或内置 `web_extract("https://x.com/<handle>")` → 两者都返回 `id`(user_id)、`username`、`name`、`description`、`followers_count`。**不返回时间线**。
- 帖文：走 `firecrawl_scrape(url="https://x.com/<handle>/status/<id>", formats=["markdown"])` 逐条取（id 从 web_search 搜索媒体引用获得）。或改用同一人物的 Instagram/Gates Notes 等替代来源获取公开表达素材。
- 阶段备注写清：`Twitter MCP 返回 "ON_DEMAND_FILE_REGEX"，改用 firecrawl/web_extract 采集主页字段；帖文按 /status/<id> 单条采或从 Instagram 等替代来源补`。

## 1. X（Twitter）主页字段

```python
firecrawl_scrape(
    url="https://x.com/<handle>",
    formats=["json"],
    waitFor=6000,
    jsonOptions={
        "prompt": "Extract the X profile header: display name, handle, bio, location, website, join date, followers, following, verification, pinned post.",
        "schema": {"type": "object", "properties": {
            "bio": {"type":"string"}, "display_name": {"type":"string"},
            "followers": {"type":"string"}, "following": {"type":"string"},
            "handle": {"type":"string"}, "join_date": {"type":"string"},
            "location": {"type":"string"}, "pinned_post": {"type":"string"},
            "verified": {"type":"string"}, "website": {"type":"string"}}},
    },
)
```

返回的 `metadata.provider.id` 若为 `x-com`，说明走的是平台代理通道，字段可信度高。

`formats=["markdown"]` 会得到更硬的结构，但**只有档案字段**：

```
# Elon Musk
## 1
- **id**: 44196397
- **username**: elonmusk
- **url**: https://x.com/elonmusk
- **name**: Elon Musk
- **description**: https://t.co/ZdBx5WABYx
### public_metrics
- **followers_count**: 239998093
```

要点：
- `id` 就是 user_id，写进报告可作最强锚点（跨改 handle 不变）。
- `description` 常常只是一个 `t.co` 短链，**不是**简介正文；不要拿它当 bio 内容解读。
- 两种 format 都**不返回时间线/帖文列表**；`formats=["links"]` 也只回主页 URL + bio 短链。

## 2. X 单帖原文（唯一可靠的帖文取证方式）

```python
firecrawl_scrape(
    url="https://x.com/<handle>/status/<status_id>",
    formats=["markdown"], onlyMainContent=True, waitFor=4000,
)
```

返回：

```
- **id**: 1812256998588662068
- **username**: elonmusk
- **url**: https://x.com/elonmusk/status/1812256998588662068
- **text**: I fully endorse President Trump and hope for his rapid recovery
- **created_at**: 2024-07-13T22:45:13.000Z
### public_metrics
- **like_count**: 2160439
- **repost_count**: 326180
- **reply_count**: 80992
```

- `text` 是原文（转发帖以 `RT @user: ...` 开头，可在报告里注明「转发」）。
- `created_at` 是 UTC，写入报告时换算成日期即可（ISO 前缀就是日期）。
- 旧 `https://twitter.com/<handle>/status/<id>` 可能整体失败（"All scraping engines failed"）；换 `x.com` 同路径通常成功 → 这是**主机别名重试**，不是「twitter 链接不支持」。
- 帖文 id 从 `web_search`（媒体引用、讨论帖）拿比猜更快；一条搜索常能带回 3–5 个近期 status 链接。

## 3. MediaWiki 章节逐节取（履历类事实主力）

必须带 User-Agent，否则会被拒。

```python
import json, urllib.request, urllib.parse, re, html

def api(params):
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "research-bot/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=60))

# ① 章节目录（含 level、index；index 就是后面要的 section 号）
secs = api({"action":"parse","page":"Elon_Musk","prop":"sections","format":"json"})["parse"]["sections"]
for s in secs:
    print(s["index"], "|", s["level"], "|", s["line"])

# ② 单节正文 → 纯文本
def section_text(n, page="Elon_Musk"):
    t = api({"action":"parse","page":page,"prop":"text","section":n,
             "format":"json","disabletoc":1})["parse"]["text"]["*"]
    t = re.sub(r"<sup.*?</sup>", "", t, flags=re.S)      # 去脚注编号
    t = re.sub(r"<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", "", t); t = html.unescape(t)
    return re.sub(r"\n{2,}", "\n", t).strip()
```

经验：
- 一次取 8–12 节、落盘成 `json.dump({n: text})`，后续 `print(out["21"][:3000])` 分次读，避免一次性灌满上下文。
- 用 `level` 判断层级：`level==2` 是一级章（如 Personal life），`level==3` 是子章。
- 章节文本尾部会带一大段 `^ 引用…` 脚注行，可只取前 60–80% 作为正文。
- 部分动态章节（如「Feud with…」）返回的是 quotebox 的 CSS 残留；正文没出来就直接改用百科/通讯社，不要在这上面反复调参。
- 需要的典型章节：Early life and education / Education / Business career 各子节 / Political positions / International relations / Legal affairs / Personal life / Wealth。

## 4. 人物照片（合法可核验 URL）

```python
d = api({"action":"query","titles":"Elon Musk","prop":"pageimages",
         "piprop":"original|thumbnail","pithumbsize":800,"format":"json"})
```

返回形如：

```
thumb: https://thumb.wikimedia.org/wikipedia/commons/thumb/6/69/Elon_Musk_-_54820081119_...jpg/960px-....jpg?utm_source=en.wikipedia.org&...
orig : https://upload.wikimedia.org/wikipedia/commons/6/69/Elon_Musk_-_54820081119_...jpg?utm_source=...
```

发布前两步清洗：

1. `thumb.wikimedia.org` → `upload.wikimedia.org`（同路径，`/wikipedia/commons/thumb/...` 结构不变）。
2. 去掉 `?utm_source=...&utm_campaign=...` 全部查询串。

多人页（人脉章）可批量：

```python
api({"action":"query","titles":"Donald Trump|Gwynne Shotwell|Kimbal Musk",
     "prop":"pageimages","piprop":"thumbnail","pithumbsize":600,"format":"json"})
```

同一调用还能拿履历简介（确认头衔用）：

```python
api({"action":"query","titles":"Gwynne Shotwell","prop":"extracts",
     "exintro":1,"explaintext":1,"format":"json","redirects":1})
```

## 5. 官网/通讯社/百科的取法分工

| 目标 | 取法 | 备注 |
|------|------|------|
| 机构自述职务 | `firecrawl_scrape` 或 `web_extract` 官网人物页 | 一手来源，结论句优先引它 |
| 当年最新事实（IPO、捐款、诉讼、纪录片） | 大英百科全书 `britannica.com/money/<Name>` | 条目常一天内更新；先取全文再按 `## <节名>` 定位切片，因为 TOC 会重复出现同名标题 |
| 时间敏感的单一事件 | `web_search` → `web_extract` 通讯社原文（Reuters/AP/BBC/Guardian） | 摘要只能证明摘要；数字与引语必须进正文 |
| 法规/披露 | 公司招股书、SEC 文件、法院裁定 | 冲突时以它为准 |

大 char_limit 取百科后再切片的最小写法：

```python
c = web_extract(["https://www.britannica.com/money/Elon-Musk"], char_limit=60000)["results"][0]["content"]
start = c.find("## Politics and DOGE")          # 注意找带 ## 的正文标题，不是 TOC 里的链接
print(c[start:start+5000])
```

## 6. 阶段备注模板（降级/缺口要留痕）

```
主账号：<平台> <handle> 卡面字段 display_name=<>, id=<>, followers=<>；
时间线未由主页返回，帖文按 /status/<id> 单帖采，共 N 条（日期 + 原文 + 互动量）。
账号搜索：<tool> 第 1 次 top_sites=40 超时 360s；第 2 次 top_sites=12 + tags 过滤仍 0 条（120s 上限中断）→ 转官方页 + 网页搜索交叉核验。
```
