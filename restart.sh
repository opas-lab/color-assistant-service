#!/bin/bash

# 先调用 stop.sh 终止进程
bash stop.sh

# 启动 app 并将日志写入 app.log
# 定义日志文件路径
LOG_FILE="logs/app.log"
python app.py 2>&1 | tee -a $LOG_FILE &

echo "The service has been started successfully."
