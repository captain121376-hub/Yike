"""macOS regressions. No real API, clipboard, speech or LaunchAgent mutations."""
import configparser
import os
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

if sys.platform == 'darwin':
    import translator as t
    from yike_ui import SettingsWindow


@unittest.skipUnless(sys.platform == 'darwin', 'macOS application')
class TranslatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = Path(self.temp.name)/'translator_config.ini'
        p = patch.object(t, 'CONFIG_FILE', str(self.config))
        p.start()
        self.addCleanup(p.stop)

        self.secret = ''
        def write(secret):
            self.secret = secret
        for name, replacement in [('read_key', lambda: self.secret), ('write_key', write)]:
            patcher = patch.object(t, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        language_patch = patch.object(t, '_language_choices', {'source_lang': 'auto', 'target_lang': 'auto'})
        language_patch.start()
        self.addCleanup(language_patch.stop)
        t._gesture.reset()
        while not t._ui_queue.empty():
            t._ui_queue.get_nowait()

    def root(self):
        root = t.tk.Tk()
        root.withdraw()
        def cleanup():
            for job in root.tk.splitlist(root.tk.call('after', 'info')):
                root.after_cancel(job)
            root.destroy()
        self.addCleanup(cleanup)
        return root

    def test_native_menu_dispatch_in_subprocess(self):
        import subprocess
        result = subprocess.run([sys.executable, str(Path(t.__file__).resolve()),
                                 '--smoke-test-menu'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('MENU_SMOKE_OK', result.stdout)

    def test_fresh_and_saved_api_settings(self):
        self.assertEqual(t.load_api_key(), '')
        t.save_api_settings('sk-test')
        self.assertEqual(t.load_api_settings(), {'api_key':'sk-test','base_url':'','model':''})

    def test_legacy_key_stays_on_original_provider(self):
        self.config.write_text('[settings]\napi_key = old-test\n')
        settings = t.load_api_settings()
        self.assertEqual(settings['model'], 'glm-4-flash-250414')
        self.assertIn('bigmodel.cn', settings['base_url'])
        t.save_api_key('replacement')
        self.assertEqual(t.load_api_settings()['base_url'], settings['base_url'])

    def test_save_preferences_removes_old_appearance_only(self):
        self.config.write_text('[appearance]\ntheme = old\n[glass]\nblur = 20\n[other]\nkeep = yes\n')
        t.save_preferences({'api_key':'sk-test','base_url':'','model':''}, 'cmd', 0.35)
        cfg = t._read_config()
        self.assertFalse(cfg.has_section('appearance'))
        self.assertFalse(cfg.has_section('glass'))
        self.assertEqual(cfg.get('other','keep'), 'yes')
        self.assertEqual(t.load_hotkey_settings(), {'modifier':'cmd','interval':0.35})

    def test_short_key_valid_for_deepseek(self):
        self.assertIsNotNone(t.validate_api_settings('sk-test',t.DEFAULT_BASE_URL,t.MODEL)[0])
        self.assertIsNone(t.validate_api_settings('', '', '')[0])
        self.assertIsNone(t.validate_api_settings('sk-test','ftp://example.com','custom')[0])

    def test_translation_endpoint_and_thinking(self):
        response=Mock()
        response.json.return_value={'choices':[{'message':{'content':'  你好  '}}]}
        with patch.object(t.requests,'post',return_value=response) as post:
            self.assertEqual(t.request_translation('Hello','test'), '你好')
            self.assertEqual(post.call_args.args[0], 'https://api.deepseek.com/chat/completions')
            self.assertEqual(post.call_args.kwargs['json']['thinking'], {'type':'disabled'})
            t.request_translation('你好','test','https://example.com/v1','custom')
            self.assertNotIn('thinking',post.call_args.kwargs['json'])
            self.assertEqual(post.call_args.kwargs['json']['model'],'custom')

    def test_translation_errors_are_visible(self):
        with patch.object(t.requests,'post',side_effect=t.requests.Timeout('timeout')):
            self.assertIn('超时',t.translate('Hello'))

    def test_language_and_endpoint(self):
        self.assertEqual(t.detect_lang('中文 text'),'zh')
        self.assertEqual(t.detect_lang('Hello'),'en')
        self.assertEqual(t.chat_completions_url('https://example.com/chat/completions'),
                         'https://example.com/chat/completions')

    def test_launch_agent_escapes_paths(self):
        path=Path(self.temp.name)/'agent.plist'
        with patch.object(t,'_launch_agent_path',return_value=str(path)), \
             patch.object(t,'_launch_agent_program',return_value=['/tmp/a & b/译刻']), \
             patch.object(t.subprocess,'run'):
            t.set_startup(True)
            self.assertEqual(plistlib.loads(path.read_bytes())['ProgramArguments'], ['/tmp/a & b/译刻'])
            t.set_startup(False)
        self.assertFalse(path.exists())

    def test_popup_position_stays_in_work_area(self):
        x,y=t.choose_popup_position((900,700,950,740),480,300,(0,25,1000,780))
        self.assertGreaterEqual(x,0)
        self.assertLessEqual(x+480,1000)
        self.assertLessEqual(y+300,780)

    def test_settings_navigation_cancel_has_no_side_effect(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False):
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            for page in ('general','appearance','hotkeys','about','model'):
                editor.navigate(page)
                root.update()
            editor.key.set('changed')
            editor.window.destroy()
        self.assertFalse(self.config.exists())

    def test_settings_sidebar_uses_monochrome_controls(self):
        from tkinter import ttk
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False):
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            for page in ('general','hotkeys','model'):
                editor.navigate(page)
                root.update()
                pending=list(editor.window.winfo_children())
                while pending:
                    widget=pending.pop()
                    self.assertNotIsInstance(widget,(ttk.Checkbutton,ttk.Radiobutton,ttk.Combobox))
                    pending.extend(widget.winfo_children())
                self.assertTrue(editor.nav[page].active)
            editor.navigate('hotkeys')
            self.assertTrue(editor.nav['hotkeys'].active)
            self.assertFalse(editor.nav['general'].active)
            editor.navigate('about')
            self.assertEqual(editor.page,'general')
            editor.window.destroy()

    def test_settings_general_switch_and_display_persist(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False), \
             patch.object(t,'set_startup') as startup, \
             patch.object(t,'update_appearance') as appearance:
            editor=SettingsWindow(root,t,{'api_key':'sk-test'},page='general')
            editor.startup_switch.toggle()
            startup.assert_called_once_with(True)
            editor.display_choice.select(2)
            self.assertEqual(editor.display.get(),'dark')
            self.assertEqual(t._read_config().get('settings','display_mode'),'dark')
            appearance.assert_called_once()
            editor.window.destroy()

    def test_settings_hotkey_stepper_saves_interval(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False), \
             patch.object(t,'save_hotkey_settings') as save, \
             patch.object(t,'apply_hotkey_settings') as apply:
            editor=SettingsWindow(root,t,{'api_key':'sk-test'},page='hotkeys')
            editor.interval_stepper.adjust(1)
            self.assertAlmostEqual(editor.interval.get(),.45)
            save.assert_called_with('ctrl',.45)
            apply.assert_called_once()
            editor.window.destroy()

    def test_settings_save_persists_model_and_hotkey(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False), patch.object(t,'set_startup') as startup:
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            editor.modifier.set('option')
            editor.interval.set(.3)
            editor.save_hotkey()
            editor.save()
            editor.window.destroy()
            startup.assert_not_called()
        self.assertEqual(t.load_api_key(),'sk-test')
        self.assertEqual(t.load_hotkey_settings()['modifier'],'option')
        self.assertEqual(editor.result['api_key'],'sk-test')

    def test_settings_key_visibility_uses_icon_and_toggles_mask(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False):
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            self.assertEqual(editor.key_visibility.text, '显示')
            self.assertEqual(editor.key_entry.cget('show'),'•')
            editor.toggle_key()
            self.assertTrue(editor.show_key)
            self.assertEqual(editor.key_entry.cget('show'),'')
            editor.window.destroy()

    def test_connection_test_returns_on_main_thread(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False), \
             patch.object(t,'request_translation',return_value='你好') as request:
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            editor.test()
            for _ in range(100):
                import time
                root.update()
                time.sleep(.005)
                if not editor.testing:break
            self.assertEqual(editor.status.get(),'连接成功')
            request.assert_called_once()
            editor.window.destroy()

    def test_popup_pin_copy_and_result(self):
        root=self.root()
        popup=t.PopupManager(root,poll=False)
        self.addCleanup(popup.close)
        with patch.object(t,'get_work_area',return_value=(0,25,1400,1000)):
            popup._show('Hello','翻译中…',300,200)
            popup._set_result('你好')
            popup.toggle_pin()
            self.assertTrue(popup.pinned)
            with patch.object(t.pyperclip,'copy') as copy:
                popup.copy()
                copy.assert_called_once_with('你好')
            self.assertEqual(popup.result_text.get('1.0','end-1c'),'你好')
            popup.close()

    def test_popup_uses_stable_design_size_and_loading_style(self):
        root=self.root()
        popup=t.PopupManager(root,poll=False)
        self.addCleanup(popup.close)
        with patch.object(t,'get_work_area',return_value=(0,25,1400,1000)):
            popup._show('Hello','翻译中…',300,200)
            root.update()
            self.assertEqual(popup.popup.winfo_width(),400)
            self.assertGreaterEqual(popup.popup.winfo_height(),240)
            self.assertLessEqual(popup.popup.winfo_height(),480)
            self.assertEqual(popup.result_text.cget('fg'),t.PALETTE['muted'])
            popup._set_result('你好')
            self.assertEqual(popup.result_text.cget('fg'),t.PALETTE['text'])
            popup.close()

    def test_ctrl_c_gesture_does_not_trigger_translation(self):
        with patch.multiple(t,_ctrl_pressed=False,_last_ctrl_click_t=0.,_simulating=False,
                            _hotkey_modifier='ctrl'), patch.object(t.threading,'Thread') as thread:
            key=t.pynkb.Key.ctrl_l
            t.on_key_press(key)
            t.on_key_press(t.pynkb.KeyCode.from_char('c'))
            t.on_key_release(key)
            thread.assert_not_called()

    def test_double_ctrl_triggers_worker(self):
        with patch.multiple(t,_ctrl_pressed=False,_last_ctrl_click_t=0.,_simulating=False,
                            _hotkey_modifier='ctrl'), patch.object(t.threading,'Thread') as thread:
            key=t.pynkb.Key.ctrl_l
            t.on_key_press(key);t.on_key_release(key)
            t.on_key_press(key);t.on_key_release(key)
            thread.assert_called_once()

    def test_worker_shows_empty_selection_without_touching_clipboard(self):
        with patch.object(t, 'get_mouse_pos', return_value=(10, 10)), \
             patch.object(t, 'get_foreground_window', return_value=123), \
             patch.object(t, 'resolve_selection_bounds', return_value=None), \
             patch.object(t, 'selected_text', return_value=''), \
             patch.object(t.pyperclip, 'copy') as copy:
            t.translation_worker()
        messages = [t._ui_queue.get_nowait(), t._ui_queue.get_nowait()]
        self.assertEqual(messages[0][0], 'begin')
        self.assertIn('先选中', messages[1][2])
        copy.assert_not_called()

    def test_keychain_failure_preserves_plaintext_for_migration(self):
        self.config.write_text('[settings]\napi_key = old-test\n')
        with patch.object(t, 'write_key', side_effect=t.CredentialError('locked')):
            with self.assertRaises(t.CredentialError):
                t.load_api_settings()
        self.assertEqual(t._read_config().get('settings', 'api_key'), 'old-test')

    def test_keychain_migration_removes_plaintext_after_verification(self):
        self.config.write_text('[settings]\napi_key = old-test\n')
        t.load_api_settings()
        self.assertFalse(t._read_config().has_option('settings', 'api_key'))
        self.assertEqual(self.secret, 'old-test')
        self.assertIn('bigmodel.cn', t.load_api_settings()['base_url'])

    def test_popup_ignores_stale_result_and_closed_request(self):
        root = self.root()
        popup = t.PopupManager(root, poll=False)
        self.addCleanup(popup.close)
        with patch.object(t, '_request_sequence', 2), patch.object(t, 'get_work_area', return_value=(0, 0, 1200, 900)):
            t._ui_queue.put(('begin', 2, 20, 20, None))
            t._ui_queue.put(('result', 1, 'old'))
            t._ui_queue.put(('result', 2, 'latest'))
            popup._poll()
            self.assertEqual(popup._translation, 'latest')
            popup.close()
            t._ui_queue.put(('result', 2, 'late'))
            popup._poll()
            self.assertIsNone(popup.popup)

    def test_request_errors_are_classified_without_leaking_body(self):
        for status in (401, 429):
            response = t.requests.Response()
            response.status_code = status
            message = t.error_message(t.requests.HTTPError('SECRET', response=response))
            self.assertIn(str(status), message)
            self.assertNotIn('SECRET', message)

    def test_language_direction_updates_after_selection_arrives(self):
        self.assertEqual(t.detect_lang('日本語です'), 'ja')
        self.assertEqual(t.detect_lang('한국어'), 'ko')
        root = self.root()
        popup = t.PopupManager(root, poll=False)
        self.addCleanup(popup.close)
        with patch.object(t, '_request_sequence', 8), patch.object(t, 'get_work_area', return_value=(0, 0, 1200, 900)):
            t._ui_queue.put(('begin', 8, 20, 20, None))
            t._ui_queue.put(('source', 8, '中文测试'))
            popup._poll()
            self.assertEqual(popup.direction.cget('text'), '中文 → 英语')
            windows = [w for w in t.AppKit.NSApplication.sharedApplication().windows() if w.title() == '译刻翻译']
            self.assertTrue(windows)
            self.assertTrue(all(not w.hasShadow() for w in windows))

    def test_selection_is_captured_before_popup_is_queued(self):
        def read(pid, point=None):
            self.assertTrue(t._ui_queue.empty())
            return '你好'
        with patch.object(t, 'selected_text', side_effect=read), \
             patch.object(t, 'get_mouse_pos', return_value=(10, 10)), \
             patch.object(t, 'get_foreground_window', return_value=12), \
             patch.object(t, 'resolve_selection_bounds', return_value=None), \
             patch.object(t, 'API_KEY', 'test'), \
             patch.object(t, 'request_translation', return_value='Hello'):
            t.translation_worker()
        messages = [t._ui_queue.get_nowait() for _ in range(3)]
        self.assertEqual([m[0] for m in messages], ['begin', 'source', 'result'])
        self.assertEqual(messages[-1][-1], 'Hello')

    def test_hanging_selection_returns_visible_timeout(self):
        import threading
        gate = threading.Event()
        with patch.object(t, 'selected_text', side_effect=lambda pid: gate.wait(1)):
            try:
                with self.assertRaisesRegex(RuntimeError, '读取选区超时'):
                    t.capture_selection(12, timeout=.01)
            finally:
                gate.set()

    def test_fractional_selection_coordinates_render_chinese_result(self):
        root = self.root()
        popup = t.PopupManager(root, poll=False)
        self.addCleanup(popup.close)
        with patch.object(t, '_request_sequence', 22), patch.object(t, 'get_work_area', return_value=(-1200, 25, 1200, 900)):
            t._ui_queue.put(('begin', 22, 100, 200, (-410.5, 180.25, -220.75, 210.5)))
            t._ui_queue.put(('source', 22, '你好，世界'))
            t._ui_queue.put(('result', 22, 'Hello, world'))
            popup._poll()
            self.assertEqual(popup.direction.cget('text'), '中文 → 英语')
            self.assertEqual(popup.source.cget('text'), '你好，世界')
            self.assertEqual(popup.result_text.get('1.0', 'end-1c'), 'Hello, world')
            self.assertEqual(popup.request_id, 22)
            coordinates = t.choose_popup_position((10.5, 10.5, 30.25, 40.75), 400, 240, (0, 25, 1200, 900))
            self.assertTrue(all(isinstance(value, int) for value in coordinates))

    def test_selected_language_reaches_model_request(self):
        response = Mock()
        response.json.return_value = {'choices': [{'message': {'content': 'Bonjour'}}]}
        with patch.object(t.requests, 'post', return_value=response) as post:
            t.request_translation('你好', 'test', source_lang='zh', target_lang='fr')
        prompt = post.call_args.kwargs['json']['messages'][0]['content']
        self.assertIn('原文语言为中文', prompt)
        self.assertIn('翻译成法语', prompt)

    def test_main_language_swap_exchanges_successful_text_and_invalidates_old_request(self):
        from yike_ui import MainWindow
        root = self.root()
        editor = MainWindow(root, t, lambda: None)
        editor.source.insert('1.0', '你好')
        editor.result.config(state='normal')
        editor.result.insert('1.0', 'Hello')
        editor.result.config(state='disabled')
        editor.last_success = True
        token = editor.generation
        editor.swap_languages()
        self.assertEqual(editor.languages.values(), {'source_lang': 'en', 'target_lang': 'zh'})
        self.assertEqual(editor.source.get('1.0', 'end-1c'), 'Hello')
        self.assertEqual(editor.result.get('1.0', 'end-1c'), '你好')
        self.assertGreater(editor.generation, token)

    def test_popup_language_change_uses_captured_source(self):
        root = self.root()
        popup = t.PopupManager(root, poll=False)
        self.addCleanup(popup.close)
        with patch.object(t, 'get_work_area', return_value=(0, 0, 1200, 900)), \
             patch.object(t, 'API_KEY', 'test'), \
             patch.object(t, 'request_translation', return_value='Bonjour') as request:
            popup._show('你好', '翻译中…', 100, 100)
            popup.languages.target.set('法语')
            popup.retranslate()
            import time
            for _ in range(50):
                if request.called:
                    break
                time.sleep(.01)
            self.assertEqual(request.call_args.args[0], '你好')
            self.assertEqual(request.call_args.kwargs['target_lang'], 'fr')
            self.assertEqual(popup.direction.cget('text'), '中文 → 法语')
