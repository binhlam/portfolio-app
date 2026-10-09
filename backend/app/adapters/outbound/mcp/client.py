from fastmcp import Client, FastMCP

from app.application.ports.chat import ToolDefinition, ToolUnavailable


class MCPToolGateway:
    def __init__(self, server: FastMCP | str):
        self.server = server

    async def discover(self) -> list[ToolDefinition]:
        try:
            async with Client(self.server, timeout=10) as client:
                return [
                    ToolDefinition(tool.name, tool.description or "", tool.inputSchema)
                    for tool in await client.list_tools()
                ]
        except Exception as exc:
            raise ToolUnavailable("The project tools could not be discovered. Try again.") from exc

    async def call(self, name: str, arguments: dict) -> dict:
        try:
            async with Client(self.server, timeout=10) as client:
                result = await client.call_tool(name, arguments)
                return result.data
        except Exception as exc:
            raise ToolUnavailable(f"Tool {name} failed: {exc}") from exc

