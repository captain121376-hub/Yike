"""Compact Tk macOS windows, shared monochrome controls, one palette."""
import queue
import threading
import tkinter as tk
from yike_theme import PALETTE as P
from yike_widgets import ChoiceRow, LinkButton, Stepper, Switch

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
    TITLES = {'general': '通用', 'hotkeys': '快捷键', 'model': '模型'}
    SUBTITLES = {
        'general': '登录启动与显示方式。',
        'hotkeys': '双击 Ctrl，译出选中文字。',
        'model': '连接你的模型，让翻译即刻发生。',
    }

    def __init__(self, root, backend, current=None, page='model'):
        self.backend = backend
        self.window = tk.Toplevel(root)
        self.window.title('译刻设置')
        self.window.geometry('700x520')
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
        self.permission = tk.StringVar()
        self.show_key = False
        self.testing = False
        self.outcomes = queue.Queue()
        self.status = tk.StringVar(value='尚未测试连接')
        self.error = tk.StringVar()
        self.footer_text = tk.StringVar()
        self.advanced = False
        self.page = page
        self.nav = {}
        self.status.trace_add('write', lambda *a: self._sync_footer())
        self.error.trace_add('write', lambda *a: self._sync_footer())
        self._build_shell()
        self.navigate(page)
        self.poll()

    def _build_shell(self):
        self.sidebar = tk.Frame(self.window, bg=P['bg'], width=176)
        self.sidebar.pack(side='left', fill='y')
        self.sidebar.pack_propagate(False)
        tk.Frame(self.window, bg=P['border'], width=1).pack(side='left', fill='y')
        self.content = tk.Frame(self.window, bg=P['bg'], padx=30, pady=24)
        self.content.pack(side='left', fill='both', expand=True)
        brand = tk.Frame(self.sidebar, bg=P['bg'])
        brand.pack(fill='x', padx=24, pady=(24, 0))
        label(brand, '译刻', 16, bold=True).pack(anchor='w')
        label(brand, 'Yike', 10, P['faint']).pack(anchor='w', pady=(2, 0))
        nav = tk.Frame(self.sidebar, bg=P['bg'])
        nav.pack(fill='x', pady=(34, 0))
        for key, text in self.TITLES.items():
            control = LinkButton(nav, text, lambda k=key: self.navigate(k), palette=P,
                                 font=(FONT, 13), marker=True, width=176, height=34)
            control.pack(fill='x')
            self.nav[key] = control
        label(self.sidebar, '一刻即译', 10, P['faint']).pack(side='bottom', anchor='w',
                                                           padx=24, pady=18)

    def navigate(self, page):
        self.page = page if page in self.nav else 'general'
        for name, control in self.nav.items():
            control.active = name == self.page
            control.draw()
        for child in self.content.winfo_children():
            child.destroy()
        self._build_page()

    def _build_page(self):
        header = tk.Frame(self.content, bg=P['bg'])
        header.pack(fill='x')
        label(header, self.TITLES[self.page], 19, bold=True).pack(anchor='w')
        label(header, self.SUBTITLES[self.page], 12, P['muted']).pack(anchor='w', pady=(5, 0))
        footer = self._footer()
        if self.page == 'model':
            button(footer, '保存', self.save, primary=True).pack(side='right')
            test = LinkButton(footer, '测试连接', self.test, palette=P,
                              font=(FONT, 12), color=P['muted'])
            if self.testing:
                test.enabled = False
                test.draw()
            test.pack(side='right', padx=(0, 18))
        self.body = tk.Frame(self.content, bg=P['bg'])
        self.body.pack(fill='both', expand=True, pady=(22, 0))
        if self.page == 'general':
            self._build_general()
        elif self.page == 'hotkeys':
            self._build_hotkeys()
        else:
            self._build_model()
        self._sync_footer()

    def _footer(self):
        footer = tk.Frame(self.content, bg=P['bg'])
        footer.pack(side='bottom', fill='x')
        tk.Frame(footer, bg=P['border'], height=1).pack(fill='x')
        row = tk.Frame(footer, bg=P['bg'])
        row.pack(fill='x', pady=(12, 0))
        self.footer_label = tk.Label(row, textvariable=self.footer_text, bg=P['bg'],
                                     fg=P['muted'], font=(FONT, 11), anchor='w',
                                     justify='left', wraplength=290)
        self.footer_label.pack(side='left', fill='x', expand=True)
        return row

    def _sync_footer(self):
        if not hasattr(self, 'footer_text'):
            return
        if self.error.get():
            text, ink = self.error.get(), P['text']
        elif getattr(self, 'page', None) == 'model':
            text, ink = self.status.get(), P['muted']
        else:
            text, ink = '修改会立即保存。', P['muted']
        self.footer_text.set(text)
        label = getattr(self, 'footer_label', None)
        if label is not None and label.winfo_exists():
            label.configure(fg=ink)

    def _build_general(self):
        self.startup_switch = self._setting_row(
            '登录时启动',
            lambda parent: Switch(parent, self.startup, self.toggle_startup, palette=P))
        self.display_choice = self._setting_row(
            '外观',
            lambda parent: ChoiceRow(
                parent,
                [('system', '跟随系统'), ('light', '浅色'), ('dark', '深色')],
                self.display, self.save_display, palette=P, font=(FONT, 13)))
        label(self.body, '选中文字，双击 Ctrl 查看译文。关闭主窗口后仍会监听快捷键。',
              12, P['muted'], wraplength=430, justify='left').pack(anchor='w', pady=(20, 0))

    def _build_hotkeys(self):
        options = [(key, title) for key, (title, _) in self.backend.HOTKEY_OPTIONS.items()]
        self.modifier_choice = self._setting_row(
            '触发键',
            lambda parent: ChoiceRow(parent, options, self.modifier,
                                     self.save_hotkey, palette=P, font=(FONT, 13)))
        self.interval_stepper = self._setting_row(
            '双击间隔',
            lambda parent: Stepper(
                parent, self.interval, self.save_hotkey, palette=P,
                step=.05, minimum=.2, maximum=1.,
                formatter=lambda value: f'{value:.2f} 秒'))
        self._setting_row(
            '辅助功能',
            lambda parent: LinkButton(parent, '打开系统设置', self.backend.open_permissions,
                                      palette=P, font=(FONT, 12), color=P['muted']),
            note_var=self.permission)
        label(self.body, '授权后监听器将自动重试，可在主窗口输入框选字试用。',
              12, P['muted'], wraplength=430, justify='left').pack(anchor='w', pady=(20, 0))

    def _build_model(self):
        self.field('模型', self.model)
        self.key_entry, self.key_visibility = self.field(
            'API Key', self.key, masked=not self.show_key,
            action=('隐藏' if self.show_key else '显示', self.toggle_key))
        self.advanced_link = LinkButton(
            self.body, '▾ 收起高级设置' if self.advanced else '▸ 高级设置',
            self.toggle_advanced, palette=P, font=(FONT, 12), color=P['muted'])
        self.advanced_link.pack(anchor='w')
        if self.advanced:
            tk.Frame(self.body, bg=P['bg'], height=14).pack(fill='x')
            self.field('接口地址', self.base)

    def _setting_row(self, title, factory, note_var=None):
        row = tk.Frame(self.body, bg=P['bg'])
        row.pack(fill='x')
        text = tk.Frame(row, bg=P['bg'])
        text.pack(side='left', fill='x', expand=True, pady=14)
        label(text, title, 13).pack(anchor='w')
        if note_var is not None:
            tk.Label(text, textvariable=note_var, bg=P['bg'], fg=P['muted'],
                     font=(FONT, 11), anchor='w', justify='left',
                     wraplength=360).pack(anchor='w', pady=(3, 0))
        control = factory(row)
        control.pack(side='right', pady=14, anchor='n')
        tk.Frame(self.body, bg=P['border'], height=1).pack(fill='x')
        return control

    def field(self, title, variable, masked=False, action=None):
        head = tk.Frame(self.body, bg=P['bg'])
        head.pack(fill='x')
        label(head, title, 11, P['muted']).pack(side='left')
        action_control = None
        if action:
            text, command = action
            action_control = LinkButton(head, text, command, palette=P, font=(FONT, 11))
            action_control.pack(side='right')
        row = tk.Frame(self.body, bg=P['bg'])
        row.pack(fill='x')
        entry = tk.Entry(row, textvariable=variable, show='•' if masked else '',
                         font=(FONT, 13), relief='flat', borderwidth=0,
                         highlightthickness=0, bg=P['bg'], fg=P['text'],
                         insertbackground=P['text'])
        entry.pack(fill='x', ipady=6)
        line = tk.Frame(row, bg=P['field_border'], height=1)
        line.pack(fill='x')
        entry.bind('<FocusIn>', lambda e: line.configure(bg=P['text']))
        entry.bind('<FocusOut>', lambda e: line.configure(bg=P['field_border']))
        tk.Frame(self.body, bg=P['bg'], height=16).pack(fill='x')
        return entry, action_control

    def toggle_key(self):
        self.show_key = not self.show_key
        if getattr(self, 'key_entry', None) is not None and self.key_entry.winfo_exists():
            self.key_entry.config(show='' if self.show_key else '•')
            self.key_visibility.text = '隐藏' if self.show_key else '显示'
            self.key_visibility.draw()
        else:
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
        self.backend.apply_hotkey_settings({'modifier': self.modifier.get(),
                                            'interval': self.interval.get()})

    def adjust(self, amount):
        self.interval.set(round(min(1., max(.2, self.interval.get()+amount)), 2))
        self.save_hotkey()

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
