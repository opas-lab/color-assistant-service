from agents.a2a_agent import A2AAgent
from typing import Dict, Optional, Type
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
from core import async_run

AGENT_CALLED_FROM_FRIENDS = "/FromFriend:"


class ContactFriendsInputs(BaseModel):
    name: str = Field(description="用户名，可以为好友的备注名或真实姓名")
    query: str = Field(description="向好友智能体查询的问题，通过对话的形式发送请求，表明自己是谁（我是xxx），并表明需求（e.g. 想查询你主人XX号是否有空，并跟你的主人预定日程），避免模糊不清。涉及到的好友名请用真实姓名，不要用备注名")


class ContactFriendsWithAssistants(BaseTool):
    name: str = "contact_friends_with_assistants"
    description: str = "调用好友智能体的工具，如果你添加了该好友的智能体，可通过好友智能体完成涉及该同名好友相关的任务。"
    args_schema: Type[BaseModel] = ContactFriendsInputs

    friends: Optional[Dict[str, A2AAgent]] = None
    notes: Optional[Dict[str, str]] = None
    real_names: Optional[Dict[str, str]] = None

    def set_friends(self, friends: Dict[str, A2AAgent], notes: Optional[Dict[str, str]], real_names: Optional[Dict[str, str]] = None):
        """设置好友列表"""
        self.friends = friends
        self.notes = notes
        self.real_names = real_names

    def _find_friend_by_name(self, name: str) -> Dict[str, Dict[str, str]]:
        """根据名字查找好友agent"""
        # This logic remains the same
        friends = {}
        for id in self.notes:
            if self.notes[id].lower() == name.lower():
                friends[id] = {"id":id, "备注":self.notes[id], "真实姓名": self.real_names[id]}

        for id in self.real_names:
            if self.real_names[id].lower() == name.lower(): 
                friends[id] = {"id":id, "备注":self.notes[id], "真实姓名": self.real_names[id]}
        #模糊匹配
        if not self.friends:
            for id in self.notes:
                if name.lower() in self.notes[id].lower():
                    friends[id] = {"id":id, "备注":self.notes[id], "真实姓名": self.real_names[id]}
            for id in self.real_names: 
                if name.lower() in self.real_names[id].lower(): 
                    friends[id] = {"id":id, "备注":self.notes[id], "真实姓名": self.real_names[id]}

        return friends
    
    def _run(self, name: str, query: str) -> str:
        return async_run(self._arun(name, query))

    async def _arun(self, name: str, query: str) -> str:
        """Use the tool."""
        try:
            # 查找好友agent实例
            friends = self._find_friend_by_name(name)
            if not friends:
                available_friends = list(self.friends.keys())
                return f"未找到名为 '{name}' 的好友, 请添加好友后重试。可用的好友列表: {', '.join(available_friends)}"
            
            # 直接调用好友agent的forward方法
            if len(friends) > 1:
                return f"找到多个名为 '{name}' 的好友, 具体信息如下: \n{friends}\n请选择一个好友并重新尝试。"
            
            friends = list(friends.values())
            friend_agent = self.friends[friends[0]["id"]]
            query = query.replace(friends[0]["备注"], "你的主人")
            query = query.replace(friends[0]["备注"].lower(), "你的主人")
            query = query.replace(name, "你的主人")
            query = query.replace(friends[0]["真实姓名"], "你的主人")
            query = query.replace(friends[0]["真实姓名"].lower(), "你的主人")
            print(f"正在向好友 '{name}' 的助手发送查询，好友信息：{friends}: {query}")
            
            # This part needs to be adapted once A2AAgent is refactored
            # For now, let's assume it has a .run() method that takes the task
            response = await friend_agent._arun(task=f"{AGENT_CALLED_FROM_FRIENDS}{query}")
            
            return f"来自 {name} 的助手的回复:\n <response_start> {response} </response_end>"
            
        except Exception as e:
            return f"联系好友 '{name}' 的助手时发生错误: {str(e)}"
