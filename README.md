# 译刻 Yike

**一刻即译。** macOS 菜单栏划词翻译工具。选中文字，双击 Ctrl，即可在选区附近查看中英翻译。

## 功能

- 黑白极简界面，侧栏设置，分组表单；设计稿位于 `design/`。
- 弹窗显示原文与译文，支持选中复制、⌘C、⌘A、朗读原文、拖动和固定。
- 默认 DeepSeek：`https://api.deepseek.com` / `deepseek-flash`，关闭思考模式。
- 支持自定义 OpenAI 兼容 Chat Completions 接口。
- 侧栏包含通用、模型服务、外观、快捷键与关于。仅保留极简外观。
- 可在通用页选择登录时启动；默认不自动注册启动项。

## 运行

仅支持 macOS。需要 Python 3.11+（含 Tkinter），以及可用的网络和模型 API Key。打包环境还需与 Python 版本兼容的 py2app。

双击 `start.command`，或执行：

```sh
python3 -m venv .venv-mac
.venv-mac/bin/python -m pip install -r requirements.txt
.venv-mac/bin/python translator.py
```

首次启动在模型服务页输入密钥并保存。菜单栏“设置…”随时可修改。需在系统设置 → 隐私与安全性 → 辅助功能中授予运行程序权限（源码模式通常是终端/Python，打包后是译刻）。普通翻译不需要屏幕录制权限。

## 配置与隐私

源码运行时配置保存在项目的 `translator_config.ini`；打包后沿用 `~/Library/Application Support/DoubleCtrlTranslator/translator_config.ini`，以兼容旧安装。默认服务商标记为 `defaults_version = 2`。旧智谱配置会保留旧接口和模型，切换到 DeepSeek 时请换用对应密钥。

API Key 明文保存在本机。翻译会将选中文字发送到所配置的模型服务；朗读通过 edge-tts 发送原文至 Microsoft 在线语音服务。不记录选中文字，不截屏。不要共享实际配置或已配置的整个运行目录。

读取选中文字依赖模拟 ⌘C，会临时使用剪贴板并尝试恢复原来的文本；图片和富文本不保证恢复。键盘监听仅用于识别双击手势。快速重复触发时仅执行一个请求，避免剪贴板和结果相互覆盖。

## 开发与打包

```sh
.venv-mac/bin/python -m unittest discover -s tests -v
.venv-mac/bin/python -m pip check
.venv-mac/bin/python -m pip install -r requirements-dev.txt
./build-mac.sh
```

`translator.py`：配置、macOS 系统集成、翻译请求、快捷键与弹窗。`yike_ui.py`：侧栏设置页。`yike_widgets.py`：统一按钮与绘制工具。`yike_theme.py`：单色品牌与旧配置解析。`assets/`：SVG、PNG、ICNS 图标。

构建产物为 `releases/macos/Yike.app` 和 `Yike.dmg`。本机 ad-hoc 签名不等于 Apple 公证；对外分发前需自行安排签名、公证及目标机器测试。不要携带真实配置文件。安装后可在通用页开启登录启动；旧 LaunchAgent 标识保留，以避免重复启动。

## 限制

适合短句和段落，请求输出上限为 512 tokens；长译文可滚动。中英方向由简单汉字规则判断，无 OCR。鼠标拖选后优先在选区附近显示；键盘选区回退到鼠标附近。辅助功能权限、目标应用的复制行为、真实网络翻译和语音播放需要实机验证。仅使用 Tkinter，未迁移到 SwiftUI/AppKit 原生控件。

项目采用 MIT License，第三方组件和在线服务遵循各自条款。参见 [CONTRIBUTING.md](CONTRIBUTING.md)。
