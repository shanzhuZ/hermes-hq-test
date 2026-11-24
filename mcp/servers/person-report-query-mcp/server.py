# -*- coding: utf-8 -*-
"""
人物成报库查询 MCP：按 xw_person_tag 筛人 + 读成报正文。
供问答 Agent 检索本库写报结果，禁止臆造。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastmcp import FastMCP

import query_client

mcp = FastMCP("Person Report Query MCP")


@mcp.tool()
def list_tag_dimensions() -> dict:
    """列出成报结构化标签的受控维度码（问答筛选用）。

    返回 dimension_code、中文说明，以及合法 value（yes/no/unknown）与 confidence。
    调用 search_persons_by_tags 前应先确认维度码。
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
    """按人物成报标签筛选写报任务（读 xw_person_tag + xw_chat_task）。

    【01/写报问答主检索】用于「外向的人」「涉A学历」「层次较高」等条件筛人。

    Args:
        filters: 条件列表，每项 {dimension_code, value}。
                 value 默认建议 yes；例：
                 [{"dimension_code":"personality_extrovert","value":"yes"}]
        match: all=同时满足全部条件（AND）；any=满足任一（OR）。默认 all。
        min_confidence: 最低置信度 high/medium/low，默认 medium（含 high）。
        skill_name: 默认 person-public-profile（写报）。
        only_done: 仅已完成成报任务，默认 true。
        limit: 返回条数上限，默认 20，最大 50。

    Returns:
        ok, count, items[{task_id,user_message,tags,answer_len,...}]。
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
    """按 task_id 读取人物写报成报正文与标签。

    Args:
        task_id: search_persons_by_tags 返回的 task_id。
        max_chars: 成报正文最大字符数，默认 4000。
        include_tags: 是否附带该任务全部 xw_person_tag，默认 true。

    Returns:
        answer_markdown（可能截断）、tags、user_message、status 等。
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
        only_done: 仅已完成任务。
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
