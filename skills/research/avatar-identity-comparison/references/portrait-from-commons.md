# 从 Wikimedia Commons 取「可引用的本人肖像」（头像/帖图皆非人像时的正路）

适用：`person_image`（或等价自拟相位）里，认定账号的头像与已采帖图**都不是人像**（名人常把头像换成火箭/产品/口号图、默认插画），
而报告文首需要一张「能写来源、能判读为本人」的照片。Commons 的优势是**授权与描述页都可引用**，成报「照片来源」一行有官方落点。

## 1) 检索 + 元数据（一次调用拿全）

```bash
curl -s "https://commons.wikimedia.org/w/api.php?action=query&format=json\
&generator=search&gsrsearch=<Name>%20portrait&gsrnamespace=6&gsrlimit=15\
&prop=imageinfo&iiprop=url|size|extmetadata&iiurlwidth=800" \
| python -c "import json,sys; d=json.load(sys.stdin); \
[print(p['title'],'|',p['imageinfo'][0]['thumburl'],'|',p['imageinfo'][0]['width'],'x',p['imageinfo'][0]['height'],'|', \
p['imageinfo'][0]['extmetadata'].get('LicenseShortName',{}).get('value',''),'|',p['imageinfo'][0]['descriptionurl']) \
for p in d.get('query',{}).get('pages',{}).values()]"
```

- `gsrnamespace=6` = File 命名空间；不加会混进条目页。
- `iiprop=url|size|extmetadata` 一次带回：原图 URL、像素尺寸、`LicenseShortName`（CC BY-SA / Public domain 等）、`descriptionurl`（成报「照片来源」就写它）。
- 挑选口径：优先官方活动/机构肖像（Royal Society、政府/大学发布、Public domain），避开 painted portrait / drawing / 合成图；尺寸 ≥ 800px 才够文首显示。
- 保存 `descriptionurl` 而不是只存图片直链——成报要「来源机构｜来源页 URL」两段。

## 2) 下载与本地送检

- **用原图路径** `https://upload.wikimedia.org/wikipedia/commons/<a>/<ab>/<File>`；带浏览器 UA 取：
  `curl -sL -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" -o portrait.jpg "<url>"`。
- `thumb.wikimedia.org/.../960px-...` 这类缩略主机可能直接返回 HTML 文档（`file` 显示 `HTML document`），
  用 `python -c "from PIL import Image; print(Image.open('portrait.jpg').size)"` 校验确实是图片再送检。
- `mcp__image_analysis__analyze_image(image_path_or_url="C:/.../portrait.jpg", ...)` **接受本地绝对路径**（自动转 base64）；
  远端 URL 被判 blocked/private 时，先落盘再送本地路径是最稳的一步。
- 判读口径不变：问「是否真人正面照 / 主体是谁 / 结合 context_text 是否为目标本人 / 有无文字水印」，置信度三档；
  `analyze_image` 结果与本地 `vision_analyze` 双通道一致时再定 `likeness_confidence=高`。

## 3) 冻结字段

```json
{
  "person_photo_url": "https://upload.wikimedia.org/wikipedia/commons/3/34/<File>%28crop2%29.jpg",
  "person_photo_source_url": "https://commons.wikimedia.org/wiki/File:<File>_(crop2).jpg",
  "person_photo_source_label": "Wikimedia Commons 肖像｜Royal Society 活动照",
  "person_photo_kind": "web",
  "likeness_verdict": "likely_self",
  "likeness_confidence": "高"
}
```

同时另写一条研判卡记录「账号头像 = `not_person`，未采用」，否则读报人看不出头像已被评估过。

## 4) URL 规范化（会直接决定成报是否裂图）

- Commons 文件名常含括号：`Elon_Musk_Royal_Society_(crop2).jpg`。写进 Markdown `![](url)` 时**必须百分号编码**
  → `%28` `%29`，否则括号提前闭合，图片渲染失败。空格换 `_`，其余特殊字符一并编码。
- 去掉 `?utm_source=...&utm_campaign=...` 追踪参数（`web_search`/`file` 返回的 thumburl 常带）。
- 冻结链接必须是 http(s)；`kind=web` 时来源行写「来源机构｜descriptionurl」两段。

## 5) 提交前自检

- 把冻结的 `person_photo_url` 原样粘进浏览器/`curl -sI` 复核一次，确认 200 且 `Content-Type: image/*`。
- 提交 `xw_submit_display_records` 前逐字核对 URL（占位串、错拼的文件名会原样入库）；
  已写错的卡片重发一张「修正版」记录，比事后解释便宜。
