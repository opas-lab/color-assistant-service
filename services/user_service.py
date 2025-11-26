from config import CFG
from fastapi_pagination import Page
from http import HTTPStatus
from services.base_http_service import BaseHttpService


class UserService(BaseHttpService):
    def get_users(
        self,
        page_num: int = 1,
        page_size: int = 10,
    ) -> Page:
        params = {
            "page_num": page_num,
            "page_size": page_size,
        }
        response = self.session.get(url=f"{CFG.store.api_base}/api/v1/users", params=params)
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return Page(**(response["data"]))

    def get_user(self, id) -> dict:
        response = self.session.get(
            url=f"{CFG.store.api_base}/api/v1/users/{id}",
        )
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return response["data"]

    def update_user(
        self,
        id: str,
        name: str,
    ) -> dict:
        response = self.session.put(
            url=f"{CFG.store.api_base}/api/v1/users/{id}",
            data={"name": name},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return response["data"]


user_service = UserService()
