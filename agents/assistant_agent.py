import asyncio
import datetime
import json
import logging
import operator
import os
import sys
import yaml
from a2a.types import AgentCard
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
from agents.a2a_agent import A2AAgent
from agents.cloud_mcp_server import CloudMCPServer
from agents.device_mcp_server import DeviceMCPServer
from aiohttp import ClientSession
from config import CFG
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolCall,
    ToolMessage,
)
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from local_tools import ContactFriendsWithAssistants, EmergencyCall, final_answer
from pathlib import Path
from services import (
    agent_service,
    data_service,
    enabled_service,
    friend_service,
    mcp_server_service,
    user_service,
)
from typing import TypedDict, Annotated, List, Dict, Tuple
from urllib.parse import urljoin

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.insert(0, parent_dir)


logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], operator.add]
    task: str
    step_counter: int
    user_id: str
    base_url: str
    # Prompt variables
    user_name: str
    user_info: str
    friend_names: str
    formatted_time: str


class AssistantAgent:
    system_tool_schema = None
    prompt_templates = None

    def __init__(self, user_id: str, base_url: str, **kwargs):
        self.user_id = user_id
        self.base_url = base_url
        self.is_cancelled = False
        # 1. Initialize Model
        self.chat_model = ChatOpenAI(
            model=CFG.llm.model_id,
            api_key=CFG.llm.api_key,
            base_url=CFG.llm.api_base,
            temperature=CFG.llm.temperature,
        )

    @classmethod
    async def init_system_tool_config(cls):
        """服务启动时初始化一次，缓存配置"""
        try:
            if cls.system_tool_schema is None:
                cls.system_tool_schema = json.loads(
                    Path("tools/system_tool.json").read_text(encoding="utf-8")
                )
            if cls.prompt_templates is None:
                prompt_file = Path(__file__).parent.parent / "prompts" / "assistant_agent_toolcalling.yaml"
                cls.prompt_templates = yaml.safe_load(prompt_file.read_text(encoding="utf-8"))
        except Exception as e:
            raise RuntimeError(f"Failed to read config files: {str(e)}") from e

    async def init_all_tools(self, session, is_from_friend):
        await self.init_system_tool_config()
        # 2. Load tools (使用异步并行加载)
        all_tools = await self._get_tools_and_agents_async(session)
        self.friends, self.friends_notes, self.friends_real_names = (
            await self._get_friends()
        )
        if not is_from_friend:
            friend_tool = ContactFriendsWithAssistants()
            friend_tool.set_friends(
                self.friends, self.friends_notes, self.friends_real_names
            )
            all_tools.append(friend_tool)

        # 添加final_answer工具
        all_tools.append(final_answer)

        # Extract system tools and initialize EmergencyCall tool
        system_tools = {tool.name: tool for tool in all_tools}
        if (
            "system_make_phone_call" in system_tools
            and "system_query_contacts" in system_tools
        ):
            emergency_tool = EmergencyCall(
                system_make_phone_call_func=system_tools["system_make_phone_call"],
                system_query_contacts_func=system_tools["system_query_contacts"],
                system_get_current_location_func=system_tools.get(
                    "system_get_current_location"
                ),
            )
            all_tools.append(emergency_tool)

        # 3. Create Prompt
        self.name = (
            user_service.get_user(self.user_id)["name"] or f"UserID_{self.user_id}"
        )
        system_prompt_template = self.prompt_templates["system_prompt"]

        self.prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt_template),
                MessagesPlaceholder(variable_name="messages"),
            ]
        )

        # 4. Bind tools and prompt to model
        self.model = self.prompt | self.chat_model.bind_tools(all_tools)

        # 5. Build and compile graph
        self.graph = self._build_graph(all_tools)

    def _build_graph(self, tools: List[BaseTool]):
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self.call_model)
        workflow.add_node("action", ToolNode(tools))
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self.should_continue,
            {
                "continue": "action",
                "end": END,
            },
        )
        workflow.add_conditional_edges(
            "action",
            self.should_end,
            {
                "end": END,
                "continue": "agent",
            },
        )
        return workflow.compile()

    async def call_model(self, state: AgentState):
        response = await self.model.ainvoke(state)

        # 在节点函数中处理final_answer逻辑和状态更新
        updates = {"messages": [response]}

        # 如果响应没有工具调用，添加final_answer工具调用
        if not response.tool_calls:
            final_answer_response = AIMessage(
                content="",
                tool_calls=[
                    ToolCall(
                        name="final_answer",
                        args={"answer": response.content},
                        id=response.id,
                    )
                ],
            )
            updates["messages"] = [final_answer_response]
        return updates

    async def should_end(self, state: AgentState) -> str:
        """决定是否结束执行"""
        for message in reversed(state["messages"]):
            # 检查是否包含final_answer工具调用,如果包含则结束
            if (
                isinstance(message, AIMessage)
                and hasattr(message, "tool_calls")
                and message.tool_calls
            ):
                for tool_call in message.tool_calls:
                    if tool_call.get("name") == "final_answer":
                        return "end"
        return "continue"

    async def should_continue(self, state: AgentState) -> str:
        """决定是否继续执行，确保final_answer工具调用后结束"""
        # 检查是否超过最大步数
        if state["step_counter"] > CFG.llm.max_steps:
            return "end"

        # 条件边缘函数只负责路由决策，状态修改已移到call_model节点函数中
        return "continue"

    async def run(self, task: str, stream: bool = False, **kwargs):
        """
        Runs the agent with a given task.
        If stream=False, returns the final content as a string.
        If stream=True, returns raw LangGraph event stream for processing by executor.
        """
        initial_state = await self._create_initial_state(task)

        # --- Non-Streaming Path ---
        if not stream:
            final_state = await self.graph.ainvoke(
                initial_state, config={"recursion_limit": 25}
            )

            # 检查是否调用了final_answer工具
            final_answer_found = False
            final_answer_result = None

            # 遍历所有消息，查找final_answer工具调用的结果
            for message in final_state["messages"]:
                if isinstance(message, ToolMessage) and message.name == "final_answer":
                    final_answer_found = True
                    final_answer_result = message.content
                    break

            # 如果找到了final_answer工具调用的结果，返回它
            if final_answer_found:
                return final_answer_result

            # 如果没有调用final_answer工具，检查最后一条消息
            last_message = final_state["messages"][-1]

            # 如果最后一条消息是直接的内容输出（没有工具调用），包装为final_answer
            if isinstance(last_message, AIMessage) and (
                not hasattr(last_message, "tool_calls") or not last_message.tool_calls
            ):
                final_answer_result = (
                    last_message.content
                    if hasattr(last_message, "content")
                    else str(last_message)
                )
                return final_answer_result

            # 其他情况，返回最后一条消息的内容
            return (
                final_state["messages"][-1].content
                if hasattr(final_state["messages"][-1], "content")
                else str(final_state["messages"][-1])
            )

        # --- Streaming Path ---
        # 直接返回LangGraph原始事件流，让executor处理所有逻辑
        return self.graph.astream_events(
            initial_state, config={"recursion_limit": 25}, version="v2"
        )

    async def _create_initial_state(self, task: str) -> dict:
        """创建初始状态，避免重复代码"""
        user_data = await self._get_enabled_user_data()
        return {
            "task": task,
            "messages": [HumanMessage(content=task)],
            "step_counter": 0,
            "user_id": self.user_id,
            "base_url": self.base_url,
            "user_name": self.name,
            "user_info": self._process_user_data(user_data),
            "friend_names": "\n".join(
                [
                    f"{self.friends_real_names[fid]}: {self.friends_notes[fid]}"
                    for fid in self.friends
                ]
            ),
            "formatted_time": self._get_time(),
        }

    def get_memory_messages_from_list(self, messages: List[BaseMessage]) -> List[Dict]:
        """Serializes a list of messages for long-term memory."""
        memory_messages = []
        for message in messages:
            if isinstance(message, (HumanMessage, AIMessage, ToolMessage)):
                memory_messages.append(message.model_dump())
        return memory_messages

    def get_memory_messages_from_state(self, state: AgentState) -> List[Dict]:
        """Extracts serializable messages from the final agent state for long-term memory."""
        return self.get_memory_messages_from_list(state["messages"])

    # --- Helper & Tool Loading Methods ---

    def _get_time(self):
        current_time = datetime.datetime.now()
        formatted_time = current_time.strftime("%Y-%m-%d %H:%M:%S")
        today = datetime.date.today()
        weekday_map = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        weekday_num = today.weekday()
        return f"{formatted_time} {weekday_map[weekday_num]}"

    def _process_user_data(self, enabled_user_data: str) -> str:
        if enabled_user_data is None:
            return ""
        enabled_user_data = json.loads(enabled_user_data)
        enabled_user_data_str = ""
        for key in enabled_user_data:
            if key in ["个人信息", "助手记忆"]:
                enabled_user_data_str += f"{key}: {enabled_user_data[key]}\n"
        return enabled_user_data_str

    async def _get_agent_card(self, url: str) -> AgentCard:
        agent_card_url = f"{url}{AGENT_CARD_WELL_KNOWN_PATH}"
        async with ClientSession() as session:
            async with session.get(agent_card_url) as response:
                response.raise_for_status()

                # 检查响应内容类型
                content_type = response.headers.get("content-type", "")
                if not content_type.startswith("application/json"):
                    raise RuntimeError(f"Unexpected content type: {content_type}")

                try:
                    agent_card_data = await response.json()
                except Exception as e:
                    response_text = await response.text()
                    raise ValueError(
                        f"Invalid JSON format: {response_text}. URL: {agent_card_url}, Error: {str(e)}"
                    )

                return AgentCard.model_validate(agent_card_data)

    async def _get_friends(
        self,
    ) -> Tuple[Dict[str, A2AAgent], Dict[str, str], Dict[str, str]]:
        friends = friend_service.get_friends(user_id=self.user_id, page_size=10).items
        notes = {}
        friend_agents = {}
        friends_real_names = {}
        for friend in friends:
            friend_id = friend["friend_id"]
            notes[friend_id] = friend["notes"] or "<无备注名>"
            url = urljoin(self.base_url, f"api/v1/users/{friend_id}")
            agent_card = await self._get_agent_card(url)
            friend_agent = A2AAgent(agent_card)
            friend_agents[friend_id] = friend_agent
            real_name = (
                friend_agent.name.split("_")[-1]
                if "_" in friend_agent.name
                else friend_agent.name
            )
            friends_real_names[friend_id] = real_name
        return friend_agents, notes, friends_real_names

    async def _get_tools_and_agents_async(self, session) -> list[BaseTool]:
        """异步并行加载工具和代理，提高启动速度"""

        tools = await self._get_tools_async(session)
        agents = await self._get_agents_async(session)
        # 合并结果
        all_tools = tools + agents
        return all_tools

    async def _get_tools_async(self, session) -> list[BaseTool]:
        """异步版本的 _get_tools 方法"""
        # 获取启用的 MCP 服务器 ID
        mcp_server_ids = await enabled_service.get_enabled_mcp_servers(self.user_id, session)
        mcp_servers = (
            mcp_server_service.get_mcp_servers(
                mcp_server_ids=mcp_server_ids, page_size=10
            ).items
            if len(mcp_server_ids) > 0
            else []
        )

        # 获取用户数据和禁用工具列表
        user_data = (await data_service.get_user_data(self.user_id, session)).to_dict()
        disabled_tool_names = set()
        if user_data and "data" in user_data:
            for item in user_data["data"]:
                if item["enabled"]:
                    continue
                for data_entry in item["data"]:
                    key = data_entry.get("key", "")
                    if key and key.startswith("device://"):
                        tool_name = key.split("/")[-1]
                        if tool_name:
                            disabled_tool_names.add(tool_name)

        # 加载系统工具
        filtered_schema = [
            tool
            for tool in self.system_tool_schema
            if tool.get("name") not in disabled_tool_names
        ]
        mcp_servers.append(
            {
                "url": "device://research.tongtailab.superassistant/tool",
                "schema": filtered_schema,
            }
        )

        # 并行创建所有 MCP 服务器工具
        async def create_server_tools(mcp_server):
            """为单个 MCP 服务器创建工具的异步函数"""
            if mcp_server["url"].startswith("device://"):
                server_tools = DeviceMCPServer(
                    url=mcp_server["url"],
                    schema=mcp_server["schema"],
                    user_id=self.user_id,
                ).get_tools()
            else:
                server_tools = await CloudMCPServer(url=mcp_server["url"]).get_tools()
            return server_tools

        # 并行执行所有 MCP 服务器工具创建
        if mcp_servers:
            server_tools_lists = await asyncio.gather(
                *[create_server_tools(server) for server in mcp_servers],
                return_exceptions=True,
            )

            # 合并所有工具，过滤掉异常
            tools = []
            for server_tools in server_tools_lists:
                if isinstance(server_tools, list):
                    tools.extend(server_tools)
                else:
                    # 记录异常但不中断整个流程
                    logger.warning(
                        f"Warning: Failed to load tools from server: {server_tools}"
                    )
        else:
            tools = []

        return tools

    async def _get_agents_async(self, session) -> list[A2AAgent]:
        """异步版本的 _get_agents 方法"""
        agent_ids = await enabled_service.get_enabled_agents(self.user_id, session)
        agents = (
            agent_service.get_agents(agent_ids=agent_ids, page_size=10).items
            if len(agent_ids) > 0
            else []
        )

        # 并行创建所有 A2AAgent 实例
        async def create_agent(agent):
            """为单个 agent 创建 A2AAgent 实例的异步函数"""
            url = agent["url"]
            agent_card = await self._get_agent_card(url)
            return A2AAgent(agent_card)

        if agents:
            agent_instances = await asyncio.gather(
                *[create_agent(agent) for agent in agents], return_exceptions=True
            )

            # 过滤掉异常，只返回成功创建的代理
            return [agent for agent in agent_instances if isinstance(agent, A2AAgent)]
        else:
            return []

    async def _get_enabled_user_data(self) -> str:
        user_data = await data_service.get_user_data(self.user_id)
        if user_data is None or not user_data.data:
            return None
        data = user_data.data
        enabled_items = {}
        for item in data:
            if isinstance(item, dict) and item.get("enabled"):
                item_data = item.get("data", [])
                if (
                    isinstance(item_data, list)
                    and item_data
                    and all(
                        isinstance(d, dict) and "key" in d and "value" in d
                        for d in item_data
                    )
                ):
                    enabled_items[item["type"]] = {
                        d["key"]: d["value"] for d in item_data
                    }
        return json.dumps(enabled_items, ensure_ascii=False, indent=2)
