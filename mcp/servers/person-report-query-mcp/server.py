# -*- coding: utf-8 -*-
"""
人物成报库查询 MCP：按 xw_tag_person_profile 筛人 + 读成报正文。
供问答 Agent 检索本库写报结果，禁止臆造。
"""

from __future__ import annotations

from typing import Any, Dict, List

from fastmcp import FastMCP

import query_client

mcp = FastMCP("Person Report Query MCP")


@mcp.tool()
def list_tag_dimensions() -> dict:
    """列出人物画像可筛字段（对齐 test.json）。

    返回 field、中文说明、固定枚举（若有）。
    调用 search_persons_by_tags 前应先确认字段名。
    """
    return query_client.list_dimensions()


@mcp.tool()
def search_persons_by_tags(
    filters: List[Dict[str, Any]],
    match: str = "all",
    min_confidence: str = "medium",
    skill_name: str = "person-public-profile",
    only_done: bool = True,
    limit: int = 20,
) -> dict:
    """按人物画像字段筛选写报任务（读 xw_tag_person_profile + xw_chat_task）。

    【写报问答主检索】用于「法律行业」「80后」「澳门」等条件筛人。

    Args:
        filters: 条件列表，每项 {field, value}（亦兼容 dimension_code）。
                 例：[{"field":"industry","value":"法律"}]
                 可信度：[{"field":"research_evidence.confidence","value":"high"}]
        match: all=同时满足全部条件（AND）；any=满足任一（OR）。默认 all。
        min_confidence: 对已填 research_evidence.confidence 的最低要求；空置信度仍可命中。
        skill_name: 默认 person-public-profile（写报）。
        only_done: 仅已完成成报任务，默认 true。
        limit: 返回条数上限，默认 20，最大 50。

    Returns:
        ok, count, items[{task_id,user_message,profile,answer_len,...}]。
        下一步用 get_person_report(task_id) 取成报正文。
    """
    return query_client.search_by_tags(
        filters=filters,
        match=match,
        min_confidence=min_confidence,
        skill_name=skill_name,
        only_done=only_done,
        limit=limit,
    )


@mcp.tool()
def get_person_report(
    task_id: str,
    max_chars: int = 4000,
    include_tags: bool = True,
) -> dict:
    """按 task_id 读取人物写报成报正文与画像标签。

    Args:
        task_id: search_persons_by_tags 返回的 task_id。
        max_chars: 成报正文最大字符数，默认 4000。
        include_tags: 是否附带 xw_tag_person_profile 画像，默认 true。

    Returns:
        answer_markdown（可能截断）、profile、user_message、status 等。
    """
    return query_client.get_person_report(
        task_id=task_id,
        max_chars=max_chars,
        include_tags=include_tags,
    )


@mcp.tool()
def search_reports_by_keyword(
    keyword: str,
    skill_name: str = "person-public-profile",
    only_done: bool = True,
    limit: int = 10,
) -> dict:
    """在写报 user_message / 成报正文中关键词模糊搜索（兜底）。

    精确条件请优先 search_persons_by_tags。本工具用于姓名/片段检索。

    Args:
        keyword: 关键词（≤100 字）。
        skill_name: 默认 person-public-profile。
        only_done: 仅已完成，默认 true。
        limit: 默认 10，最大 30。
    """
    return query_client.search_by_keyword(
        keyword=keyword,
        skill_name=skill_name,
        only_done=only_done,
        limit=limit,
    )


if __name__ == "__main__":
    mcp.run()
