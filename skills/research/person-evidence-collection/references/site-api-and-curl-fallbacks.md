# 站点自有接口与 curl 兜底（scraper 配额/拒抓时的实测路径）

**场景**：Firecrawl 报 `Rate limit exceeded` / `Insufficient credits` / `we do not support this site`，而人物取证还没采完。
这一层不需要任何 MCP 配额，实测可直接拿到媒体原文、百科履历、LinkedIn 帖文全文。**先试这一层，再退回 browser。**

原则：每换一层都在阶段备注里写明「原层失败原因 + 现用层」，报告正文不写管线元叙述。

## 0. 通用工具：curl 拉页面 + 正则洗文本

```bash
cd "$LOCALAPPDATA/Temp"   # Windows/MSYS；Linux 用 /tmp
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
curl -s -L -m 45 -A "$UA" "<URL>" -o page.html -w "%{http_code} %{size_download}\n"
```

```python
import re, html
def txt(p):
    s = open(p, encoding='utf-8', errors='ignore').read()
    s = re.sub(r'(?is)<(script|style|noscript).*?</\1>', ' ', s)
    s = re.sub(r'(?s)<[^>]+>', ' ', s)
    s = html.unescape(s)
    s = re.sub(r'[ \t\r\f\v]+', ' ', s)
    return re.sub(r'\n\s*\n+', '\n', s).strip()

t = txt('page.html')
i = t.find('<人名>')          # 只打印命中位置附近，避免整页灌进上下文
print(t[max(0, i-800): i+6000])
```

批量抓多篇时把结果 `json.dump` 到临时文件，再按关键词切片打印；一次调用里抓 3–5 篇最稳。

## 1. WordPress 站点：一次列全相关文章（最高性价比）

澳门葡文媒体、大量机构站都是 WordPress，`wp-json` 直接给搜索结果，比 SERP 稳：

```bash
curl -s -A "$UA" "https://hojemacau.com.mo/wp-json/wp/v2/search?search=Cottinelli&per_page=20" -o hm.json
curl -s -A "$UA" "https://pontofinal-macau.com/wp-json/wp/v2/search?search=Cottinelli&per_page=20" -o pf.json
```

```python
import json
for r in json.load(open('hm.json', encoding='utf-8')):
    print('-', r['title'], '|', r['url'])
```

得到的是 `title` / `url` / `subtype`（post|page）列表，可直接当作「该媒体历年涉此人报道清单」，再挑 3–5 篇按第 0 节抓正文。
`per_page` 上限一般 100；关键词可换成姓名片段、机构名、配偶姓名分别跑一遍，用来找家属与合作方线索。

## 2. Google News RSS：拿「媒体报道 + 日期 + 媒体名」

```bash
curl -s -L -A "$UA" "https://news.google.com/rss/search?q=%22Catarina+Cottinelli%22&hl=pt-PT&gl=PT&ceid=PT:pt-419" -o gn.xml
```

```python
import re, html
s = open('gn.xml', encoding='utf-8', errors='ignore').read()
for it in re.findall(r'<item>(.*?)</item>', s, re.S):
    t = re.search(r'<title>(.*?)</title>', it, re.S)
    d = re.search(r'<pubDate>(.*?)</pubDate>', it)
    src = re.search(r'<source[^>]*>(.*?)</source>', it)
    print('-', html.unescape(t.group(1)) if t else '', '|', d.group(1) if d else '', '|', src.group(1) if src else '')
```

用来判「事件有没有被媒体记录、大致日期、哪家媒体」，比网页搜索省一次抓取；`hl`/`gl`/`ceid` 换成目标语言地区（`zh-CN`/`en-US` 同理）。

## 3. MediaWiki API：履历/家世背景

```bash
curl -s "https://pt.wikipedia.org/w/api.php?action=query&prop=extracts&explaintext=1&format=json&redirects=1&titles=Cottinelli_Telmo"
```

- `redirects=1` 必加，异写/别名条目会重定向。
- 一次可 `titles=A|B|C` 批量；`explaintext=1` 直接给纯文本，无需洗 HTML。
- 家族人物（父/外祖父/机构）各取一次，人物报告的家世与机构背景就有了可引用来源。

## 4. LinkedIn

| 目标 | 路径 | 说明 |
|------|------|------|
| 个人主页字段 | `firecrawl_scrape(url)`（`proxy: "auto"`, `waitFor: 4000`） | 返回 About、任职起止、学历明细、技能、语言、联系人数量、profile ID |
| 单条帖文全文 | `curl` 抓 `linkedin.com/posts/...`，取 `og:description` | 帖文正文常完整落在 meta 里，含日期 |

```python
import re, html
s = open('li.html', encoding='utf-8', errors='ignore').read()
m = re.search(r'<meta property="og:description" content="(.*?)"', s, re.S)
print(html.unescape(m.group(1)) if m else 'none')
```

`og:title` 往往带「作者 | N comments」；页面里还能用 `20\d\d-\d\d-\d\d` 抓发布日期。
LinkedIn 的 `/in/<slug>` 与 `/posts/...` 是两套 URL，主页字段与帖文要分别取。

## 5. Instagram

`firecrawl_scrape("https://www.instagram.com/<handle>/")` 对**公开可见的档案壳**有效：即使账号设为私密，也常返回
`followers` / `following` 计数与最近 9–10 条帖文的文案、日期、点赞数、帖子链接。
这些足以支撑「账号确为本人 + 关注艺术/机构议题」的认定，但**不能**用于内容立场推断（私密账号内容不完整）。

## 6. Facebook：只拿得到搜索摘要

`firecrawl_scrape` 与 `web_extract` 对 `facebook.com` 均直接拒抓（“do not support this site”）。可得信息只有
`web_search` 返回的索引摘要（主页显示名、居住城市、`Married to <姓名>` 之类）。

处理口径：
1. 摘要里的事实（显示名、居住地、自述配偶）可以写进报告，但标注「据搜索引擎索引的主页摘要」。
2. 账号结论只能 **probable**，不能 confirmed；第七章写「页面受平台限制未能全量核验」。
3. 配偶姓名由此得到后，用第 1、2 节的方法去媒体库里核同名人物履历，并明确区分「同名人物」与「已确认同一人」。

## 7. SERP HTML 直抓不可靠

`html.duckduckgo.com` / `www.bing.com` 的 HTML 端点常返回 202 或几百字节的反爬占位页。
不要在这上面反复重试：改用第 1、2 节（站点自有搜索 + Google News RSS）或 `web_search` 本身。

## 8. maigret 的预算

`mcp__maigret__search_username(username=..., top_sites=60)` 在 60 站点量级可能超过 MCP 调用 360s 上限，返回 timeout、拿不到任何候选。
做法：`top_sites` 控制在 20–30，或用 `sites=[...]` 只扫目标平台；超时一次就停，改由第 1、2 节 + `web_search` 人工交叉发现，
并在阶段备注写「扫描超时，未获候选，故不排除存在未识别的小众平台账号」——这句要原样进报告账号认定，别写成「无其他账号」。

## 9. 交付前的自检

- [ ] 每条事实都有可直接打开的 URL（不是搜索结果页）
- [ ] 抓取层降级原因已写进阶段备注，未写进正文
- [ ] 被拒抓平台对应的账号结论已降档（probable / unconfirmed），未硬写 confirmed
- [ ] 媒体清单（第 1 节）与最终引用清单对得上，没有「搜到但没读」的条目被当作证据
