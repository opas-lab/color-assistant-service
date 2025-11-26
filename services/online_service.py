from config import CFG
from http import HTTPStatus
from services.base_http_service import BaseHttpService


class OnlineService(BaseHttpService):
    def online_user(
        self,
        user_id: str,
    ) -> dict:
        url = f"{CFG.social.api_base}/api/v1/users/{user_id}/online"
        response = self.session.post(
            url=url,
        )
        response.raise_for_status()
        response_data = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])
        return response_data["data"]

    def offline_user(
        self,
        user_id: str,
    ) -> dict:
        url = f"{CFG.social.api_base}/api/v1/users/{user_id}/offline"
        response = self.session.post(
            url=url,
        )
        response.raise_for_status()
        response_data = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])
        return response_data["data"]


online_service = OnlineService()
