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


@unittest.skipUnless(sys.platform == 'darwin', 'Desktop UI')
class MonochromeControlTests(unittest.TestCase):
    def root(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        return root

    def test_switch_toggles_variable_and_command(self):
        import tkinter as tk
        from yike_widgets import Switch
        from yike_theme import PALETTE
        root = self.root()
        variable = tk.BooleanVar(value=False)
        command = Mock()
        switch = Switch(root, variable, command=command, palette=PALETTE)
        switch.pack()
        root.update()
        self.assertFalse(variable.get())
        switch.toggle()
        self.assertTrue(variable.get())
        command.assert_called_once_with()
        switch.toggle()
        self.assertFalse(variable.get())
        self.assertEqual(command.call_count, 2)
        # The switch is drawn, not a native blue ttk control.
        self.assertTrue(switch.find_all())

    def test_choice_row_selects_by_click_and_keyboard(self):
        import tkinter as tk
        from types import SimpleNamespace
        from yike_widgets import ChoiceRow
        from yike_theme import PALETTE
        root = self.root()
        variable = tk.StringVar(value='light')
        command = Mock()
        row = ChoiceRow(root, [('system', '跟随系统'), ('light', '浅色'),
                               ('dark', '深色')], variable, command, palette=PALETTE)
        row.pack()
        root.update()
        row._click(SimpleNamespace(x=row.offsets[0] + 2))
        self.assertEqual(variable.get(), 'system')
        row._arrow(1)
        self.assertEqual(variable.get(), 'light')
        row._arrow(-1)
        self.assertEqual(variable.get(), 'system')
        self.assertEqual(command.call_count, 3)
        self.assertTrue(row.find_all())

    def test_stepper_clamps_and_saves(self):
        import tkinter as tk
        from yike_widgets import Stepper
        from yike_theme import PALETTE
        root = self.root()
        variable = tk.DoubleVar(value=.4)
        command = Mock()
        stepper = Stepper(root, variable, command, palette=PALETTE,
                          step=.05, minimum=.2, maximum=.5)
        stepper.pack()
        root.update()
        stepper.adjust(1)
        self.assertAlmostEqual(variable.get(), .45)
        for _ in range(10):
            stepper.adjust(1)
        self.assertAlmostEqual(variable.get(), .5)
        for _ in range(20):
            stepper.adjust(-1)
        self.assertAlmostEqual(variable.get(), .2)
        self.assertEqual(command.call_count, 31)

    def test_link_button_invokes_and_marks_active_page(self):
        from yike_widgets import LinkButton
        from yike_theme import PALETTE
        root = self.root()
        callback = Mock()
        control = LinkButton(root, '模型', callback, palette=PALETTE,
                             marker=True, width=160, height=32)
        control.pack()
        root.update()
        control.invoke()
        callback.assert_called_once_with()
        self.assertFalse(any(control.type(item) == 'rectangle'
                             for item in control.find_all()))
        control.active = True
        control.draw()
        self.assertTrue(any(control.type(item) == 'rectangle'
                            for item in control.find_all()))
