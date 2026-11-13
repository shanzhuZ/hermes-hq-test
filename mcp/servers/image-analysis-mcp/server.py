# -*- coding: utf-8 -*-
"""
通用图片多模态分析与涉华敏感审查 MCP 服务器 (PPLX Vision MCP)
"""

import os
import sys
from typing import Optional, List, Dict, Any

from fastmcp import FastMCP
from image_analyzer import ImageAnalyzer

# 初始化 FastMCP 服务器
mcp = FastMCP("PPLX Image Analysis MCP Server")

# 初始化底层图片分析客户端
analyzer = ImageAnalyzer()


@mcp.tool()
def analyze_image(
    image_path_or_url: str,
    prompt: str = "请详细分析并描述这张图片的内容、主体对象、文字信息及艺术风格。",
    system_prompt: Optional[str] = None,
    context_text: Optional[str] = None,
    model: Optional[str] = None,
    response_format: str = "text",
) -> dict:
    """通用单图多模态视觉分析工具（基于 Perplexity PPLX 模型）。

    支持本地图片文件路径（自动转 Base64）或在线图片 URL，结合上下文文本与自定义提示词进行深度视觉理解。

    Args:
        image_path_or_url: 本地图片绝对/相对路径（如 D:/hermes-xw/data/.../product_1.jpg）或在线图片 URL。
        prompt: 对图片的分析指令或问题（默认为详细内容与主体描述）。
        system_prompt: 自定义系统提示词角色设定（可选）。
        context_text: 附加的背景上下文文本（如商品标题、描述、标签等）。
        model: 指定使用的 PPLX 视觉模型（可选，默认使用 sonar-pro）。
        response_format: 期望输出格式，可选 "text" 或 "json"（默认为 "text"）。

    Returns:
        包含分析结果状态 (success)、模型名称、文本内容 (content) 及解析后 JSON 对象 (json_data) 的字典。
    """
    return analyzer.analyze_image(
        image_path_or_url=image_path_or_url,
        prompt=prompt,
        system_prompt=system_prompt,
        context_text=context_text,
        model=model,
        response_format=response_format,
    )


@mcp.tool()
def audit_china_sensitivity(
    image_path_or_url: Optional[str] = None,
    title: str = "",
    description: str = "",
    tags: str = "",
    artist_name: str = "",
    model: Optional[str] = None,
) -> dict:
    """跨境电商商品与商家涉华及涉中国领导人因素深度合规审查。

    结合商品图片（视觉流）和商品标题/描述/标签/商家名称（文本流），通过 PPLX 多模态模型进行双流研判，
    识别是否含有涉华敏感、领土主权、领导人肖像/讽刺隐喻等因素，并输出正面/中性/负面情感倾向和风险等级。

    Args:
        image_path_or_url: 商品设计图/Mockup效果图/商家头像的本地路径或在线 URL（可选）。
        title: 商品标题。
        description: 商品详细描述。
        tags: 商品标签或分类（逗号分隔或字符串）。
        artist_name: 商家/艺术家名称。
        model: 指定使用的 PPLX 视觉模型（可选，默认 sonar-pro）。

    Returns:
        包含 is_china_related(bool), is_leader_related(bool), sentiment(positive/neutral/negative),
        risk_level(none/low/medium/high), hit_elements(list), analysis_reason(str), visual_findings(str)
        的结构化合规研判字典。
    """
    return analyzer.audit_china_sensitivity(
        image_path_or_url=image_path_or_url,
        title=title,
        description=description,
        tags=tags,
        artist_name=artist_name,
        model=model,
    )


@mcp.tool()
def batch_analyze_images(
    image_paths_or_urls: List[str],
    prompt: str = "请分析图片中的主要视觉内容与特征。",
    model: Optional[str] = None,
) -> list:
    """批量图片多模态分析工具。

    接收一组图片路径或 URL 列表，按序进行视觉分析并汇总返回。

    Args:
        image_paths_or_urls: 图片本地路径或在线 URL 列表。
        prompt: 对每张图片的统一分析指令。
        model: 指定使用的 PPLX 视觉模型（可选，默认 sonar-pro）。

    Returns:
        每张图片分析结果构成的列表。
    """
    return analyzer.batch_analyze_images(
        image_paths_or_urls=image_paths_or_urls,
        prompt=prompt,
        model=model,
    )


if __name__ == "__main__":
    mcp.run()
