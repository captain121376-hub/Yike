#!/usr/bin/env bash
set -euo pipefail

# macOS 启动脚本：创建虚拟环境（如缺失）并运行翻译工具。
# 双击本文件即可在「终端」中启动；首次运行会安装依赖。

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 需要带 Tkinter 的 Python 3.11+。系统自带 python3 通常已包含；
# 若报 "No module named tkinter"，请改为 Homebrew/Framework 版 Python 路径。
PYTHON="${PYTHON:-python3}"

VENV="$SCRIPT_DIR/.venv-mac"

if [ ! -x "$VENV/bin/python" ]; then
    echo "创建虚拟环境 $VENV ..."
    "$PYTHON" -m venv "$VENV"
    "$VENV/bin/python" -m pip install --upgrade pip
    "$VENV/bin/python" -m pip install -r requirements.txt
fi

exec "$VENV/bin/python" "$SCRIPT_DIR/translator.py"
