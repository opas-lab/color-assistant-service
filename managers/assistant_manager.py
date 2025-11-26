import logging
from agents import AssistantAgentServer
from core import Singleton
from fastapi import FastAPI

logger = logging.getLogger(__name__)


class AssistantManager(metaclass=Singleton):
    # Singleton class to manage assistant agents for online users

    def get_assistant_agent_card(
        self, user_id: str, app: FastAPI, base_url: str,
    ):
        logger.info(f"Getting user {user_id}'s agent card")

        return AssistantAgentServer(
            user_id, app, base_url
        ).get_agent_card()


assistant_manager = AssistantManager()
