import requests
from config import CFG
from core import Singleton
from fastapi_pagination import Page
from http import HTTPStatus
from typing import List


class AgentService(metaclass=Singleton):
    def get_agents(
        self,
        query: str = None,
        agent_ids: List[int] = None,
        page_num: int = 1,
        page_size: int = 10,
    ) -> Page:
        params = {
            "query": query,
            "agent_ids": agent_ids,
            "page_num": page_num,
            "page_size": page_size,
        }
        response = requests.get(
            url=f"{CFG.store.api_base}/api/v1/agents", params=params
        )
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return Page(**(response["data"]))

    def get_agent(
        self,
        agent_id: int
    ) -> dict:
        response = requests.get(
            url=f"{CFG.store.api_base}/api/v1/agents/{agent_id}")
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])
        return response["data"]

agent_service = AgentService()
