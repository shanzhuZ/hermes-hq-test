# 平台元数据取证 & 无检索引擎时的降级路径

来源：2026-12 一次名人（Bill Gates）八章成报实战，全部命令均实跑通过。用于补齐 SKILL.md「取证三件套」之下的具体手法。

## 1. 帖文日期恢复：snowflake 反推

`mcp__twitter__get_user_tweets` 返回 `created_at`；但 `mcp__twitter__search_tweets` 的返回体常常**只有 id/text/likes/retweets，没有 created_at**。不要因此放弃这条证据——按推文 id 的 snowflake 结构反推：

```
ts_ms = (id >> 22) + 1288834974657      # Twitter epoch
created = datetime.utcfromtimestamp(ts_ms/1000)   # 输出 %Y-%m-%d %H:%M UTC
```

```bash
python -c "
import datetime
for i in [1669832656542920704, 2127913487276163509]:
    ts=((i>>22)+1288834974657)/1000
    print(i, datetime.datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d %H:%M UTC'))
"
```

报告里写「平台｜日期｜原文摘录｜链接」时，日期用这个 UTC 值即可（遇到与新闻事件同日的情况，往往正好互相印证，例如 2023-06-16 访华帖 ↔ 同日习近平会见报道）。若拿不准，就在正文写日期并注明「按推文 id 推算」。

## 2. 主页外链自证：短链逐层解析

主页 bio 里的 `t.co/...` 常直接指向本人官方站点——这是**平台原始字段之外最省力的强互指证据**：

```bash
curl -sI -L --max-time 25 "https://t.co/TiXXwOGE95" | grep -i "^location:"
# location: https://gatesnot.es/tgn
# location: https://www.gatesnotes.com/?WT.mc_id=...
```

结论句式：「主页外链经 2 次跳转落到官方站点 gatesnotes.com」→ confirmed（高）。注意某些跳转会带 `WT.mc_id` 之类营销参数，引用时删掉。

## 3. MediaWiki API：三件事一次取全

```python
# a) 官方站点/社交账号发现：条目全部外链，按域名过滤
api(action="parse", page="Bill_Gates", prop="externallinks")      # → parse.externallinks
# 过滤 re.search(r"(twitter|x\.com|instagram|facebook|linkedin|youtube|gatesnotes|threads)", l, re.I)

# b) 主图（发布前必须规范化）
api(action="query", titles="Bill_Gates", prop="pageimages", piprop="original|thumbnail")
# thumb.wikimedia.org/...?...utm_* → upload.wikimedia.org/...（去查询串、去 utm_*）

# c) 章节目录 + 逐节 wikitext（不要整篇抓）
api(action="parse", page="Bill_Gates", prop="sections")
api(action="parse", page="Bill_Gates", prop="wikitext", section=28)   # Wealth
```

要点：
- 章节号会随条目编辑漂移，**每次先列 sections 再按名字找号**，别硬编码 28。
- 清洗顺序：去 `<ref .../>` → 去 `<ref>...</ref>` → 去 `{{...}}` → 去 HTML 标签 → `[[a|b]]`→b → 去 `'''`。
- 详情页/数字先落盘成 JSON（`~/osint/<name>_sections.json`），再按需打印 1–3 节，避免整篇条目灌满上下文。

## 4. 百科内部检索：外部搜索不可用时的主题证据来源

当外部检索引擎后端不可用（额度、限流、鉴权）时，`list=search` 仍能给出主题相关条目与带引文的摘要，足以定位「涉华表态」「奖项」「争议」这类事实：

```python
api(action="query", list="search", srsearch="比尔·盖茨 习近平", srlimit=5)
```

实战收获（同一手法）：中文维基该条目的「外国荣誉称号」节直接给出可引用的一手外交口 URL（mfa.gov.cn 2018 王毅「中国人民的老朋友」、新华网 2020 习近平回信、VOA 2023 会见），比二手新闻综述更硬。

## 5. 关系人事实先核死亡/任期状态

写「人脉资源」前，对每位关系人取一次 intro 摘要（`prop=extracts&exintro=1&explaintext=1`）核对**在世状态与现任职务**：本次即靠此确认巴菲特生于 1930-08-30、**卒于 2026-12-01**（与当事人当日悼念帖同日互证）、保罗·艾伦卒于 2018-10-15、梅琳达 2024 年已卸任基金会联合主席。若只凭旧记忆写「现任伯克希尔董事长」，整章即错。

## 6. 平台反爬的定档口径（不是「不存在」）

实测同一人四个平台：

| 平台 | 返回 | 定档 |
|------|------|------|
| LinkedIn | HTTP 999（反爬拒绝） | 未核实 |
| Facebook | HTTP 400 | 未核实 |
| Instagram | HTTP 200 但正文为空 | 未核实 |
| Threads | HTTP 200 无档案字段 | 未核实 |

统一写「本次未取得可核验档案，列为未核实，不作认定也不据此断言不存在」。另：官网根域对 `curl` 回 403 很常见，**不影响**把它列进第八章来源清单（浏览器可正常访问）；但照片/图片 URL 必须 200 校验后才准放进正文。

## 7. maigret 预算

`search_username(username, top_sites=30)` 对常见 handle 仍可能撞上 360s 的 MCP 上限并整单返回 TimeoutError。此时按 SKILL.md 口径：**不重跑同一用户名**，阶段备注写「单次调用超时（360s MCP 上限）无结果」，转 X/YouTube 专用 MCP + 百科/官网交叉互指，报告里不出现「未发现该人账号」这类结论。
