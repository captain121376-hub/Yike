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
            root.withdraw()
            root.tk.call('::tk::mac::ReopenApplication')
            app.drain()
            root.update()
            assert root.state() == 'normal'
            root.iconify()
            app.commands.put('main')
            app.drain()
            root.update()
            assert root.state() == 'normal'
            checks.append('menu, reopen, minimized restore')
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
            root.after_cancel(job)
        root.destroy()
    if errors or not checks:
        raise RuntimeError(f'Menu smoke failed: {errors}')
    print('MENU_SMOKE_OK: ' + ', '.join(checks), flush=True)
