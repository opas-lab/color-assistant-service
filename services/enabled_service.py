from entities import EnabledAgent, EnabledMCPServer
from services.agent_service import agent_service
from services.base_service import BaseService
from services.mcp_server_service import mcp_server_service
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List


class EnabledService(BaseService):
    async def enable_mcp_server(self, user_id, mcp_server_id, enabled, session: AsyncSession = None) -> EnabledMCPServer:
        async with self._get_session(session) as session:
            try:
                enabled_mcp_server = await self.get_enabled_mcp_server(user_id, mcp_server_id)
                if enabled_mcp_server:
                    if enabled:
                        return enabled_mcp_server
                    else:
                        return await self.delete_enabled_mcp_server(user_id=user_id, mcp_server_id=mcp_server_id, session=session)
                else:
                    if enabled:
                        mcp_server = mcp_server_service.get_mcp_server(mcp_server_id)
                        if not mcp_server["enabled"]:
                            raise ValueError(f"MCP Server {mcp_server_id} 未启用")
                        enabled_mcp_server = EnabledMCPServer(user_id=user_id, mcp_server_id=mcp_server_id)
                        session.add(enabled_mcp_server)
                        await session.commit()
                        return enabled_mcp_server
                    else:
                        raise ValueError("EnabledMCPServer not found")
            except Exception as e:
                await session.rollback()
                raise e

    async def get_enabled_mcp_server(self, user_id, mcp_server_id, session: AsyncSession = None) -> EnabledMCPServer:
        async with self._get_session(session) as session:
            try:
                select_stmt = select(EnabledMCPServer).filter_by(
                    user_id=user_id, mcp_server_id=mcp_server_id
                )
                result = await session.execute(select_stmt)
                return result.scalars().first()
            except Exception as e:
                await session.rollback()
                raise e

    async def get_enabled_mcp_servers(self, user_id: str = None, session: AsyncSession = None) -> List:
        async with self._get_session(session) as session:
            try:
                select_stmt = select(EnabledMCPServer).filter_by(user_id=user_id)
                result = await session.execute(select_stmt)
                # 提取结果时需通过 scalars() 获取所有匹配记录
                enabled_mcp_servers = result.scalars().all()
                return [enabled_mcp_server.mcp_server_id for enabled_mcp_server in enabled_mcp_servers]
            except Exception as e:
                await session.rollback()
                raise e

    async def delete_enabled_mcp_server(self, user_id, mcp_server_id, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                enabled_mcp_server = await self.get_enabled_mcp_server(user_id, mcp_server_id, session)
                await session.delete(enabled_mcp_server)
                await session.commit()
                return enabled_mcp_server
            except Exception as e:
                await session.rollback()
                raise e

    async def enable_agent(self, user_id: str, agent_id: str, enabled: bool, session: AsyncSession = None) -> EnabledAgent:
        async with self._get_session(session) as session:
            try:
                enabled_agent = await self.get_enabled_agent(user_id, agent_id, session)
                if enabled_agent:
                    if enabled:
                        return enabled_agent
                    else:
                        return await self.delete_enabled_agent(user_id, agent_id, session)
                else:
                    if enabled:
                        agent = agent_service.get_agent(agent_id)
                        if not agent["enabled"]:
                            raise ValueError(f"Agent {agent_id} 未启用")
                        enabled_agent = EnabledAgent(user_id=user_id, agent_id=agent_id)
                        session.add(enabled_agent)
                        await session.commit()
                        return enabled_agent
                    else:
                        raise ValueError("EnabledAgent not found")
            except Exception as e:
                await session.rollback()
                raise e

    async def get_enabled_agents(self, user_id: str = None, session: AsyncSession = None) -> List:
        async with self._get_session(session) as session:
            try:
                select_stmt = select(EnabledAgent).filter_by(user_id=user_id)
                result = await session.execute(select_stmt)
                enabled_agents = result.scalars().all()
                return [enabled_agent.agent_id for enabled_agent in enabled_agents]
            except Exception as e:
                await session.rollback()
                raise e

    async def delete_enabled_agent(self, user_id, agent_id, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                enabled_agent = await self.get_enabled_agent(user_id, agent_id, session)
                if enabled_agent is None:
                    raise ValueError("EnabledAgent not found")
                await session.delete(enabled_agent)
                await session.commit()
                return enabled_agent
            except Exception as e:
                await session.rollback()
                raise e

    async def get_enabled_agent(self, user_id, agent_id, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                select_stmt = select(EnabledAgent).filter_by(
                    user_id=user_id, agent_id=agent_id
                )
                result = await session.execute(select_stmt)
                return result.scalars().first()
            except Exception as e:
                await session.rollback()
                raise e


enabled_service = EnabledService()
