# 01 采集规则（薄版 · hermes-hq-test）

## 模式

- **跨平台（默认）**：seed → maigret → profiles → account_confirm → posts → report  
- **单平台**：用户明确「不要跨平台 / 仅当前平台」时禁止 maigret 与候选主页；只做种子主页 → 认定 → 种子发文 → 三节  

## 禁止

- **`terminal` / shell**（含自写 twikit/python 脚本、curl 旁路采数据）  
- `web_search` / `web_extract` / `browser_*` / firecrawl 搜网页补候选  
- 加载 `person-public-profile` 写八章画像  
- 中途 clarify 问用户是否跳过认定/发文  
- 在 `report` 前输出「一、」「二、」「三、」  

twitter MCP 暂时搜不到时：再 `tool_search`/`tool_describe`；仍失败 → 备注后 Apify，**禁止 terminal**。

## 工具优先级

1. 平台 MCP（twitter / weibo / youtube / bilibili…）  
2. Apify（无 MCP 或 MCP 失败）  
3. 失败跳过该候选，在 2.4 写事实原因  

## 认定

- 可信 = 种子 + 文本（及可选图片）依据支持同一人的候选  
- 用 `xw_submit_display_records` 写认定卡片（`data_type=verdict`）  

## 发文

- 仅对可信账号；Twitter 优先 MCP 拉帖；微博/YouTube 等同理  
- 多平台用 `xw_add_phase_steps(parent_code=posts, …)`  

## 本仓库暂缓（相对 xa 全量 01）

- 图片资产 HBase / `image_pipeline`  
- 视频子节点 / `video_report`  
- OCR/vision 硬门槛（有则用，无则登记 URL 继续）  
