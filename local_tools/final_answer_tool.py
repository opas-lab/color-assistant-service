from langchain_core.tools import tool
import logging

logger = logging.getLogger(__name__)


@tool
async def final_answer(answer: str) -> str:
    """
    用于向用户提供最终回复。当完成任务或需要结束对话时，必须使用此工具。

    Args:
        answer: 最终的用户回复内容
    """
    logger.info(f"Final answer provided: {answer}")
    return answer
