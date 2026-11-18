# Yike V1.1 验收记录

日期：2026-11-17（Asia/Shanghai）。环境：macOS 27.2.1 (26B131)，arm64，Python 3.14.4。基线 db5755521799fac418d9d911eb2c84f2914bc41d；修复分支 fix/yike-v1.1-window-experience。更改未提交、未推送，用户原有 yike-macos-ux-spec-v1.1.md 保留。

**BLOCKED：未实机验收。** 自动化可以创建真实 Tk 窗口并执行 Cocoa 菜单回调，但当前进程 AXIsProcessTrusted=False；未提供真实模型凭据。桌面界面检查工具 getState 30 秒连接超时。以下 PASS 不代表真实选区、Dock 点击、系统权限与网络翻译已经验收。

## 已执行命令

| 验证 | 命令 | 结果 |
|---|---|---|
| 热键第一阶段 | `.venv-mac/bin/python -m unittest discover -s tests -p test_gesture.py -v` | PASS：完整双击、单击、长按、重复、组合键 |
| 完整回归 | `.venv-mac/bin/python -m unittest discover -s tests -v` | PASS：33 tests，2.267s，OK |
| 依赖一致性 | `.venv-mac/bin/python -m pip check` | PASS：No broken requirements found |
| 语法 | `.venv-mac/bin/python -m py_compile translator.py yike_ui.py yike_security.py yike_gesture.py` | PASS |
| 差异格式 | `git diff --check` | PASS |
| 实际构建 | `./build-mac.sh` | PASS：py2app、ad-hoc codesign、codesign --verify --deep --strict、DMG |
| 打包后窗口冒烟 | `releases/macos/Yike.app/Contents/MacOS/Yike --smoke-test-menu` | PASS：MENU_SMOKE_OK: menu, reopen, minimized restore |
| 包配置 | 读取 `Contents/Info.plist` | PASS：1.1.0、com.doublectrl.translator、LSUIElement=False |
| lint/typecheck | 无对应配置或脚本 | 不适用，未虚构命令 |

构建器报告可选导入缺失列表，不等于运行依赖缺失；实际包内窗口冒烟通过。hdiutil 输出未来弃用提示，当前 DMG 成功生成。签名是本机 ad-hoc，未进行 Apple 公证或外部发布。

首轮回归发现旧断言和真实错误后已修正（AX 模块来源、Tcl_Obj 颜色类型）；最终无失败。测试密钥使用内存替身，HTTP 使用 mock，不将 mock 请求成功当作真实 API 验收。首次旧测试误写的新服务测试占位项已按已知测试值清理。

## 实机矩阵

| 编号 | 场景 | 状态 | 证据 / 仍需操作 |
|---|---|---|---|
| T01 | Notes/TextEdit 选字双 Ctrl | BLOCKED | 缺辅助功能权限与真实 Key；应用内授权后选英文再双击，确认立即 loading、译文、复制 |
| T02 | Chrome/Safari 选区 | BLOCKED | 观察 AX 支持与焦点；不支持时应明确提示粘贴主窗口；不可改动原剪贴板 |
| T03 | 无选区 | BLOCKED | worker 单测 PASS，真实按键后确认“请先选中文字” |
| T04 | 单击、长按、Ctrl+C | BLOCKED | 状态机测试 PASS；真实全局/本地输入各试一次，不应误触发 |
| T05 | 间隔与重启持久化 | BLOCKED | 配置测试 PASS；设置 .20/.40/1.00 后重启，检查实际响应 |
| T06 | 拒绝/重新授权 | BLOCKED | 当前检测 False；主窗有引导，打开设置授权，等待两秒或重启后重试 |
| T07 | 缺 Key、错误 Key、429、断网、超时 | BLOCKED | 分类 mock 测试 PASS；真实服务和网络尚未执行，测试连接不能仅凭保存成功 |
| T08 | 连续不同选区请求 | BLOCKED | stale/closed-response 单测 PASS；真实先后触发，后一个译文不得被旧回包覆盖 |
| T09 | Dock 首启/关闭/隐藏/最小化/仅设置 | BLOCKED | Cocoa→Tk 回调、withdraw/reopen、iconify/restore 冒烟 PASS；尚未真实点击 Dock 五种状态 |
| T10 | 关闭主窗后热键 | BLOCKED | 主窗 close 为 withdraw，需真实全局按键验证 |
| T11 | ⌘, / ⌘W | BLOCKED | 已绑定，需实际键盘检查设置关闭不退出；菜单冒烟 PASS |
| T12 | 浅/深/跟随系统 | BLOCKED | token 与 native appearance 已实现；未完成截图、对比度与实时系统切换目视验收 |
| T13 | 多屏/边缘/缩放/Space | BLOCKED | 定位单测 PASS，负坐标几何支持；需真实多屏、全屏选区验证 |
| T14 | 退出重开/Keychain | BLOCKED | 迁移成功清除与失败保留测试 PASS；真实 Key 授权、锁定钥匙串、重开未验收 |
| T15 | 实际 .app | PASS（构建与冒烟） / BLOCKED（完整体验） | 包已构建、签名、运行冒烟；全局热键、Dock、TCC、真实 API 等仍需以上操作 |

## 用户可执行验收步骤

1. Finder 打开 `releases/macos/Yike.app`。确认出现约 680×520 主窗口、Dock 图标、输入/翻译/结果/复制，以及缺 Key 引导。菜单“设置…”或 ⌘, 打开独立约 680×480 设置。
2. 设置 → 模型输入真实 API Key，明确点击“保存密钥与模型”，再点“测试连接”。在钥匙串访问中搜索服务 com.doublectrl.translator；本地 INI 不应含 api_key。不要把配置或密钥粘贴到问题反馈。
3. 设置 → 快捷键 → 打开辅助功能设置，对实际运行的译刻授权（源码运行则是终端/Python）。等待两秒；如果系统要求重新启动，完全退出后重开。
4. 在 Notes、TextEdit、Safari、Chrome 各选一段英文/中文并双击 Ctrl。确认 loading 先出现、焦点尽量留在来源、复制真实译文。未选中时提示；密码框或 Secure Input 时拒绝读取。提前在剪贴板放富文本/图片，验证没有被选区读取破坏。
5. 单击 Ctrl、按住超过 .35 秒、Ctrl+C、Shift+Ctrl、在译刻输入框选字后双击；设置 .20/.40/1.00 间隔并重启复测。
6. 用错误 Key 测试应有 401；断网重试出现网络错误。429 在服务真实出现时记录；没有条件时保持 BLOCKED，不能伪造真实 429。快速触发两段选区，确认旧回包不覆盖。loading 时关闭再重开，不能复活旧窗口。
7. 首次启动、主窗关闭、⌘H 隐藏、最小化、只有设置打开五种状态分别点击 Dock，均应恢复主窗口；关闭主窗口后继续试双 Ctrl。⌘W 关闭设置，菜单“退出译刻”才真正退出。
8. 主窗与设置切换浅色/深色/跟随系统，并切系统外观；检查文字、输入、焦点、按钮。双屏不同缩放、屏幕四边、负坐标显示器和全屏 Space 选字检查浮窗不离屏。
9. 退出重开确认设置与密钥有效；锁定钥匙串时应报错且不得清除唯一旧明文。记录实际结果与截图，再将矩阵对应项改为 PASS/FAIL。

## 交付与风险

- 应用：`/Users/tian/Ryan/yike-译刻/releases/macos/Yike.app`
- 镜像：`/Users/tian/Ryan/yike-译刻/releases/macos/Yike.dmg`
- 重建：项目目录执行 `.venv-mac/bin/python -m pip install -r requirements-dev.txt`，然后 `./build-mac.sh`。
- 主要改动：translator.py（选区/热键/请求/窗口生命周期）、yike_gesture.py（状态机）、yike_security.py（Keychain）、yike_ui.py（主窗和设置）、yike_theme.py（外观 token）、setup.py（Dock/版本/模块）、测试与 README。
- 剪贴板回退已移除，AX 不兼容网站可能需要主窗粘贴；这是当前兼容性边界。取消使结果失效，不能撤销已发送请求。Tk 控件改善不等于全量 AppKit 界面；真实焦点、系统授权和 Keychain 身份需要验收。

## 回滚

没有覆盖已有用户配置、没有提交/推送。要撤销本轮代码，先退出运行中的译刻，将本轮变更另存（例如 `git diff --binary > /tmp/yike-v1.1-rollback.patch`），然后仅恢复本轮已跟踪文件：

```sh
git restore --source=db5755521799fac418d9d911eb2c84f2914bc41d -- README.md requirements.txt setup.py tests/test_translator.py tests/test_yike_widgets.py translator.py yike_smoke.py yike_theme.py yike_ui.py
```

新加的 docs、tests/test_gesture.py、yike_gesture.py、yike_security.py 可先移到项目外备份，再切回 main。**不要使用 git clean 或全目录 reset，也不要删用户提供的规范文件。** 如果真实凭据已成功迁移到 Keychain，旧版本只认识 INI，不能自动读取；不建议为了回滚把 Key 导出明文，优先保留安全存储适配或修复前进。已有 LaunchAgent 标识与配置目录保持兼容。

## 第二轮验收（用户反馈按钮边框与热键无反应）

本节覆盖上文相应的旧记录：

- PASS：35 tests，2.755s，OK；新增 AppKit 修饰键完整双击、全局/本地重复事件去重、回调返回约定和无静态按钮边框回归。
- PASS：实际截图确认 /Applications/Yike.app 主窗口按钮的灰色底板已消失。
- PASS：再次执行 build-mac.sh，完成 .app/DMG 构建及签名校验；更新安装位置 /Applications/Yike.app，保留 releases/macos/Yike-before-input-fix.app 供回滚。
- 已证实阻塞：实际应用窗口显示未获辅助功能授权；检查进程的授权 True 不能用来替代应用授权。系统设置中旧 Yike 开关为 on，需对当前本机签名匹配的程序重新添加条目。用户已进行一次授权操作，但重启后的应用截图仍显示 False，不能报告已恢复。
- BLOCKED：桌面工具拒绝 modifier-only 按键（keyPressIncludedNoNonModifierKeys）；真实双击 Ctrl 必须由用户在当前安装应用上操作。网络 mock 与事件 mock 不能冒充真实选区翻译成功。
- 按钮不再使用 ttk.Button；输入框、开关及选项保留 ttk。原回滚清单还需备份新文件 yike_input.py 和 tests/test_native_input.py。

## 当前安装应用权限恢复（2026-11-17）

PASS：用户明确授权重新添加 /Applications/Yike.app。通过系统设置“设备控制和数据访问”移除旧 Yike 条目，用户完成触控 ID 验证，再从应用程序列表选择确切的 /Applications/Yike.app 添加；新条目为 on。打开当前应用后实际截图显示“快捷键已就绪：双击 ctrl（0.40 秒）”，覆盖上文“当前应用仍未授权”的旧阻塞记录。

真实双 Ctrl → 选区 → API → 译文链路仍待用户实际按键确认。桌面控制工具不支持单独修饰键输入，不能把监听就绪状态当作真实翻译验收通过。

## 语言方向与阴影修正

用户已确认实际双 Ctrl 能出现翻译（真实链路可用；未指定具体应用）。发现浮窗 begin 以空文本创建，旧方向标题默认为英译中，source 到达后不更新。现已在 source 阶段同步方向：中文→英语，日语/韩语→中文，其他语言自动识别→中文；非中文请求提示词不再假定英文。

PASS：36 项测试（2.576s），包括中文 source 到达后方向更新、日语韩语识别，以及真实 Cocoa 浮窗 hasShadow=False。Tk 输入框显式 borderwidth=0、highlightthickness=0；模型页输入改为平面 Entry，移除原生凹陷效果。依赖与 diff 检查通过。真实跨语言网络输出质量仍以用户操作为准。

已更新 /Applications/Yike.app，并在 releases/macos/Yike-before-direction-fix.app 保留前版。安装后实际截图确认主窗 Text 输入/结果区的高亮边缘消失。安装位置的 --smoke-test-menu 通过。更新本机 ad-hoc 签名后，应用实际再次显示未获辅助功能授权；已向用户请求重新添加当前条目的许可，不能把之前一版授权通过沿用到本版。

语言/阴影版授权复核：用户明确允许重新添加权限。已在系统设置移除旧条目并重新选择 /Applications/Yike.app，新条目 on。当前应用实际截图显示“快捷键已就绪：双击 ctrl（0.40 秒）”，同时显示“已收到触发键；请完整按下并松开两次”。本版授权与按键接收恢复；尚未把中文/外语真实译文质量标记为已验收。

## 中文 loading 后续修复验证

PASS：38 项 unittest（最终 5.868s），pip check 与 diff 检查通过。新增先保存中文选区再排队浮窗、读取挂起时有明确超时回归；按钮取消鼠标点击的持续焦点描边和文字下沉。build-mac.sh 构建/签名/DMG 与安装位置 --smoke-test-menu 通过。当前 /Applications/Yike.app 已更新，上一版备份 releases/macos/Yike-before-selection-fix.app。

首次启动改为后台待命（已配置 Key 时），Dock/菜单仍打开主窗；不再主动 app.show()。桌面工具再次选择应用会发起 reopen，观察到主窗恢复属于预期 reopen 行为，不能据此冒充单次冷启动人工验收。

本版已使用稳定的本机开发证书签名。用户确认允许重新添加当前程序权限后，系统条目 on，实际应用截图显示快捷键已就绪。已向用户请求原位置中文实测；结果未收到前保持 BLOCKED，不能把 mock 中 Hello 当作真实中文翻译成功。

## 最终真实故障定位与复测

真实运行 stderr 确认异常：PopupManager.position 用整数格式处理了浮点选区坐标，抛出 `ValueError: Unknown format code 'd' for object of type 'float'`，导致浮窗 _show 未完成、request_id 未绑定，source/result 被忽略，表面上一直 loading。此前“中文读取卡住”的推断不能作为已确认根因；以本异常证据为准。

PASS：修复坐标取整及拖拽几何边界；39 项测试（2.621s），含负数/小数坐标下中文 source→英文 result 完整渲染；实际构建、签名校验及安装位置冒烟通过。应用更新到 /Applications/Yike.app，备份 releases/macos/Yike-before-coordinate-fix.app。

PASS（用户实机确认）：同一原失败位置选中文、双击 Ctrl，用户反馈“正常显示英文译文”。此前英文已有真实结果。未指定具体来源应用，因此不把此结果扩大为 Notes/TextEdit/所有浏览器全矩阵通过。

PASS：实际截图显示更新后快捷键已就绪，同一开发证书签名保留了系统授权，本次无需重新添加权限。未改动配置或密钥，未提交/推送。

## 无底色输入区与上下拉伸

已将主窗原文/译文、多行输入和设置页所有模型/密钥/地址输入背景统一为窗口背景，移除常驻 ttk.Scrollbar；Text 保留原生触控板/滚轮滚动。主窗改为 vertical PanedWindow，上下区域可拖动分界空隙调整高度，无边框/把手装饰。按钮 cursor 固定为 arrow。

PASS：39 项回归（2.801s）、pip check、diff 检查、开发证书签名构建及安装位置冒烟。额外真实 Tk 布局检查确认 sash 移动实际改变输入高度，原文/译文背景与窗口一致。实际安装应用截图确认白色输入区、右侧粗滚动条消失，快捷键仍已就绪。新版已安装 /Applications/Yike.app；前版备份 releases/macos/Yike-before-flat-input.app。

## 输入细边框、按钮悬停与双向语言选择

主窗口与小浮窗新增原文/目标语言选择和 ⇄ 交换。可选中文、英语、日语、韩语、法语、德语、西班牙语、俄语、葡萄牙语；原文可自动识别，目标可自动匹配（中文→英文、其他→中文）。指定选项实际进入请求提示词；默认模型与非思考设置不变。主窗口选择后点击翻译；浮窗使用已捕获原文自动重新翻译，不再读取来源选区。交换后有成功结果时一起交换原文与译文；错误不当作原文交换。新请求编号隔离旧响应。

输入区与设置 Entry 外框新增 1px 淡灰边框，背景继续与窗口一致。按钮高度 34、圆角9，悬停淡灰填充，箭头光标不变；键盘焦点提示保留。

PASS：42 项 unittest（2.725s），新增指定法语进入 HTTP payload、主窗交换文字与语言并失效旧请求、浮窗更换目标语言使用已捕获中文的回归；网络使用 mock，不冒充多语言真实 API 验收。pip check / diff 检查通过。实际构建、开发证书签名验证及安装位置 --smoke-test-menu 通过。实际截图确认主窗语言行、淡灰细边框、无灰色输入背景与粗滚动条；快捷键权限仍有效。

应用已更新 /Applications/Yike.app；前版备份 releases/macos/Yike-before-languages.app。新增模块 yike_languages.py。语言选择在本次运行中共享默认值，未新增明文密钥/历史记录。各外语真实翻译质量尚未逐语言人工验收。

## 无框语言入口与首次热键窗口修复

PASS：固定“中英互译”移除，语言入口移到“输入原文”同一行；两个窗口共享同一无框文字按钮+语言菜单。原生 Menubutton 的实机外框未满足要求，已改为 YikeButton 并重建，最终截图确认无灰底/灰框。

PASS（自动化）：42 项回归（最终4.800s），完整开发签名构建及安装位置冒烟；新增冒烟断言在首次创建浮窗、模拟弹窗 reopen 后 main_window 仍为 None、根窗口 withdrawn；正常 reopen 创建主窗并可从最小化恢复。

第一次实机用户反馈“仍然出现大面板”，说明此前根窗口拆分并不足够。第二版新增热键/浮窗期间 reopen 抑制，已安装并以诊断方式后台启动，等待用户真实首次 Ctrl 反馈；收到结果前保持该实机项 BLOCKED。菜单“打开译刻”不受抑制；热键后1.5秒内的 Dock 点击存在被同时过滤的边界，未将自动化通过扩大为所有时序全部通过。

PASS（本轮最终用户实机确认）：最终版后台启动后，用户直接在其他应用选字并首次双击 Ctrl，反馈“只出现小浮窗”。此反馈覆盖上文本轮首次热键项的 BLOCKED 状态；不扩大为所有 Dock 时间边界通过。

## 设置页黑白极简改版

设置页重做为左侧文字导航 + 右侧分组行，移除全部原生 ttk 单选、复选和下拉控件，避免 Aqua 蓝色强调色与灰色胶囊底。

- 导航只保留黑色选中文字与左侧短竖线；品牌、页标题、12pt 灰色副标题和 1px 发丝线承担层级，不再重复整行按钮。
- 新增自绘 `Switch`、`ChoiceRow`、`Stepper`、`LinkButton`：登录启动为黑白开关，外观与触发键为黑色下划线文字选项，双击间隔为 −/值/+ 步进器，显示密钥、高级设置、测试连接为无框文字按钮。
- 模型页字段只保留底部发丝线，聚焦转黑；API Key 的显示/隐藏移到字段标题行右侧；接口地址收进 `▸ 高级设置`。
- 底部固定状态行与黑色“保存”主按钮；通用、快捷键页提示“修改会立即保存”。窗口 700×520，深色模式沿用同一调色板并在切换时重绘自绘控件。

PASS（自动化）：49 项回归通过，pip check 通过，`--smoke-test-menu` 通过；浅色三页、模型页高级设置展开、深色快捷键页及深色实时切换共 6 组 2× 窗口渲染截图核对。未新增外发请求或配置字段；用户实机观感尚未确认。

## Codex 回复正文选区（2026-11-18）

PASS（用户实机确认）：按鼠标选区定位控件的兼容版安装后，用户在 Codex 回复正文中拖选一句文字，指针停在选区附近并双击 Ctrl，反馈“成功读取并翻译”。56 项自动回归、实际包构建、签名及安装位置冒烟通过。详见 docs/app-selection-compatibility.md；不覆盖图片/OCR、密码框及其他 App 全矩阵。原有未提交界面改动已保留，当前修复分支 fix/app-selection-compatibility，未提交或推送。
