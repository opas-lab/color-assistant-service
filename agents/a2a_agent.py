import httpx
from a2a.client import A2AClient
from a2a.types import (
    AgentCard,
    Message,
    MessageSendParams,
    Part,
    Role,
    SendMessageRequest,
    SendMessageSuccessResponse,
    SendStreamingMessageRequest,
    SendStreamingMessageSuccessResponse,
    Task,
    TaskStatusUpdateEvent,
    TextPart,
)
from config import CFG
from core import async_run
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
from typing import Type, Optional, Dict
from uuid import uuid4


class A2AAgentInputs(BaseModel):
    task: str = Field(description="Long detailed description of the task.")
    additional_args: Optional[Dict] = Field(
        description="Dictionary of extra inputs to pass to the managed agent, e.g. images, dataframes, or any other contextual data it may need."
    )


class A2AAgent(BaseTool):
    name: str = "a2a_agent"  # Placeholder, will be overwritten in __init__
    description: str = (
        "A tool to interact with another agent."  # Placeholder, will be overwritten in __init__
    )
    args_schema: Type[BaseModel] = A2AAgentInputs
    agent_card: Optional[AgentCard] = (
        None  # Declare the field for Pydantic v2 compatibility
    )

    def __init__(self, agent_card):
        # Call super().__init__() with the dynamic values
        super().__init__(
            name=agent_card.name,
            description=agent_card.description,
        )

        # Set agent_card after initialization
        self.agent_card = agent_card

    def _run(self, task: str, additional_args: dict | None = None) -> str:
        """Use the tool."""
        return async_run(self._arun(task, additional_args))

    async def _arun(self, task: str, additional_args: dict | None = None) -> str:
        """Use the tool asynchronously."""
        async with httpx.AsyncClient(timeout=CFG.api.timeout) as httpx_client:
            a2a_client = A2AClient(
                httpx_client=httpx_client,
                agent_card=self.agent_card,
            )
            params = MessageSendParams(
                message=Message(
                    role=Role.user,
                    parts=[Part(TextPart(text=task, metadata=additional_args))],
                    messageId=uuid4().hex,
                ),
            )
            if self.agent_card.capabilities.streaming:
                request = SendStreamingMessageRequest(
                    id=uuid4().hex,
                    params=params,
                )
                response = ""
                async for chunk in a2a_client.send_message_streaming(request):
                    if isinstance(
                        chunk.root, SendStreamingMessageSuccessResponse
                    ) and isinstance(chunk.root.result, TaskStatusUpdateEvent):
                        message = chunk.root.result.status.message
                        if message:
                            if chunk.root.result.final:
                                response += message.parts[0].root.text
            else:
                request = SendMessageRequest(id=uuid4().hex, params=params)
                response = await a2a_client.send_message(request)
                if isinstance(response.root, SendMessageSuccessResponse) and isinstance(
                    response.root.result, Task
                ):
                    response = response.root.result.artifacts[0].parts[0].root.text
            return response
