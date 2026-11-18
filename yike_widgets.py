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


class LinkButton(tk.Canvas):
    """Text-only action. Chrome appears only on hover, focus or active state."""
    def __init__(self, master, text='', command=None, palette=None,
                 font=('SF Pro Text', 12), color=None, active=False,
                 underline=False, marker=False, align='left', **kwargs):
        self.palette = palette or {}
        self.text = text
        self.command = command
        self.color = color
        self.active = active
        self.show_underline = underline
        self.show_marker = marker
        self.align = align
        self.hovered = self.pressed = self.keyboard_focus = False
        self.enabled = True
        self.font = tkfont.Font(master, font=font)
        bg = kwargs.pop('bg', master.cget('bg'))
        width = kwargs.pop('width', self.font.measure(text) + 6)
        height = kwargs.pop('height', self.font.metrics('linespace') + 6)
        super().__init__(master, bg=bg, width=width, height=height,
                         highlightthickness=0, borderwidth=0, takefocus=True, **kwargs)
        self.bind('<Configure>', lambda e=None: self.draw())
        self.bind('<Enter>', lambda e=None: self._hover(True))
        self.bind('<Leave>', lambda e=None: self._hover(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<FocusIn>', self._focus_in)
        self.bind('<FocusOut>', lambda e=None: self._focus_out())
        self.bind('<space>', lambda e=None: self.invoke())
        self.bind('<Return>', lambda e=None: self.invoke())
        self.draw()

    def _hover(self, inside):
        self.hovered = inside
        self.draw()

    def _press(self, event):
        self.keyboard_focus = False
        self.pressed = True
        self.focus_set()
        self.draw()

    def _release(self, event):
        activate = (self.pressed and 0 <= event.x < self.winfo_width()
                    and 0 <= event.y < self.winfo_height())
        self.pressed = False
        self.draw()
        if activate:
            self.invoke()

    def _focus_in(self, event=None):
        self.keyboard_focus = True
        self.draw()

    def _focus_out(self, event=None):
        self.keyboard_focus = False
        self.draw()

    def invoke(self):
        if self.enabled and self.command:
            return self.command()

    def draw(self):
        p = self.palette
        if not p:
            return
        self.delete('all')
        self.rounded_images = []
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = int(float(super().cget('width')))
        if h <= 1:
            h = int(float(super().cget('height')))
        ink = self.color or (p['text'] if self.active else p['muted'])
        if self.hovered or self.pressed:
            ink = self.color or p['text']
        if not self.enabled:
            ink = p['faint']
        x = 24 if self.show_marker else 2
        anchor = 'w'
        if self.align == 'right':
            x, anchor = w-2, 'e'
        self.create_text(x, h/2, text=self.text, anchor=anchor,
                         font=self.font, fill=ink)
        if self.show_marker and self.active:
            self.create_rectangle(12, h/2-7, 14, h/2+7, fill=p['text'], width=0)
        if self.show_underline and self.active:
            width = self.font.measure(self.text)
            left = x if anchor == 'w' else x-width
            self.create_line(left, h-3, left+width, h-3, fill=ink, width=1.5)
        if self.keyboard_focus:
            width = self.font.measure(self.text)
            left = x-3 if anchor == 'w' else x-width-3
            self.create_rectangle(left, 1, left+width+6, h-2,
                                  outline=p['faint'], dash=(2, 2), width=1)
        super().configure(cursor='hand2' if self.enabled else 'arrow')


class Switch(tk.Canvas):
    """Monochrome on/off switch bound to a BooleanVar."""
    def __init__(self, master, variable, command=None, palette=None, **kwargs):
        self.palette = palette or {}
        self.variable = variable
        self.command = command
        self.hovered = self.keyboard_focus = False
        bg = kwargs.pop('bg', master.cget('bg'))
        super().__init__(master, bg=bg, width=38, height=22,
                         highlightthickness=0, borderwidth=0, takefocus=True, **kwargs)
        self.bind('<Configure>', lambda e=None: self.draw())
        self.bind('<Enter>', lambda e=None: self._hover(True))
        self.bind('<Leave>', lambda e=None: self._hover(False))
        self.bind('<Button-1>', lambda e=None: self.toggle())
        self.bind('<FocusIn>', lambda e=None: self._focus(True))
        self.bind('<FocusOut>', lambda e=None: self._focus(False))
        self.bind('<space>', lambda e=None: self.toggle())
        self.bind('<Return>', lambda e=None: self.toggle())
        self._trace = self.variable.trace_add('write', lambda *a: self.draw())
        self._trace_widget = self.variable
        self.bind('<Destroy>', self._unbind)
        self.draw()

    def _unbind(self, event):
        if event.widget is not self:
            return
        try:
            self._trace_widget.trace_remove('write', self._trace)
        except (tk.TclError, ValueError):
            pass

    def _hover(self, inside):
        self.hovered = inside
        self.draw()

    def _focus(self, inside):
        self.keyboard_focus = inside
        self.draw()

    def toggle(self):
        self.variable.set(not bool(self.variable.get()))
        if self.command:
            self.command()

    def draw(self):
        p = self.palette
        if not p:
            return
        self.delete('all')
        self.rounded_images = []
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = 38
        if h <= 1:
            h = 22
        on = bool(self.variable.get())
        if on:
            track, outline = p['accent'], p['accent']
            knob, knob_outline = p['on_accent'], p['accent']
        else:
            track = p['bg']
            outline = p['muted'] if self.hovered else p['field_border']
            knob, knob_outline = p['surface'], outline
        rounded_rect(self, (1, 1, w-1, h-1), (h-2)/2, fill=track,
                     outline=outline, width=1)
        pad = 4
        diameter = h-2*pad
        left = w-pad-diameter if on else pad
        self.create_oval(left, pad, left+diameter, pad+diameter,
                         fill=knob, outline=knob_outline, width=1)
        if self.keyboard_focus:
            self.create_rectangle(0, 0, w-1, h-1, outline=p['faint'],
                                  dash=(2, 2), width=1)
        super().configure(cursor='hand2')


class ChoiceRow(tk.Canvas):
    """Text options with a black underline for the current choice."""
    def __init__(self, master, options, variable, command=None, palette=None,
                 font=('SF Pro Text', 13), gap=22, **kwargs):
        self.palette = palette or {}
        self.options = list(options)
        self.variable = variable
        self.command = command
        self.font = tkfont.Font(master, font=font)
        self.gap = gap
        self.hovered = self.keyboard_focus = False
        self.hover_index = None
        self.offsets = []
        x = 2
        for _, title in self.options:
            self.offsets.append(x)
            x += self.font.measure(title) + gap
        bg = kwargs.pop('bg', master.cget('bg'))
        super().__init__(master, bg=bg, width=max(1, x-gap+4),
                         height=self.font.metrics('linespace')+10,
                         highlightthickness=0, borderwidth=0, takefocus=True, **kwargs)
        self.bind('<Configure>', lambda e=None: self.draw())
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e=None: self._hover(None))
        self.bind('<Button-1>', self._click)
        self.bind('<FocusIn>', lambda e=None: self._focus(True))
        self.bind('<FocusOut>', lambda e=None: self._focus(False))
        self.bind('<Left>', lambda e=None: self._arrow(-1))
        self.bind('<Right>', lambda e=None: self._arrow(1))
        self._trace = self.variable.trace_add('write', lambda *a: self.draw())
        self._trace_widget = self.variable
        self.bind('<Destroy>', self._unbind)
        self.draw()

    def _unbind(self, event):
        if event.widget is not self:
            return
        try:
            self._trace_widget.trace_remove('write', self._trace)
        except (tk.TclError, ValueError):
            pass

    def _index_at(self, x):
        for index, (_, title) in enumerate(self.options):
            left = self.offsets[index]
            if left-8 <= x <= left+self.font.measure(title)+8:
                return index
        return None

    def _motion(self, event):
        self._hover(self._index_at(event.x))

    def _hover(self, index):
        self.hover_index = index
        self.draw()

    def _focus(self, inside):
        self.keyboard_focus = inside
        self.draw()

    def _click(self, event):
        index = self._index_at(event.x)
        if index is not None:
            self.focus_set()
            self.select(index)

    def _arrow(self, delta):
        values = [value for value, _ in self.options]
        try:
            index = values.index(self.variable.get())
        except ValueError:
            index = 0
        self.select(max(0, min(len(values)-1, index+delta)))

    def select(self, index):
        value = self.options[index][0]
        if self.variable.get() != value:
            self.variable.set(value)
        if self.command:
            self.command()

    def draw(self):
        p = self.palette
        if not p:
            return
        self.delete('all')
        self.rounded_images = []
        h = self.winfo_height()
        if h <= 1:
            h = self.font.metrics('linespace')+10
        selected = self.variable.get()
        for index, (value, title) in enumerate(self.options):
            left = self.offsets[index]
            ink = p['text'] if value == selected else p['muted']
            if self.hover_index == index:
                ink = p['text']
            self.create_text(left, h/2-2, text=title, anchor='w',
                             font=self.font, fill=ink)
            if value == selected:
                self.create_line(left, h-2, left+self.font.measure(title), h-2,
                                 fill=ink, width=1.5)
        if self.keyboard_focus:
            values = [value for value, _ in self.options]
            index = values.index(selected) if selected in values else 0
            left = self.offsets[index]
            width = self.font.measure(self.options[index][1])
            self.create_rectangle(left-4, 0, left+width+4, h-1,
                                  outline=p['faint'], dash=(2, 2), width=1)
        super().configure(cursor='hand2')


class Stepper(tk.Canvas):
    """Bordered − value + control for a small numeric range."""
    def __init__(self, master, variable, command=None, palette=None, step=.05,
                 minimum=.2, maximum=1., formatter=None, **kwargs):
        self.palette = palette or {}
        self.variable = variable
        self.command = command
        self.step = step
        self.minimum = minimum
        self.maximum = maximum
        self.formatter = formatter or (lambda value: f'{value:.2f}')
        self.hover_zone = None
        self.keyboard_focus = False
        bg = kwargs.pop('bg', master.cget('bg'))
        super().__init__(master, bg=bg, width=108, height=28,
                         highlightthickness=0, borderwidth=0, takefocus=True, **kwargs)
        self.bind('<Configure>', lambda e=None: self.draw())
        self.bind('<Motion>', self._motion)
        self.bind('<Leave>', lambda e=None: self._hover(None))
        self.bind('<Button-1>', self._click)
        self.bind('<FocusIn>', lambda e=None: self._focus(True))
        self.bind('<FocusOut>', lambda e=None: self._focus(False))
        self.bind('<Left>', lambda e=None: self.adjust(-1))
        self.bind('<Right>', lambda e=None: self.adjust(1))
        self._trace = self.variable.trace_add('write', lambda *a: self.draw())
        self._trace_widget = self.variable
        self.bind('<Destroy>', self._unbind)
        self.draw()

    def _unbind(self, event):
        if event.widget is not self:
            return
        try:
            self._trace_widget.trace_remove('write', self._trace)
        except (tk.TclError, ValueError):
            pass

    def _zone_at(self, x, width):
        if x <= 28:
            return 'minus'
        if x >= width-28:
            return 'plus'
        return None

    def _motion(self, event):
        self._hover(self._zone_at(event.x, self.winfo_width() or 108))

    def _hover(self, zone):
        self.hover_zone = zone
        self.draw()

    def _focus(self, inside):
        self.keyboard_focus = inside
        self.draw()

    def _click(self, event):
        zone = self._zone_at(event.x, self.winfo_width() or 108)
        if zone:
            self.focus_set()
            self.adjust(-1 if zone == 'minus' else 1)

    def adjust(self, direction):
        value = round(float(self.variable.get()) + direction*self.step, 2)
        value = min(self.maximum, max(self.minimum, value))
        if value != self.variable.get():
            self.variable.set(value)
        if self.command:
            self.command()

    def draw(self):
        p = self.palette
        if not p:
            return
        self.delete('all')
        self.rounded_images = []
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = 108
        if h <= 1:
            h = 28
        rounded_rect(self, (1, 1, w-1, h-1), 7, fill=p['bg'],
                     outline=p['field_border'], width=1)
        minus_ink = p['text'] if self.hover_zone == 'minus' else p['muted']
        plus_ink = p['text'] if self.hover_zone == 'plus' else p['muted']
        self.create_text(16, h/2, text='−', font=('SF Pro Text', 14), fill=minus_ink)
        self.create_text(w-16, h/2, text='+', font=('SF Pro Text', 14), fill=plus_ink)
        self.create_text(w/2, h/2, text=self.formatter(float(self.variable.get())),
                         font=('SF Pro Text', 12), fill=p['text'])
        if self.keyboard_focus:
            self.create_rectangle(0, 0, w-1, h-1, outline=p['faint'],
                                  dash=(2, 2), width=1)
        super().configure(cursor='hand2')
