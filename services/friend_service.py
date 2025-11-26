from config import CFG
from fastapi_pagination import Page
from http import HTTPStatus
from services.base_http_service import BaseHttpService


class FriendService(BaseHttpService):
    def get_friends(
        self,
        user_id: str = None,
        page_num: int = 1,
        page_size: int = 10,
    ) -> Page:
        params = {
            "user_id": user_id,
            "page_num": page_num,
            "page_size": page_size,
        }
        response = self.session.get(
            url=f"{CFG.social.api_base}/api/v1/users/{user_id}/friends", params=params
        )
        response.raise_for_status()
        response = response.json()
        if response["code"] != HTTPStatus.OK:
            raise RuntimeError(response["message"])

        return Page(**(response["data"]))


friend_service = FriendService()
