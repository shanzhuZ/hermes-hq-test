# 02 扩建规则（薄版 · hermes-hq-test）

## 模式

- **默认跨平台**：seed → maigret → profiles_posts → streams → account_verify → report  
- **单平台**：仅当用户明确「不要跨平台」；可省略 maigret，profiles_posts 只做种子主页+发文  

## 与 01 关键差异

- 步骤 `profiles_posts`：**主页与发文同批**，按平台清单做完再进入核查  
- 禁止：只采完种子 Twitter 发文就跳到成报  
- 第四节：只保留 **HIGH + 种子**  

## 禁止

- **`terminal` / shell**（含自写爬虫）  
- `web_search` / `web_extract` / `browser_*` / firecrawl 搜网页补候选  
- 加载 `person-public-profile` 写八章画像，或输出 01 三节标题冒充扩建  
- 在 `report` 前输出「一、」「二、」「三、」「四、」  
- 第四节列出 MEDIUM/LOW  

twitter MCP 暂时搜不到：再 `tool_search`/`tool_describe`；仍失败 → 备注后 Apify，**禁止 terminal**。

## 工具优先级

1. 平台 MCP  
2. Apify  
3. 失败跳过该候选，在第三节写事实原因  

## 图片流（必做）

- 有 `avatar_url` → 必须调 `mcp__ocr__*` + `mcp__image_analysis__analyze_image`  
- 入库：Hook → `collect_display_records` + `collect_images`（HBase/本地原图，OCR/Vision 回填）  
- 工具全不可用或调用失败：记 URL + 失败原因，**不得**假装已比对  

## 认定

- HIGH：文本 + 图片流（若有）依据支持同一人  
- 用 `xw_submit_display_records` 写认定卡片（`data_type=verdict`，含等级）  

## 本仓库暂缓（相对 xa 全量 02）

- 独立 `image_pipeline` 常驻进程（钩子内联；可补跑 `scripts/run_image_pipeline.py`）  
- 视频子节点  
