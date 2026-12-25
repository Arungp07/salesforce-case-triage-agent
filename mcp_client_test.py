import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            for t in listed.tools:
                print(t.name, "|", t.description, "| required:", t.input_schema.get("required"))
            result = await session.call_tool("search_knowledge", {"query": "I can't sign in, my account is locked"})
            print(result.content)


asyncio.run(main())