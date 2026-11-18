---
name: avatar-identity-comparison
description: "Compare avatars across accounts: OCR→vision ladder."
version: 1.0.0
author: hermes-curator
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [avatar, image-flow, identity, ocr, vision, 图片流, 头像比对]
    related_skills: [account-intelligence-collect, account-intelligence-expand, account-intelligence-verification, person-public-profile]
---

# 头像图片流比对（avatar-identity-comparison）

**定位**：账号采集/核查任务里的「图片流」技术环节——怎么取到高清头像、怎么在视觉工具失败时降级、以及**怎么判读**（既不放弃比对，也不过度推断）。

触发词：头像比对、图片流、双流比对、头像是否同一人、avatar comparison。

不负责：业务报告结构、阶段进度、发文采集。那些归 `account-intelligence-*` / `person-public-profile`。

## 何时用

- 任务要求「文本流 + 图片流双流比对」、认定前必须做头像核查。
- 需要判断两个不同平台账号是否同一人/同一主体。
- 头像拿到手但没法用人脸比对（名人、品牌号、题材图）。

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
- [ ] 报告图片流为四列表格（账号/URL/OCR/视觉）
- [ ] 无凭据缺失的「未做图片流比对」
