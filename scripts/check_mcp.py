"""Small command-line smoke test for the MCP client/server connection."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from clients.anime_client import AnimeMCPClient


async def main(title: str) -> None:
    client = AnimeMCPClient()
    print("tools:", await client.list_tools())
    result = await client.call_tool("search_anime", {"title": title, "limit": 3})
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("title", nargs="?", default="Frieren")
    args = parser.parse_args()
    asyncio.run(main(args.title))
