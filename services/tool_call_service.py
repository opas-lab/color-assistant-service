import aiohttp
from config import CFG
from core import Singleton
from http import HTTPStatus


class ToolCallService(metaclass=Singleton):
    # 使用异步方法，不然可能会产生残留线程
    async def call_tool(self, user_id: str, arguments: dict) -> dict:
        url = f"{CFG.social.api_base}/api/v1/users/{user_id}/tool_call"
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url=url,
                json=arguments,
                timeout=300
            ) as response:
                response.raise_for_status()
                response_data = await response.json()
                if response_data["code"] != HTTPStatus.OK:
                    raise RuntimeError(response_data["message"])
                return response_data["data"]


tool_call_service = ToolCallService()
