# Anime MCP Agent Demo

LLM을 나중에 연결할 수 있도록 만든 로컬 MCP 데모입니다. 현재는 Streamlit 입력을
간단한 규칙 기반 라우터가 해석하고, MCP 클라이언트가 로컬 서버의 도구를 호출합니다.

```text
사용자
  ↓ 프롬프트
Streamlit Host (app.py)
  ↓ 도구 선택: 현재 규칙 기반 / 추후 LLM
MCP Client (clients/anime_client.py)
  ↓ MCP stdio
MCP Server (servers/anime_server.py)
  ↓ HTTPS
AniList GraphQL API (공개 데이터)
```

## 실행 방법

Python 3.10 이상과 `uv` 사용을 권장합니다.

```powershell
uv sync
uv run streamlit run app.py
```

브라우저에서 표시되는 주소(기본값 `http://localhost:8501`)를 열고 애니메이션
이름을 입력합니다. API 키는 필요하지 않습니다.

`pip`을 사용하려면 다음과 같이 실행할 수 있습니다.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
streamlit run app.py
```

## MCP 연결만 확인하기

UI 없이 클라이언트가 서버를 시작하고 도구를 호출하는 전체 경로를 확인합니다.

```powershell
uv run python -m scripts.check_mcp "Cowboy Bebop"
```

서버를 MCP Inspector로 직접 살펴보려면 다음 명령을 사용할 수 있습니다.

```powershell
uv run mcp dev servers/anime_server.py
```

## 테스트

```powershell
uv sync --extra dev
uv run pytest
```

## LLM 연결 지점

`host/routing.py`의 `route_prompt()`를 LLM 호출로 교체합니다. LLM에는
`AnimeMCPClient.list_tools()`로 얻은 도구 설명을 전달하고, 모델이 선택한 도구명과
인자를 `call_tool()`에 넘기면 됩니다. MCP 서버와 AniList API 어댑터는 변경할 필요가
없습니다.

## 데이터 출처 및 주의사항

- 애니메이션 검색은 공개 AniList GraphQL API를 사용하며 별도 키가 필요 없습니다.
- 공개 API이므로 응답 지연이나 요청 제한(HTTP 429)이 발생할 수 있습니다.
- Streamlit 호스트는 각 요청마다 로컬 MCP 서버 subprocess를 열고 닫습니다. 데모에는
  단순하고 안전하지만, 배포 단계에서는 지속 세션 또는 Streamable HTTP 전송 방식으로
  바꾸는 것이 적합합니다.
