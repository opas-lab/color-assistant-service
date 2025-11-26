from http import HTTPStatus
from typing import Dict, List, Optional, Union
from pydantic import BaseModel


class Response(BaseModel):
    code: int = HTTPStatus.OK
    message: str = HTTPStatus.OK.phrase
    data: Optional[Union[Dict, List]] = None  # 支持单个Dict或Dict列表
