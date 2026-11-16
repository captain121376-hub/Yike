"""Minimal macOS settings, matching design/yike-minimal-settings.svg."""
import queue
import threading
import tkinter as tk
from PIL import ImageTk, Image, ImageDraw
from yike_theme import PALETTE as P, make_logo
from yike_widgets import YikeButton, rounded_rect

FONT = 'SF Pro Text'


def label(parent, text, size=13, color=None, bold=False, background=None, **kw):
    return tk.Label(parent, text=text, bg=background or parent.cget('bg'), fg=color or P['text'],
                    font=(FONT, -size, 'bold' if bold else 'normal'), anchor='w', **kw)


def button(parent, text, command, primary=False, **kw):
    kw.setdefault('plain', not primary)
    return YikeButton(parent, text=text, command=command, palette=P,
                      primary=primary, font=(FONT, -13), **kw)


def nav_icon(name, master):
    image = Image.new('RGBA', (60, 60))
    d = ImageDraw.Draw(image)
    color = P['muted']
    if name in ('general', 'appearance', 'about'):
        d.ellipse((9, 9, 51, 51), outline=color, width=4)
        if name == 'general':
            d.ellipse((23, 23, 37, 37), outline=color, width=4)
        elif name == 'appearance':
            d.pieslice((9, 9, 51, 51), 90, 270, fill=color)
        else:
            d.line((30, 27, 30, 42), fill=color, width=4)
            d.ellipse((28, 18, 32, 22), fill=color)
    elif name == 'model':
        d.rounded_rectangle((13, 13, 47, 47), 7, outline=color, width=4)
        for offset in (22, 38):
            for line in ((offset,5,offset,13),(offset,47,offset,55),
                         (5,offset,13,offset),(47,offset,55,offset)):
                d.line(line, fill=color, width=4)
    else:
        d.rounded_rectangle((6, 14, 54, 46), 6, outline=color, width=4)
        for x in (16, 29, 42):
            d.line((x, 24, x+3, 24), fill=color, width=4)
        d.line((17, 36, 43, 36), fill=color, width=4)
    return ImageTk.PhotoImage(image.resize((20,20), Image.Resampling.LANCZOS), master=master)


def visibility_icon(visible, master):
    """Draw a monochrome eye; a slash indicates that the secret is hidden."""
    image = Image.new('RGBA', (60, 60))
    d = ImageDraw.Draw(image)
    color = P['muted']
    top = [(4, 30), (14, 20), (24, 15), (30, 14), (36, 15), (46, 20), (56, 30)]
    bottom = [(56, 30), (46, 40), (36, 45), (30, 46), (24, 45), (14, 40), (4, 30)]
    d.line(top, fill=color, width=4, joint='curve')
    d.line(bottom, fill=color, width=4, joint='curve')
    d.ellipse((25, 25, 35, 35), fill=color)
    if not visible:
        d.line((10, 10, 50, 50), fill=color, width=4)
    return ImageTk.PhotoImage(image.resize((18, 18), Image.Resampling.LANCZOS), master=master)


class SettingsWindow:
    def __init__(self, root, backend, current=None, page='model'):
        self.backend = backend
        current = current or backend.current_api_settings()
        self.window = tk.Toplevel(root)
        self.window.title('译刻设置')
        self.window.configure(bg=P['bg'])
        self.window.geometry('804x558')
        self.window.resizable(False, False)
        self.window.grab_set()
        self.window.lift()
        self.result = None
        self.key = tk.StringVar(value=current.get('api_key', ''))
        self.base = tk.StringVar(value=current.get('base_url') or backend.DEFAULT_BASE_URL)
        self.model = tk.StringVar(value=current.get('model') or backend.MODEL)
        hotkey = backend.load_hotkey_settings()
        self.modifier = tk.StringVar(value=hotkey['modifier'])
        self.interval = tk.DoubleVar(value=hotkey['interval'])
        self.startup = backend.is_startup_enabled()
        self.startup_original = self.startup
        self.show_key = False
        self.testing = False
        self.outcomes = queue.Queue()
        self.status = tk.StringVar(value='尚未测试')
        self.error = tk.StringVar()
        self.sidebar = tk.Frame(self.window, bg=P['sidebar'], width=184)
        self.sidebar.pack(side='left', fill='y')
        self.sidebar.pack_propagate(False)
        self.logo = ImageTk.PhotoImage(make_logo(size=30), master=self.window)
        tk.Label(self.sidebar, image=self.logo, bg=P['sidebar']).place(x=20, y=34)
        label(self.sidebar, '译刻', bold=True).place(x=60, y=34)
        label(self.sidebar, 'Yike', 12, P['muted']).place(x=60, y=54)
        self.nav = {}
        for i, (key, text) in enumerate([('general', '通用'), ('model', '模型服务'),
                                        ('appearance', '外观'), ('hotkeys', '快捷键'),
                                        ('about', '关于译刻')]):
            control = button(self.sidebar, text, lambda k=key: self.navigate(k),
                             plain=True, align='left', icon_photo=nav_icon(key, self.window))
            control.place(x=12, y=110+i*40, width=160, height=34)
            self.nav[key] = control
        label(self.sidebar, '一刻即译', 12, P['muted']).place(x=24, y=514)
        self.content = tk.Frame(self.window, bg=P['bg'])
        self.content.pack(side='left', fill='both', expand=True)
        self.window.bind('<Escape>', lambda e: self.window.destroy())
        self.window.bind('<Return>', lambda e: self.save())
        self.window.bind('<Command-s>', lambda e: self.save())
        self.navigate(page)
        self.window.after(80, self.poll)
        self.window.update_idletasks()
        self.window.geometry(f'+{max(0,(root.winfo_screenwidth()-804)//2)}+{max(30,(root.winfo_screenheight()-558)//2)}')

    def heading(self, title, subtitle):
        label(self.content, title, 24, bold=True).place(x=36, y=30)
        label(self.content, subtitle, 12, P['muted']).place(x=36, y=64)

    def field(self, title, variable, x, y, width, masked=False):
        label(self.content, title, bold=True).place(x=x, y=y)
        frame = tk.Canvas(self.content, bg=P['bg'], highlightthickness=0)
        frame.place(x=x, y=y+28, width=width, height=36)

        def draw_border(focused=False):
            frame.delete('field_border')
            border = rounded_rect(frame, (0, 0, width, 36), 7, fill=P['bg'],
                                  outline=P['accent'] if focused else P['field_border'])
            frame.addtag_withtag('field_border', border)

        draw_border()
        entry = tk.Entry(frame, textvariable=variable, show='•' if masked else '',
                         font=(FONT, -13), bg=P['bg'], fg=P['text'], relief='flat',
                         highlightthickness=0, insertbackground=P['text'],
                         selectbackground=P['selection'], selectforeground=P['on_accent'])
        entry.place(x=10, y=7, width=width-20, height=22)
        entry.bind('<FocusIn>', lambda event: draw_border(True))
        entry.bind('<FocusOut>', lambda event: draw_border(False))
        return entry

    def navigate(self, page):
        self.page = page
        for name, control in self.nav.items():
            control.primary = False
            control.plain = name != page
            control.palette = {**P, 'surface': '#e9e9e9' if name == page else P['surface']}
            control.draw()
        for child in self.content.winfo_children():
            child.destroy()
        if page == 'model':
            self.heading('模型服务', '连接你的模型，让翻译即刻发生。')
            label(self.content, '服务提供商', bold=True).place(x=36, y=100)
            card = tk.Canvas(self.content, bg='white', highlightthickness=0)
            card.place(x=36, y=130, width=548, height=58)
            rounded_rect(card, (0, 0, 548, 58), 10, fill='#fafafa', outline=P['border'])
            label(card, 'DeepSeek' if 'api.deepseek.com' in self.base.get() else '自定义接口', bold=True, background='#fafafa').place(x=16, y=10)
            label(card, 'OpenAI 兼容接口', 12, P['muted'], background='#fafafa').place(x=16, y=31)
            self.key_entry = self.field('API Key', self.key, 36, 212, 548, not self.show_key)
            label(self.content, '仅保存在本机', 12, P['muted']).place(x=466, y=212)
            self.field('接口地址', self.base, 36, 290, 268)
            self.field('模型', self.model, 320, 290, 264)
            label(self.content, '支持 OpenAI 兼容接口，可填写完整请求地址。', 12, P['muted']).place(x=36, y=368)
            button(self.content, '测试中…' if self.testing else '测试连接', self.test,
                   state='disabled' if self.testing else 'normal').place(x=36, y=400, width=92, height=30)
            tk.Label(self.content, textvariable=self.status, bg='white', fg=P['muted'],
                     font=(FONT, -12), anchor='w', wraplength=350).place(x=144, y=401, width=404, height=38)
            self.key_visibility = button(
                self.content, '', self.toggle_key, compact=True,
                icon_photo=visibility_icon(self.show_key, self.window))
            self.key_visibility.place(x=540, y=244, width=32, height=28)
            # Leave room for the visibility action at the end of the key field.
            self.key_entry.place_configure(width=484)
        elif page == 'general':
            self.heading('通用', '管理译刻的日常运行方式。')
            label(self.content, '登录时启动译刻', bold=True).place(x=36, y=122)
            label(self.content, '在菜单栏待命，随时翻译选中的文字。', 12, P['muted']).place(x=36, y=151)
            button(self.content, '已开启' if self.startup else '已关闭', self.toggle_startup,
                   primary=self.startup).place(x=480, y=120, width=100, height=30)
        elif page == 'appearance':
            self.heading('外观', '黑白之间，专注文字本身。')
            label(self.content, '极简主义', 17, bold=True).place(x=36, y=122)
            label(self.content, '单色图标 · 浅色阅读背景 · 一致的控件与间距', 13, P['muted']).place(x=36, y=155)
            sample = tk.Frame(self.content, bg=P['sidebar'], padx=24, pady=24)
            sample.place(x=36, y=206, width=548, height=154)
            label(sample, 'A little progress, every day.', 13, P['muted']).pack(anchor='w')
            label(sample, '每天进步一点点。', 22).pack(anchor='w', pady=(16, 0))
        elif page == 'hotkeys':
            self.heading('快捷键', '选中文字，双击触发键即可翻译。')
            label(self.content, '触发键', bold=True).place(x=36, y=124)
            for i, (key, (text, _)) in enumerate(self.backend.HOTKEY_OPTIONS.items()):
                button(self.content, text, lambda k=key: self.select_key(k),
                       primary=self.modifier.get() == key).place(x=36+i*138, y=154, width=128, height=30)
            label(self.content, '双击间隔', bold=True).place(x=36, y=226)
            button(self.content, '−', lambda: self.adjust(-0.05)).place(x=36, y=258, width=32, height=30)
            label(self.content, f'{self.interval.get():.2f} 秒').place(x=88, y=263)
            button(self.content, '+', lambda: self.adjust(0.05)).place(x=168, y=258, width=32, height=30)
            label(self.content, '间隔越短越灵敏，范围为 0.20–1.00 秒。', 12, P['muted']).place(x=36, y=312)
        else:
            self.heading('关于译刻', 'Yike · 一刻即译')
            label(self.content, '选中文字，双击触发键。', 17, bold=True).place(x=36, y=124)
            label(self.content, '译刻会在选区附近显示译文。可复制、朗读或固定弹窗。\n\n'
                  '首次使用，请在系统设置中授予辅助功能权限。\n'
                  '翻译会把选中文字发送至你配置的模型服务。\n'
                  '朗读使用 Microsoft Edge 在线语音服务。\n\n'
                  'API Key 以明文保存在本机，请勿分享配置文件。',
                  13, P['muted'], justify='left', wraplength=530).place(x=36, y=164)
        tk.Frame(self.content, bg=P['border'], height=1).place(x=36, y=464, width=548)
        tk.Label(self.content, textvariable=self.error, bg='white', fg='#a12d23',
                 font=(FONT, -11), wraplength=350, anchor='w').place(x=36, y=482, width=350, height=52)
        button(self.content, '取消', self.window.destroy).place(x=424, y=490, width=72, height=30)
        button(self.content, '保存', self.save, primary=True).place(x=508, y=490, width=76, height=30)

    def toggle_key(self):
        self.show_key = not self.show_key
        self.navigate('model')

    def toggle_startup(self):
        self.startup = not self.startup
        self.navigate('general')

    def select_key(self, key):
        self.modifier.set(key)
        self.navigate('hotkeys')

    def adjust(self, amount):
        self.interval.set(round(min(1.0, max(0.2, self.interval.get()+amount)), 2))
        self.navigate('hotkeys')

    def test(self):
        if self.testing:
            return
        settings, error = self.backend.validate_api_settings(self.key.get(), self.base.get(), self.model.get())
        if error:
            self.error.set(error)
            return
        self.testing = True
        self.status.set('正在连接…')
        self.navigate('model')
        def work():
            try:
                self.backend.request_translation('Hello', **settings)
                self.outcomes.put('连接成功')
            except Exception:
                self.outcomes.put('连接失败，请检查接口、密钥及网络。')
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        if not self.window.winfo_exists():
            return
        try:
            self.status.set(self.outcomes.get_nowait())
            self.testing = False
            if self.page == 'model':
                self.navigate('model')
        except queue.Empty:
            pass
        self.window.after(80, self.poll)

    def save(self):
        settings, error = self.backend.validate_api_settings(self.key.get(), self.base.get(), self.model.get())
        if error:
            self.error.set(error)
            return
        try:
            self.backend.save_preferences(settings, self.modifier.get(), self.interval.get())
            if self.startup != self.startup_original:
                self.backend.set_startup(self.startup)
        except OSError:
            self.error.set('保存失败，请检查配置目录的写入权限。')
            return
        self.backend.apply_api_settings(settings)
        self.backend.apply_hotkey_settings({'modifier': self.modifier.get(), 'interval': self.interval.get()})
        self.result = settings
        self.window.destroy()
