"""Redbubble MCP Server.

提供 3 个原生工具（支持本地自动下载图片与格式化 JSON 存储）：
- search_redbubble: 关键词搜索商品列表（含价格、预览图、卖家用户名）
- get_product_details: 获取商品完整详情（高清图、描述、库存、币种、退换政策）
- get_artist_info: 获取创作者/卖家主页资料与设计列表
"""
import os
from typing import Optional

from mcp.server.fastmcp import FastMCP
from redbubble_client import RedbubbleClient

mcp = FastMCP("redbubble")
client = RedbubbleClient()


@mcp.tool()
def search_redbubble(
    query: str,
    page: int = 1,
    sort_order: Optional[str] = "trending",
    category: Optional[str] = None,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """搜索 Redbubble 平台商品。

    Args:
        query: 搜索关键词，例如 "vintage cat", "cyberpunk sticker", "programmer t-shirt"。
        page: 页码（默认为 1）。
        sort_order: 排序方式。可选: "trending" (热门趋势), "recent" (最新上架), "most-relevant" (最相关)。
        category: 可选品类过滤，例如 "stickers", "t-shirts", "mugs", "posters"。
        save_json: 是否将搜索结果结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将搜索出的商品预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品列表（标题、价格、币种、卖家名、商品链接、预览图以及本地存储路径）的字典。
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
def get_product_details(
    url_or_work_id: str,
    save_json: bool = False,
    download_images: bool = False,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Redbubble 某个商品的详细信息。

    Args:
        url_or_work_id: 商品详情页 URL（从 search_redbubble 得到的 url 字段），或者纯数字 work_id。
        save_json: 是否将商品完整详情结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将商品高清图自动下载到本地（默认为 False）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含完整标题、描述、高清图片列表、价格、币种、库存状态、退换货条款及本地文件路径的字典。
    """
    return client.get_details(
        url=url_or_work_id,
        save_json=save_json,
        download_images=download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_artist_info(
    artist_username: str,
    save_json: bool = False,
    download_images: bool = False,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Redbubble 卖家/创作者的主页设计及公开资料。

    Args:
        artist_username: 创作者用户名（从商品数据中的 artist 字段获得）。
        save_json: 是否将创作者主页数据结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将创作者近期代表作设计图下载到本地（默认为 False）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含创作者昵称、主页链接、个人简介以及近期代表作列表的字典。
    """
    return client.get_artist(
        artist_username=artist_username,
        save_json=save_json,
        download_images=download_images,
        save_dir=save_dir,
    )


if __name__ == "__main__":
    mcp.run()
