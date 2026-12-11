---
name: avatar-identity-comparison
description: "Compare avatars across accounts or pick a target-person portrait: OCR→vision ladder."
version: 1.1.0
author: hermes-curator
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [avatar, image-flow, identity, ocr, vision, 图片流, 头像比对, 目标人物图片]
    related_skills: [account-intelligence-collect, account-intelligence-expand, account-intelligence-verification, person-public-profile]
---

# 头像图片流比对（avatar-identity-comparison）

**定位**：账号采集/核查与人物公开资料写报里的「图片流」技术环节——怎么取到高清头像、怎么在视觉工具失败时降级、以及**怎么判读**（既不放弃比对，也不过度推断）；亦支持单目标「是否像本人 / 能否作成报照片」。

触发词：头像比对、图片流、双流比对、头像是否同一人、目标人物图片、成报选图、avatar comparison。

不负责：业务报告结构、阶段进度、发文采集、是否在计划树插入 `person_image`（由 `person-public-profile` 模型自拟）。那些归 `account-intelligence-*` / `person-public-profile`。

## 何时用

- 任务要求「文本流 + 图片流双流比对」、认定前必须做头像核查。
- 需要判断两个不同平台账号是否同一人/同一主体。
- 头像拿到手但没法用人脸比对（名人、品牌号、题材图）。
- `person-public-profile` 的 `person_image`（或等价自拟相位）：对认定账号头像/公开网页人像做「是否像本人」研判并选出 0～1 张成报照片。

## 降级阶梯（按序，逐级记录，不许跳）

1. **OCR**：`mcp__ocr__perform_ocr(input_data=<url>)`
   - `No text detected in image` = **调用成功、结果为空**。写「未检出文字」，不要写成工具失败。
   - 昵称/水印/品牌字样命中时，是最硬的文本级图片证据。
2. **视觉模型**：`mcp__image_analysis__analyze_image(image_path_or_url=<url>, prompt=..., context_text=...)`
   - 返回 `{"success": false, "error": ...}`（如缺 API Key）→ 记一次，立刻降级，**不要**多次重试、不要停住问用户。
3. **原生视觉**：`vision_analyze(image_url=<url>, question=...)` —— 图片进上下文后自行判读。这一步能真正完成比对，通常是最终可用路径。
4. 三级全失败 → 在报告图片流节写 URL + 每级失败原因，继续后续阶段。

平台专用 URL 变体与主机替换见 [references/platform-image-urls.md](references/platform-image-urls.md)。

## 判读口径（关键，最容易写错）

| 观察到 | 正确结论 | 错误结论 |
|--------|----------|----------|
| 头像是产品/风景/火箭/Logo，无人脸 | 「无人脸可比对，无法作人脸同一性判断」+ 题材风格一致作为**辅助证据** + 认定强度标「中」 | 「头像一致，确认为同一人」 |
| 两号头像为同一主题的不同实拍（同场景不同角度） | 主体关联的辅助支持，强度中 | 人脸同一性已证 |
| 平台默认占位头像（GitHub identicon 等） | **反证**：从未上传自定义头像，不支持关联 | 忽略该字段 |
| OCR 命中一致的品牌词/昵称 | 文本级图片证据，可与文本流叠加 | 单独作为同一人定论 |
| 头像为本人清晰正脸且两号一致 | 可写「视觉判定为同一人」，仍标注为模型判读、非平台原始字段 | — |

判定强度用词固定三档：**高**（人脸清晰一致 / 平台原始字段直接互链）、**中**（同题材不同实拍、同名同 handle + 弱图像证据）、**低**（仅用户名巧合）。

## 单目标人选图（person-public-profile / `person_image`）

用途：不是跨账号「是否同一人」，而是对**单个目标**判断候选图是否像本人，并决定成报文首贴哪一张。

### 候选来源优先级

1. **有认定账号**：主页头像 → 封面/横幅（若含清晰人脸）→ 至多 1～2 张已采帖图中的清晰人像。先换平台高清 URL 变体再送 OCR/Vision。
2. **无社交**：`public_web` 已落地的讲者页/机构页/新闻配图中的人像 URL；仍无则本阶段用 firecrawl / `web_search` 补搜，**禁止**仅因同名就选图。

### 单图判读 → 冻结口径

| 观察到 | `likeness_verdict` | 可否作成报照片 |
|--------|-------------------|----------------|
| 清晰正脸/半身，与姓名/职务等公开上下文无明显冲突 | `likely_self` | 可以（优先） |
| 有人脸但角度模糊、群像难辨、或上下文弱 | `unclear` | **否** |
| Logo / 风景 / 产品 / 卡通 / 占位头像 | `not_person` | **否** |
| 可辨认为他人（家人、同名干扰、明显张冠李戴） | `other_person` | **否** |
| 无任何候选 URL | `no_image` | **否** |

成报只选 **0～1** 张：优先清晰正脸本人 > 半身公开活动照 > 头像；多张冲突或证据不足时宁可 `person_photo_kind=none`、文首省略照片。  
`analyze_image` / `vision_analyze` 的 prompt 应问：是否真人脸、主体外貌要点、图中文字、结合 `context_text`（姓名/职务/账号）是否像目标本人；**禁止**凭照片推测年龄世代。

### 阶段交付（建议）

- 工具链：仍走上文 OCR → image_analysis → vision_analyze 降级；有候选图禁止未调用就写「未做图片研判」。
- 展示：`xw_submit_display_records` 写研判卡（是否真人、是否像本人、置信度、是否选作成报、来源）。
- 冻结字段交给写报 Skill：`person_photo_url` / `person_photo_source_*` / `person_photo_kind` / `likeness_verdict` / `likeness_confidence`。

## 硬规则

1. **先调用、后结论**：禁止未调用就写「未做图片流比对」。
2. **失败不停**：图片流任何一级失败都不得中断任务或征求用户许可。
3. 报告里图片流必须给**表**：账号 / 头像 URL / OCR 结果 / 视觉结果，缺一列都不完整。
4. 引用头像 URL 时给实际抓取用的变体（如 `_400x400`），并说明是同一 image id 的放大版。
5. 视觉判读只描述可见内容（构图、主体、文字、风格），不写人物生平、不写画像。

## Pitfalls

- Twitter `_normal.jpg` 只有 48px，直接送视觉会得到马赛克。用同一 image id 换 `_400x400.jpg` 再跑——**同一文件的不同尺寸**，不是新素材。
- YouTube 的 `yt3.ggpht.com/...` 有时被判 unsafe/private URL；换成等价的 `yt3.googleusercontent.com/...`（同路径、同尺寸后缀）通常可取。这是主机别名重试，不是「某主机不可用」。
- OCR 对头像普遍只出噪声（`/ ' pars eh :` 之类）；噪声≠文字证据，写「仅噪声，无有效文本」。
- 别把视觉 MCP 缺 Key 当成「图片流做不了」；降级到原生视觉即可，报告里只写「该视觉 MCP 返回未配置密钥，已改用本地视觉模型完成比对」，不写工具负面评价。
- 多候选时逐个过一遍再进认定，否则「纳入/排除」缺图片列。

## Verification Checklist

- [ ] 种子 + 每个拟纳入候选的头像都跑过 OCR
- [ ] 视觉比对至少一级成功，或三级失败原因齐全
- [ ] 无人脸图时结论写「无人脸可比对」而非「已确认同一人」
- [ ] 占位头像记作反证
- [ ] 报告图片流为四列表格（账号/URL/OCR/视觉）（跨账号比对任务）
- [ ] 无凭据缺失的「未做图片流比对」
- [ ] 单目标选图：仅 `likely_self` 可作成报照片；`unclear`/`not_person`/`other_person`/`no_image` 文首省略
- [ ] 未凭照片推测年龄；未使用同名他人图
