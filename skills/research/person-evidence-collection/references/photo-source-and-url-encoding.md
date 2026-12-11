# 人物照片来源与 URL 规范化（头像非人像 / 括号文件名 / 展示入库）

配套阅读：`avatar-identity-comparison` 的 [references/portrait-from-commons.md](../../avatar-identity-comparison/references/portrait-from-commons.md)（完整判读与冻结字段配方）。
本文件只补「取证侧」的三条硬经验。

## 1) 名人头像常常不是人像，别在账号里反复找

实测：`x.com/elonmusk` 主页只返回档案字段（`id` / `username` / `name` / `description` / `public_metrics.followers_count`），
经代理取回的头像 400×400 是**火箭发射塔实拍图**——`analyze_image` 判「非人像、无人脸」，`likeness_verdict=not_person`。
结论：名人（尤其科技/政治人物）把头像换成产品、口号、题材图很常见。
- 头像判 `not_person` 时**不要**在帖图里继续碰运气，直接转公开肖像库（Commons `imageinfo`）。
- 报告里要同时留下两条痕迹：「账号头像 = not_person，未采用」+「成报照片取自 X 肖像页」，否则读报人看不出头像已被评估。
- 主页只出档案字段，**不返回时间线**；帖文一律走 `/status/<id>` 单帖抓（见 `x-and-wiki-recipes.md` §2）。

## 2) 照片 URL 三件套：主图 + 来源页 + 授权

Commons `imageinfo` 一次带回 `thumburl` / `width×height` / `LicenseShortName` / `descriptionurl`：

```bash
curl -s "https://commons.wikimedia.org/w/api.php?action=query&format=json\
&generator=search&gsrsearch=<Name>%20portrait&gsrnamespace=6&gsrlimit=15\
&prop=imageinfo&iiprop=url|size|extmetadata&iiurlwidth=800"
```

- 挑官方活动照/机构发布（Royal Society、政府、大学）、Public domain 或 CC 授权；避开 painted portrait、drawing、合成图。
- 成报来源行 = 「来源机构｜`descriptionurl`」；只存图片直链会缺可核查的落地页。
- 下载走 `upload.wikimedia.org` 原图路径并带浏览器 UA：
  `curl -sL -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -o p.jpg "<url>"`；
  缩略主机（`thumb.wikimedia.org`）可能返回 HTML 文档，`file` 或 PIL 校验通过再送视觉。
- `mcp__image_analysis__analyze_image` 接受**本地绝对路径**（自动 base64）——远端 URL 被判 blocked/private 时先落盘再送本地路径最稳。

## 3) 写进 Markdown 与展示入库前必须做的字符处理

- Commons 文件名常带括号：`Elon_Musk_Royal_Society_(crop2).jpg` → 写进 `![](url)` 必须是
  `..._%28crop2%29.jpg`，否则括号提前闭合、前端裂图。空格换 `_`，其余特殊字符一并百分号编码。
- 去掉 `?utm_source=...&utm_campaign=...` 全部查询串（搜索与 API 返回常带）。
- 冻结字段里的 URL 与展示卡（`xw_submit_display_records`）里的 URL 要**逐字一致**；提交前自己念一遍，
  占位串或错拼文件名会原样入库。已写错的卡片重发一张「修正版」记录，比事后解释便宜。
- 冻结链接必须是 http(s)；`person_photo_kind` 取 `avatar` / `web` / `post` / `none`，来自肖像页时统一 `web`。
