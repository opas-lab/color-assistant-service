#!/bin/bash

# 定义日志文件路径
LOG_FILE="logs/app.log"
PID_FILE="logs/app.pid"

touch $LOG_FILE

# 检查 PID 文件是否存在
if [ -f "$PID_FILE" ]; then
    # 读取 PID
    PID=$(cat $PID_FILE)
    # 检查 PID 是否存在
    if kill -0 $PID > /dev/null 2>&1; then
        echo "Service is already running with PID $PID"
        exit 1
    else
        echo "Previous instance with PID $PID is not running, starting new instance"
        rm -f $PID_FILE
    fi
fi

# 启动 uvicorn 并将日志写入 app.log
uvicorn app:app --host 0.0.0.0 --port 5000 --log-level info 2>&1 | tee -a $LOG_FILE &

# 记录 PID
echo $! > $PID_FILE

echo "Service started with PID $!"
