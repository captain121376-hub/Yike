import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock


@unittest.skipUnless(sys.platform == 'darwin', 'Desktop UI')
class ButtonTests(unittest.TestCase):
    def test_disabled_and_cancelled_click_do_not_invoke(self):
        import tkinter as tk
        from yike_widgets import YikeButton
        from yike_theme import PALETTE
        root = tk.Tk()
        self.addCleanup(root.destroy)
        callback = Mock()
        button = YikeButton(root, text='复制', palette=PALETTE, command=callback)
        button.pack()
        root.update()
        button._press(SimpleNamespace())
        button._release(SimpleNamespace(x=-1, y=-1))
        callback.assert_not_called()
        button.config(state='disabled')
        button.invoke()
        callback.assert_not_called()
        button.config(state='normal', text='已复制')
        button.invoke()
        callback.assert_called_once_with()
        self.assertEqual(button._key(None), 'break')
        self.assertEqual(callback.call_count, 2)

    def test_custom_placed_height_centers_text_and_background(self):
        import tkinter as tk
        from yike_widgets import YikeButton
        from yike_theme import PALETTE
        root = tk.Tk()
        self.addCleanup(root.destroy)
        button = YikeButton(root, text='模型服务', palette=PALETTE)
        button.place(x=0, y=0, width=160, height=34)
        root.update()
        text = next(item for item in button.find_all()
                    if button.type(item) == 'text')
        background = next(item for item in button.find_all()
                          if button.type(item) == 'image')
        self.assertEqual(button.coords(text), [80.0, 17.0])
        self.assertEqual(button.bbox(background), (2, 2, 158, 32))

    def test_regular_button_is_plain_until_hovered(self):
        import tkinter as tk
        from yike_ui import button as create_button
        root = tk.Tk()
        self.addCleanup(root.destroy)
        button = create_button(root, '取消', None)
        button.pack()
        root.update()
        self.assertTrue(button.plain)
        self.assertFalse(any(button.type(item) == 'image'
                             for item in button.find_all()))
        button._hover(True)
        self.assertTrue(any(button.type(item) == 'image'
                            for item in button.find_all()))
        button._hover(False)
        self.assertFalse(any(button.type(item) == 'image'
                             for item in button.find_all()))

    def test_icon_only_button_is_centered(self):
        import tkinter as tk
        from yike_ui import visibility_icon
        from yike_widgets import YikeButton
        from yike_theme import PALETTE
        root = tk.Tk()
        self.addCleanup(root.destroy)
        button = YikeButton(root, text='', palette=PALETTE, plain=True,
                            icon_photo=visibility_icon(False, root), compact=True)
        button.place(x=0, y=0, width=32, height=28)
        root.update()
        icon = next(item for item in button.find_all()
                    if button.type(item) == 'image')
        self.assertEqual(button.coords(icon), [16.0, 14.0])
        self.assertFalse(any(button.type(item) == 'text'
                             for item in button.find_all()))
