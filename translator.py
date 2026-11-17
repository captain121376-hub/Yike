#!/usr/bin/env python3
"""译刻 Yike — macOS selection translator."""
import asyncio
import configparser
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import AppKit
import Quartz
import ApplicationServices as AX
import logging
from yike_security import read_key, write_key, CredentialError
import pyperclip
import pystray
import requests
from pynput import keyboard as pynkb
from pynput import mouse as pynmouse
from PIL import ImageTk
from yike_theme import MODEL, BASE_URL, PALETTE, api_settings_from_config, make_logo
from yike_widgets import YikeButton
from yike_languages import LANGUAGES, resolve_languages, translation_prompt

SYS_FONT = 'SF Pro Text'
SYS_FONT_UI = 'SF Pro Text'
SYS_FONT_MONO = 'Menlo'


DEFAULT_BASE_URL = BASE_URL


def _app_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _config_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.expanduser('~/Library/Application Support/DoubleCtrlTranslator')
    return _app_dir()


CONFIG_FILE = os.path.join(_config_dir(), 'translator_config.ini')


def _read_config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    if os.path.exists(CONFIG_FILE):
        cfg.read(CONFIG_FILE, encoding='utf-8')
    return cfg


def _write_config(cfg: configparser.ConfigParser):
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=os.path.dirname(CONFIG_FILE), delete=False, encoding='utf-8') as f:
        temporary = f.name
        cfg.write(f)
    os.replace(temporary, CONFIG_FILE)


def load_api_settings() -> dict:
    """api_key, base_url and model; empty base_url / model mean the defaults."""
    cfg = _read_config()
    settings = api_settings_from_config(cfg)
    legacy = settings['api_key']
    if legacy:
        # Verify first. Failure must leave the only existing credential intact.
        write_key(legacy)
        save_api_settings(**settings)
    else:
        settings['api_key'] = read_key()
    return settings


def save_api_settings(api_key: str, base_url: str='', model: str=''):
    cfg = _read_config()
    if not cfg.has_section('settings'):
        cfg.add_section('settings')
    write_key(api_key)
    cfg['settings'].update(base_url=base_url, model=model, defaults_version='2')
    cfg.remove_option('settings', 'api_key')
    _write_config(cfg)


def load_api_key() -> str:
    return load_api_settings()['api_key']


def save_api_key(key: str):
    settings = load_api_settings()
    settings['api_key'] = key
    save_api_settings(**settings)


HOTKEY_OPTIONS = {'ctrl': ('Ctrl', (pynkb.Key.ctrl_l, pynkb.Key.ctrl_r)), 'cmd': ('⌘ Cmd', (pynkb.Key.cmd_l, pynkb.Key.cmd_r)), 'option': ('⌥ Option', (pynkb.Key.alt_l, pynkb.Key.alt_r)), 'shift': ('⇧ Shift', (pynkb.Key.shift_l, pynkb.Key.shift_r))}


DEFAULT_HOTKEY_MODIFIER = 'ctrl'


DEFAULT_DOUBLE_CLICK_INTERVAL = 0.4


HOTKEY_INTERVAL_MIN = 0.2


HOTKEY_INTERVAL_MAX = 1.0


def hotkey_keys(modifier: str):
    """触发键对应的 pynput Key 元组（左右两个物理键）。"""
    return HOTKEY_OPTIONS.get(modifier, HOTKEY_OPTIONS[DEFAULT_HOTKEY_MODIFIER])[1]


def load_hotkey_settings() -> dict:
    cfg = _read_config()
    modifier = cfg.get('settings', 'hotkey_modifier', fallback=DEFAULT_HOTKEY_MODIFIER).strip()
    if modifier not in HOTKEY_OPTIONS:
        modifier = DEFAULT_HOTKEY_MODIFIER
    try:
        interval = float(cfg.get('settings', 'double_click_interval', fallback=str(DEFAULT_DOUBLE_CLICK_INTERVAL)))
    except ValueError:
        interval = DEFAULT_DOUBLE_CLICK_INTERVAL
    interval = min(HOTKEY_INTERVAL_MAX, max(HOTKEY_INTERVAL_MIN, interval))
    return {'modifier': modifier, 'interval': interval}


def save_hotkey_settings(modifier: str, interval: float):
    cfg = _read_config()
    if not cfg.has_section('settings'):
        cfg.add_section('settings')
    cfg['settings']['hotkey_modifier'] = modifier
    cfg['settings']['double_click_interval'] = str(interval)
    _write_config(cfg)


def apply_hotkey_settings(settings: dict):
    global _hotkey_modifier, _double_click_interval
    _hotkey_modifier = settings.get('modifier', DEFAULT_HOTKEY_MODIFIER)
    if _hotkey_modifier not in HOTKEY_OPTIONS:
        _hotkey_modifier = DEFAULT_HOTKEY_MODIFIER
    if '_gesture' in globals():
        _gesture.reset()
    _double_click_interval = min(HOTKEY_INTERVAL_MAX, max(HOTKEY_INTERVAL_MIN, float(settings.get('interval', DEFAULT_DOUBLE_CLICK_INTERVAL))))


def _launch_agent_label() -> str:
    return 'com.doublectrl.translator'


def _launch_agent_path() -> str:
    return os.path.expanduser(f'~/Library/LaunchAgents/{_launch_agent_label()}.plist')


def _launch_agent_program() -> list[str]:
    if getattr(sys, 'frozen', False):
        app = os.path.dirname(os.path.dirname(os.path.dirname(sys.executable)))
        return ['/usr/bin/open', app]
    return [sys.executable, os.path.abspath(__file__)]


def is_startup_enabled() -> bool:
    return os.path.exists(_launch_agent_path())


def set_startup(enable: bool):
    import plistlib
    path = _launch_agent_path()
    if enable:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as stream:
            plistlib.dump({'Label': _launch_agent_label(),
                           'ProgramArguments': _launch_agent_program(),
                           'RunAtLoad': True}, stream)
        subprocess.run(['launchctl', 'unload', path], capture_output=True)
        subprocess.run(['launchctl', 'load', path], capture_output=True)
    elif os.path.exists(path):
        subprocess.run(['launchctl', 'unload', path], capture_output=True)
        os.unlink(path)


def validate_api_settings(api_key: str, base_url: str, model: str) -> tuple[dict | None, str]:
    """Normalize the dialog input; returns (settings, '') or (None, error message).

    Values equal to the defaults are stored empty so a later change of the
    default endpoint or model reaches users who never customized them.
    """
    api_key, base_url, model = (api_key.strip(), base_url.strip().rstrip('/'), model.strip())
    if not api_key:
        return (None, 'API Key 不能为空')
    if base_url and (not re.match('https?://[^\\s/]+', base_url)):
        return (None, '接口地址需以 http:// 或 https:// 开头')
    if base_url == DEFAULT_BASE_URL:
        base_url = ''
    if model == MODEL:
        model = ''
    return ({'api_key': api_key, 'base_url': base_url, 'model': model}, '')


API_KEY = ''


API_BASE_URL = ''


API_MODEL = ''


def apply_api_settings(settings: dict):
    global API_KEY, API_BASE_URL, API_MODEL
    API_KEY = settings.get('api_key', '')
    API_BASE_URL = settings.get('base_url', '')
    API_MODEL = settings.get('model', '')


def current_api_settings() -> dict:
    return {'api_key': API_KEY, 'base_url': API_BASE_URL, 'model': API_MODEL}


def chat_completions_url(base_url: str='') -> str:
    """Accept either a base such as https://api.openai.com/v1 or the full endpoint."""
    base = (base_url.strip() or DEFAULT_BASE_URL).rstrip('/')
    return base if base.endswith('/chat/completions') else base + '/chat/completions'


def detect_lang(text: str) -> str:
    if any('\u3040' <= ch <= '\u30ff' for ch in text):
        return 'ja'
    if any('\uac00' <= ch <= '\ud7af' for ch in text):
        return 'ko'
    for ch in text:
        if '一' <= ch <= '鿿':
            return 'zh'
    return 'en'


def translation_direction(text, source_lang='auto', target_lang='auto'):
    if not text.strip():
        return '自动识别语言…'
    source, target = resolve_languages(text, source_lang, target_lang, detect_lang)
    return f'{LANGUAGES[source]} → {LANGUAGES[target]}'


def remove_popup_shadow(window):
    window.update_idletasks()
    for native in AppKit.NSApplication.sharedApplication().windows():
        if str(native.title()) == window.title():
            native.setHasShadow_(False)
            native.invalidateShadow()


def request_translation(text: str, api_key: str, base_url: str='', model: str='', source_lang='auto', target_lang='auto') -> str:
    prompt = translation_prompt(text, source_lang, target_lang, detect_lang)
    from urllib.parse import urlsplit
    endpoint = chat_completions_url(base_url)
    payload = {'model': model.strip() or MODEL, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': 512, 'temperature': 0.3}
    if urlsplit(endpoint).hostname == 'api.deepseek.com':
        payload['thinking'] = {'type': 'disabled'}
    r = requests.post(endpoint, headers={'Authorization': f'Bearer {api_key}'}, json=payload, timeout=30)
    r.raise_for_status()
    return r.json()['choices'][0]['message']['content'].strip()


_language_choices = {'source_lang': 'auto', 'target_lang': 'auto'}


def language_choices():
    return _language_choices.copy()


def set_language_choices(source_lang, target_lang):
    _language_choices.update(source_lang=source_lang, target_lang=target_lang)


def translate(text: str) -> str:
    try:
        return request_translation(text, API_KEY, API_BASE_URL, API_MODEL)
    except Exception as error:
        return error_message(error)


def speak_text(text: str, on_done, popup: 'tk.Toplevel'):
    """Play synthesized audio off-thread; poll completion on the UI thread."""
    completed = threading.Event()

    def work():
        path = None
        try:
            import edge_tts
            voice = 'zh-CN-XiaoxiaoNeural' if detect_lang(text) == 'zh' else 'en-US-JennyNeural'
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as stream:
                path = stream.name
            asyncio.run(edge_tts.Communicate(text, voice).save(path))
            subprocess.run(['afplay', path], check=False)
        except Exception:
            pass
        finally:
            if path and os.path.exists(path):
                os.unlink(path)
            completed.set()

    def poll():
        if not popup.winfo_exists():
            return
        if completed.is_set():
            on_done()
        else:
            popup.after(80, poll)

    threading.Thread(target=work, daemon=True).start()
    popup.after(80, poll)


def get_mouse_pos() -> tuple[int, int]:
    pos = pynmouse.Controller().position
    return (int(pos[0]), int(pos[1]))


def get_foreground_window() -> int:
    try:
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        return int(app.processIdentifier())
    except Exception:
        return 0


class MouseSelectionTracker:
    """Remember a recent left-button drag without reading selected text."""

    def __init__(self):
        self._lock = threading.Lock()
        self._start: tuple[int, int] | None = None
        self._bounds: tuple[int, int, int, int] | None = None
        self._window = 0
        self._finished_at = 0.0

    def clear(self):
        with self._lock:
            self._start = None
            self._bounds = None

    def on_click(self, x, y, button, pressed):
        if button != pynmouse.Button.left:
            return
        with self._lock:
            if pressed:
                self._start = (x, y)
                self._bounds = None
                return
            start = self._start
            self._start = None
            if not start or max(abs(x - start[0]), abs(y - start[1])) < 4:
                self._bounds = None
                return
            self._bounds = (min(start[0], x), min(start[1], y), max(start[0], x), max(start[1], y))
            self._window = get_foreground_window()
            self._finished_at = time.monotonic()

    def on_scroll(self, x, y, dx, dy):
        self.clear()

    def get_bounds(self, now: float, window: int) -> tuple[int, int, int, int] | None:
        with self._lock:
            if self._bounds and self._window == window and (0 <= now - self._finished_at <= 60):
                return self._bounds
            return None


_mouse_selection = MouseSelectionTracker()


def resolve_selection_bounds(tracker: MouseSelectionTracker=_mouse_selection) -> tuple[int, int, int, int] | None:
    bounds = tracker.get_bounds(time.monotonic(), get_foreground_window())
    if bounds:
        _selection_diagnostic('mouse_drag_bounds', f'bounds={bounds}')
        return bounds
    return get_selection_bounds()


def _selection_diagnostic(status: str, detail: str=''):
    path = os.environ.get('TRANSLATOR_SELECTION_DIAGNOSTICS')
    if not path:
        return
    try:
        with open(path, 'a', encoding='utf-8') as log:
            log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {status} {detail}\n")
    except OSError:
        pass


def get_selection_bounds() -> tuple[int, int, int, int] | None:
    """Keyboard selections fall back to the pointer; mouse drags retain their bounds."""
    _selection_diagnostic('macos_skip_bounds')
    return None


def get_work_area(x: int, y: int) -> tuple[int, int, int, int]:
    screens = AppKit.NSScreen.screens()
    primary_height = screens[0].frame().size.height
    for screen in screens:
        frame = screen.frame()
        left, top = frame.origin.x, primary_height-frame.origin.y-frame.size.height
        if left <= x < left+frame.size.width and top <= y < top+frame.size.height:
            visible = screen.visibleFrame()
            return (int(visible.origin.x), int(primary_height-visible.origin.y-visible.size.height),
                    int(visible.origin.x+visible.size.width), int(primary_height-visible.origin.y))
    frame = screens[0].visibleFrame()
    return (int(frame.origin.x), int(primary_height-frame.origin.y-frame.size.height),
            int(frame.origin.x+frame.size.width), int(primary_height-frame.origin.y))


def choose_popup_position(bounds: tuple[int, int, int, int], width: int, height: int, work_area: tuple[int, int, int, int]) -> tuple[int, int]:
    left, top, right, bottom = bounds
    work_left, work_top, work_right, work_bottom = work_area
    min_x, min_y = (work_left + 8, work_top + 8)
    max_x = max(min_x, work_right - width - 8)
    max_y = max(min_y, work_bottom - height - 8)
    if right + 12 <= max_x:
        px = right + 12
    elif left - width - 12 >= min_x:
        px = left - width - 12
    else:
        px = min(max(right + 12, min_x), max_x)
    if bottom + 12 <= max_y:
        py = bottom + 12
    elif top - height - 12 >= min_y:
        py = top - height - 12
    else:
        py = min(max(bottom + 12, min_y), max_y)
    return (round(px), round(py))


def send_ctrl_c():
    global _simulating
    _simulating = True
    kb = pynkb.Controller()
    kb.press(pynkb.Key.cmd)
    kb.press('c')
    kb.release('c')
    kb.release(pynkb.Key.cmd)
    time.sleep(0.15)
    _simulating = False


def ui_scale(root: tk.Misc) -> float:
    return root.winfo_fpixels('1i') / 96


_ui_queue: queue.Queue = queue.Queue()


_simulating = False


_hotkey_modifier = DEFAULT_HOTKEY_MODIFIER


_double_click_interval = DEFAULT_DOUBLE_CLICK_INTERVAL


_ctrl_pressed = False


_ctrl_press_time = 0.0


_last_ctrl_click_t = 0.0


_other_key_in_ctrl = False


_translation_lock = threading.Lock()


def error_message(error):
    if isinstance(error, requests.Timeout):
        return '连接超时，请重试。'
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else 0
        return {401: 'API Key 无效（401），请在设置中更换。',
                403: '服务拒绝访问（403），请检查权限。',
                429: '请求过于频繁或额度不足（429），请稍后重试。'}.get(status, '模型服务返回错误，请稍后重试。')
    if isinstance(error, requests.ConnectionError):
        return '无法连接网络，请检查网络后重试。'
    if isinstance(error, CredentialError):
        return str(error)
    return '请求失败，请检查模型配置后重试。'


def accessibility_allowed():
    return bool(AX.AXIsProcessTrusted())


def open_permissions():
    subprocess.Popen(['open', 'x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility'])


def selected_text(pid):
    """AX only: no simulated copy, no clipboard mutation, no activation."""
    if not accessibility_allowed():
        raise RuntimeError('请在系统设置 → 隐私与安全性 → 辅助功能中授权译刻，然后重试。')
    # Secure Event Input covers password fields even when the AX role is unavailable.
    import ctypes
    carbon = ctypes.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
    if carbon.IsSecureEventInputEnabled():
        raise RuntimeError('安全输入已开启，译刻不会读取此输入框。')
    app = AX.AXUIElementCreateApplication(pid)
    AX.AXUIElementSetMessagingTimeout(app, .25)
    status, element = AX.AXUIElementCopyAttributeValue(app, 'AXFocusedUIElement', None)
    if status or element is None:
        raise RuntimeError('无法读取此应用选区，请复制文字到译刻主窗口翻译。')
    AX.AXUIElementSetMessagingTimeout(element, .25)
    _, role = AX.AXUIElementCopyAttributeValue(element, 'AXSubrole', None)
    if role == 'AXSecureTextField':
        raise RuntimeError('安全输入框不可读取。')
    status, text = AX.AXUIElementCopyAttributeValue(element, 'AXSelectedText', None)
    if status:
        raise RuntimeError('此应用不提供选区访问，请复制文字到译刻主窗口翻译。')
    return str(text or '').strip()


_request_sequence = 0
_request_guard = threading.Lock()


def capture_selection(pid, timeout=.8):
    """Freeze the source selection before Tk can activate any new window."""
    outcome = queue.Queue(maxsize=1)
    def read():
        try:
            outcome.put((selected_text(pid), None))
        except Exception as error:
            outcome.put(('', error))
    threading.Thread(target=read, daemon=True).start()
    try:
        text, error = outcome.get(timeout=timeout)
    except queue.Empty:
        raise RuntimeError('读取选区超时，请重新选中文字后重试，或粘贴到主窗口。') from None
    if error:
        raise error
    return text


def translation_worker():
    global _request_sequence
    with _request_guard:
        _request_sequence += 1
        request_id = _request_sequence
    mx, my = get_mouse_pos()
    pid = get_foreground_window()
    bounds = resolve_selection_bounds()
    logging.info('hotkey.detected')
    languages = language_choices()
    text, selection_error = '', None
    try:
        text = capture_selection(pid)
    except Exception as error:
        selection_error = error
    # The captured source is now independent of focus changes caused by Tk.
    _ui_queue.put(('begin', request_id, mx, my, bounds))
    try:
        if selection_error:
            raise selection_error
        if not text:
            raise RuntimeError('请先选中文字。')
        logging.info('selection.captured')
        _ui_queue.put(('source', request_id, text))
        if not API_KEY:
            raise RuntimeError('请先在设置 → 模型中保存 API Key。')
        logging.info('translate.started')
        result = request_translation(text, **current_api_settings(), **languages)
        logging.info('translate.finished')
        _ui_queue.put(('result', request_id, result))
    except Exception as error:
        message = str(error) if isinstance(error, RuntimeError) else error_message(error)
        _ui_queue.put(('error', request_id, message))


MAX_HOLD = 0.35


from yike_gesture import DoubleTap
_gesture = DoubleTap()
_last_hotkey_trigger = float('-inf')
_popup_transition = False


def on_key_press(key):
    if _simulating:
        return
    if key in hotkey_keys(_hotkey_modifier):
        _ui_queue.put(('key_seen', None))
    if key == pynkb.Key.esc:
        _ui_queue.put(('escape', None))
    _gesture.event(key, True, hotkey_keys(_hotkey_modifier), _double_click_interval, time.monotonic())


def on_key_release(key):
    global _last_hotkey_trigger
    if not _simulating and _gesture.event(key, False, hotkey_keys(_hotkey_modifier), _double_click_interval, time.monotonic()):
        _last_hotkey_trigger = time.monotonic()
        threading.Thread(target=translation_worker, daemon=True).start()


def _hotkey_display_name() -> str:
    return HOTKEY_OPTIONS.get(load_hotkey_settings()['modifier'], HOTKEY_OPTIONS[DEFAULT_HOTKEY_MODIFIER])[0]


def save_preferences(settings: dict, modifier: str, interval: float):
    """Save the form together, retaining legacy API defaults and unrelated options."""
    cfg = _read_config()
    if not cfg.has_section('settings'):
        cfg.add_section('settings')
    write_key(settings['api_key'])
    cfg.remove_option('settings', 'api_key')
    cfg['settings'].update(base_url=settings.get('base_url', ''), model=settings.get('model', ''), defaults_version='2', hotkey_modifier=modifier,
                           double_click_interval=str(interval))
    # Discard obsolete appearance configuration without changing API credentials.
    for section in ('appearance', 'glass'):
        cfg.remove_section(section)
    _write_config(cfg)


def show_settings_dialog(root, current=None, page='model'):
    from yike_ui import SettingsWindow
    editor = SettingsWindow(root, sys.modules[__name__], current, page)
    root.wait_window(editor.window)
    return editor.result


class PopupManager:
    """Selectable translation popover with pinning and main-thread UI updates."""
    def __init__(self, root, poll=True):
        self.root = root
        self.popup = None
        self._translation = ''
        self._original = ''
        self.pinned = False
        self._listener = None
        self._outside = queue.Queue()
        self._scale = 1.0
        self.request_id = None
        self.status = None
        if poll:
            self._poll()

    def _poll(self):
        # Do not schedule a second drain while Cocoa/Tk is constructing a popup.
        try:
            self._drain_messages()
        finally:
            self.root.after(50, self._poll)

    def _drain_messages(self):
        try:
            while True:
                message = _ui_queue.get_nowait()
                kind, request_id, *values = message
                if kind == 'key_seen':
                    if self.status is not None:
                        self.status.set('已收到触发键；请完整按下并松开两次。')
                elif kind == 'escape':
                    if not self.pinned:
                        self.close()
                elif kind == 'begin' and request_id == _request_sequence:
                    if self.status is not None:
                        self.status.set('已识别双击，正在读取选区…')
                    self._show('', '读取选区 / 翻译中…', *values)
                    self.request_id = request_id
                elif request_id == self.request_id and self.popup and self.popup.winfo_exists():
                    if kind == 'source':
                        self._original = values[0]
                        self.direction.config(text=translation_direction(values[0], **self.languages.values()))
                        self.source.config(text=values[0][:240])
                    elif kind in ('result', 'error'):
                        self._valid_result = kind == 'result'
                        self._set_result(values[0])
        except queue.Empty:
            pass
        try:
            while True:
                x, y = self._outside.get_nowait()
                if self.popup and self.popup.winfo_exists() and not self.pinned:
                    w = self.popup
                    if not (w.winfo_rootx() <= x <= w.winfo_rootx()+w.winfo_width()
                            and w.winfo_rooty() <= y <= w.winfo_rooty()+w.winfo_height()):
                        self.close()
        except queue.Empty:
            pass

    def close(self):
        if self._listener:
            self._listener.stop()
            self._listener = None
        if self.popup and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None
        self.request_id = None

    def _show(self, text, placeholder, x, y, selection_bounds=None):
        global _popup_transition, _last_hotkey_trigger
        _popup_transition = True
        try:
            self._build_popup(text, placeholder, x, y, selection_bounds)
        finally:
            _popup_transition = False
            _last_hotkey_trigger = time.monotonic()

    def _build_popup(self, text, placeholder, x, y, selection_bounds=None):
        from yike_ui import label, button, LanguageControls
        self.close()
        self._original = text
        self._translation = ''
        self._valid_result = False
        self.pinned = False
        self.anchor = (x, y)
        self.bounds = selection_bounds
        self.dragged = False
        w = self.popup = tk.Toplevel(self.root)
        w.title('译刻翻译')
        w.configure(bg=PALETTE['bg'])
        # Keep short and long selections visually consistent with the approved design.
        w.minsize(400, 240)
        w.overrideredirect(True)
        try:
            w.tk.call('::tk::unsupported::MacWindowStyle', 'style', w._w, 'help', 'noActivates')
        except tk.TclError:
            pass
        w.attributes('-topmost', True)
        w.bind('<Escape>', lambda e: self.close() if not self.pinned else None)
        body = tk.Frame(w, bg=PALETTE['bg'], padx=20, pady=16)
        body.pack(fill='both', expand=True)
        header = tk.Frame(body, bg=PALETTE['bg'])
        header.pack(fill='x', pady=(0, 12))
        self.logo = ImageTk.PhotoImage(make_logo(size=20), master=w)
        tk.Label(header, image=self.logo, bg=PALETTE['bg']).pack(side='left')
        name = label(header, '译刻', bold=True)
        name.pack(side='left', padx=8)
        button(header, '×', self.close, compact=True).pack(side='right')
        self.pin = button(header, '固定', self.toggle_pin)
        self.pin.pack(side='right', padx=(0, 8))
        tk.Frame(body, bg=PALETTE['border'], height=1).pack(fill='x', pady=(0, 16))
        source_header = tk.Frame(body, bg=PALETTE['bg'])
        source_header.pack(fill='x', pady=(0, 8))
        label(source_header, '输入原文', 12).pack(side='left', padx=(0, 6))
        self.languages = LanguageControls(source_header, sys.modules[__name__], self.retranslate, self.swap_languages)
        self.languages.pack(side='left')
        self.direction = label(body, translation_direction(text, **self.languages.values()), 12, PALETTE['muted'])
        self.direction.pack(anchor='w', pady=(0, 12))
        source = self.source = label(body, text if len(text) <= 240 else text[:240]+'…', 13,
                       PALETTE['muted'], justify='left', wraplength=352)
        source.pack(anchor='w', pady=(0, 16))
        self.result_text = tk.Text(body, bg=PALETTE['bg'], fg=PALETTE['muted'],
                                   font=(SYS_FONT, 14), width=32, height=2,
                                   wrap='word', relief='flat', highlightthickness=0,
                                   borderwidth=0, selectbackground=PALETTE['selection'],
                                   selectforeground='white', padx=0, pady=0)
        self.result_text.pack(fill='both', expand=True)
        self.result_text.insert('1.0', placeholder)
        self.result_text.config(state='disabled')
        self.result_text.bind('<Command-c>', self.copy_selection)
        self.result_text.bind('<Command-a>', self.select_all)
        tk.Frame(body, bg=PALETTE['border'], height=1).pack(fill='x', pady=(16, 12))
        footer = tk.Frame(body, bg=PALETTE['bg'])
        footer.pack(fill='x')
        self.speak_btn = button(footer, '朗读原文', self.speak, state='disabled')
        self.speak_btn.pack(side='left')
        self.copy_btn = button(footer, '复制', self.copy, state='disabled')
        self.copy_btn.pack(side='right')
        button(footer, '设置…', lambda: self.root.event_generate('<<YikeSettings>>')).pack(side='right', padx=8)
        for widget in (header, name, source):
            widget.bind('<ButtonPress-1>', self.start_drag)
            widget.bind('<B1-Motion>', self.drag)
        self.position()
        w.deiconify()
        w.lift()
        remove_popup_shadow(w)
        logging.info('popup.shown')
        # Start outside-click listening after the gesture that opened the popup.
        w.after(300, lambda: self.listen(w))

    def listen(self, popup):
        if popup is not self.popup or not popup.winfo_exists():
            return
        self._listener = pynmouse.Listener(on_click=lambda x,y,b,p: self._outside.put((x,y)) if p else None)
        self._listener.start()

    def position(self):
        if self.dragged:
            return
        self.popup.update_idletasks()
        x, y = choose_popup_position(self.bounds or (*self.anchor, *self.anchor),
                                    self.popup.winfo_width(), self.popup.winfo_height(),
                                    get_work_area(*self.anchor))
        self.popup.geometry(f'{round(x):+d}{round(y):+d}')

    def _set_result(self, text):
        self._translation = text
        self.result_text.config(state='normal')
        self.result_text.delete('1.0', 'end')
        self.result_text.insert('1.0', text)
        self.result_text.config(state='disabled', fg=PALETTE['text'])
        self.result_text.update_idletasks()
        lines = self.result_text.count('1.0', 'end', 'displaylines')
        self.result_text.config(height=max(2, min(10, lines[0] if lines else 2)))
        self.copy_btn.config(state='normal')
        self.speak_btn.config(state='normal')
        self.position()

    def retranslate(self):
        global _request_sequence
        if not self._original:
            return
        with _request_guard:
            _request_sequence += 1
            self.request_id = _request_sequence
        token = self.request_id
        text = self._original
        languages = self.languages.values()
        settings = current_api_settings().copy()
        self._valid_result = False
        self._translation = ''
        self.direction.config(text=translation_direction(text, **languages))
        self.result_text.config(state='normal')
        self.result_text.delete('1.0', 'end')
        self.result_text.insert('1.0', '翻译中…')
        self.result_text.config(state='disabled', fg=PALETTE['muted'])
        self.copy_btn.config(state='disabled')
        def work():
            try:
                if not settings['api_key']:
                    raise RuntimeError('请先在设置 → 模型中保存 API Key。')
                result = request_translation(text, **settings, **languages)
                _ui_queue.put(('result', token, result))
            except Exception as error:
                message = str(error) if isinstance(error, RuntimeError) else error_message(error)
                _ui_queue.put(('error', token, message))
        threading.Thread(target=work, daemon=True).start()

    def swap_languages(self):
        self.languages.swap(self._original)
        if self._valid_result and self._translation:
            self._original = self._translation
            self.source.config(text=self._original[:240])
        self.retranslate()

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.pin.config(text='已固定' if self.pinned else '固定')

    def select_all(self, event=None):
        self.result_text.tag_add('sel', '1.0', 'end')
        return 'break'

    def copy_selection(self, event=None):
        try:
            pyperclip.copy(self.result_text.get('sel.first', 'sel.last'))
        except tk.TclError:
            self.copy()
        return 'break'

    def copy(self):
        if self._translation:
            pyperclip.copy(self._translation)
            self.copy_btn.config(text='已复制')
            popup = self.popup
            popup.after(1200, lambda: self.copy_btn.config(text='复制') if popup is self.popup else None)

    def speak(self):
        popup = self.popup
        self.speak_btn.config(text='朗读中…', state='disabled')
        def done():
            if popup is self.popup:
                self.speak_btn.config(text='朗读原文', state='normal')
        speak_text(self._original, done, popup)

    def start_drag(self, event):
        self.offset = (event.x_root-self.popup.winfo_x(), event.y_root-self.popup.winfo_y())

    def drag(self, event):
        self.dragged = True
        x, y = event.x_root-self.offset[0], event.y_root-self.offset[1]
        left, top, right, bottom = get_work_area(x, y)
        x = max(left, min(x, right-self.popup.winfo_width()))
        y = max(top, min(y, bottom-self.popup.winfo_height()))
        self.popup.geometry(f'{round(x):+d}{round(y):+d}')


def update_appearance(root, mode='system'):
    from yike_theme import LIGHT_PALETTE, DARK_PALETTE
    old = PALETTE.copy()
    app = AppKit.NSApplication.sharedApplication()
    names = {'light': AppKit.NSAppearanceNameAqua, 'dark': AppKit.NSAppearanceNameDarkAqua}
    app.setAppearance_(AppKit.NSAppearance.appearanceNamed_(names[mode]) if mode in names else None)
    appearance = app.effectiveAppearance().bestMatchFromAppearancesWithNames_([
        AppKit.NSAppearanceNameAqua, AppKit.NSAppearanceNameDarkAqua])
    PALETTE.update(DARK_PALETTE if appearance == AppKit.NSAppearanceNameDarkAqua else LIGHT_PALETTE)
    replacements = {old[k]: PALETTE[k] for k in old}
    def visit(widget):
        for option in ('bg', 'fg', 'insertbackground', 'selectbackground', 'selectforeground', 'highlightbackground', 'highlightcolor'):
            try:
                color = str(widget.cget(option))
                if color in replacements:
                    widget.configure(**{option: replacements[color]})
            except tk.TclError:
                pass
        if isinstance(widget, YikeButton):
            widget.draw()
        for child in widget.winfo_children():
            visit(child)
    visit(root)


_input_state = '正在启动快捷键监听…'


def input_status_text():
    return _input_state


class InputService:
    def __init__(self, root, status):
        from yike_input import NativeKeyboard
        self.root, self.status = root, status
        self.mouse = None
        keys = {59: pynkb.Key.ctrl_l, 62: pynkb.Key.ctrl_r,
                55: pynkb.Key.cmd_l, 54: pynkb.Key.cmd_r,
                58: pynkb.Key.alt_l, 61: pynkb.Key.alt_r,
                56: pynkb.Key.shift_l, 60: pynkb.Key.shift_r, 53: pynkb.Key.esc}
        self.keyboard = NativeKeyboard(on_key_press, on_key_release, keys)
        self.started = self.keyboard.start()
        self.authorized = None
        self.tick()

    def tick(self):
        global _input_state
        allowed = accessibility_allowed()
        if allowed != self.authorized:
            _gesture.reset()
            self.keyboard.down.clear()
            self.authorized = allowed
            # Re-register global monitor after TCC permission changes.
            self.keyboard.stop()
            self.started = self.keyboard.start()
        if not allowed:
            _input_state = '快捷键：未获辅助功能授权。请到设置 → 快捷键授权译刻。'
        elif not self.started:
            _input_state = '快捷键：事件监控启动失败，请退出译刻后重新打开。'
        else:
            _input_state = f'快捷键已就绪：双击 {_hotkey_modifier}（{_double_click_interval:.2f} 秒）'
            if self.mouse is None or not self.mouse.is_alive():
                self.mouse = pynmouse.Listener(on_click=_mouse_selection.on_click, on_scroll=_mouse_selection.on_scroll)
                self.mouse.start()
        self.status.set(_input_state)
        self.root.after(2000, self.tick)

    def stop(self):
        self.keyboard.stop()
        if self.mouse:
            self.mouse.stop()
        self.mouse = None


class Application:
    def __init__(self, root):
        from yike_ui import MainWindow
        self.root = root
        self.commands = queue.Queue()
        self.editor = None
        self.main_window = None
        self.status = tk.StringVar(master=root, value='请先配置 API Key。' if not API_KEY else '就绪')
        self.input_status = tk.StringVar(master=root, value='正在启动快捷键监听…')
        root.bind('<Map>', lambda event: root.withdraw() if event.widget is root else None)
        root.protocol('WM_DELETE_WINDOW', root.withdraw)
        root.createcommand('::tk::mac::ReopenApplication', self.reopen)
        root.createcommand('::tk::mac::ShowPreferences', lambda: self.commands.put('settings'))
        root.createcommand('::tk::mac::Quit', lambda: self.commands.put('quit'))
        root.bind_all('<Command-comma>', lambda e: self.settings())
        root.bind('<<YikeSettings>>', lambda e: self.settings())
        menu = tk.Menu(root)
        app_menu = tk.Menu(menu, name='apple', tearoff=False)
        app_menu.add_command(label='关于译刻', command=self.about)
        app_menu.add_separator()
        app_menu.add_command(label='设置…', accelerator='⌘,', command=self.settings)
        app_menu.add_separator()
        app_menu.add_command(label='退出译刻', accelerator='⌘Q', command=root.quit)
        menu.add_cascade(label='译刻', menu=app_menu)
        root.config(menu=menu)
        root.bind_all('<Command-q>', lambda e: root.quit())
        self.icon = pystray.Icon('Yike', make_logo(), '译刻 Yike', pystray.Menu(
            pystray.MenuItem('打开译刻', lambda i, m: self.commands.put('main')),
            pystray.MenuItem('设置…', lambda i, m: self.commands.put('settings')),
            pystray.MenuItem('退出译刻', lambda i, m: self.commands.put('quit'))))
        self.icon.run_detached()
        # pystray may choose accessory mode; product requires a regular Dock app.
        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
        self.drain()
        self.appearance_tick()

    def appearance_tick(self):
        update_appearance(self.root, _read_config().get('settings', 'display_mode', fallback='system'))
        self.root.after(1500, self.appearance_tick)

    def reopen(self):
        # Cocoa can deliver reopen while Tk maps the first selection panel.
        # Never interpret that activation as a request for the manual editor.
        self.commands.put(('reopen', time.monotonic(), _popup_transition))

    def show(self):
        from yike_ui import MainWindow
        if self.main_window is None or not self.main_window.root.winfo_exists():
            window = tk.Toplevel(self.root)
            self.main_window = MainWindow(window, sys.modules[__name__], self.settings,
                                          self.status, self.input_status)
        window = self.main_window.root
        window.deiconify()
        window.state('normal')
        window.lift()
        AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        window.focus_force()

    def settings(self):
        from yike_ui import SettingsWindow
        if self.editor is None or not self.editor.window.winfo_exists():
            self.editor = SettingsWindow(self.root, sys.modules[__name__])
        self.editor.window.deiconify()
        self.editor.window.lift()
        self.editor.window.focus_force()

    def about(self):
        from tkinter import messagebox
        messagebox.showinfo('关于译刻', '译刻 Yike 1.1.0\n一刻即译。\nAPI Key 存入 macOS 钥匙串。\n翻译原文发送至所配置的模型服务；朗读使用 Microsoft 在线语音。', parent=self.root)

    def drain(self):
        try:
            while True:
                command = self.commands.get_nowait()
                if isinstance(command, tuple) and command[0] == 'reopen':
                    _, triggered_at, during_popup = command
                    if during_popup or triggered_at - _last_hotkey_trigger < 1.5:
                        continue
                    command = 'main'
                if command == 'quit':
                    self.root.quit()
                    return
                if command == 'main':
                    self.show()
                else:
                    self.settings()
        except queue.Empty:
            pass
        self.root.after(50, self.drain)


def setup_tray(root):
    return Application(root).icon


def main():
    if sys.platform != 'darwin':
        raise SystemExit('译刻仅支持 macOS。')
    if '--smoke-test-menu' in sys.argv:
        from yike_smoke import run
        run(sys.modules[__name__])
        return
    root = tk.Tk()
    root.withdraw()
    credential_error = ''
    try:
        apply_api_settings(load_api_settings())
    except CredentialError as error:
        credential_error = str(error)
    apply_hotkey_settings(load_hotkey_settings())
    # Missing credentials must not prevent the app or hotkey service starting.
    app = Application(root)
    update_appearance(root, _read_config().get('settings', 'display_mode', fallback='system'))
    inputs = InputService(root, app.input_status)
    # Start as a quiet selection utility; Dock/menu explicitly opens the editor.
    root.withdraw()
    if not API_KEY or credential_error:
        app.settings()
    if credential_error:
        app.status.set(credential_error)
    icon = app.icon
    popups = PopupManager(root)
    popups.status = app.status
    try:
        root.mainloop()
    finally:
        popups.close()
        inputs.stop()
        icon.stop()
        root.destroy()


if __name__ == '__main__':
    main()
