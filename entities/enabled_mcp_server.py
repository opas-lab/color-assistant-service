from entities.base_model import BaseModel
from entities.database import Base
from sqlalchemy import Column, Integer, String


class EnabledMCPServer(Base, BaseModel):
    __tablename__ = "enabled_mcp_server"

    user_id = Column(String(255), primary_key=True)
    mcp_server_id = Column(Integer, primary_key=True)
