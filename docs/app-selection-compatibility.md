# App 选区兼容修复（2026-11-18）

用户报告 Codex 内无法读取选中文字。基线 main 0f95818，开始时已有未提交的界面/测试修改，保留并保存本地差异快照 artifacts/verification/before-app-selection.patch；本轮分支 fix/app-selection-compatibility。未提交或推送。

## 已确认的源码限制

旧 selected_text 只读取来源应用 AXFocusedUIElement 的 AXSelectedText，不支持原生范围、浏览器 TextMarker 范围和焦点内联子元素的父编辑器。Codex 运行实例 bundle_id 为 com.openai.codex，路径 /Applications/ChatGPT.app；探测时焦点节点曾不可用，后续再次查询可见。不能据此断言具体选择控件一定提供某个接口。

## 修改

新增 yike_selection.py：保留权限、Secure Event Input 检查；识别 AXSecureTextField 后直接拒绝。尝试 App 允许设置的辅助功能属性（不是修改系统权限）；对焦点节点延迟出现进行最多3次40ms重试。

依次尝试 AXSelectedText、AXSelectedTextRange + AXStringForRange、AXSelectedTextMarkerRange + AXStringForTextMarkerRange。焦点子元素不提供选区时，只向上检查同一 PID 的最多6层，不扫描整棵树、不读全文 AXValue；各消息120ms、整体预算650ms，外层原有800ms截止机制保留。

没有模拟 Cmd+C、没有改写剪贴板、没有启用 OCR。图片里的文字和不提供以上接口的控件仍可能无法读取，会明确提示粘贴到主窗，不宣称所有 App 已兼容。

## 验证

- PASS：54 项 unittest（4.197s），新增原生范围、TextMarker 范围、父编辑器、密码拒绝、仅可写属性启用、禁止全文 AXValue 回归。测试用替身，不读取真实聊天。
- PASS：pip check、git diff --check、实际 .app/DMG 构建、开发签名校验及安装位置菜单/窗口冒烟。
- 已安装 /Applications/Yike.app，前版备份 releases/macos/Yike-before-app-selection.app。
- 实机 Codex 选区读取尚待用户确认。探测只输出接口状态与字符数，未输出聊天原文或调用翻译 API。

## 安全输入误拦的真实证据与修正

用户复测显示“安全输入已开启”，未进入读取逻辑。实测 Carbon 默认返回1，显式 c_bool 后仍为 True，因此不是 ABI 误读。系统安全输入持有 PID 查询对应 Google Chrome，不能据此把 Codex 的回复正文认定成密码框。Apple TN2150 说明安全事件输入是全局键盘事件保护，后台持有者也可影响其他进程：https://developer.apple.com/library/archive/technotes/tn2150/_index.html 。没有调用 DisableSecureEventInput，没有修改 Chrome 或系统权限。

修正为仍查询安全输入（显式 bool ABI），但开启时只允许确认的只读正文选区：AXStaticText、AXWebArea，或 AXTextArea 明确不可编辑/AXValue 明确不可写。Codex 实测角色为 AXTextArea，AXEditable 不提供，而 AXValue 的 IsAttributeSettable 返回(0, False)。无法确认只读、普通编辑框和密码框继续阻断；每个焦点/父级仍检查 AXSecureTextField。

PASS：55 项 unittest（2.860s），包含安全输入下只读范围允许、编辑框拒绝；构建、签名及安装位置冒烟通过。新版已安装并后台运行。正在等待用户再次实际选择 Codex 回复正文验证，尚未报告真实翻译通过。

## 键盘焦点与鼠标正文选区不一致

用户复测仍收到安全输入提示。已确认仅有一份运行实例，包内含最新 readonly 判断，不是旧包残留。Codex 可以在正文拖选时仍让键盘焦点停留在另一控件；仅沿焦点查找不足。

新增以近期拖拽选区中心（无拖拽记录时用指针位置）调用 AXUIElementCopyElementAtPosition，验证命中元素属于来源 PID，先从命中控件及同 PID 父层查选区，再尝试焦点控件。安全输入开启时仍仅限确认的只读节点；密码节点立即拒绝，不修改系统安全保护，不读全文或剪贴板。失败日志只记录控件 role 类型与安全输入布尔值，不记录文字/范围值/密钥。

PASS：56 项 unittest（3.145s），新增“焦点composer为AXTextField、鼠标命中readonly回复正文”回归；实际构建、签名与安装位置冒烟通过。已安装并后台启动等待 Codex 选区实测，尚未确认真实通过。

## 最终实机确认

2026-11-18，用户在 Codex 回复正文拖选文字、指针停在选区附近并双击 Ctrl 后反馈“成功读取并翻译”。本场景 PASS：按鼠标命中控件读取补足了单纯焦点路径。此结果不扩大为图片/OCR、密码框或所有 App 兼容性通过。系统安全输入保护、只读范围检查和剪贴板不改写保持。
