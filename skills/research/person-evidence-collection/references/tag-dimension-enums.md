# xw_submit_tags 标签维度固定枚举值

`xw_submit_tags(profile=...)` 的部分数组字段有固定枚举约束，非法值会整份拒绝（`profile_invalid` 错误）。本文件记录常见拒因及正确值。

## 固定枚举字段

| 字段 | 合法值 | 常见踩坑 |
|------|--------|----------|
| `education_level` | `高中及以下`, `大专`, `本科`, `硕士`, `博士`, `未知` | 肄业/辍学/在读 → 不可用 `本科（肄业）`，应填 `未知` |
| `status` | `活跃`, `低活跃`, `不活跃`, `未知` | |
| `public_expression` | `积极正面`, `中立客观`, `批评性`, `未知` | |
| `social_activity` | `高`, `中`, `低`, `未知` | 近90天动态评估 |

## 拒因定位

`xw_submit_tags` 返回 `ok: false, error: "profile_invalid", errors: [...]` 时，`errors` 数组逐条指明具体字段和非法值。按提示修正后重传即可，**不需要**重新采集。

## 无依据字段

所有数组字段无依据时填 `[]`（空数组），不要填 `["无"]` 或 `["未核实"]`。`social_links` 未认定账号填 `""`（空字符串）。`business_intent` 无明确公开合作意向时填 `[]`。

## social_links 固定键

不可增删：`instagram`, `facebook`, `linkedin`, `tiktok`, `youtube`, `x`。每个键必须存在，找到本人公开账号填完整 URL，否则填 `""`。