from contextlib import asynccontextmanager  
from core import Singleton
from entities import database
from sqlalchemy.ext.asyncio import AsyncSession


class BaseService(metaclass=Singleton):

    @asynccontextmanager
    async def _get_session(self, session: AsyncSession  = None):
        """
        上下文管理器：自动处理 Session 的创建和关闭
        - 若传入 session，则直接使用（如接口层注入的）
        - 若未传入，则创建新 session，并在结束后关闭
        """
        if session:
            yield session  # 使用外部传入的 Session（无需关闭）
        else:
            async with database.AsyncSessionLocal() as new_session:
                try:
                    yield new_session
                finally:
                    await new_session.close() 
