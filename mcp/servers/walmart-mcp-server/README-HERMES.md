# Walmart MCP Server for Hermes

Walmart 平台商品搜索、详情深度解析与第三方卖家资质采集 MCP 服务。内置自动图片下载与格式化 JSON 本地存储，无需任何 API Key。

## 问答示例

帮我在 Walmart 搜索 xijinping 的商品，获取前 5 个商品详细信息与卖家详细信息，并存储为本地 json，图片下载到本地

## 反爬方案（与其他自封装 MCP 的关键差异）

Walmart 使用 **PerimeterX** 防护，即页面上的 "Robot or human?" 长按验证。实测结论：

- **纯 HTTP 请求 100% 失败**。curl_cffi 的 chrome124 / chrome120 / safari15_5 / edge101 四种指纹全部返回拦截页。
- **PerimeterX 的 cookie 无法回灌复用**。把浏览器拿到的 `_px3`、`_pxvid` 等 cookie 交给 curl_cffi 后仍然被拦，因此不能套用 Redbubble 那种"浏览器过盾一次、之后轻量直连"的两级架构。
- **无头浏览器会被识别**。同一时刻对比测试：有头模式通过并拿到 41 条商品，无头模式被拦。
- **有头 UC 浏览器可稳定通过**，多数情况下连长按都不会触发。

所以本 MCP 采用**常驻有头 UC 浏览器会话**采集：浏览器惰性创建、跨工具调用复用，空闲 `WALMART_BROWSER_IDLE_TIMEOUT` 秒后自动关闭重建。首次调用约 35 秒（含浏览器启动），之后每页 13–20 秒。偶发被拦时会自动长按重试，连续失败则重建会话换指纹。图片下载走 `i5.walmartimages.com` CDN 直连，不占用浏览器。

### 无桌面部署（Linux + Xvfb）

"必须有头"不等于"必须有桌面"。Linux 上用 **Xvfb** 起一个内存中的虚拟帧缓冲，Chrome 就以完全正常的有头模式跑在上面，无头相关的检测特征全部不存在，因此可以部署在纯命令行的服务器上。

已在无桌面环境（WSL2 Ubuntu 24.04，关闭 WSLg，`DISPLAY` 为空且无 `/tmp/.X11-unix`）实测验证：

| 模式 | 结果 |
|------|------|
| 无头 | 被拦，标题 `Robot or human?`，0 条商品 |
| 有头 + Xvfb | 通过，连续 4 个页面全部成功，字段完整率 40/40 |

Xvfb 下的耗时与 Windows 有头模式基本一致：首页 30.9 秒，后续 14.4 / 16.8 / 7.8 秒。

部署步骤：

```bash
apt-get install -y xvfb x11-utils xauth \
  fonts-liberation fonts-noto-core fonts-noto-cjk   # 字体不能省，缺字体会让指纹异常
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
apt-get install -y ./google-chrome-stable_current_amd64.deb
pip install -r requirements.txt
```

`WALMART_USE_XVFB` 在 Linux 下默认开启，无需额外配置。若 SeleniumBase 版本的 `Driver()` 不接受 `xvfb` 参数（4.52 及更早），它在 Linux 检测到无 `DISPLAY` 时会自动拉起虚拟显示，效果相同；也可以在外层用 `xvfb-run -a python server.py` 显式指定。

> Windows 上没有 Xvfb，仍然需要真实桌面会话（会弹出浏览器窗口）。

## 工具列表

1. `search_walmart`
   - 关键词搜索 Walmart 全品类商品，从页面注入的 `__NEXT_DATA__` 解析，单页可拿到 40–66 条完整记录。
   - 会聚合 `searchResult.itemStacks` 下的所有分组并剔除广告占位（`AdPlaceholder`），只保留真实商品。
   - **搜索阶段即带出 `seller_name` 与 `seller_id`**，无需为拿卖家名额外请求详情页。
   - 返回 `max_page` 便于翻页，支持排序、保存 JSON 与批量下载预览图。

2. `get_walmart_product_details`
   - 获取单个商品详情，解析 `data.product`（名称、品牌、型号、分类面包屑、定价、评分评论数、多角度主图）、`data.idml`（长描述、卖点、规格参数）与 `data.reviews`（评论摘要）。
   - 返回的 `seller` 子结构含展示名、**工商注册名**、卖家评分、评论数、店铺入口与 `catalog_seller_id`。
   - `catalog_seller_id` 是数字 ID，可直接传给 `get_walmart_seller_info`；注意它与 32 位十六进制的 `seller_id` 不是同一个值，用后者拼 URL 会得到错误页。

3. `get_walmart_seller_info`
   - 查询第三方卖家店铺资质与在售商品列表。
   - Walmart 公开的卖家信息非常完整：**工商注册名称、联系邮箱、电话、国家代码、完整注册地址（街道/城市/州/邮编/国家）**、店铺简介、评分评论数、Logo 与经营状态。
   - 店铺商品网格是客户端渲染的，`__NEXT_DATA__` 里没有，实现上会等待渲染完成后从 DOM 提取。

## 涉华审查场景的价值

`get_walmart_seller_info` 返回的 `address.country` 与 `registered_name` 是判定卖家实际归属地的**直接证据**，比其他平台靠店铺名猜测可靠得多。例如某卖家展示名为 `Muujun`，但注册名是 `changshamujunmaoyiyouxiangongsi`、`country` 为 `CN`、`countryCode` 为 `+86`、地址在 Changsha。

## 本地存储

JSON 与图片默认落在 `WALMART_DATA_DIR`（默认 `D:/hermes-xw/mcp/data/walmart`）下：

- `json/search_{关键词}_p{页码}_{时间戳}.json`
- `json/product_{itemId}_{时间戳}.json`
- `json/seller_{卖家ID}_{时间戳}.json`
- `images/...` 对应同名子目录

调用工具时也可通过 `save_dir` 参数指定自定义目录。

## 配置与集成

当前在 `config.yaml` 与 `mcp/mcp_servers.yaml` 中的注册方式是**把服务跑进 WSL 的 Ubuntu，由 Xvfb 提供虚拟显示**，这样在 Windows 上也不会弹出浏览器窗口：

```yaml
  walmart:
    enabled: true
    command: wsl.exe
    args:
      - -d
      - Ubuntu
      - -u
      - root
      - --
      - bash
      - -lc
      - >-
        cd /mnt/d/hermes-xw/mcp/servers/walmart-mcp-server &&
        export WALMART_DATA_DIR=/mnt/d/hermes-xw/mcp/data/walmart &&
        export http_proxy=http://127.0.0.1:7897 https_proxy=http://127.0.0.1:7897 &&
        export PYTHONUTF8=1 PYTHONIOENCODING=utf-8 FASTMCP_SHOW_SERVER_BANNER=false &&
        exec xvfb-run -a --server-args='-screen 0 1920x1080x24'
        /opt/collect-venv/bin/python server.py
    # 浏览器为单例资源，工具调用需串行
    supports_parallel_tool_calls: false
    timeout: 300
    connect_timeout: 60
    tools:
      include:
        - search_walmart
        - get_walmart_product_details
        - get_walmart_seller_info
```

超时设为 300 秒是因为首次调用需要启动浏览器，且被拦时会重试。

几个容易踩坑的点：

- **环境变量必须写在 bash 串里**。`wsl.exe` 不会自动把 Windows 侧的环境变量带进 Linux（除非配置 `WSLENV`），所以 Hermes 的 `env:` 块对它无效。
- **数据目录必须放在 `/mnt/d` 下**。下游的 `image-analysis` MCP 跑在 Windows，只有走 `/mnt/d` 这类映射盘，两边才能看到同一批文件。
- **返回路径会自动回译**。落盘时用的是 `/mnt/d/...`，但对外返回前会转成 `D:\...`，Windows 侧工具可直接打开。这个行为由 `WALMART_PATH_STYLE` 控制，默认 `auto`（检测到 WSL 时开启），可设为 `windows` 强制开启或 `linux` 关闭。
- **代理**。WSL 需开启镜像网络（`.wslconfig` 中 `networkingMode=mirrored`）才能用 `127.0.0.1` 访问 Windows 宿主的代理端口。

若要回退到 Windows 本机运行（需真实桌面、会弹窗），把 `command` 换成 `D:/environment/python/python.exe`、`args` 换成 `server.py` 路径即可，配置里已留有注释版本。

## 依赖安装

```bash
pip install -r requirements.txt
```
