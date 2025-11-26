from requests import Session
from requests.adapters import HTTPAdapter
from core import Singleton 

class BaseHttpService(metaclass=Singleton):
    def __init__(self):
        # 1. 初始化全局Session
        self.session = Session()
        # 2. 配置HTTPS连接池（HTTP同理，可加可不加，看你是否用HTTP）
        self.session.mount(
            "https://",
            HTTPAdapter(
                pool_connections=30,    # 连接池总连接数（默认10，无需改）
                pool_maxsize=100,       # 每个主机最大连接数（压测可提至50-200）
                max_retries=3,          # 重试3次，避免偶发网络波动
                pool_block=False        # 连接池满时不阻塞，临时新建连接
            )
        )
