from fastmcp import Client, FastMCP

from app.application.ports.chat import ToolDefinition, ToolUnavailable


class MCPToolGateway:
    def __init__(self, server: FastMCP | str, cache_discovery: bool = False):
        self.server = server
        self.cache_discovery = cache_discovery
        self.definitions = None

    async def discover(self) -> list[ToolDefinition]:
        if self.cache_discovery and self.definitions is not None:
            return list(self.definitions)
        try:
            async with Client(self.server, timeout=10) as client:
                definitions = [
                    ToolDefinition(tool.name, tool.description or "", tool.inputSchema)
                    for tool in await client.list_tools()
                ]
                if self.cache_discovery:
                    self.definitions = tuple(definitions)
                return definitions
        except Exception as exc:
            raise ToolUnavailable("The project tools could not be discovered. Try again.") from exc

    async def call(self, name: str, arguments: dict) -> dict:
        try:
            async with Client(self.server, timeout=10) as client:
                result = await client.call_tool(name, arguments)
                return result.data
        except Exception as exc:
            raise ToolUnavailable(f"Tool {name} failed: {exc}") from exc

