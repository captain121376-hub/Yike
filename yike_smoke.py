"""Native Cocoa menu dispatch and Tk window lifecycle, no credentials/network."""

def run(backend):
    root = backend.tk.Tk()
    root.withdraw()
    app = backend.Application(root)
    errors = []
    checks = []
    def check():
        try:
            # Exercise native status-menu callback, then drain on Tk thread.
            app.icon._menu_handle[0].performActionForItemAtIndex_(1)
            app.drain()
            assert app.editor.window.winfo_exists()
            app.editor.window.destroy()
            assert app.main_window is None
            assert root.state() == 'withdrawn'
            popup = backend.PopupManager(root, poll=False)
            popup._show('界面测试', '界面测试（未调用 API）', 100, 100)
            root.update()
            assert app.main_window is None
            assert root.state() == 'withdrawn'
            popup.close()
            # Reopen generated during panel mapping must not open the editor.
            root.tk.call('::tk::mac::ReopenApplication')
            app.drain()
            assert app.main_window is None
            backend._last_hotkey_trigger = float('-inf')
            root.tk.call('::tk::mac::ReopenApplication')
            app.drain()
            root.update()
            assert app.main_window.root.state() == 'normal'
            app.main_window.root.iconify()
            app.commands.put('main')
            app.drain()
            root.update()
            assert app.main_window.root.state() == 'normal'
            checks.append('hotkey popup without main window, menu, reopen, minimized restore')
        except Exception as error:
            errors.append(str(error))
        finally:
            root.quit()
    root.after(400, check)
    root.after(8000, root.quit)
    try:
        root.mainloop()
    finally:
        app.icon.stop()
        for job in root.tk.splitlist(root.tk.call('after', 'info')):
            root.tk.call('after', 'cancel', job)
        root.destroy()
    if errors or not checks:
        raise RuntimeError(f'Menu smoke failed: {errors}')
    print('MENU_SMOKE_OK: ' + ', '.join(checks), flush=True)
