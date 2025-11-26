from entities import UserData
from enum import Enum
from services.base_service import BaseService
from services.user_service import user_service
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified


class DataService(BaseService):
    async def update_user_data(self, user_id, data, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                serializable_data = self._convert_to_json_serializable(data)
                # Check if the user data is already existing
                user_data = await self.get_user_data(user_id, session)
                if not user_data:
                    user_data = UserData(user_id=user_id, data=serializable_data)
                    session.add(user_data)  # 操作内存，不需要加await
                else:
                    user_data.data = serializable_data
                    await session.merge(user_data)  # 直接和数据库交互，需要加await
                await session.commit()
                for item in serializable_data:
                    if item.get("type") == "个人信息":
                        for data_item in item.get("data", []):
                            if data_item.get("key") == "姓名":
                                user_service.update_user(user_id, data_item.get("value"))
                                break
                    else:
                        continue
                    break
                return user_data
            except Exception as e:
                await session.rollback()
                raise e

    async def get_user_data(self, user_id, session: AsyncSession = None) -> UserData:
        async with self._get_session(session) as session:
            try:
                select_stmt = select(UserData).filter_by(user_id=user_id)
                result = await session.execute(select_stmt)
                user_data = result.scalars().first()
                return user_data or UserData(user_id=user_id, data=[])
            except Exception as e:
                await session.rollback()
                raise e

    async def delete_user_data(self, user_id, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                user_data = await self.get_user_data(user_id, session)
                if not user_data:
                    return None

                # If the user data is existing, delete the record
                await session.delete(user_data)
                await session.commit()
            except Exception as e:
                await session.rollback()
                raise e

    async def enable_user_data(self, user_id, data_type, enabled, session: AsyncSession = None):
        async with self._get_session(session) as session:
            try:
                user_data = await self.get_user_data(user_id, session)
                if not user_data:
                    return None
                # Update enabled status of data type
                if data_type not in user_data.data:
                    return None
                user_data.data[data_type]["enabled"] = enabled
                flag_modified(user_data, "data")
                await session.merge(user_data)
                await session.commit()
                return user_data
            except Exception as e:
                await session.rollback()
                raise e
    
    def _convert_to_json_serializable(self, data):
        if data is None:
            return ""

        if isinstance(data, Enum):
            return data.value

        if isinstance(data, (list, tuple)):
            processed_list = []
            for item in data:
                processed_item = self._convert_to_json_serializable(item)
                processed_list.append(processed_item)
            return processed_list

        if isinstance(data, dict):
            processed_dict = {}
            for key, value in data.items():
                processed_dict[key] = self._convert_to_json_serializable(value)
            return processed_dict

        return data


data_service = DataService()
