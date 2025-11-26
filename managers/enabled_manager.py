from http import HTTPStatus
from core import Response, Singleton
from services import enabled_service


class EnabledManager(metaclass=Singleton):
    # Singleton class to manage enabling mcp servers and agents
    async def enable_mcp_server(self, user_id, mcp_server_id, enabled, session):
        try:
            enabled_mcp_server = (await enabled_service.enable_mcp_server(user_id, mcp_server_id, enabled, session)).to_dict()
            return Response(data=enabled_mcp_server)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))

    async def get_enabled_mcp_servers(self, user_id: str, session):
        try:
            enabled_mcp_servers = await enabled_service.get_enabled_mcp_servers(user_id, session)
            return Response(data=enabled_mcp_servers)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))

    async def enable_agent(self, user_id, agent_id, enabled, session):
        try:
            enabled_agent = (await enabled_service.enable_agent(user_id, agent_id, enabled, session)).to_dict()
            return Response(data=enabled_agent)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))

    async def get_enabled_agents(self, user_id: str, session):
        try:
            enabled_agents = await enabled_service.get_enabled_agents(user_id, session)
            return Response(data=enabled_agents)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))


enabled_manager = EnabledManager()
