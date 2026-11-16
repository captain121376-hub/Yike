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
import pyperclip
import pystray
import requests
from pynput import keyboard as pynkb
from pynput import mouse as pynmouse
from PIL import ImageTk
from yike_theme import MODEL, BASE_URL, PALETTE, api_settings_from_config, make_logo
from yike_widgets import YikeButton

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
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        cfg.write(f)


def load_api_settings() -> dict:
    """api_key, base_url and model; empty base_url / model mean the defaults."""
    cfg = _read_config()
    return api_settings_from_config(cfg)


def save_api_settings(api_key: str, base_url: str='', model: str=''):
    cfg = _read_config()
    if not cfg.has_section('settings'):
        cfg.add_section('settings')
    cfg['settings'].update(api_key=api_key, base_url=base_url, model=model, defaults_version='2')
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
    for ch in text:
        if '一' <= ch <= '鿿':
            return 'zh'
    return 'en'


def request_translation(text: str, api_key: str, base_url: str='', model: str='') -> str:
    prompt = f'请将以下中文翻译成英文，只输出翻译结果：\n{text}' if detect_lang(text) == 'zh' else f'请将以下英文翻译成中文，只输出翻译结果：\n{text}'
    from urllib.parse import urlsplit
    endpoint = chat_completions_url(base_url)
    payload = {'model': model.strip() or MODEL, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': 512, 'temperature': 0.3}
    if urlsplit(endpoint).hostname == 'api.deepseek.com':
        payload['thinking'] = {'type': 'disabled'}
    r = requests.post(endpoint, headers={'Authorization': f'Bearer {api_key}'}, json=payload, timeout=30)
    r.raise_for_status()
    return r.json()['choices'][0]['message']['content'].strip()


def translate(text: str) -> str:
    try:
        return request_translation(text, API_KEY, API_BASE_URL, API_MODEL)
    except Exception as e:
        return f'[Error: {e}]'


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
    return (px, py)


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


def translation_worker():
    if not _translation_lock.acquire(blocking=False):
        return
    try:
        mx, my = get_mouse_pos()
        selection_bounds = resolve_selection_bounds()
        try:
            old_clip = pyperclip.paste()
        except Exception:
            old_clip = ''
        pyperclip.copy('')
        send_ctrl_c()
        text = pyperclip.paste().strip()
        try:
            if old_clip:
                pyperclip.copy(old_clip)
        except Exception:
            pass
        if not text:
            return
        _ui_queue.put(('show', text, '翻译中…', mx, my, selection_bounds))
        _ui_queue.put(('update', translate(text)))
    finally:
        _translation_lock.release()


MAX_HOLD = 0.35


def on_key_press(key):
    global _ctrl_pressed, _ctrl_press_time, _other_key_in_ctrl, _simulating
    if _simulating:
        return
    if key in hotkey_keys(_hotkey_modifier):
        if not _ctrl_pressed:
            _ctrl_pressed = True
            _ctrl_press_time = time.time()
            _other_key_in_ctrl = False
    else:
        _mouse_selection.clear()
        if _ctrl_pressed:
            _other_key_in_ctrl = True


def on_key_release(key):
    global _ctrl_pressed, _last_ctrl_click_t, _simulating
    if _simulating:
        return
    if key not in hotkey_keys(_hotkey_modifier):
        return
    if not _ctrl_pressed:
        return
    hold = time.time() - _ctrl_press_time
    _ctrl_pressed = False
    if hold > MAX_HOLD or _other_key_in_ctrl:
        _last_ctrl_click_t = 0.0
        return
    now = time.time()
    if now - _last_ctrl_click_t < _double_click_interval:
        _last_ctrl_click_t = 0.0
        threading.Thread(target=translation_worker, daemon=True).start()
    else:
        _last_ctrl_click_t = now


def _hotkey_display_name() -> str:
    return HOTKEY_OPTIONS.get(load_hotkey_settings()['modifier'], HOTKEY_OPTIONS[DEFAULT_HOTKEY_MODIFIER])[0]


def save_preferences(settings: dict, modifier: str, interval: float):
    """Save the form together, retaining legacy API defaults and unrelated options."""
    cfg = _read_config()
    if not cfg.has_section('settings'):
        cfg.add_section('settings')
    cfg['settings'].update(**settings, defaults_version='2', hotkey_modifier=modifier,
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
        self._scale = ui_scale(root)
        if poll:
            self._poll()

    def _poll(self):
        try:
            while True:
                message = _ui_queue.get_nowait()
                if message[0] == 'show':
                    self._show(*message[1:])
                elif message[0] == 'update' and self.popup and self.popup.winfo_exists():
                    self._set_result(message[1])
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
        self.root.after(50, self._poll)

    def close(self):
        if self._listener:
            self._listener.stop()
            self._listener = None
        if self.popup and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None

    def _show(self, text, placeholder, x, y, selection_bounds=None):
        from yike_ui import label, button
        self.close()
        self._original = text
        self._translation = ''
        self.pinned = False
        self.anchor = (x, y)
        self.bounds = selection_bounds
        self.dragged = False
        w = self.popup = tk.Toplevel(self.root)
        w.configure(bg=PALETTE['bg'])
        # Keep short and long selections visually consistent with the approved design.
        w.minsize(round(480*self._scale), round(316*self._scale))
        w.overrideredirect(True)
        w.attributes('-topmost', True)
        w.bind('<Escape>', lambda e: self.close())
        body = tk.Frame(w, bg='white', padx=20, pady=16)
        body.pack(fill='both', expand=True)
        header = tk.Frame(body, bg='white')
        header.pack(fill='x', pady=(0, 12))
        self.logo = ImageTk.PhotoImage(make_logo(size=20), master=w)
        tk.Label(header, image=self.logo, bg='white').pack(side='left')
        name = label(header, '译刻', bold=True)
        name.pack(side='left', padx=8)
        button(header, '×', self.close, compact=True).pack(side='right')
        self.pin = button(header, '固定', self.toggle_pin)
        self.pin.pack(side='right', padx=(0, 8))
        tk.Frame(body, bg=PALETTE['border'], height=1).pack(fill='x', pady=(0, 16))
        direction = '中文 → 英语' if detect_lang(text) == 'zh' else '英语 → 中文'
        label(body, direction, 12, PALETTE['muted']).pack(anchor='w', pady=(0, 12))
        source = label(body, text if len(text) <= 240 else text[:240]+'…', 13,
                       PALETTE['muted'], justify='left', wraplength=round(440*self._scale))
        source.pack(anchor='w', pady=(0, 16))
        self.result_text = tk.Text(body, bg=PALETTE['bg'], fg=PALETTE['muted'],
                                   font=(SYS_FONT, -20), width=32, height=2,
                                   wrap='word', relief='flat', highlightthickness=0,
                                   borderwidth=0, selectbackground=PALETTE['selection'],
                                   selectforeground='white', padx=0, pady=0)
        self.result_text.pack(fill='both', expand=True)
        self.result_text.insert('1.0', placeholder)
        self.result_text.config(state='disabled')
        self.result_text.bind('<Command-c>', self.copy_selection)
        self.result_text.bind('<Command-a>', self.select_all)
        tk.Frame(body, bg=PALETTE['border'], height=1).pack(fill='x', pady=(16, 12))
        footer = tk.Frame(body, bg='white')
        footer.pack(fill='x')
        self.speak_btn = button(footer, '朗读原文', self.speak, state='disabled')
        self.speak_btn.pack(side='left')
        self.copy_btn = button(footer, '复制', self.copy, state='disabled')
        self.copy_btn.pack(side='right')
        for widget in (header, name, source):
            widget.bind('<ButtonPress-1>', self.start_drag)
            widget.bind('<B1-Motion>', self.drag)
        self.position()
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
        self.popup.geometry(f'+{x}+{y}')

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

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.pin.primary = self.pinned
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
        self.popup.geometry(f'+{x}+{y}')


def setup_tray(root):
    # Cocoa can call menu actions while Tcl has released its Python thread state.
    # Never call Tk (even after()) in these actions. A Tcl timer drains the queue.
    commands = queue.Queue()
    editor = None
    stopped = False

    def settings(page):
        def action(icon, item):
            commands.put(('settings', page))
        return action

    def quit_app(icon, item):
        commands.put(('quit', None))

    icon = pystray.Icon('Yike', make_logo(), '译刻 Yike · 一刻即译', pystray.Menu(
        pystray.MenuItem('设置…', settings('model')),
        pystray.MenuItem('快捷键…', settings('hotkeys')),
        pystray.MenuItem('关于译刻', settings('about')),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem('退出译刻', quit_app)))

    def drain():
        nonlocal editor, stopped
        try:
            while True:
                command, page = commands.get_nowait()
                if command == 'quit':
                    stopped = True
                    root.quit()
                    return
                from yike_ui import SettingsWindow
                if editor is None or not editor.window.winfo_exists():
                    editor = SettingsWindow(root, sys.modules[__name__], page=page)
                else:
                    editor.navigate(page)
                editor.window.deiconify()
                editor.window.lift()
                editor.window.focus_force()
        except queue.Empty:
            pass
        finally:
            if not stopped:
                root.after(50, drain)

    icon.run_detached()
    root.after(50, drain)
    return icon


def main():
    if sys.platform != 'darwin':
        raise SystemExit('译刻仅支持 macOS。')
    if '--smoke-test-menu' in sys.argv:
        from yike_smoke import run
        run(sys.modules[__name__])
        return
    root = tk.Tk()
    root.withdraw()
    apply_api_settings(load_api_settings())
    apply_hotkey_settings(load_hotkey_settings())
    while not API_KEY:
        if show_settings_dialog(root) is None:
            root.destroy()
            return
    keyboard = pynkb.Listener(on_press=on_key_press, on_release=on_key_release)
    mouse = pynmouse.Listener(on_click=_mouse_selection.on_click, on_scroll=_mouse_selection.on_scroll)
    keyboard.start()
    mouse.start()
    icon = setup_tray(root)
    popups = PopupManager(root)
    try:
        root.mainloop()
    finally:
        popups.close()
        keyboard.stop()
        mouse.stop()
        icon.stop()
        root.destroy()


if __name__ == '__main__':
    main()
