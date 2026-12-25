"""MCP server exposing the triage agent's tools to any MCP client."""
from mcp.server.mcpserver import MCPServer

import tools

# Read tools plus create_task. create_case is left out on purpose.
EXPOSED = ["lookup_account", "search_knowledge", "create_task"]

server = MCPServer("case-triage-tools")

DESCRIPTIONS = {s["name"]: s["description"] for s in tools.SCHEMAS}

for name in EXPOSED:
    server.add_tool(tools.REGISTRY[name], name=name, description=DESCRIPTIONS[name])

if __name__ == "__main__":
    server.run()  # talks over stdio