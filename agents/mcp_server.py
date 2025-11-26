from abc import ABC, abstractmethod
from langchain_core.tools import BaseTool


class MCPServer(ABC):
    def __init__(self, url: str):
        self.url = url

    @abstractmethod
    async def get_tools(self) -> list[BaseTool]:
        """To be implemented in child classes"""
        ...
