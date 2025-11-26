import asyncio
import logging
from agents.mcp_server import MCPServer
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

logger = logging.getLogger(__name__)


class CloudMCPServer(MCPServer):
    def __init__(self, url: str):
        super().__init__(url)
        
        mcp_server_parameters = {
            "default": {
                "url": url,
                "transport": "streamable_http",
            }
        }
        try:
            # Use the new, standard MultiServerMCPClient
            self.mcp_client = MultiServerMCPClient(connections=mcp_server_parameters)
        except Exception as e:
            logger.error(f"Failed to create MCP client to '{url}': {e}")
            self.mcp_client = None

    async def get_tools(self) -> list[BaseTool]:
        """
        The get_tools method from langchain-mcp-adapters should return
        a list of BaseTool-compatible tools directly.
        """
        max_retries = 3  # Maximum number of retries
        timeout_seconds = 10  # Timeout for a single request (in seconds)
        retry_interval = 5  # Interval between retries (in seconds) to avoid frequent server requests
        for retry in range(max_retries):
            try:
                async with asyncio.timeout(timeout_seconds):
                    tools = await self.mcp_client.get_tools()
                    return tools
            except asyncio.TimeoutError:
                if retry < max_retries - 1:
                    logger.warning(
                        f"CloudMCPServer (URL: {self.url}) - {retry+1}/{max_retries} request timed out ({timeout_seconds}s). Retrying in {retry_interval}s..."
                    )
                    await asyncio.sleep(retry_interval)
                else:
                    logger.error(
                        f"CloudMCPServer (URL: {self.url}) - All {max_retries} requests timed out (retry interval: {timeout_seconds}s)"
                    )
                    return []
            except Exception as e:
                logger.error(
                    f"CloudMCPServer (URL: {self.url}) - {retry+1}/{max_retries} request failed: {str(e)}"
                )
                return []
