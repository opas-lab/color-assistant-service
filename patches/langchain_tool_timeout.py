# --- Patch for langchain_mcp_adapters tool call timeout ---

import asyncio
import logging
from typing import Any, cast

from config import CFG
from langchain_core.tools import BaseTool, StructuredTool
from mcp import ClientSession
from mcp.types import Tool as MCPTool

from langchain_mcp_adapters import tools as langchain_mcp_tools
from langchain_mcp_adapters.sessions import Connection, create_session

logger = logging.getLogger(__name__)


def convert_mcp_tool_to_langchain_tool_with_timeout(
    session: ClientSession | None,
    tool: MCPTool,
    *,
    connection: Connection | None = None,
) -> BaseTool:
    """
    Patched version of convert_mcp_tool_to_langchain_tool that adds a timeout
    to the tool call.
    """
    if session is None and connection is None:
        msg = "Either a session or a connection config must be provided"
        raise ValueError(msg)

    async def call_tool(
        **arguments: dict[str, Any],
    ) -> tuple[str | list[str], list[langchain_mcp_tools.NonTextContent] | None]:
        try:
            if session is None:
                # If a session is not provided, we will create one on the fly
                async with create_session(connection) as tool_session:
                    await tool_session.initialize()
                    call_tool_result = await asyncio.wait_for(
                        cast("ClientSession", tool_session).call_tool(
                            tool.name,
                            arguments,
                        ),
                        timeout=CFG.api.timeout,
                    )
            else:
                call_tool_result = await asyncio.wait_for(
                    session.call_tool(tool.name, arguments),
                    timeout=CFG.api.timeout,
                )
            return langchain_mcp_tools._convert_call_tool_result(call_tool_result)
        except asyncio.TimeoutError:
            logger.error(f"Tool call {tool.name} timed out after {CFG.api.timeout} seconds.")
            # Return a clear error message to the agent
            raise Exception(f"Tool call {tool.name} timed out.")
        except Exception as e:
            logger.error(f"An error occurred during tool call {tool.name}: {e}")
            raise e

    return StructuredTool(
        name=tool.name,
        description=tool.description or "",
        args_schema=tool.inputSchema,
        coroutine=call_tool,
        response_format="content_and_artifact",
        metadata=tool.annotations.model_dump() if tool.annotations else None,
    )

# Apply the patch
langchain_mcp_tools.convert_mcp_tool_to_langchain_tool = (
    convert_mcp_tool_to_langchain_tool_with_timeout
)
