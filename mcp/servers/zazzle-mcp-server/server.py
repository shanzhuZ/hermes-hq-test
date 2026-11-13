import os
import sys
from typing import Optional

from fastmcp import FastMCP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from zazzle_client import ZazzleClient

# 初始化 FastMCP 服务器
mcp = FastMCP("Zazzle MCP Server")

# 初始化底层采集客户端
client = ZazzleClient()


@mcp.tool()
def search_zazzle(
    query: str,
    page: int = 1,
    sort_order: Optional[str] = "popularity",
    category: Optional[str] = None,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """搜索 Zazzle 平台商品。

    Args:
        query: 搜索关键词，例如 "xi jinping", "vintage cat", "funny programmer mug"。
        page: 页码（默认为 1）。
        sort_order: 排序方式。可选: "popularity" (热门), "newest" (最新), "price_asc", "price_desc"。
        category: 品类/部门筛选 ID（可选，对应 Zazzle 的 dp 参数）。
        save_json: 是否将搜索结果结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将搜索出的商品预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品列表（产品ID、标题、品类、价格、商品链接、预览图、店铺名称与店铺主页以及本地存储路径）的字典。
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
def get_zazzle_product_details(
    product_url_or_id: str,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Zazzle 单个商品的完整详情（含 Schema.org 结构化信息、多角度图片与卖家店铺链接）。

    Args:
        product_url_or_id: 商品完整链接或产品 ID（例如 "235990826333016331" 或 "https://www.zazzle.com/xxx-235990826333016331"）。
        save_json: 是否将商品详情结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该商品的各角度/款式高清预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含商品标题、描述、分类面包屑、款式、定价、货币、卖点、颜色尺寸、卖家店铺信息、全部图片列表及本地存储路径的字典。
    """
    return client.get_details(
        product_url_or_id=product_url_or_id,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_zazzle_store_info(
    store_name_or_url: str,
    page: int = 1,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Zazzle 卖家/店铺信息及在售商品列表。

    Args:
        store_name_or_url: 店铺 Handle 或店铺 URL（例如 "LambertaupIbQE" 或 "https://www.zazzle.com/store/lambertaupibqe"）。
        page: 店铺商品列表页码（默认为 1）。
        save_json: 是否将店铺信息及商品列表保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该店铺商品的预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置或默认 data 目录）。

    Returns:
        包含店铺名称、Handle、Profile ID、店铺主页、简介、横幅图、头像图、在售商品列表及本地存储路径的字典。
    """
    return client.get_artist(
        artist_name_or_url=store_name_or_url,
        page=page,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


if __name__ == "__main__":
    # 启动 MCP 标准 Stdio 服务
    mcp.run()
