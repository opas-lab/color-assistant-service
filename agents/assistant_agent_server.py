from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
)
from agents.assistant_agent_executor import AssistantAgentExecutor
from entities import database
from fastapi import FastAPI
from patches.database_task_store import DatabaseTaskStore
from services import user_service
from urllib.parse import urljoin


class AssistantAgentServer:
    SKILL_NAME_FORMAT = "{user_name}"
    SKILL_DESCRIPTION_FORMAT = "I am the personal assistant of {user_name}, you can contact me if you want to contact {user_name} for personal problems."
    SKILL_EXAMPLES_FORMAT = "Whether {user_name} have time on Saturday?"
    AGENT_CARD_NAME_FORMAT = "assistant_agent_of_user_{user_id}_{user_name}"
    AGENT_CARD_DESCRIPTION_FORMAT = "用户'{user_name}'的个人助理智能体"

    def __init__(self, user_id: str, app: FastAPI, base_url: str):
        self.user_id = user_id
        # Must end with a slash, or HTTP Error 307 will occur
        agent_url = f"/api/v1/users/{user_id}/a2a/"

        user_name = user_service.get_user(user_id)["name"] or f"UserID_{user_id}"
        skill = AgentSkill(
            id="assistant_agent_skill",
            name=AssistantAgentServer.SKILL_NAME_FORMAT.format(user_name=user_name),
            description=AssistantAgentServer.SKILL_DESCRIPTION_FORMAT.format(
                user_name=user_name
            ),
            tags=["assistant", "chat"],
            examples=[
                AssistantAgentServer.SKILL_EXAMPLES_FORMAT.format(user_name=user_name)
            ],
        )

        self.agent_card = AgentCard(
            name=AssistantAgentServer.AGENT_CARD_NAME_FORMAT.format(
                user_id=self.user_id, user_name=user_name
            ),
            description=(
                AssistantAgentServer.AGENT_CARD_DESCRIPTION_FORMAT.format(
                    user_name=user_name
                )
            ),
            # Remove leading slash for joining relative URL
            url=urljoin(base_url, f"{agent_url[1:]}"),
            version="1.0.0",
            defaultInputModes=["text"],
            defaultOutputModes=["text"],
            capabilities=AgentCapabilities(streaming=True),
            skills=[skill],
        )

        request_handler = DefaultRequestHandler(
            agent_executor=AssistantAgentExecutor(user_id, base_url),
            task_store=DatabaseTaskStore(engine=database.async_engine)
        )

        server = A2AStarletteApplication(
            agent_card=self.agent_card,
            http_handler=request_handler,
        )

        app.mount(agent_url, server.build())

    def get_agent_card(self):
        user_name = user_service.get_user(self.user_id)["name"] or f"UserID_{self.user_id}"
        self.update_agent_name(user_name)
        return self.agent_card

    def update_agent_name(self, user_name: str):
        skill = self.agent_card.skills[0]
        skill.name = AssistantAgentServer.SKILL_NAME_FORMAT.format(user_name=user_name)
        skill.description = AssistantAgentServer.SKILL_DESCRIPTION_FORMAT.format(
            user_name=user_name
        )
        skill.examples = [
            AssistantAgentServer.SKILL_EXAMPLES_FORMAT.format(user_name=user_name)
        ]
        self.agent_card.name = AssistantAgentServer.AGENT_CARD_NAME_FORMAT.format(
            user_id=self.user_id,
            user_name=user_name,
        )
        self.agent_card.description = (
            AssistantAgentServer.AGENT_CARD_DESCRIPTION_FORMAT.format(
                user_name=user_name
            )
        )
