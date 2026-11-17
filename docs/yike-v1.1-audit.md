# Yike V1.1 源码审计

审计基线：main，db5755521799fac418d9d911eb2c84f2914bc41d；仅未跟踪的用户文件 yike-macos-ux-spec-v1.1.md。修复分支 fix/yike-v1.1-window-experience。请求中的 /Users/otp/翻译/double-ctrl-translator 不存在，实际目录 /Users/tian/Ryan/yike-译刻。规范附件是目标要求，不是已验证根因。

框架：Python 3.11+、Tkinter、PyObjC、pynput、pystray；requests HTTP；py2app 打包（setup.py/build-mac.sh）。未发现 entitlements 文件；无 Electron/Tauri/SwiftUI。测试为 unittest；无 lint/typecheck 配置。

## 已证实的代码缺陷

- 热键链：main → pynkb.Listener → on_key_press/on_key_release → translation_worker → 模拟 Cmd+C → translate/request_translation → _ui_queue → PopupManager._poll/_show/_set_result。基线 worker 空选区直接 return；loading 在复制完成后才排队。没有权限状态提示。_translation_lock 将新触发全部丢弃到旧网络完成。队列无请求 ID。
- 选区链：resolve_selection_bounds 只利用鼠标拖选位置；get_selection_bounds 返回 None。worker 清空剪贴板且只备份 pyperclip 纯文本，原来是空或富文本时无法正确恢复；无安全输入检查。日志虽不含选中文字，但不应新增敏感请求/异常内容。
- 修饰键：基线使用 pynput 而非普通 Tk keydown，不能推断它未处理 flagsChanged。必须检查安装版本 Darwin 实现；实际 TCC、全局/本地覆盖、事件重复待实机验证。基线未跟踪先按住的其他修饰键，存在组合键误触发可能。
- Dock 链：setup.py plist LSUIElement=True；main root.withdraw()；没有主窗口类或 reopen 回调。setup_tray 只调起设置。缺少 Key 时以阻塞设置循环阻止启动监听。以上足以解释产品没有主窗口的行为，具体机器的 Dock 点击现象尚未实机复现。
- 设置链：SettingsWindow.navigate 五项导航、804×558、固定 place 坐标、各页底部取消/保存；appearance 有演示文案；save_preferences/save_api_settings 将 api_key 明文写入 INI；test 使用真实请求但吞掉分类错误。
- 请求：DeepSeek 默认 deepseek-flash，已正确发送 thinking.type=disabled，保留。translate 将原始异常拼入界面，应改为脱敏分类错误。

## 待实机验证

权限拒绝/重新授权、Secure Input、焦点与跨应用 AX 支持、Dock 与 Tk/pystray delegate 交互、Space/多屏缩放、真实 API、原生 Keychain 授权均不能仅靠 mock 宣称解决。详见验收矩阵。

## 实施与复核

- 保留 Tkinter/PyObjC 框架。新增 yike_gesture.DoubleTap，单调时钟、完整两次按下/松开、按键集合检查组合键；安装版本 pynput/keyboard/_darwin.py:240 明确包含 kCGEventFlagsChanged，279 起派发修饰键状态，未重复增加第二套监听。
- translation_worker 在 AX 读取之前排队 begin；selected_text 捕获来源 PID，不激活来源或译刻，不再模拟 Cmd+C。检测 Carbon Secure Event Input 和 AXSecureTextField；不支持 AX 时明确提示主窗口输入，主动放弃剪贴板回退以保证富文本安全。
- PopupManager 队列带 request_id；过期响应、关闭后的响应被丢弃。loading/错误显示，400pt 起始宽度、动态高度、屏幕可用区域避让；设置入口、固定、复制、Esc 与外部点击保留。Tk help/noActivates 尽量避免抢焦点，实际 App/Space 行为待实机验证。
- Application + MainWindow 分离主窗与设置；regular activation policy、LSUIElement=False、Tk ReopenApplication、native app menu、⌘, / ⌘W、关闭主窗仅 withdraw。Cocoa 菜单动作经队列回 Tk，不在原生回调中直接操作 Tk。
- InputService 每两秒检查 AX 授权并重建监听器；未授权显示指引。不修改系统权限和签名权限规则。
- 设置改为原生 ttk 控件与动态布局，三项导航，取消固定保存底栏；普通开关立即保存，Key 单独保存并验证。浅/深色单色 token；每 1.5 秒跟随系统更新。
- yike_security 使用 Security SecItem API，密钥不经命令行、不进入 INI；写入后回读一致才更新配置。旧提供商字段保留，防止旧 Key 错投 DeepSeek。原子替换 INI。Keychain 授权失败保留旧明文等待重试，不自动丢弃唯一凭据。
- requests 错误分类为未配置、401、403、429、网络、超时、格式/服务错误，不显示原始异常/响应正文。DeepSeek 默认与 disabled thinking 保持。

## 验证中发现并修正

第一轮旧测试与安全存储尚未隔离，写入新服务的已知测试占位凭据；已仅按已知测试值清除占位项，后续全部改用内存凭据替身，不触及真实服务。首轮还发现 ApplicationServices AX API 不能从 Quartz 直接调用，已改用 ApplicationServices；外观遍历遇到 Tcl_Obj 不可哈希，已转字符串。最终记录以验收文档为准。

## 实现边界

网络取消是结果失效机制，无法撤销已提交 HTTP；并发结果经过编号隔离。原生 ttk 仍属于 Tk 框架，不等于全量 AppKit 重写。未添加账号、历史同步或装饰主题。无真实 Key 时不宣称连接成功。未提交、推送或发布。

## 用户反馈后的第二轮修复

- 实际截图确认 ttk Aqua 按钮带灰色矩形底板；改为统一 YikeButton，无静态外框，保留 hover、disabled、焦点反馈。主窗口已实际截图核对按钮底板消失。
- 检查进程有 AX 授权不能代表打包应用有授权。安装位置实际为 /Applications/Yike.app，与项目构建内容相同；新版实际窗口明确显示未授权，系统设置 Yike 开关却为 on。用户重新授权并重启后仍需核对当前签名条目；不能将其写成授权已恢复。
- 输入改用 yike_input.NativeKeyboard，AppKit 全局/本地 NSEvent flagsChanged + keyDown/keyUp，物理键集合与事件签名去重；全局回调返回 None，本地回调返回原事件。权限变化重注册；未授权仍可接收本地事件，选区读取仍拒绝越权。
- 主窗口单独显示监听权限/就绪状态，并通过消息显示触发键已收到、完整双击已识别；不记录按键内容、选区或密钥。浮窗轮询预先安排下一次，避免一次 UI 错误使后续触发全部失效。
- 35 项回归通过；最终构建已更新 /Applications/Yike.app，旧版备份 releases/macos/Yike-before-input-fix.app。仅做本机更新，未推送/发布。真实修饰键无法由当前桌面工具合成（工具拒绝 modifier-only 输入），需用户实际双击验收。

权限后续复核：在用户明确授权下移除旧权限条目，用户完成触控 ID 验证后重新添加确切的 /Applications/Yike.app。系统新条目为 on，应用实际窗口随即显示“快捷键已就绪：双击 ctrl（0.40 秒）”。这证实重新添加当前程序条目恢复了应用授权；尚未将真实双 Ctrl 与跨应用翻译报告为通过。

## 中文 loading、启动主窗和按钮点击反馈

用户截图确认中文触发停在“读取选区 / 翻译中…”，而英文有结果。旧版在选区读取完成前已经排队创建浮窗，存在焦点竞态；AX 调用未设置消息超时。新 capture_selection 先取得快照（0.8 秒应用层上限），再排队创建浮窗；AX 消息超时设为 .25 秒，读取失败显示明确错误，不触碰剪贴板。新增顺序/超时回归。0.8 秒内未返回的 AX 线程为 daemon，只放回私有队列，不会继续请求或覆盖 UI。

对用户卡住的旧进程做了 sample：采样当时没有活动的选区读取工作线程，因此不能只凭 loading 画面断言 AX 一直阻塞；也检查了 UI 消息路径。PopupManager 改为完成本轮队列处理后 finally 安排下一轮，避免窗口构建期间发生重复消费。上述是代码修复与风险控制，不等同于已实机证实中文失败的唯一根因。

主窗首次显示来自 main 显式 app.show()，与热键翻译窗口无关。现改为有 Key 时静默启动，Dock/菜单仍打开主窗；缺 Key 才打开配置。按钮鼠标点击不再残留黑色焦点外框、不再下沉文字，保留键盘焦点提示。

发现本机唯一有效 Apple Development 身份；build-mac.sh 优先使用该唯一身份（也支持 YIKE_CODESIGN_IDENTITY），无唯一身份才 fallback ad-hoc。实际包已改为开发证书签名并校验通过；未公证、未发布。用户明确允许后，重新添加当前 /Applications/Yike.app 权限，实际窗口显示快捷键已就绪。持续使用同一有效证书可保持指定要求，不能保证证书更换后无需授权。

## 已由真实运行日志确认的 loading 根因

在同一签名安装应用的 stderr 诊断中重复捕获：`PopupManager._poll → _drain_messages → _show → position` 抛出 `ValueError: Unknown format code 'd' for object of type 'float'`。选择拖拽坐标来自 pynput，可以为小数；旧 choose_popup_position 原样返回小数，position 使用 `f'{x:+d}{y:+d}'`。窗口已经创建并插入 loading，但 _show 未返回，request_id 未绑定；后续 source/result 被忽略。这解释了没有工作线程仍停在 loading 的采样结果。

这不是中文识别错误，语言差异只是触发时选区坐标不同的表象。此前焦点竞态、读取超时和队列重入是风险排查与防护，尚无证据证明是本次真实失败的根因；以本节定位异常为准。现统一把屏幕位置 round 为整数，并对最终 Tk geometry 边界再转换；拖拽位置同样处理。新增带负坐标、小数边界、中文 source 和英文 result 的真实 Tk 队列回归，验证完整浮窗渲染。

## 输入原文行语言入口与首次热键主窗

移除固定“中英互译”标签，主窗和浮窗都将 LanguageControls 放在“输入原文”同一行。实机发现即使 Tk Menubutton 指定 flat/borderwidth=0，Aqua 仍绘制原生外框；最终采用 YikeButton 文字入口 + tk.Menu，下拉入口无背景和灰框，带小三角，保留语言实际选择和交换。最终安装截图已核对。

主窗口从根 Tk 拆成按需创建的 Toplevel；隐藏根窗口仅作为菜单、监听器和浮窗宿主。状态变量独立于主窗，不因热键监听而创建手动编辑器。Dock/“打开译刻”显式创建/恢复主窗。

用户第一次实测表明只拆根窗口仍会出现主窗，因此不能将该结构调整单独报告为实机解决。随后对 reopen 通道增加来源时序隔离：记录热键触发和浮窗映射阶段，ReopenApplication 入队保留事件时刻/是否处于映射；映射期间或热键后1.5秒内的系统 reopen 不作为主窗请求；菜单“打开译刻”直接 main 不受抑制。边界：在热键后1.5秒内立即点击 Dock 的 reopen 也可能被忽略，稍后点击或使用菜单可以打开。后续更精确区分 AppleEvent 来源需进一步实机证据。
