"""Isolated Cocoa-to-Tk menu smoke test, also runnable inside a built bundle."""
import tempfile
from pathlib import Path


def run(backend):
    root = backend.tk.Tk()
    root.withdraw()
    checks = []
    errors = []
    with tempfile.TemporaryDirectory(prefix='yike-menu-') as directory:
        original = backend.CONFIG_FILE
        backend.CONFIG_FILE = str(Path(directory)/'translator_config.ini')
        icon = backend.setup_tray(root)
        timers = []

        def trigger(index):
            def native_action(timer):
                # This must run in Cocoa's event dispatch, not a Tk callback.
                icon._menu_handle[0].performActionForItemAtIndex_(index)
            return native_action

        for delay, index in ((.15,0), (.55,1), (.95,2), (1.35,0), (1.8,4)):
            timers.append(backend.AppKit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(
                delay, False, trigger(index)))

        def check(expected, close=False):
            try:
                windows = [w for w in root.winfo_children() if w.winfo_exists()]
                assert len(windows) == 1, f'Expected one settings window, got {len(windows)}'
                title = [child.cget('text') for frame in windows[0].winfo_children()
                         for child in frame.winfo_children()
                         if isinstance(child, backend.tk.Label)]
                assert expected in title, f'Missing page: {expected}'
                checks.append(expected)
                if close:
                    windows[0].destroy()
            except Exception as error:
                errors.append(str(error))

        root.after(400, lambda: check('模型服务'))
        root.after(800, lambda: check('快捷键'))
        root.after(1200, lambda: check('关于译刻', close=True))
        root.after(1600, lambda: check('模型服务'))
        root.after(5000, root.quit)
        try:
            root.mainloop()
        finally:
            for timer in timers:
                timer.invalidate()
            icon.stop()
            for window in list(root.winfo_children()):
                window.destroy()
            for job in root.tk.splitlist(root.tk.call('after','info')):
                root.after_cancel(job)
            root.destroy()
            backend.CONFIG_FILE = original
    if errors or len(checks) != 4:
        raise RuntimeError(f'Menu smoke test failed: {errors}; checks={checks}')
    print('MENU_SMOKE_OK: settings, shortcuts, about, close/reopen, quit', flush=True)
