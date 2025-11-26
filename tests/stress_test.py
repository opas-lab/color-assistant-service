from datetime import datetime
import os
import aiofiles
import aiohttp
import asyncio
import httpx
import logging
import statistics
import time
from a2a.client import A2ACardResolver, A2AClient
from a2a.types import (
    MessageSendParams,
    SendStreamingMessageRequest,
    SendStreamingMessageSuccessResponse,
    TaskStatusUpdateEvent,
)
from typing import Any, List, Tuple
from uuid import uuid4

# Configure logging to show INFO level messages
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)  # Get a logger instance


class StressTester:
    def __init__(
        self,
        base_url: str,
        initial_concurrent: int = 10,
        increment: int = 10,
        max_retries: int = 3,
        timeout: int = 10,
        error_threshold: float = 0.1,
        max_concurrent = None,
        init_user_id: int = 0
    ):
        """
        初始化压力测试器
        :param base_url: 目标服务器URL
        :param initial_concurrent: 初始并发数
        :param increment: 每次增加的并发数
        :param max_retries: 单个任务最大重试次数
        :param timeout: 单个任务超时时间(秒)
        :param error_threshold: 错误率阈值，超过此值则停止测试
        :param max_concurrent: 最大并发数，超过此值则停止测试
        :param init_user_id: 初始用户id，用于几台电脑一起测
        """
        self.base_url = base_url
        self.initial_concurrent = initial_concurrent
        self.increment = increment
        self.max_retries = max_retries
        self.timeout = timeout
        self.error_threshold = error_threshold
        self.max_concurrent = max_concurrent
        self.init_user_id = init_user_id

    async def run_task(self, user_id: str) -> Tuple[bool, float]:
        """单个测试任务，向服务器发送请求"""
        start_time = time.time()
        first_byte_time = None
        timeout = httpx.Timeout(
            timeout=120, 
            connect=10,    # 建立 TCP 连接的超时（10秒，超过则报错）
            read=60,       # 从服务器读取响应数据的超时（60秒，包括普通请求的响应体读取）
            write=10,      # 向服务器发送请求数据的超时（10秒，避免发送卡住）
            pool=5         # 从连接池获取连接的超时（5秒，避免等待连接池时阻塞）
        )
        async with httpx.AsyncClient(timeout=timeout, limits=httpx.Limits(max_connections=100)) as httpx_client:
            try:
                # 用户上线（不存在时自动创建用户）
                logger.info(f"Onlining user {user_id}...")
                response = await httpx_client.request(
                    "POST",
                    f"{self.base_url}/social/api/v1/users/{user_id}/online",
                    timeout=30,
                )
                logger.info(f"Onlined user {user_id} with response: {response}")
                response.raise_for_status()
                logger.info(f"Chatting with agent of user {user_id}...")
                resolver = A2ACardResolver(
                    httpx_client=httpx_client,
                    base_url=f"{self.base_url}/api/v1/users/{user_id}",
                )
                agent_card = await resolver.get_agent_card()
                client = A2AClient(httpx_client=httpx_client, agent_card=agent_card)
                send_message_payload: dict[str, Any] = {
                    "message": {
                        "role": "user",
                        "parts": [
                            {"kind": "text", "text": "how much is 10 USD in INR?"}
                        ],
                        "messageId": uuid4().hex,
                    },
                }
                streaming_request = SendStreamingMessageRequest(
                    id=uuid4().hex,
                    params=MessageSendParams(**send_message_payload),
                )
                stream_response = client.send_message_streaming(streaming_request)
                response = ""
                first_byte_captured = True
                async for chunk in stream_response:
                    if isinstance(
                        chunk.root, SendStreamingMessageSuccessResponse
                    ) and isinstance(chunk.root.result, TaskStatusUpdateEvent):
                        message = chunk.root.result.status.message
                        if message:
                            if chunk.root.result.final:
                                if first_byte_captured:
                                    first_byte_time = time.time() - start_time  # 首字时间 = 当前时间 - 请求发送时间
                                    first_byte_captured = False
                                response += message.parts[0].root.text
                if first_byte_time is None:
                    first_byte_time = time.time() - start_time
                    logger.warning(f"User {user_id} 未捕获到首字响应，用流式总时间替代: {first_byte_time:.4f}s")
                logger.info(
                    f"\n===\nResponse from agent of user {user_id}:\n---\n{response}===\n"
                )
                return (True, time.time() - start_time, first_byte_time)
            except httpx.TimeoutException as e:
                # 明确捕获超时异常，打印具体环节
                cost = time.time() - start_time
                logger.error(f"[{user_id}] 请求超时（耗时 {cost:.2f}s）: {str(e)}")
                return (False, cost, first_byte_time or cost)
            except httpx.HTTPError as e:
                # 捕获HTTP错误（如404、500等）
                cost = time.time() - start_time
                logger.error(f"[{user_id}] HTTP错误（耗时 {cost:.2f}s）: {str(e)}")
                return (False, cost, first_byte_time or cost)
            except Exception as e:
                logger.error(
                    f"Failed to chat with agent of user {user_id}: {e}", exc_info=True
                )
                if first_byte_time is None:
                    first_byte_time = time.time() - start_time
                return (False, time.time() - start_time, first_byte_time)

    async def run_concurrent_tasks(
        self, concurrent: int
    ) -> Tuple[float, float, float, float]:
        """运行指定数量的并发任务"""
        tasks = []

        # 创建所有并发任务
        for i in range(concurrent):
            task = asyncio.create_task(self.run_task(self.init_user_id + i))
            tasks.append(task)

        # 等待所有任务完成
        results = await asyncio.gather(*tasks)

        # 统计结果
        success_count = 0
        durations = []       # 成功任务的总响应时间列表
        first_byte_durations = []
        for success, duration, first_byte_duration in results:
            if success:
                success_count += 1
                durations.append(duration)
                first_byte_durations.append(first_byte_duration)

        success_rate = success_count / concurrent if concurrent > 0 else 0
        avg_duration = statistics.mean(durations) if durations else 0
        p95_duration = self.calculate_percentile(durations, 95) if durations else 0
        avg_first_byte_duration = statistics.mean(first_byte_durations) if first_byte_durations else 0 

        return (success_rate, avg_duration, p95_duration, avg_first_byte_duration, success_count)

    def calculate_percentile(self, data: List[float], percentile: float) -> float:
        """计算指定百分比的响应时间"""
        if not data:
            return 0
        sorted_data = sorted(data)
        index = int(len(sorted_data) * percentile / 100)
        index = min(index, len(sorted_data) - 1)
        return sorted_data[index]

    async def run_test(self):
        """运行压力测试主流程"""
        concurrent = self.initial_concurrent
        max_successful_concurrent = 0
        results = []

        logger.info(f"开始测试服务器: {self.base_url}")
        logger.info(
            f"初始并发数: {self.initial_concurrent}, 每次增加: {self.increment}"
        )
        logger.info("-" * 80)
        logger.info(
            f"{'并发数':<10} {'成功率':<10} {'平均响应时间(秒)':<20} {'95%响应时间(秒)':<20} {'平均首字响应时间(秒)':<25} {'成功数'}"
        )
        logger.info("-" * 80)
        
        # 用来保存中间结果，防止中途卡死被打印冲掉
        if os.path.exists("stress_test.txt"):
            os.remove("stress_test.txt")
            logger.info("删除已存在的文件: stress_test.txt")

        async with aiohttp.ClientSession() as self.session:
            while True:
                # 运行当前并发数的测试
                start_time = time.time()
                success_rate, avg_duration, p95_duration, avg_first_byte_duration, success_count = (
                    await self.run_concurrent_tasks(concurrent)
                )
                test_duration = time.time() - start_time

                # 记录结果
                results.append(
                    {
                        "concurrent": concurrent,
                        "success_rate": success_rate,
                        "avg_duration": avg_duration,
                        "p95_duration": p95_duration,
                        "avg_first_byte_duration": avg_first_byte_duration,
                        "success_count": success_count,
                    }
                )

                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                result_str = f"[{current_time}] 并发数: {concurrent:<10}, 成功率:{success_rate:.2%}, 平均响应时间(秒):{avg_duration:.4f}, 95%响应时间(秒):{p95_duration:.4f}, 平均首字响应时间(秒): {avg_first_byte_duration:.4f}, 成功数: {success_count}"
                # 打印当前结果
                logger.info(result_str)
                async with aiofiles.open("stress_test.txt", "a", encoding="utf-8") as f:
                    await f.write(result_str + "\n")

                # 更新最大成功并发数
                if success_rate == 1.0:
                    max_successful_concurrent = concurrent

                # 检查是否需要停止测试
                if success_rate < (1 - self.error_threshold):
                    logger.info("\n测试停止：错误率超过阈值")
                    break
                if self.max_concurrent and self.max_concurrent <= concurrent:
                    logger.info("\n测试停止：达到指定并发数")
                    break
                # 增加并发数继续测试
                concurrent += self.increment

                # 简单限流，避免测试进程过度消耗资源
                await asyncio.sleep(1)

        # 输出测试总结
        logger.info("\n" + "-" * 80)
        logger.info("测试总结:")
        logger.info(f"目标服务器: {self.base_url}")
        logger.info(f"最大无错误并发数: {max_successful_concurrent}")
        if success_rate < (1 - self.error_threshold):
            logger.info(f"测试结束时并发数: {concurrent - self.increment}")
        else:
            logger.info(f"测试结束时并发数: {concurrent}")
        logger.info(f"测试结束时错误率: {1 - success_rate:.2%}")


async def main():
    # 测试配置
    BASE_URL = "http://localhost:5000"
    INITIAL_CONCURRENT = 10
    INCREMENT = 10
    TIMEOUT = 10  # 秒
    ERROR_THRESHOLD = 0.1  # 错误率超过10%则停止
    MAX_CONCURRENT = 20
    INIT_USER_ID = 340

    # 创建并运行测试器
    tester = StressTester(
        base_url=BASE_URL,
        initial_concurrent=INITIAL_CONCURRENT,
        increment=INCREMENT,
        timeout=TIMEOUT,
        error_threshold=ERROR_THRESHOLD,
        max_concurrent=MAX_CONCURRENT,
        init_user_id = INIT_USER_ID
    )
    await tester.run_test()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
