# -*- coding: utf-8 -*-
"""
Etsy 独立爬虫 MCP 服务器 (无 Key 爬虫版)
暴露工具：search_etsy_crawler, get_etsy_product_details_crawler, get_etsy_shop_info_crawler
"""

import os
import sys
from typing import Optional

from fastmcp import FastMCP
from etsy_crawler_client import EtsyCrawlerClient

# 初始化 FastMCP
mcp = FastMCP("Etsy Crawler MCP Server")

# 初始化爬虫客户端
client = EtsyCrawlerClient()


@mcp.tool()
def search_etsy_crawler(
    query: str,
    page: int = 1,
    sort_on: Optional[str] = "score",
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """搜索 Etsy 平台商品列表（爬虫版，无需官方 API Key）。

    Args:
        query: 搜索关键词，例如 "handmade necklace", "cat t-shirt", "vintage ring"。
        page: 页码（默认为 1）。
        sort_on: 排序方式。可选: "score" (相关度), "created" (最新上架), "price_asc" (价格升序), "price_desc" (价格降序)。
        save_json: 是否将搜索结果结构化保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将搜索出的商品预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选，未传时使用系统配置默认 data 目录）。

    Returns:
        包含商品列表（Listing ID、标题、价格、币种、店铺名、商品链接、预览图及本地路径）的字典。
    """
    return client.search(
        query=query,
        page=page,
        sort_on=sort_on,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_etsy_product_details_crawler(
    listing_url_or_id: str,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Etsy 单个商品完整详情及全套高清大图（爬虫版，无需官方 API Key）。

    Args:
        listing_url_or_id: 商品完整链接或 Listing ID（例如 "1726354890" 或 "https://www.etsy.com/listing/1726354890/vintage-shirt"）。
        save_json: 是否将商品详情保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将该商品的所有高清款式/细节图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选）。

    Returns:
        包含商品标题、完整描述、价格、货币、所属店铺名/链接、全套超清图片列表及本地存储路径的字典。
    """
    return client.get_details(
        listing_url_or_id=listing_url_or_id,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


@mcp.tool()
def get_etsy_shop_info_crawler(
    shop_name_or_url: str,
    page: int = 1,
    save_json: bool = False,
    download_images: bool = False,
    max_download_images: int = 10,
    save_dir: Optional[str] = None,
) -> dict:
    """获取 Etsy 卖家/店铺主页信息及在售设计作品列表（爬虫版，无需官方 API Key）。

    Args:
        shop_name_or_url: 店铺名称或主页 URL（例如 "SilverRainSilver" 或 "https://www.etsy.com/shop/SilverRainSilver"）。
        page: 店铺在售商品列表页码（默认为 1）。
        save_json: 是否将店铺信息及商品列表保存为本地 JSON 文件（默认为 False）。
        download_images: 是否将店铺作品的预览图自动下载到本地（默认为 False）。
        max_download_images: 自动下载图片的最大数量（默认前 10 张，设为 0 下载全部）。
        save_dir: 自定义本地存储目录路径（可选）。

    Returns:
        包含店铺名、店铺链接、店铺头像/横幅、在售商品列表及本地存储路径的字典。
    """
    return client.get_shop(
        shop_name_or_url=shop_name_or_url,
        page=page,
        save_json=save_json,
        download_images=download_images,
        max_download_images=max_download_images,
        save_dir=save_dir,
    )


if __name__ == "__main__":
    mcp.run()
