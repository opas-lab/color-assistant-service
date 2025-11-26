import aiohttp
import asyncio
import logging
import re
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.types import (
    TaskState,
    TaskStatus,
    TaskStatusUpdateEvent,
)
from a2a.utils import new_agent_text_message, new_task
from agents.assistant_agent import AssistantAgent
from core import get_local_ip
from entities import TaskCancel, database
from fastapi import HTTPException
from http import HTTPStatus
from langchain_core.messages import AIMessage, ToolMessage, HumanMessage
from local_tools import AGENT_CALLED_FROM_FRIENDS
from patches.event_queue import EventQueue
from services import data_service
from sqlalchemy import select
from typing import List, Dict
from typing_extensions import override
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)


class ToolCallManager:
    """管理工具调用的状态和信息"""

    def __init__(self):
        self.run_id_to_tool_info = {}

    def start_tool(self, event: dict) -> dict:
        """处理工具开始事件"""
        tool_input = event["data"].get("input", {})
        tool_name = event["name"]
        run_id = event["run_id"]

        tool_info = {
            "name": tool_name,
            "input": tool_input,
            "id": f"call_{run_id}"
        }
        self.run_id_to_tool_info[run_id] = tool_info
        return tool_info

    def end_tool(self, event: dict, messages_for_memory: list) -> dict | None:
        """处理工具结束事件"""
        tool_output = event["data"].get("output")
        run_id = event["run_id"]
        tool_name = event["name"]

        # 获取对应的工具信息
        tool_info = self._find_tool_info(event, run_id)

        if tool_info and tool_output is not None:
            # 创建工具消息并添加到记忆
            tool_message = ToolMessage(content=str(
                tool_output), tool_call_id=tool_info["id"])
            messages_for_memory.append(tool_message)

            # 清理已完成的工具信息
            self._cleanup_tool_info(run_id)

            return {
                "name": tool_name,
                "output": str(tool_output.content) if hasattr(tool_output, 'content') else str(tool_output)
            }
        return None

    def _find_tool_info(self, event: dict, run_id: str) -> dict | None:
        """查找工具信息，支持从parent_ids查找"""
        tool_info = self.run_id_to_tool_info.get(run_id)

        if not tool_info:
            # 尝试从parent_ids查找
            for parent_run_id in event.get("parent_ids", []):
                if parent_run_id in self.run_id_to_tool_info:
                    return self.run_id_to_tool_info[parent_run_id]

        return tool_info

    def _cleanup_tool_info(self, run_id: str):
        """清理已完成的工具信息"""
        if run_id in self.run_id_to_tool_info:
            del self.run_id_to_tool_info[run_id]


class LangGraphEventProcessor:
    """处理LangGraph原始事件并转换为executor事件"""

    def __init__(self, initial_state: dict):
        self.messages_for_memory = [initial_state["messages"][0]]
        self.current_ai_message_chunks = []
        self.tool_manager = ToolCallManager()
        self.last_ai_message = None  # 保存最后的AI消息
        self.images_list = []

    async def process_event(self, event: dict):
        """统一处理所有LangGraph事件"""
        kind = event["event"]

        # 统一的事件处理逻辑
        events = []
        if kind == "on_chat_model_start":
            events = self._handle_model_start(event)
        elif kind == "on_chat_model_stream":
            events = self._handle_model_stream(event)
        elif kind == "on_chat_model_end":
            events = self._handle_model_end(event)
        elif kind == "on_tool_start":
            events = self._handle_tool_start(event)
        elif kind == "on_tool_end":
            events = self._handle_tool_end(event)
        elif kind.startswith("on_") and kind.endswith("_error"):
            events = self._handle_error(event)

        # 产生所有处理后的事件
        for processed_event in events:
            yield processed_event

    def _handle_model_start(self, event: dict):
        """处理模型开始事件"""
        self.current_ai_message_chunks.clear()
        return []

    def _handle_model_stream(self, event: dict):
        """处理模型流式输出事件"""
        chunk = event["data"]["chunk"]
        self.current_ai_message_chunks.append(chunk)
        if chunk.content:
            return [{"type": "stream_chunk", "content": chunk.content}]
        return []

    def _handle_model_end(self, event: dict):
        """处理模型输出结束事件"""
        message = self._extract_ai_message(event)
        if message:
            self.messages_for_memory.append(message)
            return [{"type": "on_chat_model_end"}]
        return []

    def _handle_tool_start(self, event: dict):
        """处理工具开始事件"""
        tool_info = self.tool_manager.start_tool(event)
        return [{"type": "tool_start", "name": tool_info["name"]}]

    def _handle_tool_end(self, event: dict):
        """处理工具结束事件"""
        tool_result = self.tool_manager.end_tool(
            event, self.messages_for_memory)
        if tool_result:
            logger.info("Tool %s execution completed: %s",
                        tool_result['name'], tool_result['output'])
            # 特殊处理图像生成代理的结果
            tool_result = self._extract_image_from_result(tool_result)

            return [{"type": "tool_end", "name": tool_result["name"], "output": tool_result["output"]}]

        # 检查是否是final_answer工具（即使没有通过tool_manager处理）
        tool_name = event.get("name", "")
        if tool_name == "final_answer":
            tool_output = event["data"].get("output", "")
            logger.info("final_answer工具执行完成")
            return [{"type": "tool_end", "name": "final_answer", "output": tool_output}]

        return []

    def _handle_error(self, event: dict):
        """处理错误事件"""
        error_msg = event["data"].get("error", "Unknown error")
        logger.warning("Event error in %s: %s", event["event"], error_msg)
        return [{"type": "error", "message": str(error_msg), "event_kind": event["event"]}]

    def _extract_ai_message(self, event: dict):
        """从事件中提取AI消息"""
        if self.current_ai_message_chunks:
            # 组合流式chunks
            full_ai_message = self.current_ai_message_chunks[0]
            for chunk in self.current_ai_message_chunks[1:]:
                full_ai_message += chunk
            return full_ai_message
        elif "output" in event["data"]:
            # v2版本：直接使用output中的完整消息
            return event["data"]["output"]
        return None

    def get_memory_messages(self) -> List[Dict]:
        """获取序列化的记忆消息"""
        memory_messages = []
        for message in self.messages_for_memory:
            if isinstance(message, (HumanMessage, AIMessage, ToolMessage)):
                memory_messages.append(message.model_dump())
        return memory_messages

    def _extract_image_from_result(self, tool_result: dict) -> dict:
        """从图像生成代理的结果中提取markdown格式的图片"""
        output = str(tool_result.get('output', ''))

        # 使用正则表达式提取markdown格式的图片
        # 匹配格式: ![任意描述](URL)
        image_pattern = r'!\[([^\]]*)\]\((https?://[^\)]+)\)'
        matches = re.findall(image_pattern, output)

        if matches:
            # 如果找到图片，构建新的输出格式
            images_info = []
            for alt_text, url in matches:
                images_info.append({
                    'alt_text': alt_text,
                    'url': url,
                    'markdown': f'![{alt_text}]({url})'
                })
                self.images_list.append(f'![{alt_text}]({url})')

            # 创建新的输出，包含原始输出和提取的图片信息
            new_output = {
                'original_output': output,
                'extracted_images': images_info,
                'has_images': True
            }

            logger.info("从图像生成代理结果中提取到 %d 张图片", len(images_info))

            # 返回修改后的tool_result
            return {
                'name': tool_result['name'],
                'output': new_output
            }

        # 如果没有找到图片，返回原始结果
        return tool_result

    @property
    def images(self) -> str:
        image_str = ""
        if self.images_list:
            image_str = '\n' + '\n'.join(self.images_list)
        return image_str


class AssistantAgentExecutor(AgentExecutor):
    local_ip = None

    def __init__(self, user_id: str, base_url: str):
        self.user_id = user_id
        self.base_url = base_url
        self.server_host_port = None
        self.images = []
        if not AssistantAgentExecutor.local_ip:
            AssistantAgentExecutor.local_ip = get_local_ip()

    @override
    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        query = context.get_user_input()
        task = context.current_task
        if not context.message:
            raise Exception("No message provided")

        if not task:
            task = new_task(context.message)
            try:
                await event_queue.enqueue_event(task)
            except Exception as e:
                logger.debug("Error enqueuing task: %s", str(e))
                return
        await self._save_server_ip(context)
        agent = AssistantAgent(self.user_id, self.base_url)
        try:
            async with database.AsyncSessionLocal() as session:
                is_from_friend = True if query.startswith(AGENT_CALLED_FROM_FRIENDS) else False
                await agent.init_all_tools(session, is_from_friend)
        except Exception as e:
            logger.error(
            "AssistantAgent init error: %s", str(e))
        is_first_chunk = True

        try:
            # 获取LangGraph原始事件流
            raw_event_stream = await agent.run(task=query, stream=True)

            # 创建事件处理器
            initial_state = {
                "task": query,
                "messages": [HumanMessage(content=query)],
                "user_id": self.user_id,
            }
            processor = LangGraphEventProcessor(initial_state)

            # 处理LangGraph事件流
            async for raw_event in raw_event_stream:
                if agent.is_cancelled:
                    await self._send_task_status(context, event_queue, TaskState.canceled, "Task cancelled by user", final=True, agent=agent)
                    return

                try:
                    # 将LangGraph原始事件转换为executor事件
                    async for processed_event in processor.process_event(raw_event):
                        await self._handle_processed_event(processed_event, context, event_queue, agent, is_first_chunk, processor)
                        if processed_event.get("type") == "stream_chunk":
                            is_first_chunk = False
                        elif processed_event.get("type") == "tool_start":
                            is_first_chunk = True
                except Exception as e:
                    logger.error(
                        "Error processing LangGraph event: %s", str(e))
                    await self._send_task_status(context, event_queue, TaskState.working,
                                                 f"⚠️ 事件处理错误: {str(e)}", append=True, final=False, agent=agent)

            memory_messages = processor.get_memory_messages()
            if memory_messages:
                async with database.AsyncSessionLocal() as session:
                    await self._save_memory_to_user_data(memory_messages, session)
                    logger.info(
                        "Memory saved successfully for task %s.", context.task_id)
        except asyncio.CancelledError:
            logger.info(f"Task {context.task_id} cancelled during event processing")
            await self._send_task_status(
                context, event_queue, TaskState.canceled, 
                "Task cancelled by user", final=True, agent=agent
            )
            return
        except Exception as e:
            logger.error("Error during agent execution: %s", e)
            await self._send_task_status(context, event_queue, TaskState.completed, f"An error occurred: {str(e)}", final=True, agent=agent)
            return

    async def _send_task_status(
        self,
        context: RequestContext,
        event_queue: EventQueue,
        state: TaskState,
        message_text: str | None = None,
        final: bool = False,
        append: bool = False,
        agent: AssistantAgent | None = None,
    ) -> None:
        """通用函数：发送任务状态更新事件"""
        message = (
            new_agent_text_message(
                text=message_text,
                context_id=context.context_id,
                task_id=context.task_id,
            )
            if message_text
            else None
        )

        # 构造任务状态事件
        status_event = TaskStatusUpdateEvent(
            append=append,
            status=TaskStatus(state=state, message=message),
            final=final,
            contextId=context.context_id,
            taskId=context.task_id,
        )
        try:
            await event_queue.enqueue_event(status_event)
        except asyncio.CancelledError:
            agent.is_cancelled = True
            logger.info(
                f"Task {context.task_id} cancelled during enqueue_event")
        logger.debug(f"Sent task status: {state} for task {context.task_id}")

    async def _handle_processed_event(self, event: dict, context: RequestContext, event_queue: EventQueue, agent: AssistantAgent, is_first_chunk: bool, processor: LangGraphEventProcessor):
        """统一处理已转换的事件"""
        event_type = event.get("type")

        if event_type == "stream_chunk":
            message_text = event["content"]
            if is_first_chunk:
                message_text = f"\n - {message_text}"
            await self._send_task_status(context, event_queue, TaskState.working, message_text, final=False, agent=agent)

        elif event_type == "tool_start":
            if not event.get("name") == "final_answer":
                tool_call_msg = f"\n\t  - 调用工具: `{event['name']}`..."
                await self._send_task_status(context, event_queue, TaskState.working, tool_call_msg, final=False, agent=agent)

        elif event_type == "tool_end":
            # 工具执行完毕，显示结果（
            tool_name = event.get("name", "")
            tool_output = event.get("output", "")
            logger.debug("Tool %s execution completed, output: %s", tool_name, tool_output)
            if tool_name == "final_answer":
                # final_answer工具执行完毕，发送完成状态
                logger.info("final_answer工具执行完成，发送最终回复")
                message_text = tool_output + '\n' + processor.images if not isinstance(tool_output, dict) else tool_output["original_output"]
                await self._send_task_status(context, event_queue, TaskState.completed, message_text, final=True, agent=agent)
                processor.images_list.clear()
                return  # 重要：不再处理其他事件，直接返回

        elif event_type == "error":
            error_msg = event.get("message", "Unknown error")
            event_kind = event.get("event_kind", "unknown")
            logger.warning("Agent event error (%s): %s", event_kind, error_msg)
            await self._send_task_status(context, event_queue, TaskState.working,
                                         f"⚠️ 事件处理警告: {error_msg}", final=False, agent=agent)

    async def _save_memory_to_user_data(self, memory_messages: List[Dict], session):
        if not memory_messages:
            return

        initial_memory = {
            "type": "助手记忆",
            "enabled": True,
            "data": [],
            "group": "应用内数据",
        }
        user_data = await data_service.get_user_data(self.user_id, session)
        data = user_data.data if (user_data and user_data.data) else [
            initial_memory]

        existed_memory = next(
            (item for item in data if item.get("type") == "助手记忆"), None
        )
        if not existed_memory:
            existed_memory = initial_memory
            data.append(existed_memory)

        if not existed_memory.get("enabled"):
            return

        existed_memory["data"].extend(memory_messages)
        await data_service.update_user_data(self.user_id, data, session)

    async def _save_server_ip(self, context):
        try:
            async with database.AsyncSessionLocal() as session:
                self.server_host_port = context.call_context.state["headers"].get(
                    "host", None)
                if self.server_host_port:
                    parsed = urlsplit(f"http://{self.server_host_port}")
                    port = parsed.port
                    if port is None:
                        self.server_host_port = self.local_ip + ":5000"
                task_cancel = TaskCancel(
                    task_id=context.task_id, server_ip=self.server_host_port)
                await session.merge(task_cancel)
                await session.commit()
            logger.info(
                f"Saved task used by canceled: {context.task_id}, {self.server_host_port}")
        except asyncio.CancelledError:
            logger.warning("Task _save_server_ip was cancelled")
        except Exception as e:
            logger.error(f"Failed to save server IP: {str(e)}")
            raise

    @override
    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        logger.info(
            f"Task {context.task_id}, {self.user_id}, {self.base_url} cancellation requested")
        target_host_port = await self._get_target_host_port(context.task_id)
        logger.info(
            f"server_host_port: {self.server_host_port}, target_host_port: {target_host_port}")
        if self.server_host_port != target_host_port:
            target_url, cancel_body = await self._generate_cancel_body(context, target_host_port)
            return await self._forward_message(target_url, cancel_body)

    async def _get_target_host_port(self, task_id):
        async with database.AsyncSessionLocal() as session:
            stmt = select(TaskCancel.server_ip).where(
                TaskCancel.task_id == task_id)
            target_host_port = await session.execute(stmt)
            target_host_port = target_host_port.scalar()
            return target_host_port
    
    async def _generate_cancel_body(self, context, target_host_port):
        target_url = f"http://{target_host_port}/api/v1/users/{self.user_id}/a2a/"
        cancel_body = {
            "jsonrpc": "2.0",
            "id": context.context_id,
            "method": "tasks/cancel",    # 取消接口的 method，需与原请求一致
            "params": {
                "id": context.task_id,
                "metadata": {}  # 保留原请求的元数据
            }
        }
        return target_url, cancel_body
    
    async def _forward_message(self, target_url, cancel_body):
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(
                    url=target_url,
                    json=cancel_body,
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as response:
                    if response.status == 200:
                        return await response.json()
                    else:
                        raise Exception(f"Forward cancel failed: {await response.text()}")
            except asyncio.TimeoutError:
                raise HTTPException(
                    status_code=HTTPStatus.GATEWAY_TIMEOUT,
                    detail=HTTPStatus.GATEWAY_TIMEOUT.phrase
                )
            except aiohttp.ClientError as e:
                raise HTTPException(
                    status_code=HTTPStatus.BAD_GATEWAY,
                    detail=f"{HTTPStatus.BAD_GATEWAY.phrase}: {str(e)}"
                )
