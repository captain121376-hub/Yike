# 译刻 Yike

**一刻即译。** macOS 菜单栏划词翻译工具。选中文字，双击 Ctrl，即可在选区附近查看中英翻译。

## 下载安装

从 [Releases](https://github.com/captain121376-hub/Yike/releases/latest) 下载 `Yike-1.2.0-macos.zip` 或 `Yike-1.2.0.dmg`，解压后将 `Yike.app` 拖入“应用程序”。首次打开若被 Gatekeeper 拦截，在“系统设置 → 隐私与安全性”中允许，或右键应用选择“打开”。安装包使用开发证书签名，未做 Apple 公证。

## 功能

- 黑白极简界面，独立主窗口与三项设置导航；设计稿位于 `design/`。
- 弹窗显示原文与译文，支持选中复制、⌘C、⌘A、朗读原文、拖动和固定。
- 默认 DeepSeek：`https://api.deepseek.com` / `deepseek-flash`，关闭思考模式。
- 支持自定义 OpenAI 兼容 Chat Completions 接口。
- 主窗口与浮窗可选择中、英、日、韩、法、德、西班牙、俄、葡萄牙语，支持自动识别与 ⇄ 交换语言/成功译文。
- 输入区无灰底、淡灰细边框，支持上下拖动分区；无常驻滚动条，触控板和滚轮仍可滚动。
- 设置包含通用、快捷键、模型；支持跟随系统、浅色、深色。Dock 点击恢复主窗口，⌘, 打开设置，关闭窗口继续后台监听。
- 可在通用页选择登录时启动；默认不自动注册启动项。

## 运行

仅支持 macOS。需要 Python 3.11+（含 Tkinter），以及可用的网络和模型 API Key。打包环境还需与 Python 版本兼容的 py2app。

双击 `start.command`，或执行：

```sh
python3 -m venv .venv-mac
.venv-mac/bin/python -m pip install -r requirements.txt
.venv-mac/bin/python translator.py
```

未配置密钥时，首次启动打开设置 → 模型页；输入密钥并就地保存。已配置后启动保持后台待命，点击 Dock 或菜单“打开译刻”进入主窗口。菜单栏“设置…”随时可修改。需在系统设置 → 隐私与安全性 → 辅助功能中授予运行程序权限（源码模式通常是终端/Python，打包后是译刻）。普通翻译不需要屏幕录制权限。

## 配置与隐私

源码运行时配置保存在项目的 `translator_config.ini`；打包后沿用 `~/Library/Application Support/DoubleCtrlTranslator/translator_config.ini`，以兼容旧安装。默认服务商标记为 `defaults_version = 2`。旧智谱配置会保留旧接口和模型，切换到 DeepSeek 时请换用对应密钥。

API Key 保存到 macOS 登录钥匙串（service: com.doublectrl.translator）。检测到旧明文配置时，先写入钥匙串并回读验证，再原子更新配置移除旧值；失败保留旧文件并显示错误。翻译会将选中文字发送到所配置的模型服务；朗读通过 edge-tts 发送原文至 Microsoft 在线语音服务。不记录选中文字，不截屏。不要共享实际配置或已配置的整个运行目录。

选区读取优先定位鼠标选区控件，再尝试键盘焦点；支持辅助功能选中文字、原生范围及浏览器文本标记范围，不模拟复制、不改动剪贴板。安全输入开启时仅允许可确认的只读正文，密码框始终拒绝；未提供选区接口的应用请手动粘贴到主窗口。Codex 回复正文已通过实际选字翻译验证。后触发的请求使旧结果失效；关闭浮窗后不接受迟到结果。取消仅停止显示结果，已发出的 HTTP 请求按 30 秒超时结束。

## 开发与打包

```sh
.venv-mac/bin/python -m unittest discover -s tests -v
.venv-mac/bin/python -m pip check
.venv-mac/bin/python -m pip install -r requirements-dev.txt
./build-mac.sh
```

`translator.py`：配置、macOS 系统集成、翻译请求、快捷键与弹窗。`yike_ui.py`：侧栏设置页。`yike_widgets.py`：统一按钮与绘制工具。`yike_theme.py`：单色品牌与旧配置解析。`assets/`：SVG、PNG、ICNS 图标。

构建产物为 `releases/macos/Yike.app` 和 `Yike.dmg`。构建优先使用本机唯一有效的开发签名证书，也可设置 `YIKE_CODESIGN_IDENTITY` 指定身份；无唯一证书时回退 ad-hoc。同一有效开发证书有助于更新后保持系统授权。开发签名与 ad-hoc 均不等于 Apple 公证；对外分发前需自行安排签名、公证及目标机器测试。不要携带真实配置文件。安装后可在通用页开启登录启动；旧 LaunchAgent 标识保留，以避免重复启动。

## 限制

V1.1 实机验收仍有部分项目为 BLOCKED，记录见 [docs/yike-v1.1-acceptance.md](docs/yike-v1.1-acceptance.md)；发布包未做 Apple 公证。

适合短句和段落，请求输出上限为 512 tokens；长译文可滚动。默认自动匹配时，中文译为英文、其他语言译为中文；也可显式选择语言，无 OCR。鼠标拖选后优先在选区附近显示；键盘选区回退到鼠标附近。辅助功能权限、目标应用的辅助功能选区支持、真实网络翻译和语音播放需要实机验证。仅使用 Tkinter，未迁移到 SwiftUI/AppKit 原生控件。

项目采用 MIT License，第三方组件和在线服务遵循各自条款。参见 [CONTRIBUTING.md](CONTRIBUTING.md)。
