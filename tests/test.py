from json_repair import loads as json_repair_loads

s='[\n    {\n        "name": "final_answer",\n        "arguments": {\n            "answer": "未找到名为 "小明" 的好友，请添加好友后重试。"\n        }\n    }\n]'

print(json_repair_loads(s))

