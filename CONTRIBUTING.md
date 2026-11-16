# Contributing

译刻仅支持 macOS，使用 Python 3.11+ 和 Tkinter。运行 `start.command` 或按 README 创建 `.venv-mac`，安装 `requirements.txt`。

提交前执行：

```sh
.venv-mac/bin/python -m unittest discover -s tests -v
.venv-mac/bin/python -m pip check
```

修改打包配置后检查 `build-mac.sh`。界面改动提供实际截图，并手动检查划词、弹窗、菜单栏和朗读。测试使用临时配置和模拟请求，不访问真实翻译接口或注册真实登录启动项。

说明 macOS 与 Python 版本、复现步骤及验证结果。不要提交真实配置、密钥、选中文字、虚拟环境、构建输出或私人日志。提交前检查 `git diff --cached`。不自动提交、推送或发布。
