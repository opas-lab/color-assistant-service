from config import CFG
from fastapi_pagination import Page
from http import HTTPStatus
from typing import List
from services.base_http_service import BaseHttpService


class MCPServerService(BaseHttpService):
    def get_mcp_servers(
        self,
        query: str = None,
        mcp_server_ids: List[int] = None,
        page_num: int = 1,
        page_size: int = 10,
    ) -> Page:
        params = {
            "query": query,
            "mcp_server_ids": mcp_server_ids,
            "page_num": page_num,
            "page_size": page_size,
        }
        response = self.session.get(
            url=f"{CFG.store.api_base}/api/v1/mcp_servers", params=params
        )
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return Page(**(response["data"]))

    def get_mcp_server(
        self,
        mcp_server_id: int
    ) -> dict:
        response = self.session.get(
            url=f"{CFG.store.api_base}/api/v1/mcp_servers/{mcp_server_id}")
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])
        return response["data"]

mcp_server_service = MCPServerService()
