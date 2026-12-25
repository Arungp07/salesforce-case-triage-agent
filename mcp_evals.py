"""Evals for the MCP server: the tools must behave the same through MCP as when called directly."""
import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import tools

EXPECTED_TOOLS = {"lookup_account", "search_knowledge", "create_task"}


def decode(result):
    """Turn MCP text blocks back into Python data (one block per list item)."""
    items = [json.loads(block.text) for block in result.content]
    return items[0] if len(items) == 1 and not isinstance(items[0], list) else items


async def run():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    checks = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            listed = {t.name: t for t in (await session.list_tools()).tools}
            checks.append(("exposes exactly the 3 intended tools", set(listed) == EXPECTED_TOOLS))
            checks.append(("does not expose create_case", "create_case" not in listed))
            checks.append(("create_task requires its arguments",
                           {"case_id", "subject", "priority"} <= set(listed["create_task"].input_schema.get("required", []))))

            query = "I can't sign in, my account is locked"
            via_mcp = decode(await session.call_tool("search_knowledge", {"query": query}))
            direct = tools.REGISTRY["search_knowledge"](query)
            checks.append(("search_knowledge via MCP matches direct call", via_mcp == direct))
            checks.append(("search_knowledge ranks KA-1 first", bool(via_mcp) and via_mcp[0]["id"] == "KA-1"))

            via_mcp = decode(await session.call_tool("lookup_account", {"name": "Globex Inc"}))
            direct = tools.REGISTRY["lookup_account"]("Globex Inc")
            checks.append(("lookup_account via MCP matches direct call", via_mcp == direct))

    passed = sum(ok for _, ok in checks)
    for desc, ok in checks:
        print(("PASS" if ok else "FAIL"), desc)
    print(f"\n{passed} passed, {len(checks) - passed} failed")
    return passed == len(checks)


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(run()) else 1)
