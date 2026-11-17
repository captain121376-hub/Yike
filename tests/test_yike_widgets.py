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

    def test_borderless_button_invocation_and_disabled_state(self):
        import tkinter as tk
        from yike_widgets import YikeButton
        from yike_ui import button
        root = tk.Tk()
        self.addCleanup(root.destroy)
        callback = Mock()
        control = button(root, '复制', callback)
        self.assertIsInstance(control, YikeButton)
        self.assertTrue(control.plain)
        self.assertEqual(int(control.cget("highlightthickness")), 0)
        self.assertEqual(int(control.cget("borderwidth")), 0)
        control.invoke()
        callback.assert_called_once()
        control.config(state='disabled')
        control.invoke()
        self.assertEqual(callback.call_count, 1)
