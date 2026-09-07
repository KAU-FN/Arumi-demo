import asyncio
import nest_asyncio

from llama_index.llms.ollama import Ollama
from llama_index.core import Settings
from llama_index.core.workflow import Context
from llama_index.core.agent.workflow import FunctionAgent, ToolCall, ToolCallResult
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec

nest_asyncio.apply()


# Local LLM setting
# qwen2.5:3B, qwen2.5:1.5b, llama3.2
llm = Ollama(
    model = 'qwen2.5:3B',
    request_timeout = 120.0,
    context_window = 8000
)

Settings.llm = llm

# System prompt setting
SYSTEM_PROMPT = """\
You are an AI assistant for Tool calling, and an AI chatfellow for user.

Before you help a user, you need to work with tools to interact with user.

When you response to user, think deeply and use tools correctly.
"""

# Helper function
# LLM과 MCP tool을 연결하는 FunctionAgent 생성
async def get_agent(tools: McpToolSpec):
    # server에 있는 tool 불러오기
    tools = await tools.to_tool_list_async()

    # LLM과 MCP tool을 연결하는 agent 생성
    agent = FunctionAgent(
        name = 'Agent',
        description = 'An agent that can work with various tools to help user.',
        tools = tools,
        llm = llm,
        system_prompt = SYSTEM_PROMPT
    )

    return agent

# Helper function
# 어떤 tool을 고르는지?
async def handle_user_message(
        message_content: str,
        agent: FunctionAgent,
        agent_context: Context,
        verbose: bool = False
):
    handler = agent.run(user_msg = message_content, ctx = agent_context)

    # 받은 event를 stream
    async for event in handler.stream_events():
        # tool 호출이면 어떤 tool 호출인지?
        if verbose and type(event) == ToolCall:
            print(f"****\n Calling tool {event.tool_name} with kwargs {event.tool_kwargs} \n****")

        # tool 호출이 끝나면 결과 view
        elif verbose and type(event) == ToolCallResult:
            print(f"*** \n Tool {event.tool_name} returned {event.tool_output} \n***")
    
    response = await handler

    return str(response)

async def main():
    mcp_client = BasicMCPClient("http://127.0.0.1:8000/sse")
    mcp_tools = McpToolSpec(client = mcp_client)

    agent = await get_agent(tools = mcp_tools)
    agent_context = Context(workflow = agent)

    while True:
        user_input = input("\n Enter your message with upperCase: ")
        if user_input == 'exit':
            break

        print("\n[User]: ", user_input)

        response = await handle_user_message(
            message_content = user_input,
            agent = agent,
            agent_context = agent_context,
            verbose = True
        )

        print("\n[Agent]: ", response)

if __name__ == "__main__":
    asyncio.run(main())