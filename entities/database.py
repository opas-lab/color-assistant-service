import json
from config import CFG
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Database:
    _instance = None

    @staticmethod
    def get_instance():
        """Static access method."""
        if Database._instance is not None:
            return Database._instance

        return Database()

    def __init__(self):
        """Virtually private constructor."""
        if Database._instance is not None:
            raise Exception("This class is a singleton!")

        self.async_engine = create_async_engine(
            CFG.db.uri.replace("postgresql://", "postgresql+asyncpg://"),
            echo=False,  # 生产环境设为False，开发时可设为True便于调试
            future=True,
            json_serializer=lambda x: json.dumps(x, ensure_ascii=False, indent=2),
            pool_size=100,               # 异步连接池基础连接数
            max_overflow=140,            # 异步临时扩展连接数
            pool_timeout=30,            # 异步获取连接超时
            pool_recycle=600,          # 同同步策略，避免数据库主动断开
            pool_pre_ping=True,         # 检测连接有效性
            pool_use_lifo=True          # LIFO复用策略
        )

        self.AsyncSessionLocal = async_sessionmaker(
            bind=self.async_engine,
            class_=AsyncSession,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False
        )
        Database._instance = self

    async def get_async_session(self):
        async with self.AsyncSessionLocal() as session:
            try:
                yield session
            finally:
                await session.close()


database = Database.get_instance()

# create in local db, then export DDL for server use
if CFG.db.create_all:
    # DO NOT delete below import statements because create_all creates tables according to them
    from entities.enabled_agent import EnabledAgent
    from entities.enabled_mcp_server import EnabledMCPServer
    from entities.user_data import UserData

    print("Creating database...")
    Base.metadata.create_all(database.engine)
    print("Creating database done!")
