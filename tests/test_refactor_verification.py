# tests/test_refactor_verification.py

import asyncio
import pytest
from unittest.mock import patch, MagicMock, AsyncMock

# 在导入项目代码前，确保根目录在 sys.path 中
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from agents.assistant_agent import AssistantAgent
from config import CFG

# 定义一些测试用的常量
TEST_USER_ID = "test_user_001"
TEST_BASE_URL = "http://localhost:5000"

# --- Fixtures ---

@pytest.fixture
def mock_services():
    """模拟所有外部服务，避免在测试中产生实际的网络调用或数据库操作。"""
    with patch('agents.assistant_agent.user_service') as mock_user, \
         patch('agents.assistant_agent.enabled_service') as mock_enabled, \
         patch('agents.assistant_agent.mcp_server_service'), \
         patch('agents.assistant_agent.data_service'), \
         patch('agents.assistant_agent.friend_service'), \
         patch('services.tool_call_service.tool_call_service.call_tool', new_callable=AsyncMock) as mock_tool_call:
        
        mock_user.get_user.return_value = {"name": "Test User"}
        mock_enabled.get_enabled_mcp_servers.return_value = []
        mock_enabled.get_enabled_agents.return_value = []
        mock_friend_service = MagicMock()
        mock_friend_service.get_friends.return_value.items = []
        
        yield {
            "user": mock_user,
            "enabled": mock_enabled,
            "tool_call": mock_tool_call,
            "friend": mock_friend_service
        }

@pytest.fixture
def agent(mock_services):
    """创建一个被模拟服务包围的 AssistantAgent 实例。"""
    with patch('pathlib.Path.read_text', return_value='[]'), \
         patch('yaml.safe_load', return_value={'system_prompt': '你是{user_name}的个人助理。现在时间是：{formatted_time}。{user_info}{friend_names}'}):
        # 即使没有工具，也要确保agent能被创建
        agent_instance = AssistantAgent(user_id=TEST_USER_ID, base_url=TEST_BASE_URL)
        yield agent_instance


# --- Test Cases ---

def test_agent_creation(agent):
    """测试1: 验证 AssistantAgent 在模拟环境下能否成功实例化。"""
    assert agent is not None
    assert agent.user_id == TEST_USER_ID
    assert agent.graph is not None
    # 在新的 LangGraph 架构中，检查系统提示模板是否包含必要的占位符
    system_template = agent.prompt.messages[0].prompt.template
    assert "{user_name}" in system_template
    assert "{formatted_time}" in system_template

@pytest.mark.asyncio
async def test_simple_agent_run_no_tools(agent):
    """测试2: 验证 Agent 在没有工具的情况下，能否完成一个简单的问答任务。"""
    from langchain_core.messages import HumanMessage
    task = "你好，请问你是谁？"
    
    initial_state = {
        "task": task,
        "messages": [HumanMessage(content=task)],
        "step_counter": 0,
        "user_id": TEST_USER_ID,
        "base_url": TEST_BASE_URL,
        "user_name": "Test User",
        "user_info": "测试用户信息",
        "friend_names": "测试好友",
        "formatted_time": "2024-01-01 12:00:00 周一",
    }
    
    final_state = await agent.graph.ainvoke(initial_state)
    
    final_message = final_state['messages'][-1]
    assert final_message.content is not None
    assert len(final_message.content) > 0
    print(f"\nSimple run test response: {final_message.content}")


@pytest.mark.asyncio
async def test_device_tool_call_mocked(agent, mock_services):
    """测试3: 验证 Agent 能否正确调用一个模拟的设备工具。"""
    from langchain_core.messages import HumanMessage
    mock_tool_schema = [{
        "name": "check_weather",
        "description": "查询天气",
        "inputSchema": {"type": "object", "properties": {"city": {"type": "string"}}}
    }]
    
    from agents.device_mcp_server import DeviceMCPServer
    device_server = DeviceMCPServer(url="device://test/tool", schema=mock_tool_schema, user_id=TEST_USER_ID)
    # We need to re-build the graph with the new tools
    agent.graph = agent._build_graph(device_server.get_tools())
    
    expected_result = {"temperature": "25°C", "condition": "晴朗"}
    mock_services["tool_call"].return_value = expected_result
    
    task = "请帮我查一下北京的天气"
    initial_state = {
        "task": task,
        "messages": [HumanMessage(content=task)],
        "step_counter": 0,
        "user_id": TEST_USER_ID,
        "base_url": TEST_BASE_URL,
        "user_name": "Test User",
        "user_info": "测试用户信息",
        "friend_names": "测试好友",
        "formatted_time": "2024-01-01 12:00:00 周一",
    }
    
    final_state = await agent.graph.ainvoke(initial_state)
    
    mock_services["tool_call"].assert_called_once()
    call_args = mock_services["tool_call"].call_args[0][1]
    assert call_args['name'] == 'check_weather'
    assert 'city' in call_args['arguments']
    
    final_content = final_state['messages'][-1].content
    assert "25°C" in final_content or "晴朗" in final_content
    print(f"\nMocked tool call test response: {final_content}")


@pytest.mark.asyncio
async def test_tool_call_timeout_patch(agent, mock_services):
    """测试4: 验证我们添加的超时补丁是否生效。"""
    from langchain_core.messages import HumanMessage
    mock_tool_schema = [{"name": "long_running_task", "description": "一个耗时很长的任务"}]
    from agents.device_mcp_server import DeviceMCPServer
    device_server = DeviceMCPServer(url="device://test/tool", schema=mock_tool_schema, user_id=TEST_USER_ID)
    # We need to re-build the graph with the new tools
    agent.graph = agent._build_graph(device_server.get_tools())

    TEST_TIMEOUT = 0.1
    # 确保配置对象存在并设置超时
    if hasattr(CFG, 'api') and CFG.api is not None:
        original_timeout = CFG.api.timeout
        CFG.api.timeout = TEST_TIMEOUT
    else:
        # 如果 CFG.api 不存在，我们 mock 它
        from unittest.mock import MagicMock
        CFG.api = MagicMock()
        CFG.api.timeout = TEST_TIMEOUT
        original_timeout = 30
    
    async def long_call(*args, **kwargs):
        await asyncio.sleep(TEST_TIMEOUT + 0.5)
        return {"status": "completed"}
        
    mock_services["tool_call"].side_effect = long_call
    
    task = "请执行那个耗时很长的任务"
    initial_state = {
        "task": task,
        "messages": [HumanMessage(content=task)],
        "step_counter": 0,
        "user_id": TEST_USER_ID,
        "base_url": TEST_BASE_URL,
        "user_name": "Test User",
        "user_info": "测试用户信息",
        "friend_names": "测试好友",
        "formatted_time": "2024-01-01 12:00:00 周一",
    }
    
    with pytest.raises(Exception) as excinfo:
        await agent.graph.ainvoke(initial_state)
    
    assert "timed out" in str(excinfo.value)
    print(f"\nTimeout test successfully caught expected exception: {excinfo.value}")

    # 恢复原始超时设置
    if hasattr(CFG, 'api') and CFG.api is not None:
        CFG.api.timeout = original_timeout
