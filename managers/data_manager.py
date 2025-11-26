from http import HTTPStatus
from core import Response
from services import data_service


class DataManager:
    # Singleton class to manage user data
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(DataManager, cls).__new__(cls, *args, **kwargs)
        return cls._instance

    def __init__(self):
        pass

    async def update_user_data(self, user_id, data, session):
        try:
            user_data = (await data_service.update_user_data(user_id, data, session)).to_dict()
            return Response(data=user_data)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))

    async def get_user_data(self, user_id, session):
        try:
            user_data = (await data_service.get_user_data(user_id, session)).to_dict()
            return Response(data=user_data)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))

    async def enable_user_data(self, user_id, data_type, enabled, session):
        try:
            user_data = (await data_service.enable_user_data(user_id, data_type, enabled, session)).to_dict()
            return Response(data=user_data)
        except ValueError as e:
            return Response(code=HTTPStatus.BAD_REQUEST, message=str(e))
        except Exception as e:
            return Response(code=HTTPStatus.INTERNAL_SERVER_ERROR, message=str(e))


data_manager = DataManager()
