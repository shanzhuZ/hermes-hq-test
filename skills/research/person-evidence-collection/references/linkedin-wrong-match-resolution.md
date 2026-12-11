# LinkedIn 错配消歧：enrich 匹配到不同人时的处理

## 场景

用户提供的 LinkedIn URL 经 Crustdata people_enrich_v2 返回 `match_status: "matched"`，但 `person_data.basic_profile` 中的姓名、headline、公司等信息与目标人物完全不符。说明该 URL 在 LinkedIn 上确实存在且被 Crustdata 索引，但属于**另一个人**（同名或拼写巧合）。

典型案：Lisa Su 核查中，用户提供 `linkedin.com/in/lisa-su/`，enrich 返回 Xiaoling Su（Lloyds Banking Group，英国利物浦），而非 AMD CEO Lisa Su。

## 消歧步骤

1. **识别错配**：比对 enrich 返回的 `basic_profile.name`、`headline`、`location` 是否与目标人物一致。若 `current_title` 为空或与预期身份差异明显（如"Actuarial Assistant" vs "Chair & CEO"），说明匹配到他人。

2. **不要停——继续找正确 URL**：错配不是"该人物无领英"。从目标人物的**官方来源**获取正确领英 URL：
   - 公司官网领导层/团队页面（通常在"Leadership"或"About Us"下）
   - Wikipedia 条目 infobox 中列出的领英链接
   - 新闻/采访文章中引用的领英 URL
   - 该人物在 X/Twitter 等已认定平台的简介/链接中贴出的领英

3. **用正确 URL 重新 enrich**：传入新发现的 URL 再次调用 Crustdata people_enrich_v2，验证 `name`、`headline`、`company_name` 均匹配目标人物。

4. **在 phase 备注中写明消歧过程**：记录错误 URL、错误匹配结果、正确 URL 来源、两轮 enrich 结果的差异。这既是进度记录，也是报告第七章"账号认定"的素材。

## 官方来源 URL 示例

| 人物 | 官方来源 | 从中发现的正确领英 URL |
|------|---------|----------------------|
| Lisa Su (AMD) | amd.com/en/corporate/leadership/lisa-su.html | linkedin.com/in/lisasu-amd |

## 多 URL 同批 enrich 的效率技巧

Crustdata people_enrich_v2 的 `professional_network_profile_urls` 可同时传入最多 25 个 URL。将存疑 URL 和官方来源找到的候选 URL 一并提交，一次调用即可同时验证：
- 哪个匹配目标人物（匹配项中 `basic_profile.name` 正确者）
- 哪个匹配错人（可在 phase 备注中说明排除原因）

## 入库规则

- 仅对**目标人物正确匹配**的那条 enrich 结果调用 `xw_submit_linkedin_resume`
- 错配结果不调用入库