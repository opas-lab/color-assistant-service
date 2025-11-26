
class BaseModel:
    def to_dict(self):
        """将模型实例转换为字典"""
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}
