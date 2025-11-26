import asyncio
import json
import logging
import socket
import threading
from fastapi import Request
from sse_starlette.sse import EventSourceResponse
from starlette.routing import Route, Match, Mount
from typing import Any, AsyncGenerator, Callable, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


def async_run(coroutine):
    """在独立线程中运行异步操作，避免与主线程循环冲突"""
    result = None
    error = None

    def thread_func():
        nonlocal result, error
        try:
            # 在子线程中创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(coroutine)
        except Exception as e:
            error = e
        finally:
            loop.close()

    # 创建并启动线程
    thread = threading.Thread(target=thread_func)
    thread.start()
    # 等待线程完成
    thread.join()

    # 处理可能的错误
    if error:
        raise error

    return result


def async_call(
    async_func: Callable[..., Any],
    timeout: Optional[float] = 10.0,  # 允许自定义超时时间
) -> Callable[..., Any]:
    """
    同步包装器：将异步函数转换为同步函数，适配事件循环状态
    处理两种情况：事件循环已运行（如FastAPI主线程）或未运行
    """

    def wrapper(*args, **kwargs) -> Any:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            future = asyncio.run_coroutine_threadsafe(async_func(*args, **kwargs), loop)
            return future.result(timeout=timeout)
        else:
            return loop.run_until_complete(async_func(*args, **kwargs))

    return wrapper


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))  # 借助公共DNS获取网卡IP
            return s.getsockname()[0]
    except Exception as e:
        raise ValueError(f"Invalid IP, Error: {str(e)}")


async def find_route(request: Request) -> Tuple[Optional[Route], Dict]:
    """仅遍历Mount类型路由，查找request对应的子路由（已知A2A路由必为Mount）"""
    for route in request.app.routes:
        # 跳过非Mount类型路由，聚焦目标路由类型
        if not isinstance(route, Mount):
            continue

        # 检查请求路径是否属于当前Mount的管辖范围
        mount_match_result, _ = route.matches(request.scope)
        if mount_match_result != Match.FULL:
            continue

        # 计算子应用的相对路径（解决子路由匹配问题的核心逻辑）
        mount_path = route.path.rstrip("/")
        original_path = request.scope["path"].rstrip("/")
        sub_path = original_path.removeprefix(mount_path) or "/"  # 确保路径格式合法
        sub_scope = {**request.scope, "path": sub_path}  # 构造子应用的匹配上下文

        # 遍历子应用内路由，找到匹配的普通Route
        for sub_route in route.app.routes:
            if (
                isinstance(sub_route, Route)  # 仅处理普通Route
                and request.method in sub_route.methods  # 匹配请求方法
                and sub_route.matches(sub_scope)[0] == Match.FULL
            ):  # 完全匹配路径
                return sub_route  # 找到目标路由，直接返回

    # 未找到任何匹配的A2A路由
    return None


async def send_stream_response(request: Request, status_code: int, error_msg: str):
    """辅助函数：发送流式错误响应（SSE 格式）"""

    async def error_stream() -> AsyncGenerator[bytes, None]:
        error_data = json.dumps({"error": error_msg}, ensure_ascii=False)
        yield f"data: {error_data}\n\n".encode("utf-8")
        # 通知客户端关闭连接
        yield "event: close\ndata: \n\n".encode("utf-8")

    # 创建流式响应并发送
    stream_response = EventSourceResponse(
        error_stream(),
        status_code=status_code,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )
    await stream_response(
        scope=request.scope, receive=request.receive, send=request._send
    )
    return None
