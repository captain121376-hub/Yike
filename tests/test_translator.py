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
            self.assertIn('Error',t.translate('Hello'))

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

    def test_settings_save_persists_model_and_hotkey(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False), patch.object(t,'set_startup') as startup:
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            editor.modifier.set('option')
            editor.interval.set(.3)
            editor.save()
            startup.assert_not_called()
        self.assertEqual(t.load_api_key(),'sk-test')
        self.assertEqual(t.load_hotkey_settings()['modifier'],'option')
        self.assertEqual(editor.result['api_key'],'sk-test')

    def test_settings_key_visibility_uses_icon_and_toggles_mask(self):
        root=self.root()
        with patch.object(t,'is_startup_enabled',return_value=False):
            editor=SettingsWindow(root,t,{'api_key':'sk-test'})
            self.assertEqual(editor.key_visibility.text,'')
            self.assertIsNotNone(editor.key_visibility.icon_photo)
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
            self.assertEqual(popup.popup.winfo_width(),round(480*popup._scale))
            self.assertEqual(popup.popup.winfo_height(),round(316*popup._scale))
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

    def test_clipboard_pipeline_drops_concurrent_trigger(self):
        t._translation_lock.acquire()
        try:
            with patch.object(t,'get_mouse_pos') as mouse:
                t.translation_worker()
                mouse.assert_not_called()
        finally:
            t._translation_lock.release()
