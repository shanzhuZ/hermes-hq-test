# PPLX Image Analysis MCP Server (通用图片多模态分析与合规审查 MCP)

本项目为 `hermes-xw` 系统的图片多模态视觉分析与涉华敏感/涉中国领导人因素合规审查 MCP 扩展。底层接入 **Perplexity (PPLX) 视觉多模态 API**，支持本地图片（自动转 Base64）和在线 URL 的智能理解与双流判研。

---

## 核心功能与提供的 MCP 工具

### 1. `analyze_image`
- **功能**：通用单图多模态视觉分析工具。
- **参数**：
  - `image_path_or_url` (必填): 本地图片路径或在线 URL。
  - `prompt` (可选): 分析指令/问题（默认为详细内容与风格分析）。
  - `context_text` (可选): 背景上下文文本（如商品标题、描述、背景介绍）。
  - `system_prompt` (可选): 自定义系统角色设定。
  - `model` (可选): 指定 PPLX 视觉模型（默认 `sonar-pro`）。
  - `response_format` (可选): "text" 或 "json"。

### 2. `audit_china_sensitivity`
- **功能**：跨境电商商品与商家涉华及涉中国领导人因素深度合规审查。
- **参数**：
  - `image_path_or_url` (可选): 商品设计图/Mockup/商家头像本地路径或在线 URL。
  - `title` (可选): 商品标题。
  - `description` (可选): 商品描述。
  - `tags` (可选): 标签与品类。
  - `artist_name` (可选): 商家/艺术家名称。
  - `model` (可选): 指定模型。
- **返回结构**：
  `is_china_related`, `is_leader_related`, `sentiment` (positive/neutral/negative), `risk_level` (none/low/medium/high), `hit_elements`, `analysis_reason`, `visual_findings`。

### 3. `batch_analyze_images`
- **功能**：批量图片多模态视觉分析工具。
- **参数**：
  - `image_paths_or_urls` (必填): 图片路径或 URL 列表。
  - `prompt` (可选): 统一分析指令。
  - `model` (可选): 指定模型。

---

## Hermes 配置接入

### 1. 环境变量 (.env)
```bash
PERPLEXITY_API_KEY=your_pplx_api_key_here
PERPLEXITY_API_URL=https://api.perplexity.ai/chat/completions
PPLX_VISION_MODEL=sonar-pro
HTTP_PROXY=http://127.0.0.1:7897
HTTPS_PROXY=http://127.0.0.1:7897
```

### 2. `config.yaml` / `mcp/mcp_servers.yaml`
```yaml
  image-analysis:
    enabled: true
    command: D:/environment/python/python.exe
    args:
      - D:/hermes-xw/mcp/servers/image-analysis-mcp/server.py
    env:
      PERPLEXITY_API_KEY: ${PERPLEXITY_API_KEY}
      PERPLEXITY_API_URL: ${PERPLEXITY_API_URL}
      PPLX_VISION_MODEL: ${PPLX_VISION_MODEL}
      HTTP_PROXY: ${HTTP_PROXY}
      HTTPS_PROXY: ${HTTPS_PROXY}
      ALL_PROXY: ${HTTPS_PROXY}
      PYTHONUTF8: '1'
      PYTHONIOENCODING: utf-8
      FASTMCP_SHOW_SERVER_BANNER: 'false'
    supports_parallel_tool_calls: true
    timeout: 180
    connect_timeout: 60
    tools:
      include:
        - analyze_image
        - audit_china_sensitivity
        - batch_analyze_images
```
