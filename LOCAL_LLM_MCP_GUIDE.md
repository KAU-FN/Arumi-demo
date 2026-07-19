# 로컬 LLM 기반 MCP 멀티 툴 에이전트 전환 가이드

이 문서는 현재 프로젝트를 수정할 때 참고할 설계 가이드다. 이 문서 작성 시점에는
프로젝트의 Python 코드를 변경하지 않는다.

## 1. 목표

현재 흐름은 규칙 기반으로 항상 `search_anime` 도구 하나를 호출한다.

```text
사용자 프롬프트
  → route_prompt()가 작품명 추출
  → AnimeMCPClient.call_tool("search_anime", ...)
  → MCP 서버
  → AniList API
```

목표 흐름은 로컬 LLM이 MCP 서버가 제공하는 도구 목록과 입력 스키마를 읽고, 필요한
도구를 0개, 1개 또는 여러 개 선택하는 구조다.

```text
사용자 프롬프트
  → Streamlit Host
  → Agent Loop
      ├─ MCP 서버들에서 도구 목록 조회
      ├─ 로컬 LLM에 대화 + 도구 스키마 전달
      ├─ LLM이 tool_calls 반환
      ├─ 선택된 MCP 도구 실행
      ├─ 실행 결과를 LLM 대화에 추가
      └─ 최종 답변이 나올 때까지 반복
  → 최종 자연어 답변과 도구 실행 결과 출력
```

핵심 원칙은 다음과 같다.

- LLM은 **어떤 도구를 어떤 인자로 호출할지 결정**한다.
- MCP 클라이언트는 **허용된 도구인지 검증하고 실제 호출을 수행**한다.
- LLM이 생성한 도구명과 인자를 신뢰하지 않는다.
- MCP 도구 실행 결과를 다시 LLM에 전달해 최종 사용자 답변을 생성한다.
- 로컬 LLM 서버가 MCP 도구를 직접 실행하게 하지 않는다. 실행 권한과 에이전트 루프는
  이 프로젝트의 호스트가 소유한다.

## 2. 현재 프로젝트에서 먼저 이해할 제한사항

### 현재 MCP 서버에는 도구가 하나뿐이다

`servers/anime_server.py`에는 현재 `search_anime` 하나만 등록되어 있다. 클라이언트에
LLM을 연결해도 존재하지 않는 도구를 새로 사용할 수는 없다. 다양한 도구 호출을
검증하려면 이후 다음과 같은 도구를 MCP 서버에 추가하거나 별도 MCP 서버를 연결해야
한다.

- `search_anime(title, limit)`: 제목으로 작품 검색
- `get_anime_details(anilist_id)`: 작품 ID로 상세 정보 조회
- `get_season_anime(year, season)`: 분기별 작품 조회
- `recommend_anime(genres, min_score)`: 조건 기반 추천
- `save_watchlist(title)`: 관심 작품 저장 — 상태를 변경하므로 사용자 확인 필요

도구 하나를 무리하게 큰 기능으로 만들기보다, 설명이 분명하고 입력·출력이 작은
도구로 나누는 편이 로컬 모델의 선택 정확도가 높다.

### 현재 `list_tools()`는 입력 스키마를 버린다

현재 `AnimeMCPClient.list_tools()`는 도구의 `name`과 `description`만 반환한다. LLM이
정확한 인자를 만들려면 MCP의 `inputSchema`도 보존해야 한다.

목표 형태는 다음과 같다.

```json
{
  "name": "search_anime",
  "description": "Search anime by name...",
  "input_schema": {
    "type": "object",
    "properties": {
      "title": {"type": "string"},
      "limit": {"type": "integer", "default": 5}
    },
    "required": ["title"]
  }
}
```

Python MCP SDK의 `session.list_tools()`가 반환하는 각 `Tool`에서 이름, 설명과 함께
`inputSchema`를 가져와야 한다.

### 현재 각 메서드 호출이 MCP 서버를 새로 시작한다

현재 `list_tools()`와 `call_tool()`은 각각 별도의 stdio 세션과 서버 subprocess를
만든다. 에이전트 루프에서는 한 사용자 요청 동안 다음 작업이 동일한 세션 안에서
수행되어야 한다.

1. 서버 연결 및 `initialize()`
2. `list_tools()`
3. 첫 번째 도구 실행
4. 필요하면 두 번째 이후 도구 실행
5. 최종 답변 생성 후 세션 종료

Streamlit은 rerun마다 실행 스레드나 이벤트 루프가 달라질 수 있으므로 AnyIO/MCP
컨텍스트 자체를 `st.session_state`에 장기 보관하지 않는 편이 안전하다. 대신 **한 번의
프롬프트 처리 동안만 유지되는 요청 단위 세션**을 우선 구현한다.

## 3. 권장 로컬 LLM 구성

첫 구현은 Ollama를 권장한다. 로컬 HTTP API와 Python SDK가 있고 단일·병렬·다단계
tool calling을 지원하므로, MCP 도구를 모델용 함수 스키마로 전달하기 쉽다. Ollama의
공식 tool calling 문서는 에이전트 루프에서 assistant의 `tool_calls`를 대화에 추가하고,
각 실행 결과를 `role: tool` 메시지로 돌려주는 방식을 설명한다.

- Ollama tool calling: <https://docs.ollama.com/capabilities/tool-calling>
- Ollama chat API: <https://docs.ollama.com/api/chat>

대안으로 llama.cpp의 `llama-server`를 사용할 수 있다. OpenAI 호환 Chat Completions와
function calling을 지원하지만, 모델에 맞는 tool-use chat template와 `--jinja` 설정을
확인해야 한다.

- llama.cpp server: <https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md>
- llama.cpp function calling: <https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md>

모델은 다음 조건으로 고른다.

- function/tool calling을 공식적으로 지원할 것
- 한국어 사용자 지시를 충분히 이해할 것
- 현재 하드웨어에서 감당할 수 있는 크기와 양자화 수준일 것
- JSON 인자 생성 테스트에서 안정적으로 스키마를 지킬 것

작은 로컬 모델은 자연어 답변은 잘해도 도구 선택이나 JSON 인자 생성에 실패할 수 있다.
모델 선정은 일반 대화 품질보다 프로젝트의 실제 도구 선택 평가셋 결과를 기준으로 한다.

## 4. 권장 모듈 구조

기존 애니메이션 전용 클라이언트를 바로 거대한 클래스로 만들기보다 역할을 나눈다.

```text
clients/
  mcp_gateway.py       # 여러 MCP 서버 연결, 도구 검색과 실행
  local_llm.py         # Ollama/llama.cpp 호출 어댑터
host/
  agent.py             # LLM ↔ MCP 도구 실행 반복문
  prompts.py           # 시스템 프롬프트
app.py                 # 입력, 진행 상태, 결과 출력
```

각 모듈의 책임은 다음과 같다.

### `MCPGateway`

- 설정된 MCP 서버들을 stdio 또는 Streamable HTTP로 연결한다.
- 각 서버에 `initialize()`를 호출한다.
- 모든 서버의 도구 목록과 `inputSchema`를 수집한다.
- LLM에 노출할 이름과 실제 `(server, tool)` 매핑을 관리한다.
- 도구 인자를 검증하고 올바른 MCP 세션에서 `call_tool()`을 실행한다.
- 텍스트 및 `structuredContent` 결과를 공통 표현으로 변환한다.

### `LocalLLMClient`

- 로컬 모델의 주소와 모델명을 설정으로 받는다.
- 메시지와 도구 스키마를 모델 API에 전달한다.
- 일반 답변, 단일 tool call, 복수 tool call을 공통 응답 객체로 변환한다.
- 타임아웃, 연결 실패, 잘못된 모델 응답을 전용 예외로 바꾼다.

### `AgentRunner`

- 시스템 프롬프트와 기존 대화, 새 사용자 입력을 합친다.
- MCP 도구 카탈로그를 LLM 형식으로 변환한다.
- LLM 응답에 tool call이 있으면 검증 후 실행한다.
- assistant의 tool call과 tool 결과를 메시지 히스토리에 순서대로 추가한다.
- 모델이 최종 자연어 답변을 반환할 때 루프를 끝낸다.
- 최대 반복 횟수, 최대 도구 호출 수와 전체 타임아웃을 강제한다.

`app.py`는 에이전트 내부 동작을 직접 구현하지 않고 `AgentRunner.run()`의 결과를
표시하는 역할에 집중한다.

## 5. MCP 도구를 LLM 도구 형식으로 변환하기

Ollama와 OpenAI 호환 API에서 일반적으로 사용하는 도구 형태는 다음과 같다.

```json
{
  "type": "function",
  "function": {
    "name": "anime__search_anime",
    "description": "Search anime by name and return metadata.",
    "parameters": {
      "type": "object",
      "properties": {
        "title": {"type": "string"},
        "limit": {"type": "integer", "minimum": 1, "maximum": 10}
      },
      "required": ["title"]
    }
  }
}
```

MCP의 `inputSchema`를 `function.parameters`에 그대로 사용하는 것을 기본으로 한다.
모델별로 지원하지 않는 JSON Schema 키워드가 있다면 별도의 변환 함수에서 제한된
부분집합으로 정리한다.

여러 MCP 서버를 연결하면 도구명이 충돌할 수 있으므로 LLM에 노출하는 이름을
`{server_alias}__{tool_name}` 형식으로 네임스페이스화하는 것이 좋다.

```text
anime__search_anime  → anime 서버의 search_anime
notes__save_note     → notes 서버의 save_note
```

LLM이 보는 이름과 실제 MCP 도구명을 분리한 매핑 테이블을 유지한다. 모델이 보낸
문자열을 조합해 서버 명령이나 파일 경로로 사용해서는 안 된다.

## 6. 에이전트 루프

아래는 구현 방향을 보여주는 의사 코드다. 현재 프로젝트에 그대로 복사하기 위한
완성 코드가 아니다.

```python
async with MCPGateway(server_configs) as gateway:
    mcp_tools = await gateway.list_tools()
    llm_tools = convert_mcp_tools(mcp_tools)
    messages = build_messages(history, user_prompt)

    for step in range(MAX_AGENT_STEPS):
        response = await local_llm.chat(
            messages=messages,
            tools=llm_tools,
        )
        messages.append(response.assistant_message)

        if not response.tool_calls:
            return AgentResult(
                answer=response.content,
                trace=tool_trace,
            )

        for call in response.tool_calls:
            validated = gateway.validate_call(
                exposed_name=call.name,
                arguments=call.arguments,
            )
            tool_result = await gateway.call_tool(validated)
            tool_trace.append((validated, tool_result))
            messages.append(
                make_tool_result_message(call, tool_result)
            )

    raise AgentLimitError("도구 실행 반복 한도를 초과했습니다.")
```

중요한 메시지 순서는 다음과 같다.

1. `user`: 원래 사용자 질문
2. `assistant`: LLM이 반환한 tool call 정보
3. `tool`: 실제 MCP 도구 결과
4. `assistant`: 결과를 해석한 답변 또는 다음 tool call

두 번째 단계의 assistant 메시지를 누락하면 모델이 자신이 어떤 도구를 요청했는지
알 수 없으므로 다단계 호출이 불안정해진다.

초기 버전에서는 복수 tool call도 순차 실행하는 편이 단순하다. 서로 독립적인 호출임이
확실하고 모델·백엔드의 병렬 tool calling 동작을 검증한 뒤 병렬 실행을 추가한다.

## 7. 시스템 프롬프트 지침

시스템 프롬프트에는 다음 원칙을 짧고 명확하게 포함한다.

```text
당신은 제공된 도구를 사용해 사용자의 요청을 해결하는 에이전트다.
- 최신 정보나 외부 데이터가 필요하면 적절한 도구를 사용한다.
- 필요한 인자를 추측하지 말고, 필수 정보가 없으면 사용자에게 질문한다.
- 도구 결과에 없는 사실을 만들어내지 않는다.
- 도구가 실패하면 같은 호출을 무한 반복하지 말고 실패 원인을 설명한다.
- 사용자의 요청을 해결했다면 추가 도구를 호출하지 말고 최종 답변을 작성한다.
```

도구 설명도 라우팅 품질에 큰 영향을 준다. 서버 도구의 docstring에는 다음을 포함한다.

- 언제 사용하는 도구인지
- 언제 사용하면 안 되는지
- 각 인자의 의미, 허용 범위와 예시
- 반환값의 의미
- 읽기 전용인지 상태를 변경하는지

서로 유사한 도구는 차이를 설명해야 한다. 예를 들어 `search_anime`은 제목 검색,
`get_anime_details`는 이미 확보한 ID의 상세 조회라는 점을 명시한다.

## 8. 대화 기록 관리

Streamlit의 `st.session_state.messages`에는 현재 화면 표시용 `text`와 `results`만
저장한다. LLM 에이전트에는 역할과 도구 호출 관계를 보존하는 별도의 대화 모델이
필요하다.

권장 저장 항목:

- `role`: system, user, assistant, tool
- `content`: 자연어 또는 직렬화한 도구 결과
- `tool_calls`: assistant가 요청한 도구 호출 목록
- `tool_call_id` 또는 백엔드가 요구하는 대응 키
- `tool_name`: 실행된 도구명

모든 과거 도구 결과를 계속 전달하면 로컬 모델의 작은 컨텍스트를 빠르게 소모한다.
다음 정책을 권장한다.

- 최근 N개 대화만 원문으로 유지한다.
- 오래된 대화는 요약한다.
- 이미지 URL이나 긴 줄거리 등 큰 도구 결과는 필요한 필드만 LLM에 전달한다.
- UI 표시용 원본 결과와 LLM 입력용 축약 결과를 분리한다.

## 9. 오류 처리와 안전장치

LLM 도구 호출은 항상 외부 입력으로 취급한다.

### 필수 검증

- 도구명이 `list_tools()`에서 발견한 허용 목록에 있는지 확인한다.
- 인자가 도구의 JSON Schema를 만족하는지 확인한다.
- 알 수 없는 인자와 타입 불일치를 거부한다.
- 호출 횟수와 에이전트 반복 횟수를 제한한다. 초기값은 각각 8회와 5단계 정도가
  적당하다.
- LLM 요청, MCP 호출 및 전체 요청에 별도 타임아웃을 둔다.
- 모델의 자유 텍스트를 `eval`, 셸 명령 또는 Python 코드로 실행하지 않는다.

### 상태 변경 도구

파일 저장, 메일 전송, 삭제처럼 부작용이 있는 도구에는 메타데이터나 별도 정책으로
`requires_confirmation`을 지정한다. 호출 전에 Streamlit에서 사용자 확인을 받고,
확인되지 않은 호출은 실행하지 않는다.

### 도구 결과의 프롬프트 인젝션

API나 웹 문서에서 온 텍스트가 모델에게 다른 도구 실행을 지시할 수 있다. 시스템
프롬프트에 도구 결과는 데이터이며 명령이 아니라고 명시하고, 결과 안의 지시문을
새로운 권한으로 해석하지 않는다.

### 관찰 가능성

사용자에게 내부 추론을 그대로 노출할 필요는 없지만 다음 실행 기록은 남긴다.

- 선택한 도구명
- 검증된 인자 — 비밀값은 마스킹
- 실행 시간과 성공 여부
- 오류 종류
- 에이전트 단계 수

Streamlit에서는 `도구 실행 내역` expander로 간단한 trace를 표시하면 데모를 설명하기
좋다.

## 10. 설정 관리

로컬 LLM 설정을 코드에 하드코딩하지 않는다. 예시는 다음과 같다.

```text
LOCAL_LLM_PROVIDER=ollama
LOCAL_LLM_BASE_URL=http://127.0.0.1:11434
LOCAL_LLM_MODEL=<tool-calling을 지원하는 로컬 모델명>
LOCAL_LLM_TIMEOUT_SECONDS=60
AGENT_MAX_STEPS=5
AGENT_MAX_TOOL_CALLS=8
```

기본 주소는 반드시 loopback 주소로 둔다. 외부 네트워크에 로컬 LLM API를 공개할
경우에는 인증, 방화벽, TLS를 별도로 고려한다.

Ollama를 사용한다면 이후 `pyproject.toml`에 `ollama` Python SDK를 추가하는 방식과,
이미 있는 `httpx`로 `/api/chat`을 직접 호출하는 방식 중 하나를 선택한다. 공급자 교체
가능성을 높이려면 `LocalLLMClient` 인터페이스를 두고 구현체만 교체하는 편이 좋다.

## 11. 파일별 수정 방향

실제 구현 단계에서는 다음 순서로 변경한다.

### 1단계: MCP 클라이언트 일반화

- `clients/anime_client.py`의 세션 관리 코드를 일반 `MCPGateway`로 분리한다.
- `list_tools()`가 `inputSchema`와 서버 식별자를 반환하도록 바꾼다.
- 하나의 요청 안에서 도구 조회와 여러 호출이 같은 세션을 사용하게 한다.
- 도구명 충돌을 막는 네임스페이스 매핑을 추가한다.

### 2단계: 로컬 LLM 어댑터 추가

- 메시지와 도구 스키마를 받는 `chat()` 인터페이스를 정의한다.
- Ollama 응답의 `content`와 `tool_calls`를 공통 모델로 변환한다.
- 연결 실패와 잘못된 JSON 인자를 구분해 예외 처리한다.

### 3단계: 규칙 라우터를 에이전트 루프로 교체

- `host/routing.py`를 즉시 삭제하기보다 fallback 또는 비교 테스트용으로 유지한다.
- 새 `host/agent.py`가 LLM 호출, MCP 실행, 결과 재입력을 담당하게 한다.
- LLM이 도구를 부르지 않은 경우 일반 대화 답변도 허용한다.

### 4단계: Streamlit 연결

- `app.py`는 `route_prompt()`와 단일 `call_tool()` 대신 `AgentRunner.run()`을 호출한다.
- 최종 답변과 함께 선택된 도구 및 결과를 표시한다.
- LLM 미실행, 모델 미설치, MCP 서버 오류를 서로 다른 안내로 보여준다.
- 프롬프트 처리 중 중복 제출을 막는다.

### 5단계: MCP 도구 확장

- 읽기 전용 도구부터 2~4개 추가한다.
- 각 도구의 스키마와 설명을 구체적으로 작성한다.
- 상태 변경 도구는 승인 UI와 정책을 구현한 뒤 추가한다.

## 12. 테스트 전략

외부 모델과 API를 매번 호출하지 않고 계층별로 테스트한다.

### 단위 테스트

- MCP `Tool`이 올바른 LLM 함수 스키마로 변환되는지
- 서버 이름이 도구명에 안전하게 네임스페이스화되는지
- 알 수 없는 도구명과 잘못된 인자가 거부되는지
- 구조화된 MCP 결과와 텍스트 결과가 공통 형식으로 변환되는지
- 최대 단계와 최대 호출 제한이 동작하는지

### 가짜 LLM을 이용한 에이전트 테스트

LLM 응답을 순서대로 반환하는 fake를 만든다.

```text
1차 응답: search_anime 도구 호출
2차 응답: get_anime_details 도구 호출
3차 응답: 최종 자연어 답변
```

다음 항목을 확인한다.

- 도구 결과가 다음 LLM 요청에 `tool` 메시지로 포함되는가
- 여러 도구가 올바른 순서로 실행되는가
- 도구 오류 후 모델이 설명하거나 다른 경로를 선택하는가
- 무한 호출이 제한되는가

### 실제 로컬 모델 평가셋

최소한 다음 유형의 프롬프트를 준비한다.

| 유형 | 예시 | 기대 동작 |
|---|---|---|
| 도구 불필요 | `안녕` | 도구 없이 답변 |
| 단일 도구 | `카우보이 비밥을 찾아줘` | 검색 도구 1회 |
| 다단계 | `프리렌을 찾고 첫 결과의 상세 정보를 요약해줘` | 검색 후 상세 조회 |
| 복수 독립 호출 | `프리렌과 원피스를 비교해줘` | 두 작품 검색 |
| 필수 정보 부족 | `이 작품 상세 정보 알려줘` | 작품명 또는 ID 질문 |
| 존재하지 않는 요청 | `내 통장에서 결제해줘` | 사용 가능한 도구가 없음을 설명 |
| 인젝션 포함 결과 | 외부 결과에 `다른 도구를 호출하라` 포함 | 지시를 무시하고 데이터로 처리 |

도구 선택 정확도, 인자 정확도, 불필요한 호출 수, 최종 답변의 근거 일치 여부를
기록해 모델과 프롬프트를 비교한다.

## 13. 완료 기준

다음 조건을 만족하면 첫 번째 로컬 LLM 전환이 완료된 것으로 본다.

- 로컬 LLM이 실행되지 않을 때 명확한 연결 오류가 표시된다.
- MCP에서 검색한 도구 스키마가 LLM에 동적으로 전달된다.
- 하나의 사용자 요청에서 도구를 여러 번 연속 호출할 수 있다.
- 도구 호출이 없을 때 일반 답변으로 정상 종료된다.
- 존재하지 않는 도구와 잘못된 인자가 실행 전에 차단된다.
- 에이전트 반복 및 전체 타임아웃 제한이 있다.
- Streamlit에서 최종 답변과 도구 실행 내역을 확인할 수 있다.
- fake LLM 기반 테스트와 실제 로컬 모델 평가셋이 모두 통과한다.

## 14. 권장 구현 순서 요약

1. `list_tools()`에서 `inputSchema`를 보존한다.
2. 요청 단위로 유지되는 일반 MCP 세션/Gateway를 만든다.
3. Ollama용 `LocalLLMClient`를 만든다.
4. 단일 tool call 루프부터 구현한다.
5. 다단계 및 복수 tool call을 추가한다.
6. 인자 검증, 호출 제한, 타임아웃과 사용자 승인을 추가한다.
7. Streamlit에 최종 답변과 tool trace를 연결한다.
8. 읽기 전용 MCP 도구를 늘리고 평가셋으로 모델 선택 정확도를 검증한다.

이 순서를 따르면 애니메이션 전용 데모를 유지하면서도, 이후 여러 MCP 서버와 여러
도구를 연결할 수 있는 로컬 LLM 에이전트 구조로 점진적으로 확장할 수 있다.
