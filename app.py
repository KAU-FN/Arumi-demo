"""Streamlit-based MCP host.

The host owns the user interaction and delegates tool execution to an MCP
client.  ``route_prompt`` is intentionally kept separate so an LLM can replace
the current deterministic routing later.
"""

from __future__ import annotations

import asyncio

import streamlit as st

from clients.anime_client import AnimeMCPClient, MCPClientError
from host.routing import route_prompt


st.set_page_config(page_title="Anime MCP Agent Demo", page_icon="🎬", layout="wide")


def run_async(coro):
    """Run an async MCP request from Streamlit's synchronous script context."""
    return asyncio.run(coro)


def render_result(anime: dict) -> None:
    image_url = anime.get("image_url")
    image_col, info_col = st.columns([1, 3])
    with image_col:
        if image_url:
            st.image(image_url, use_container_width=True)
    with info_col:
        title = anime.get("title_english") or anime.get("title") or "제목 없음"
        original_title = anime.get("title")
        st.subheader(title)
        if original_title and original_title != title:
            st.caption(original_title)

        meta = [
            f"평점: {anime['score']}" if anime.get("score") is not None else None,
            f"방영 상태: {anime['status']}" if anime.get("status") else None,
            f"에피소드: {anime['episodes']}" if anime.get("episodes") else None,
            f"연도: {anime['year']}" if anime.get("year") else None,
        ]
        st.write(" · ".join(item for item in meta if item))

        genres = anime.get("genres", [])
        if genres:
            st.write("장르: " + ", ".join(genres))
        studios = anime.get("studios", [])
        if studios:
            st.write("제작사: " + ", ".join(studios))

        synopsis = anime.get("synopsis")
        if synopsis:
            st.write(synopsis)
        if anime.get("url"):
            st.link_button("AniList에서 보기", anime["url"])


st.title("🎬 Anime MCP Agent Demo")
st.caption("Streamlit Host → MCP Client → MCP Server → AniList API")

with st.sidebar:
    st.header("데모 정보")
    st.write("현재는 LLM 없이 입력 전체를 애니메이션 검색어로 사용합니다.")
    st.write("LLM을 연결하면 `host/routing.py`만 도구 선택 로직으로 교체할 수 있습니다.")
    st.divider()
    if st.button("대화 초기화", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        if message.get("results"):
            for anime in message["results"]:
                render_result(anime)
                st.divider()

prompt = st.chat_input("애니메이션 이름을 입력하세요. 예: Frieren, 진격의 거인")
if prompt:
    st.session_state.messages.append({"role": "user", "text": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            route = route_prompt(prompt)
            with st.spinner(f"'{route.arguments['title']}' 검색 중..."):
                client = AnimeMCPClient()
                response = run_async(
                    client.call_tool(route.tool_name, route.arguments)
                )
            results = response.get("results", [])
            if results:
                answer = f"검색 결과 {len(results)}개를 찾았습니다."
                st.markdown(answer)
                for anime in results:
                    render_result(anime)
                    st.divider()
            else:
                answer = "검색 결과가 없습니다. 영문 또는 일본어 제목으로도 시도해 보세요."
                st.info(answer)
            st.session_state.messages.append(
                {"role": "assistant", "text": answer, "results": results}
            )
        except (ValueError, MCPClientError) as exc:
            answer = f"요청을 처리하지 못했습니다: {exc}"
            st.error(answer)
            st.session_state.messages.append({"role": "assistant", "text": answer})
        except Exception as exc:  # Keep the demo UI alive on transport/API errors.
            answer = f"서버 연결 중 오류가 발생했습니다: {exc}"
            st.error(answer)
            st.session_state.messages.append({"role": "assistant", "text": answer})
