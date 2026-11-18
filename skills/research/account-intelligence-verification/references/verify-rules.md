# 03 核查规则（薄版 · hermes-hq-test）

## 身份

- 用户点名的多个「平台 + handle/uid」= 全部种子  
- **禁止** Maigret / 简介互链发现后当成新种子扩建  

## 模式

`seed` → `profiles` → `posts` → `streams` → `match` → `report`

## 禁止

- **`terminal` / shell**（含自写爬虫、`image_pipeline` CLI）  
- `web_search` / `web_extract` / `browser_*` / firecrawl  
- `maigret`（本 Skill 不做跨平台发现）  
- 加载 `person-public-profile` 写八章画像  
- 在 `report` 前输出「一、」「二、」「三、」  
- 输出「四、」或扩建式第四节  

## 工具优先级

1. 平台 MCP（twitter / weibo / youtube / bilibili…）  
2. Apify 三轮（Actor → get_actor_run → get_dataset_items）  
3. 失败跳过该账号，在第三节写事实原因  

## 主页 / 发文

- `profiles`：只采主页；禁止本阶段发文工具  
- `posts`：近 31 天（北京时间）发文；禁止本阶段 OCR/Vision  
- YouTube：`channelId` 传账号名或 UC；禁止编造伪 UC；禁止用 web 代替 MCP  

## 图片流（必做）

- 有 `avatar_url` → 必须调 `mcp__ocr__*` + `mcp__image_analysis__analyze_image`  
- 入库：Hook → `collect_display_records` + `collect_images`  
- 工具失败：记 URL + 原因，**不得**假装已比对  

## 核验

- 文本流 + 图片流（若有）说明匹配/不匹配原因  
- 用 `xw_submit_display_records` 写核验卡片（`data_type=verdict`）  

## 本仓库暂缓

- 独立 `image_pipeline` 常驻进程（钩子内联；可补跑 `scripts/run_image_pipeline.py`）  
- 视频子节点  
