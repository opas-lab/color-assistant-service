import re
from typing import Type, Callable, Optional
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field, ConfigDict
from core import async_run
import json
def is_all_digits(phone_number):
    # This function remains the same
    pattern = r'^\d+$'
    return bool(re.match(pattern, phone_number))


class EmergencyCallInputs(BaseModel):
    name: str = Field(description="联系人名称，如家庭医生，紧急联系人")
    content: str = Field(description="拨打电话时的紧急内容描述，描述用户当前的现状，如果用户未提供，则采用默认值：用户xx紧急求救")
    owner_info: str = Field(description="机主信息，包括姓名、过往病史、近期行为、当前症状及体征、年龄性别等信息，用于在通话时向对方介绍用户状态，如果未能获取，则采用默认值：酷助理")


class EmergencyCall(BaseTool):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    name: str = "emergency_call"
    description: str = "紧急呼叫工具，用于在紧急情况下向家庭医生或紧急联系人拨打求救电话。"
    args_schema: Type[BaseModel] = EmergencyCallInputs

    system_make_phone_call_func: BaseTool
    system_query_contacts_func: BaseTool
    system_get_current_location_func: Optional[BaseTool] = None

    def _run(self, name: str, content: str, owner_info: str) -> str:
        return async_run(self._arun(name, content, owner_info))

    async def _arun(self, name: str, content: str, owner_info: str) -> str:
        """Use the tool."""
        try:
            # Use invoke method instead of direct call for LangChain tools
            phone_number_result = await self.system_query_contacts_func.ainvoke({"query": name})
            # Assuming the result might be a string like "name, 1234567890"
            phone_number_result = json.loads(phone_number_result)
            phone_number = ""
            if 'result' in phone_number_result:
                if "content" in phone_number_result["result"] and phone_number_result["result"]["content"]:
                    phone_number = phone_number_result["result"]["content"][0]["text"].split(',')[1].strip()
            
            if not phone_number or not is_all_digits(phone_number):
                return f"未找到{name}手机号码，请检查联系人列表。"
            
            if self.system_get_current_location_func:
                location = await self.system_get_current_location_func.ainvoke({})
                location = json.loads(location)
                location = location.get("result", {}).get("content", [{}])[0].get("text", "")
                owner_info += f"，当前位置：{location}"

            result = await self.system_make_phone_call_func.ainvoke({
                "name": name,
                "phoneNumber": phone_number,
                "content": content,
                "owner_info": {"info": owner_info, "emergency": True}
            })

            return f"紧急呼叫已发起：{result}"

        except Exception as e:
            return f"紧急呼叫失败：{str(e)}"