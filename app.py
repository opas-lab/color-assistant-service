import logging
import re
import time
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from agents.device_mcp_server import DeviceMCPServer
from config import CFG
from core import find_route, send_stream_response
from entities import database
from fastapi import (
    Body,
    FastAPI,
    HTTPException,
    Query,
    Request,
)
from fastapi import Depends
from fastapi.responses import JSONResponse, Response
from http import HTTPStatus
from managers import assistant_manager, data_manager, enabled_manager
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse


# 配置日志
level = CFG.log.level.upper() if isinstance(CFG.log.level, str) else CFG.log.level
logging.basicConfig(level=level)
logger = logging.getLogger(__name__)

# 创建FastAPI应用实例
app = FastAPI(
    title="Assistant Service API",
    root_path=CFG.api.root_path,
    docs_url=CFG.api.docs_url,
    redoc_url=CFG.api.redoc_url,
)


###
# 用户数据管理
###
@app.put("/api/v1/users/{user_id}/data", summary="更新用户数据", tags=["用户数据管理"])
async def update_user_data(
    request: Request,
    user_id: str,
    data: list = Body(...),
    session: AsyncSession = Depends(database.get_async_session),
):
    return await data_manager.update_user_data(user_id, data, session)


@app.get("/api/v1/users/{user_id}/data", summary="获取用户数据", tags=["用户数据管理"])
async def get_user_data(
    request: Request, user_id: str, session: AsyncSession = Depends(database.get_async_session)
):
    return await data_manager.get_user_data(user_id, session)


@app.post(
    "/api/v1/users/{user_id}/data/{data_type}",
    summary="启用/禁用用户数据",
    tags=["用户数据管理"],
)
async def enable_user_data(
    request: Request,
    user_id: str,
    data_type: str,
    enabled: bool = Query(..., description="是否启用"),
    session: AsyncSession = Depends(database.get_async_session),
):
    return await data_manager.enable_user_data(user_id, data_type, enabled, session)


###
# 用户工具管理
###
@app.post(
    "/api/v1/users/{user_id}/mcp_servers/{mcp_server_id}",
    summary="启用/禁用MCP Server",
    tags=["用户工具管理"],
)
async def enable_mcp_server(
    request: Request,
    user_id: str,
    mcp_server_id: int,
    enabled: bool = Query(..., description="是否启用"),
    session: AsyncSession = Depends(database.get_async_session),
):
    return await enabled_manager.enable_mcp_server(user_id, mcp_server_id, enabled, session)


@app.get(
    "/api/v1/users/{user_id}/mcp_servers",
    summary="获取用户启用MCP Server列表",
    tags=["用户工具管理"],
)
async def get_mcp_servers(
    request: Request, user_id: str, session: AsyncSession = Depends(database.get_async_session)
):
    return await enabled_manager.get_enabled_mcp_servers(user_id, session)


@app.post(
    "/api/v1/users/{user_id}/agents/{agent_id}",
    summary="启用/禁用Agent",
    tags=["用户工具管理"],
)
async def enable_agent(
    request: Request,
    user_id: str,
    agent_id: int,
    enabled: bool = Query(..., description="是否启用"),
    session: AsyncSession = Depends(database.get_async_session),
):
    return await enabled_manager.enable_agent(user_id, agent_id, enabled, session)


@app.get(
    "/api/v1/users/{user_id}/agents",
    summary="获取用户启用Agent列表",
    tags=["用户工具管理"],
)
async def get_agents(
    request: Request, user_id: str, session: AsyncSession = Depends(database.get_async_session)
):
    return await enabled_manager.get_enabled_agents(user_id, session)


###
# 用户对话
###
@app.get(
    "/api/v1/users/{user_id}" + AGENT_CARD_WELL_KNOWN_PATH,
    summary="获取用户助理的AgentCard",
    tags=["用户对话"],
)
async def get_assistant_agent_card(
    request: Request,
    user_id: str,
):
    return assistant_manager.get_assistant_agent_card(
        user_id,
        app,
        str(
            request.base_url.replace(scheme="https")
            if request.headers.get("X-Forwarded-Proto") == "https"
            else request.base_url.replace(
                port=request.headers.get("x-gateway-port", "5000")
            )
        ),
    )


# 避免在不同实例上获取AgentCard和A2A时出现404错误
@app.exception_handler(HTTPStatus.NOT_FOUND.value)
async def not_found_handler(request: Request, exc: HTTPException):
    # 检查请求路径是否匹配a2a url模式
    pattern = r"^/api/v1/users/([\w-]+)/a2a/$"
    match = re.fullmatch(pattern, request.url.path)
    if not match:
        # 对于其他请求，返回默认的404响应
        return JSONResponse(
            status_code=HTTPStatus.NOT_FOUND.value,
            content=HTTPStatus.NOT_FOUND.phrase,
        )

    try:
        user_id = match.group(1)
        await get_assistant_agent_card(request, user_id)
        a2a_route = await find_route(request)
        if not a2a_route:
            return await send_stream_response(
                request,
                status_code=HTTPStatus.NOT_FOUND.value,
                error_msg=f"A2A interface for user {user_id} not found",
            )

        a2a_response = await a2a_route.endpoint(request=request)
        if isinstance(a2a_response, (EventSourceResponse, Response)):
            await a2a_response(
                scope=request.scope, receive=request.receive, send=request._send
            )
        return None
    except Exception as e:
        return await send_stream_response(
            request,
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR.value,
            error_msg=f"Failed to connect to A2A agent: {str(e)}",
        )


# 启动FastAPI应用
if __name__ == "__main__":
    import uvicorn

    config = uvicorn.Config(app, host="0.0.0.0", port=5000, log_level=CFG.log.level)
    server = uvicorn.Server(config)
    server.run()
