"""MCP server exposing anime information tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

try:
    from servers.anime_api import search_anime_api
except ModuleNotFoundError:  # Supports direct execution by MCP Inspector.
    from anime_api import search_anime_api


mcp = FastMCP(
    "anime-information-server",
    instructions="Search public anime metadata by title using the AniList API.",
)


@mcp.tool()
async def search_anime(title: str, limit: int = 5) -> dict[str, Any]:
    """Search anime by name and return normalized title, synopsis and metadata.

    Args:
        title: Anime title in Korean, English, romaji, or Japanese.
        limit: Number of search results from 1 to 10.
    """
    return await search_anime_api(title=title, limit=limit)


if __name__ == "__main__":
    mcp.run(transport="stdio")
