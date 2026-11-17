"""Shared rounded controls for Yike; no platform-native button bevels."""
import tkinter as tk
from tkinter import font as tkfont


def rounded_rect(canvas, box, radius=10, **kwargs):
    from PIL import Image, ImageDraw, ImageTk
    x0, y0, x1, y1 = box
    w, h = max(1, round(x1-x0)), max(1, round(y1-y0))
    image = Image.new('RGBA', (w*3, h*3))
    ImageDraw.Draw(image).rounded_rectangle(
        (1, 1, w*3-2, h*3-2), radius=radius*3,
        fill=kwargs.get('fill') or None, outline=kwargs.get('outline') or None,
        width=max(1, round(kwargs.get('width', 1)*3)))
    photo = ImageTk.PhotoImage(image.resize((w, h), Image.Resampling.LANCZOS), master=canvas)
    if not hasattr(canvas, 'rounded_images'):
        canvas.rounded_images = []
    canvas.rounded_images.append(photo)
    return canvas.create_image(x0, y0, image=photo, anchor='nw')


class YikeButton(tk.Canvas):
    """Keyboard-accessible button with hover, pressed, disabled and focus states."""
    def __init__(self, master, text='', command=None, palette=None, primary=False,
                 compact=False, **kwargs):
        self.plain = kwargs.pop('plain', False)
        self.align = kwargs.pop('align', 'center')
        self.icon_photo = kwargs.pop('icon_photo', None)
        self.palette = palette
        self.primary = primary
        self.text = text
        self.command = command
        self.button_state = kwargs.pop('state', 'normal')
        self.hovered = self.pressed = False
        self.keyboard_focus = False
        self.button_font = kwargs.pop('font', ('TkDefaultFont', -13))
        family, size, *weight = self.button_font
        self.button_font = (family, -abs(size), *weight)
        bg = kwargs.pop('bg', master.cget('bg'))
        for key in ('fg', 'activeforeground', 'activebackground', 'relief',
                    'borderwidth', 'padx', 'pady', 'cursor'):
            kwargs.pop(key, None)
        font = tkfont.Font(master, font=self.button_font)
        self.unit = master.winfo_fpixels('1i')/96
        width = (28 if compact else max(64, font.measure(text)/self.unit+24))*self.unit
        super().__init__(master, bg=bg, width=round(width), height=round(34*self.unit),
                         highlightthickness=0, borderwidth=0, takefocus=True, **kwargs)
        self.bind('<Configure>', lambda e=None: self.draw())
        self.bind('<Enter>', lambda e=None: self._hover(True))
        self.bind('<Leave>', lambda e=None: self._hover(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<FocusIn>', self._focus_in)
        self.bind('<FocusOut>', lambda e=None: self.draw())
        self.bind('<space>', lambda e=None: self.invoke())
        self.bind('<Return>', self._key)
        self.draw()

    def _focus_in(self, event):
        if not self.pressed:
            self.keyboard_focus = True
        self.draw()

    def _key(self, event):
        self.invoke()
        return 'break'

    def _hover(self, inside):
        self.hovered = inside
        if not inside:
            self.pressed = False
        self.draw()

    def _press(self, event):
        if self.button_state != 'disabled':
            self.keyboard_focus = False
            self.pressed = True
            self.focus_set()
            self.draw()

    def _release(self, event):
        activate = self.pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self.pressed = False
        self.draw()
        if activate:
            self.invoke()

    def invoke(self):
        if self.button_state != 'disabled' and self.command:
            return self.command()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs.update(cnf)
            cnf = None
        if not kwargs:
            return super().configure(cnf)
        self.text = kwargs.pop('text', self.text)
        self.button_state = kwargs.pop('state', self.button_state)
        for key in ('fg', 'activeforeground', 'activebackground'):
            kwargs.pop(key, None)
        if kwargs:
            super().configure(**kwargs)
        self.draw()

    config = configure

    def draw(self):
        p = self.palette
        if not p:
            return
        self.delete('all')
        self.rounded_images = []
        # place()/pack() can override the requested size without changing cget().
        # Use the mapped geometry so custom-height buttons stay centered and unclipped.
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = int(float(super().cget('width')))
        if h <= 1:
            h = int(float(super().cget('height')))
        disabled = self.button_state == 'disabled'
        fill = p['accent'] if self.primary and not disabled else p['surface']
        if (self.hovered or self.pressed) and not disabled:
            fill = p['selection'] if self.primary else p['surface']
        ink = p['muted'] if disabled else ('white' if self.primary else p['text'])
        if not self.plain or self.hovered or self.pressed:
            rounded_rect(self, (2, 2, w-2, h-2), 9*self.unit, fill=fill, outline='')
        if self.keyboard_focus and self.focus_get() is self:
            rounded_rect(self, (1, 1, w-1, h-1), 8*self.unit,
                         fill='', outline=p['accent'], width=1)
        if self.icon_photo:
            if self.text:
                self.create_image(14, h/2, image=self.icon_photo, anchor='w')
            else:
                self.create_image(w/2, h/2,
                                  image=self.icon_photo, anchor='center')
        if self.text:
            self.create_text(44 if self.align == 'left' else w/2,
                             h/2, text=self.text,
                             anchor='w' if self.align == 'left' else 'center',
                             font=self.button_font, fill=ink)
        super().configure(cursor='arrow')
