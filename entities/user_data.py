from entities.base_model import BaseModel
from entities.database import Base
from sqlalchemy import Column, JSON, String


class UserData(Base, BaseModel):
    __tablename__ = "user_data"

    user_id = Column(String(255), primary_key=True)
    data = Column(JSON, nullable=False)
