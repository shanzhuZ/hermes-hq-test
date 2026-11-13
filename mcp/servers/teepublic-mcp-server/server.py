import os
import sys
from typing import Optional

from fastmcp import FastMCP
from teepublic_client import TeePublicClient

# 初始化 FastMCP 服务器
mcp = FastMCP("TeePublic MCP Server")

# 初始化底层采集客户端
client = TeePublicClient()


@mcp.tool()
def search_teepublic(
    query: str,
    page: int = 1,
    sort_order: Optional[str] = "popular",
    category: Optional[str] = "t-shirts",
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """搜索 TeePublic 平台商品。

    Args:
        query: 搜索关键词，例如 "vintage cat", "cyberpunk sticker", "programmer t-shirt"。
        page: 页码（默认为 1）。
        sort_order: 排序方式。可选: "popular" (热门), "newest" (最新), "relevant" (最相关)。
        category: 品类过滤。可选: "t-shirts", "stickers", "mugs", "hoodies", "posters", "phone-cases" 等。
        save_json: 是否将搜索结果结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将搜索出的商品预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品列表（设计ID、标题、价格、币种、卖家名、商品链接、预览图以及本地存储路径）的字典。
    """
    return client.search(
        query=query,
        page=page,
        sort_order=sort_order,
        category=category,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_teepublic_product_details(
    product_url_or_id: str,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 TeePublic 单个商品的完整详情（含 Schema.org 结构化信息、多款式图片与卖家链接）。

    Args:
        product_url_or_id: 商品完整链接或设计 ID（例如 "7943191" 或 "https://www.teepublic.com/t-shirt/7943191-cyberpunk"）。
        save_json: 是否将商品详情结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该商品的各角度/各颜色款式高清预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品标题、描述、分类、标签、定价、货币、设计师信息、商品全部图片列表及本地存储路径的字典。
    """
    return client.get_details(
        product_url_or_id=product_url_or_id,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_teepublic_artist_info(
    artist_name_or_url: str,
    page: int = 1,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 TeePublic 卖家/艺术家店铺信息及设计作品列表。

    Args:
        artist_name_or_url: 艺术家用户名或店铺 URL（例如 "kohtart" 或 "https://www.teepublic.com/user/kohtart"）。
        page: 店铺作品列表页码（默认为 1）。
        save_json: 是否将艺术家信息及作品列表保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该艺术家店铺作品的预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含艺术家用户名、店铺主页、头像、背景图、作品列表及本地存储路径的字典。
    """
    return client.get_artist(
        artist_name_or_url=artist_name_or_url,
        page=page,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


if __name__ == "__main__":
    # 启动 MCP 标准 Stdio 服务
    mcp.run()
