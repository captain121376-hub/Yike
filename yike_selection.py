"""Read only the selected range; never copy a whole document or alter pasteboard."""
import time
import logging
import ApplicationServices as AX


class SelectionUnavailable(RuntimeError):
    pass


def secure_event_input_enabled():
    import ctypes
    carbon = ctypes.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
    function = carbon.IsSecureEventInputEnabled
    function.argtypes = []
    function.restype = ctypes.c_bool
    return bool(function())


def is_readonly_text(element):
    role = attribute(element, 'AXRole')
    if role in ('AXStaticText', 'AXWebArea'):
        return True
    if role != 'AXTextArea':
        return False
    editable = attribute(element, 'AXEditable')
    if editable is not None:
        return editable is False
    # Codex exposes read-only reply text as AXTextArea without AXEditable.
    status, writable = AX.AXUIElementIsAttributeSettable(element, 'AXValue', None)
    return status == 0 and not writable


def attribute(element, name):
    status, value = AX.AXUIElementCopyAttributeValue(element, name, None)
    return value if status == 0 else None


def check_secure(element):
    for name in ('AXSubrole', 'AXRole'):
        if attribute(element, name) == 'AXSecureTextField':
            raise SelectionUnavailable('安全输入框不可读取。')


def enable_app_accessibility(app):
    # Some Electron/Chromium apps expose their tree only after opting in.
    # These are app attributes, not system permission changes.
    for name in ('AXManualAccessibility', 'AXEnhancedUserInterface'):
        status, writable = AX.AXUIElementIsAttributeSettable(app, name, None)
        if status == 0 and writable:
            AX.AXUIElementSetAttributeValue(app, name, True)


def read_selected_range(element):
    check_secure(element)
    text = attribute(element, 'AXSelectedText')
    if isinstance(text, str) and text.strip():
        return text.strip()
    # Native editors and browser accessibility implementations use either range form.
    for range_name, string_name in (
        ('AXSelectedTextRange', 'AXStringForRange'),
        ('AXSelectedTextMarkerRange', 'AXStringForTextMarkerRange'),
    ):
        selected_range = attribute(element, range_name)
        if selected_range is None:
            continue
        status, result = AX.AXUIElementCopyParameterizedAttributeValue(
            element, string_name, selected_range, None)
        if status == 0 and isinstance(result, str) and result.strip():
            return result.strip()
    return ''


def read_app_selection(pid, budget=.65, secure_input=False, point=None):
    deadline = time.monotonic() + budget
    app = AX.AXUIElementCreateApplication(pid)
    AX.AXUIElementSetMessagingTimeout(app, .12)
    focused = attribute(app, 'AXFocusedUIElement')
    if focused is not None:
        check_secure(focused)
    enable_app_accessibility(app)
    focused = attribute(app, 'AXFocusedUIElement') or focused
    # WKWebView/Electron may publish the accessibility tree asynchronously.
    for _ in range(3):
        if focused is not None or time.monotonic() >= deadline:
            break
        time.sleep(.04)
        focused = attribute(app, 'AXFocusedUIElement')
    candidates = []
    if point is not None:
        status, hit = AX.AXUIElementCopyElementAtPosition(app, float(point[0]), float(point[1]), None)
        if status == 0 and hit is not None:
            status, owner = AX.AXUIElementGetPid(hit, None)
            if status == 0 and owner == pid:
                candidates.append(hit)
    if focused is not None:
        check_secure(focused)
        candidates.append(focused)
    if not candidates:
        raise SelectionUnavailable('此应用未提供选区访问。请选中可复制文字，或粘贴到译刻主窗口。图片文字暂不支持。')
    seen = []
    roles = []
    for candidate in candidates:
        element = candidate
        for _ in range(8):
            if element is None or time.monotonic() > deadline or any(element == item for item in seen):
                break
            seen.append(element)
            AX.AXUIElementSetMessagingTimeout(element, .08)
            check_secure(element)
            roles.append(str(attribute(element, 'AXRole')))
            text = read_selected_range(element) if not secure_input or is_readonly_text(element) else ''
            if text:
                return text
            parent = attribute(element, 'AXParent')
            if parent is None:
                break
            status, owner = AX.AXUIElementGetPid(parent, None)
            if status != 0 or owner != pid:
                break
            element = parent
    logging.warning('selection.unavailable secure=%s roles=%s', secure_input, ','.join(roles))
    if secure_input:
        raise SelectionUnavailable('系统安全输入已开启；未找到可确认的只读正文选区。密码和编辑框不会读取，请选中回复正文后重试。')
    raise SelectionUnavailable('未能读取此应用的选中文字。请确认选中的是可复制文字；也可粘贴到译刻主窗口。图片文字暂不支持。')
