import atexit
import os
import sys
from typing import Optional

from fastmcp import FastMCP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from walmart_client import WalmartClient

# 初始化 FastMCP 服务器
mcp = FastMCP("Walmart MCP Server")

# 初始化底层采集客户端（浏览器会话惰性创建）
client = WalmartClient()

# 进程退出时确保关闭常驻浏览器，避免遗留 chromedriver 进程
atexit.register(client.close)


@mcp.tool()
def search_walmart(
    query: str,
    page: int = 1,
    sort_order: Optional[str] = None,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """搜索 Walmart 平台商品。

    Args:
        query: 搜索关键词，例如 "xijinping", "cat mug", "china flag"。
        page: 页码（默认为 1）。
        sort_order: 排序方式。可选: "best_match", "price_low", "price_high", "best_seller", "rating_high", "new"。
        save_json: 是否将搜索结果结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将搜索出的商品预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品列表（item_id、标题、品牌、价格、评分、商品链接、预览图、卖家名称与卖家 ID）
        及分页信息、本地存储路径的字典。搜索结果中已直接带出卖家名称，无需额外请求。
    """
    return client.search(
        query=query,
        page=page,
        sort_order=sort_order,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_walmart_product_details(
    product_url_or_id: str,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Walmart 单个商品的完整详情（含卖家资质、多角度主图、规格参数与评论摘要）。

    Args:
        product_url_or_id: 商品链接或 usItemId（例如 "348486332" 或 "https://www.walmart.com/ip/xxx/348486332"）。
        save_json: 是否将商品详情结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该商品的全部主图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品名称、品牌、分类面包屑、长短描述、卖点、规格参数、定价、评分评论数、
        全部图片列表，以及 seller 子结构（展示名、工商注册名、卖家评分、店铺入口、
        catalog_seller_id）的字典。catalog_seller_id 可直接传给 get_walmart_seller_info。
    """
    return client.get_details(
        product_url_or_id=product_url_or_id,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_walmart_seller_info(
    seller_id_or_url: str,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Walmart 第三方卖家的店铺资质与在售商品列表。

    Walmart 会公开第三方卖家的工商注册名称、联系邮箱、电话与完整注册地址（含国家代码），
    是判定卖家实际归属地的直接依据。

    Args:
        seller_id_or_url: 数字卖家 ID 或店铺 URL（例如 "102575429" 或 "https://www.walmart.com/seller/102575429"）。
            该 ID 来自商品详情返回的 seller.catalog_seller_id 字段，注意不是 32 位十六进制的 seller_id。
        save_json: 是否将店铺信息及商品列表保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该店铺商品的预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含店铺展示名、工商注册名、卖家类型、店铺简介、联系方式（邮箱/电话/国家代码）、
        注册地址（街道/城市/州/邮编/国家）、评分与评论数、Logo、经营状态及在售商品列表的字典。
    """
    return client.get_seller(
        seller_id_or_url=seller_id_or_url,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


if __name__ == "__main__":
    # 启动 MCP 标准 Stdio 服务
    mcp.run()
