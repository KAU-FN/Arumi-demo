"""AniList API adapter and response normalization."""

from __future__ import annotations

import html
import re
from typing import Any

import httpx


ANILIST_GRAPHQL_URL = "https://graphql.anilist.co"
ANIME_SEARCH_QUERY = """
query SearchAnime($search: String!, $perPage: Int!) {
  Page(page: 1, perPage: $perPage) {
    media(search: $search, type: ANIME, isAdult: false, sort: SEARCH_MATCH) {
      id
      idMal
      title { romaji english native }
      description(asHtml: false)
      averageScore
      episodes
      status
      seasonYear
      genres
      coverImage { extraLarge large }
      siteUrl
      studios(isMain: true) { nodes { name } }
    }
  }
}
"""


class AnimeAPIError(RuntimeError):
    """A user-safe error raised when the upstream API cannot be queried."""


def normalize_anime(item: dict[str, Any]) -> dict[str, Any]:
    title = item.get("title") or {}
    cover_image = item.get("coverImage") or {}
    studios = item.get("studios") or {}
    studio_nodes = studios.get("nodes") or []
    average_score = item.get("averageScore")
    description = item.get("description")
    if description:
        description = re.sub(r"<br\s*/?>", "\n\n", description, flags=re.IGNORECASE)
        description = re.sub(r"<[^>]+>", "", description)
        description = re.sub(r"\n{3,}", "\n\n", description)
        description = html.unescape(description).strip()
    return {
        "anilist_id": item.get("id"),
        "mal_id": item.get("idMal"),
        "title": title.get("romaji"),
        "title_english": title.get("english"),
        "title_japanese": title.get("native"),
        "synopsis": description,
        "score": round(average_score / 10, 1) if average_score is not None else None,
        "episodes": item.get("episodes"),
        "status": item.get("status"),
        "year": item.get("seasonYear"),
        "genres": item.get("genres") or [],
        "studios": [
            studio["name"]
            for studio in studio_nodes
            if isinstance(studio, dict) and studio.get("name")
        ],
        "image_url": cover_image.get("extraLarge") or cover_image.get("large"),
        "url": item.get("siteUrl"),
    }


async def search_anime_api(title: str, limit: int = 5) -> dict[str, Any]:
    title = title.strip()
    if not title:
        raise ValueError("title must not be empty")
    limit = max(1, min(limit, 10))

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(15.0),
            headers={"User-Agent": "anime-mcp-demo/0.1"},
        ) as client:
            response = await client.post(
                ANILIST_GRAPHQL_URL,
                json={
                    "query": ANIME_SEARCH_QUERY,
                    "variables": {"search": title, "perPage": limit},
                },
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise AnimeAPIError("애니메이션 API 응답 시간이 초과되었습니다.") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise AnimeAPIError("API 요청 한도를 초과했습니다. 잠시 후 다시 시도해 주세요.") from exc
        if exc.response.status_code == 400:
            try:
                error_payload = exc.response.json()
                message = error_payload["errors"][0]["message"]
            except (ValueError, KeyError, IndexError, TypeError):
                message = "요청 형식 검증 실패"
            raise AnimeAPIError(f"애니메이션 API 오류: {message}") from exc
        raise AnimeAPIError(f"애니메이션 API 오류: HTTP {exc.response.status_code}") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise AnimeAPIError("애니메이션 API에 연결할 수 없습니다.") from exc

    if not isinstance(payload, dict):
        raise AnimeAPIError("애니메이션 API 응답 형식이 올바르지 않습니다.")
    if payload.get("errors"):
        message = payload["errors"][0].get("message", "GraphQL 요청 실패")
        raise AnimeAPIError(f"애니메이션 API 오류: {message}")

    data = ((payload.get("data") or {}).get("Page") or {}).get("media") or []
    return {
        "query": title,
        "count": len(data),
        "results": [normalize_anime(item) for item in data if isinstance(item, dict)],
        "source": "AniList GraphQL API",
    }
