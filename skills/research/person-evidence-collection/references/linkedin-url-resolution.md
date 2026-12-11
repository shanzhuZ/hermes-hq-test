# LinkedIn URL 解析与 Crustdata 精确匹配

## 场景

用户提供的 LinkedIn 个人主页 URL 在 Crustdata 返回 `match_status: not_found`，但该人物确实有活跃的领英档案。

## 常见原因

- **URL 后缀/额外路径段**：URL 可能包含额外后缀（如 `/in/sundar-pichai-bbb06714`），正确 vanity URL 仅为 `/in/sundarpichai`。Crustdata 做精确匹配，额外字符导致 not_found。
- **lnkd.in 短链**：短链需要先解析为完整 `linkedin.com/in/` 格式。
- **拼写变体**：连字符、数字后缀等。

## 解决步骤

1. 用 `web_search("人物名 LinkedIn site:linkedin.com/in/")` 查找正确的 vanity URL
2. 比较搜索结果：官方档案通常在结果前列，description 匹配人物身份
3. 用正确 URL 重新调用 Crustdata enrich

## 注意事项

- 不要因为一次 not_found 就判定「该人物无领英档案」
- 领英 URL 中 `-bbb06714` 类后缀是 LinkedIn 生成的唯一标识符，但并非标准 vanity URL，Crustdata 不识别
- 正确 vanity URL 通常为 `linkedin.com/in/` + 姓名拼音或缩写