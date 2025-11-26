from entities.base_model import BaseModel
from entities.database import Base
from sqlalchemy import Column, Integer, String


class EnabledAgent(Base, BaseModel):
    __tablename__ = "enabled_agent"

    user_id = Column(String(255), primary_key=True)
    agent_id = Column(Integer, primary_key=True)
