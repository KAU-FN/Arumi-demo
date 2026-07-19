"""Deterministic routing seam to be replaced by an LLM later."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class ToolRoute:
    tool_name: str
    arguments: dict[str, Any]


def route_prompt(prompt: str) -> ToolRoute:
    """Route a prompt to the anime search tool without using an LLM.

    Quoted text is preferred.  Otherwise a few common Korean request phrases
    are stripped while preserving titles such as ``One Piece``.
    """
    cleaned = prompt.strip()
    if not cleaned:
        raise ValueError("애니메이션 이름을 입력해 주세요.")

    quoted = re.search(r'["“「『](.+?)["”」』]', cleaned)
    if quoted:
        title = quoted.group(1).strip()
    else:
        title = cleaned
        prefixes = (
            "애니메이션 ",
            "애니 ",
        )
        for prefix in prefixes:
            if title.startswith(prefix):
                title = title[len(prefix):]
                break
        suffixes = (
            " 정보 알려줘",
            " 정보 보여줘",
            " 알려줘",
            " 찾아줘",
            " 검색해줘",
            " 검색",
        )
        for suffix in suffixes:
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()
                break

    if not title:
        raise ValueError("검색할 작품명을 찾지 못했습니다.")
    return ToolRoute("search_anime", {"title": title, "limit": 5})

