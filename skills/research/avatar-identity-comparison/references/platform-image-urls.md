# 平台头像 URL 变体与取图配方

全部来自实际调用验证（twitter MCP / youtube MCP / maigret / vision_analyze）。

## Twitter / X

MCP 返回的 `profile_image_url` 形如：

```
https://pbs.twimg.com/profile_images/<image_id>/<hash>_normal.jpg
```

| 后缀 | 尺寸 | 用途 |
|------|------|------|
| `_normal.jpg` | 48×48 | 原字段值，仅登记用 |
| `_400x400.jpg` | 400×400 | **送 OCR / 视觉用这个** |
| `_200x200.jpg` | 200×200 | 中间档 |

把 `_normal` 换成 `_400x400`，其余不变——同一 image_id、同一 hash，属同一文件不同尺寸，报告里注明即可。

头像常见「非人像」：@elonmusk 的即 Starship 发射塔/捕获臂逆光剪影（无脸可对）。这类不做人脸判定，改用题材一致性作辅助证据。

## YouTube

`get_channel_stats` 的 `thumbnailUrl` 通常是 `s88`：

```
https://yt3.ggpht.com/<hash>=s88-c-k-c0x00ffffff-no-rj
https://yt3.googleusercontent.com/<hash>=s900-c-k-c0x00ffffff-no-rj
```

- 把 `=s88-...` 换成 `=s400-...` 或 `=s900-...` 取大图。
- 若 `yt3.ggpht.com` 被判 unsafe/private URL，替换主机为 `yt3.googleusercontent.com`（路径与尺寸后缀保持原样）再试。

## GitHub

```
https://avatars.githubusercontent.com/u/<uid>?v=4
```

- 默认几何 identicon = 用户从未上传头像 → 身份关联的**反证**，不是中性信息。
- maigret 会给 `uid`、`created_at`、`follower_count`、`following_count`、`public_repos_count`、`public_gists_count`，可直接写进文本流；本族任务通常无 GitHub MCP 映射，主页字段以 maigret 返回为准。
- gist 页（`gist.github.com/<user>`）与 identicon 同样只证明「URL 存在」，不构成账号认定。

## WordPress.org / Gravatar

```
https://profiles.wordpress.org/<user>/
https://www.gravatar.com/avatar/<md5>?s=1024
```

只有 `username` + gravatar md5，无显示名/站点内容。图像可比性极低（多为默认头像），一般直接排除，不进图片流。

## 视觉调用参数建议

- `analyze_image` 的 `prompt` 明确要求三件事：可否辨认人脸及依据、有无文字/水印/logo、画面风格（照片/插画/截图）。
- `context_text` 填「平台 + handle + 已知身份字段」，避免模型自由发挥。
- `vision_analyze` 的 `question` 同理，并明确「只描述可见内容，不推测身份背景」。
