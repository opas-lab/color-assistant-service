from entities.base_model import BaseModel
from entities.database import Base
from sqlalchemy import Column, String


class TaskCancel(Base, BaseModel):
    __tablename__ = "task_cancel"

    task_id = Column(String(64), primary_key=True)
    server_ip = Column(String(32), nullable=False)
