from app.config import get_settings


class MCPRuleClient:
    """MCP HTTP client. Uses MCP Streamable HTTP; local KB fallback is handled by caller."""
    def __init__(self, server_url: str | None = None):
        self.server_url = server_url or get_settings().mcp_server_url

    async def get_rule_explanation(self, rule_id: str) -> dict:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        async with streamablehttp_client(self.server_url) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool("get_rule_explanation", {"rule_id": rule_id})
                if result.isError:
                    raise RuntimeError(f"MCP tool failed for {rule_id}")
                for content in result.content:
                    if getattr(content, "text", None):
                        import json
                        return json.loads(content.text)
        raise RuntimeError("MCP returned no text content")
