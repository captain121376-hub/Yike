import configparser
import unittest

from yike_theme import PALETTE, api_settings_from_config


class MigrationTests(unittest.TestCase):
    def settings(self, text):
        cfg = configparser.ConfigParser()
        cfg.read_string(text)
        return api_settings_from_config(cfg)

    def test_old_key_keeps_glm_endpoint_and_model(self):
        settings = self.settings('[settings]\napi_key = old-test-key\n')
        self.assertEqual(settings['base_url'], 'https://open.bigmodel.cn/api/paas/v4')
        self.assertEqual(settings['model'], 'glm-4-flash-250414')

    def test_new_key_uses_new_defaults(self):
        settings = self.settings('[settings]\napi_key = sk-test\ndefaults_version = 2\n')
        self.assertEqual(settings['base_url'], '')
        self.assertEqual(settings['model'], '')

    def test_old_custom_provider_is_preserved(self):
        settings = self.settings('[settings]\napi_key = old-test\n'
                                 'base_url = https://example.com\nmodel = custom\n')
        self.assertEqual(settings['base_url'], 'https://example.com')
        self.assertEqual(settings['model'], 'custom')

    def test_fresh_config_has_no_legacy_endpoint(self):
        self.assertEqual(self.settings(''), {'api_key': '', 'base_url': '', 'model': ''})

    def test_minimal_palette_is_monochrome(self):
        for color in PALETTE.values():
            if color.startswith('#'):
                self.assertEqual(color[1:3], color[3:5])
                self.assertEqual(color[3:5], color[5:7])
