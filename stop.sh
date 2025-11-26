#!/bin/bash

# 查询占用端口的进程并终止
port=5000
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    pid=$(lsof -i :$port -t)
    if [ -n "$pid" ]; then
        echo "Killing process $pid on port $port..."
        kill -9 $pid
    else
        echo "No process found on port $port."
    fi
elif [[ "$OSTYPE" == "cygwin" || "$OSTYPE" == "msys" || "$OSTYPE" == "win32" ]]; then
    # 在 Git Bash 中使用 awk 时，变量 $5 需要用单引号括起来，以避免被 shell 解释。
    # 此外，awk 的字段分隔符默认是空格或制表符，但在 netstat 的输出中，字段之间可能包含多个空格，这可能导致 awk 无法正确解析字段。
    # 为了确保 awk 能够正确解析字段，可以使用 awk 的 -F 选项来指定字段分隔符。
    pid=$(netstat -ano | findstr ":$port" | findstr "LISTENING" | awk -F '[ ]+' '{print $6}')
    if [ -n "$pid" ]; then
        echo "Killing process $pid on port $port..."
        taskkill //PID $pid //F
    else
        echo "No process found on port $port."
    fi
else
    echo "Unsupported OS: $OSTYPE"
    exit 1
fi
