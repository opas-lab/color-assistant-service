import logging
import uuid
import json
from agents.mcp_server import MCPServer
from core import async_run
from services import tool_call_service
from langchain_core.tools import BaseTool, StructuredTool
from typing import List
from pydantic import create_model, Field

logger = logging.getLogger(__name__)


class DeviceMCPServer(MCPServer):
    def __init__(self, url: str, schema: list[dict], user_id: str):
        super().__init__(url)
        self.user_id = user_id
        self.schema = schema
        self.tools = self._convert_schema_to_tools(schema)

    def _convert_schema_to_tools(self, schema: list[dict]) -> List[BaseTool]:
        converted_tools = []
        for tool_schema in schema:
            # Keep the original name for backend calls, use snake_case for LangChain
            original_name = tool_schema.get("name", "")
            tool_name = original_name.replace("-", "_")
            tool_description = tool_schema.get("description", "")
            
            # Create Pydantic model from JSON schema
            input_schema = tool_schema.get("inputSchema", {})
            properties = input_schema.get("properties", {})
            required_fields = input_schema.get("required", [])
            
            # Build field definitions for Pydantic model
            field_definitions = {}
            for field_name, field_info in properties.items():
                field_type = self._json_type_to_python_type(field_info.get("type", "string"))
                field_description = field_info.get("description", "")
                
                if field_name in required_fields:
                    field_definitions[field_name] = (field_type, Field(description=field_description))
                else:
                    field_definitions[field_name] = (field_type, Field(default=None, description=field_description))
            
            # Create dynamic Pydantic model
            if field_definitions:
                ArgsModel = create_model(f"{tool_name}Args", **field_definitions)
            else:
                # Create empty model for tools with no parameters
                ArgsModel = create_model(f"{tool_name}Args")

            # Define a single async function for tool execution
            def create_async_tool_func(original_tool_name, langchain_tool_name):
                async def atool_func(**kwargs) -> str:
                    logger.info(f"Tool {langchain_tool_name} called (async) with kwargs: {kwargs}")
                    call_args = {k: v for k, v in kwargs.items() if v is not None}
                    logger.info(f"Final async call_args for {original_tool_name}: {call_args}")
                    return await self.on_call_tool(original_tool_name, call_args)
                return atool_func

            # Define a sync wrapper that calls the async version
            def create_sync_tool_func(async_func, langchain_tool_name):
                def tool_func(**kwargs) -> str:
                    logger.info(f"Tool {langchain_tool_name} called (sync wrapper) with kwargs: {kwargs}")
                    return async_run(async_func(**kwargs))
                return tool_func

            # Create the async function first
            async_func = create_async_tool_func(original_name, tool_name)
            
            # Create the sync wrapper for the 'func' argument
            sync_func = create_sync_tool_func(async_func, tool_name)

            # Create StructuredTool with both sync and async handlers
            dynamic_tool = StructuredTool(
                name=tool_name,
                description=tool_description,
                args_schema=ArgsModel,
                func=sync_func,
                coroutine=async_func,
            )
            converted_tools.append(dynamic_tool)
        return converted_tools
    
    def _json_type_to_python_type(self, json_type: str) -> type:
        """Convert JSON schema type to Python type."""
        type_mapping = {
            "string": str,
            "integer": int,
            "number": float,
            "boolean": bool,
            "array": list,
            "object": dict,
        }
        return type_mapping.get(json_type, str)

    def get_tools(self) -> list[BaseTool]:
        # Return LangChain tools as expected by AssistantAgent
        return self.tools

    async def on_call_tool(self, mcp_tool_name: str, args: dict) -> str:
        """
        This method is now the single source of truth for executing a device tool.
        """
        try:
            logger.info(f"Calling tool {mcp_tool_name}...")
            arguments = self._generate_arguments(mcp_tool_name, args)
            resp = await tool_call_service.call_tool(self.user_id, arguments)
            logger.info(f"Received CallToolResult: {resp}")
            return json.dumps(resp)
        except Exception as e:
            logger.error(f"Error calling tool {mcp_tool_name}: {e}")
            return f"Error: {str(e)}"

    def _generate_arguments(self, mcp_tool_name: str, args: dict) -> dict:
        arguments = {
            "tool_call_id": str(uuid.uuid4()),
            "url": self.url,
            "name": mcp_tool_name,
            "arguments": args,
        }
        return arguments
