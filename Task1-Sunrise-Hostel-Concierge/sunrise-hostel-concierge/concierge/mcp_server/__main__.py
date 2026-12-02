"""Run the MCP server: python -m concierge.mcp_server"""

from concierge import logs
from concierge.mcp_server.server import mcp

if __name__ == "__main__":
    logs.setup("mcp-server")
    mcp.run(transport="streamable-http")
