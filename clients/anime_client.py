"""Client for the local anime MCP server using the stdio transport."""

from __future__ import annotations

import json
from contextlib import AsyncExitStack
from pathlib import Path
import sys
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent


class MCPClientError(RuntimeError):
    """Raised when an MCP tool call fails or returns an unexpected payload."""


class AnimeMCPClient:
    def __init__(self, project_root: Path | None = None) -> None:
        self.project_root = project_root or Path(__file__).resolve().parents[1]

    async def list_tools(self) -> list[dict[str, str]]:
        async with self._session() as session:
            response = await session.list_tools()
            return [
                {"name": tool.name, "description": tool.description or ""}
                for tool in response.tools
            ]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        error_detail: str | None = None
        payload: dict[str, Any] | None = None
        async with self._session() as session:
            result = await session.call_tool(name, arguments=arguments)
            if result.isError:
                error_detail = " ".join(
                    block.text for block in result.content if isinstance(block, TextContent)
                )
            elif result.structuredContent is not None:
                structured = result.structuredContent
                # Some SDK versions wrap non-model return values in ``result``.
                if set(structured) == {"result"} and isinstance(structured["result"], dict):
                    payload = structured["result"]
                else:
                    payload = structured
            else:
                for block in result.content:
                    if isinstance(block, TextContent):
                        try:
                            parsed = json.loads(block.text)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(parsed, dict):
                            payload = parsed
                            break

        # Raise only after the AnyIO-backed MCP contexts have closed cleanly.
        if error_detail is not None:
            raise MCPClientError(error_detail or f"MCP 도구 '{name}' 호출 실패")
        if payload is None:
            raise MCPClientError("MCP 서버가 해석 가능한 결과를 반환하지 않았습니다.")
        return payload

    def _session(self):
        """Build a fresh stdio session; the context manager owns the subprocess."""
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "servers.anime_server"],
            cwd=str(self.project_root),
        )
        return _InitializedSession(params)


class _InitializedSession:
    def __init__(self, params: StdioServerParameters) -> None:
        self.params = params
        self._stack: AsyncExitStack | None = None

    async def __aenter__(self) -> ClientSession:
        self._stack = AsyncExitStack()
        try:
            read_stream, write_stream = await self._stack.enter_async_context(
                stdio_client(self.params)
            )
            session = await self._stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            await session.initialize()
            return session
        except BaseException:
            await self._stack.aclose()
            raise

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        if self._stack is not None:
            await self._stack.__aexit__(exc_type, exc, traceback)
