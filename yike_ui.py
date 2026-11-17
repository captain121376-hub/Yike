"""Compact Tk macOS windows, native ttk controls, one monochrome palette."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from yike_theme import PALETTE as P

FONT = 'SF Pro Text'


def label(parent, text, size=13, color=None, bold=False, background=None, **kw):
    return tk.Label(parent, text=text, bg=background or parent.cget('bg'), fg=color or P['text'],
                    font=(FONT, size, 'bold' if bold else 'normal'), anchor='w', **kw)


def button(parent, text, command, primary=False, **kw):
    from yike_widgets import YikeButton
    return YikeButton(parent, text=text, command=command, palette=P,
                      primary=primary, plain=not primary, font=(FONT, 13), **kw)


def text_area(parent, height):
    frame = tk.Frame(parent, bg=P['bg'])
    text = tk.Text(frame, height=height, wrap='word', font=(FONT, 13), relief='flat', borderwidth=0, highlightthickness=1, highlightbackground=P['border'], highlightcolor=P['border'],
                   bg=P['bg'], fg=P['text'], insertbackground=P['text'],
                   selectbackground=P['selection'], selectforeground=P['on_accent'], padx=8, pady=8)
    text.pack(fill='both', expand=True)
    frame.pack(fill='both', expand=True, pady=8)
    return text


class LanguageControls(tk.Frame):
    def __init__(self, parent, backend, changed, swap):
        super().__init__(parent, bg=P['bg'])
        from yike_languages import LANGUAGES
        self.backend = backend
        self.source_names = {'auto': '自动识别', **LANGUAGES}
        self.target_names = {'auto': '自动匹配', **LANGUAGES}
        current = backend.language_choices()
        self.source = tk.StringVar(value=self.source_names[current['source_lang']])
        self.target = tk.StringVar(value=self.target_names[current['target_lang']])
        self.controls = []
        for variable, names in ((self.source, self.source_names), (self.target, self.target_names)):
            if variable is self.target:
                button(self, '⇄', swap, compact=True).pack(side='left', padx=4)
            control = button(self, variable.get()+' ▾', None)
            menu = tk.Menu(control, tearoff=False)
            for title in names.values():
                menu.add_radiobutton(label=title, variable=variable, value=title,
                                     command=lambda: self.select(changed))
            control.command = lambda c=control, m=menu: m.tk_popup(c.winfo_rootx(), c.winfo_rooty()+c.winfo_height())
            variable.trace_add('write', lambda *args, v=variable, c=control: c.config(text=v.get()+' ▾'))
            control.pack(side='left')
            self.controls.append(control)

    def values(self):
        return {'source_lang': next(k for k, v in self.source_names.items() if v == self.source.get()),
                'target_lang': next(k for k, v in self.target_names.items() if v == self.target.get())}

    def select(self, changed):
        self.backend.set_language_choices(**self.values())
        changed()

    def swap(self, text):
        from yike_languages import resolve_languages
        values = self.values()
        source, target = resolve_languages(text, values['source_lang'], values['target_lang'], self.backend.detect_lang)
        self.source.set(self.source_names[target])
        self.target.set(self.target_names[source])
        self.backend.set_language_choices(**self.values())


class MainWindow:
    def __init__(self, root, backend, settings, status=None, input_status=None):
        self.root, self.backend = root, backend
        root.title('译刻 Yike')
        root.geometry('680x520')
        root.minsize(520, 440)
        root.configure(bg=P['bg'])
        root.protocol('WM_DELETE_WINDOW', root.withdraw)
        root.bind('<Command-w>', lambda e: root.withdraw())
        self.body = tk.Frame(root, bg=P['bg'], padx=24, pady=16)
        self.body.pack(fill='both', expand=True)
        header = tk.Frame(self.body, bg=P['bg'])
        header.pack(fill='x')
        label(header, '译刻', 22, bold=True).pack(side='left')
        button(header, '设置…', settings).pack(side='right')
        self.panes = tk.PanedWindow(self.body, orient='vertical', bg=P['bg'],
                                    borderwidth=0, relief='flat', sashwidth=8,
                                    sashrelief='flat', showhandle=False, opaqueresize=True,
                                    sashcursor='sb_v_double_arrow')
        self.panes.pack(fill='both', expand=True, pady=(8, 0))
        source_panel = tk.Frame(self.panes, bg=P['bg'])
        result_panel = tk.Frame(self.panes, bg=P['bg'])
        self.panes.add(source_panel, minsize=140, stretch='always')
        self.panes.add(result_panel, minsize=80, stretch='always')
        source_header = tk.Frame(source_panel, bg=P['bg'])
        source_header.pack(fill='x')
        label(source_header, '输入原文').pack(side='left', padx=(0, 8))
        self.languages = LanguageControls(source_header, backend, self.language_changed, self.swap_languages)
        self.languages.pack(side='left')
        self.source = text_area(source_panel, 5)
        actions = tk.Frame(source_panel, bg=P['bg'])
        actions.pack(fill='x')
        button(actions, '翻译', self.translate).pack(side='left')
        button(actions, '取消', self.cancel).pack(side='left', padx=8)
        button(actions, '复制译文', self.copy).pack(side='right')
        self.result = text_area(result_panel, 6)
        self.result.config(state='disabled')
        self.status = status if status is not None else tk.StringVar(value='请先在设置 → 模型中保存 API Key。' if not backend.API_KEY else '就绪')
        tk.Label(self.body, textvariable=self.status, bg=P['bg'], fg=P['muted'], wraplength=620, anchor='w').pack(fill='x')
        self.input_status = input_status if input_status is not None else tk.StringVar(value='正在启动快捷键监听…')
        tk.Label(self.body, textvariable=self.input_status, bg=P['bg'], fg=P['muted'], wraplength=620, anchor='w').pack(fill='x')
        self.outcomes = queue.Queue()
        self.generation = 0
        self.last_success = False
        self.poll()

    def language_changed(self):
        self.generation += 1
        self.last_success = False
        self.status.set('语言已切换，点击翻译。')

    def swap_languages(self):
        original = self.source.get('1.0', 'end-1c')
        translated = self.result.get('1.0', 'end-1c')
        self.languages.swap(original)
        if self.last_success and translated:
            self.source.delete('1.0', 'end')
            self.source.insert('1.0', translated)
            self.result.config(state='normal')
            self.result.delete('1.0', 'end')
            self.result.insert('1.0', original)
            self.result.config(state='disabled')
        self.language_changed()

    def cancel(self):
        self.generation += 1
        self.status.set('已取消显示本次结果；后台连接将按超时结束。')

    def translate(self):
        text = self.source.get('1.0', 'end-1c').strip()
        if not text or not self.backend.API_KEY:
            self.status.set('请输入原文。' if not text else '请先在设置 → 模型中保存 API Key。')
            return
        self.generation += 1
        token = self.generation
        settings = self.backend.current_api_settings().copy()
        languages = self.languages.values()
        self.last_success = False
        self.status.set('翻译中…')
        def work():
            try:
                self.outcomes.put((token, self.backend.request_translation(text, **settings, **languages), True))
            except Exception as error:
                self.outcomes.put((token, self.backend.error_message(error), False))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                token, text, success = self.outcomes.get_nowait()
                if token == self.generation:
                    self.last_success = success
                    self.status.set('翻译完成' if success else text)
                    self.result.config(state='normal')
                    self.result.delete('1.0', 'end')
                    self.result.insert('1.0', text if success else '')
                    self.result.config(state='disabled')
        except queue.Empty:
            pass
        self.root.after(60, self.poll)

    def copy(self):
        text = self.result.get('1.0', 'end-1c')
        if text:
            self.backend.pyperclip.copy(text)
            self.status.set('已复制译文')


class SettingsWindow:
    def __init__(self, root, backend, current=None, page='model'):
        self.backend = backend
        self.window = tk.Toplevel(root)
        self.window.title('译刻设置')
        self.window.geometry('680x480')
        self.window.resizable(False, False)
        self.window.configure(bg=P['bg'])
        self.window.bind('<Command-w>', lambda e: self.window.destroy())
        self.window.bind('<Escape>', lambda e: self.window.destroy())
        self.result = None
        current = current or backend.current_api_settings()
        self.key = tk.StringVar(value=current.get('api_key', ''))
        self.base = tk.StringVar(value=current.get('base_url') or backend.DEFAULT_BASE_URL)
        self.model = tk.StringVar(value=current.get('model') or backend.MODEL)
        hotkey = backend.load_hotkey_settings()
        self.modifier = tk.StringVar(value=hotkey['modifier'])
        self.interval = tk.DoubleVar(value=hotkey['interval'])
        self.display = tk.StringVar(value=backend._read_config().get('settings', 'display_mode', fallback='system'))
        self.startup = tk.BooleanVar(value=backend.is_startup_enabled())
        self.show_key = False
        self.testing = False
        self.outcomes = queue.Queue()
        self.status = tk.StringVar(value='尚未测试连接')
        self.error = tk.StringVar()
        self.advanced = False
        nav = tk.Frame(self.window, bg=P['bg'], padx=24, pady=8)
        nav.pack(fill='x')
        self.nav = {}
        for key, text in [('general', '通用'), ('hotkeys', '快捷键'), ('model', '模型')]:
            self.nav[key] = button(nav, text, lambda k=key: self.navigate(k))
            self.nav[key].pack(side='left', padx=(0, 8))
        self.content = tk.Frame(self.window, bg=P['bg'], padx=24, pady=8)
        self.content.pack(fill='both', expand=True)
        self.navigate(page)
        self.poll()

    def navigate(self, page):
        self.page = page if page in self.nav else 'general'
        for name, control in self.nav.items():
            control.plain = name != self.page
            control.config(state='normal')
        for child in self.content.winfo_children():
            child.destroy()
        titles = {'general': '通用', 'hotkeys': '快捷键', 'model': '模型'}
        label(self.content, titles[self.page], 22, bold=True).pack(anchor='w', pady=(0, 12))
        if self.page == 'general':
            ttk.Checkbutton(self.content, text='登录时启动', variable=self.startup, command=self.toggle_startup).pack(anchor='w', pady=8)
            label(self.content, '显示模式').pack(anchor='w', pady=8)
            row = tk.Frame(self.content, bg=P['bg'])
            row.pack(fill='x')
            for value, title in [('system', '跟随系统'), ('light', '浅色'), ('dark', '深色')]:
                ttk.Radiobutton(row, text=title, value=value, variable=self.display, command=self.save_display).pack(side='left', padx=(0, 16))
            label(self.content, '选中文字，双击 Ctrl 查看译文。关闭主窗口后仍会监听快捷键。', wraplength=600).pack(anchor='w', pady=24)
        elif self.page == 'hotkeys':
            label(self.content, '触发键').pack(anchor='w')
            row = tk.Frame(self.content, bg=P['bg'])
            row.pack(fill='x', pady=8)
            for key, (title, _) in self.backend.HOTKEY_OPTIONS.items():
                ttk.Radiobutton(row, text=title, value=key, variable=self.modifier, command=self.save_hotkey).pack(side='left', padx=(0, 16))
            label(self.content, '双击间隔（0.20–1.00 秒）').pack(anchor='w', pady=8)
            row = tk.Frame(self.content, bg=P['bg'])
            row.pack(fill='x')
            button(row, '−', lambda: self.adjust(-.05)).pack(side='left')
            label(row, f'{self.interval.get():.2f} 秒').pack(side='left', padx=16)
            button(row, '+', lambda: self.adjust(.05)).pack(side='left')
            self.permission = tk.StringVar()
            tk.Label(self.content, textvariable=self.permission, bg=P['bg'], fg=P['text'], wraplength=600, anchor='w').pack(fill='x', pady=16)
            button(self.content, '打开辅助功能设置', self.backend.open_permissions).pack(anchor='w')
            label(self.content, '授权后监听器将自动重试。可在主窗口输入框选字试用。', wraplength=600).pack(anchor='w', pady=16)
        else:
            self.field('服务商 / 模型', self.model)
            self.key_entry = self.field('API Key · macOS 钥匙串', self.key, masked=not self.show_key)
            row = tk.Frame(self.content, bg=P['bg'])
            row.pack(fill='x', pady=8)
            self.key_visibility = button(row, '隐藏' if self.show_key else '显示', self.toggle_key)
            self.key_visibility.pack(side='left')
            button(row, '保存密钥与模型', self.save).pack(side='left', padx=8)
            test = button(row, '测试连接', self.test)
            test.pack(side='left')
            if self.testing:
                test.config(state='disabled')
            button(self.content, '收起高级设置' if self.advanced else '高级设置', self.toggle_advanced).pack(anchor='w')
            if self.advanced:
                self.field('接口地址（默认 DeepSeek）', self.base)
            tk.Label(self.content, textvariable=self.status, bg=P['bg'], fg=P['muted'], anchor='w', wraplength=600).pack(fill='x', pady=8)
        tk.Label(self.content, textvariable=self.error, bg=P['bg'], fg=P['text'], anchor='w', wraplength=600).pack(fill='x', pady=8)

    def field(self, title, variable, masked=False):
        label(self.content, title, bold=True).pack(anchor='w', pady=(4, 4))
        frame = tk.Frame(self.content, bg=P['bg'], borderwidth=0, highlightthickness=1, highlightbackground=P['border'], highlightcolor=P['border'], padx=8, pady=6)
        frame.pack(fill='x', pady=(0, 4))
        entry = tk.Entry(frame, textvariable=variable, show='•' if masked else '', font=(FONT, 13),
                         relief='flat', borderwidth=0, highlightthickness=0,
                         bg=P['bg'], fg=P['text'], insertbackground=P['text'])
        entry.pack(fill='x')
        return entry

    def toggle_key(self):
        self.show_key = not self.show_key
        self.navigate('model')

    def toggle_advanced(self):
        self.advanced = not self.advanced
        self.navigate('model')

    def toggle_startup(self):
        try:
            self.backend.set_startup(self.startup.get())
            self.error.set('')
        except OSError:
            self.startup.set(self.backend.is_startup_enabled())
            self.error.set('无法修改登录启动项，请检查权限。')

    def save_hotkey(self):
        self.backend.save_hotkey_settings(self.modifier.get(), self.interval.get())
        self.backend.apply_hotkey_settings({'modifier': self.modifier.get(), 'interval': self.interval.get()})

    def adjust(self, amount):
        self.interval.set(round(min(1., max(.2, self.interval.get()+amount)), 2))
        self.save_hotkey()
        self.navigate('hotkeys')

    def save_display(self):
        cfg = self.backend._read_config()
        if not cfg.has_section('settings'):
            cfg.add_section('settings')
        cfg['settings']['display_mode'] = self.display.get()
        self.backend._write_config(cfg)
        self.backend.update_appearance(self.window._root(), self.display.get())

    def save(self):
        settings, error = self.backend.validate_api_settings(self.key.get(), self.base.get(), self.model.get())
        if error:
            self.error.set(error)
            return False
        try:
            self.backend.save_api_settings(**settings)
        except (OSError, self.backend.CredentialError) as error:
            self.error.set('保存失败；旧配置保留。请检查钥匙串和配置目录权限。')
            return False
        self.backend.apply_api_settings(settings)
        self.result = settings
        self.error.set('')
        self.status.set('已保存到钥匙串；尚未验证连接。')
        return True

    def test(self):
        if self.testing or not self.save():
            return
        settings = self.backend.current_api_settings().copy()
        self.testing = True
        self.status.set('正在连接…')
        self.navigate('model')
        def work():
            try:
                self.backend.request_translation('Hello', **settings)
                self.outcomes.put('连接成功')
            except Exception as error:
                self.outcomes.put(self.backend.error_message(error))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        if not self.window.winfo_exists():
            return
        if self.page == 'hotkeys':
            self.permission.set(self.backend.input_status_text())
        try:
            self.status.set(self.outcomes.get_nowait())
            self.testing = False
            if self.page == 'model':
                self.navigate('model')
        except queue.Empty:
            pass
        self.window.after(100, self.poll)
