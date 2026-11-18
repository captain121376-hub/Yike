"""Yike brand palettes and safe configuration migration (no GUI dependencies)."""

MODEL = 'deepseek-flash'
BASE_URL = 'https://api.deepseek.com'
LEGACY_MODEL = 'glm-4-flash-250414'
LEGACY_BASE_URL = 'https://open.bigmodel.cn/api/paas/v4'
PALETTE = dict(bg='#ffffff', surface='#f4f4f4', sidebar='#f7f7f7',
               text='#202020', muted='#6f6f6f', faint='#9a9a9a', border='#e6e6e6',
               field_border='#d8d8d8', accent='#252525',
               selection='#414141', on_accent='#ffffff')


def api_settings_from_config(cfg):
    settings = {key: cfg.get('settings', key, fallback='').strip()
                for key in ('api_key', 'base_url', 'model')}
    # Before Yike, empty endpoint/model meant GLM. Never send that key to DeepSeek.
    if settings['api_key'] and not cfg.has_option('settings', 'defaults_version'):
        if not settings['base_url']:
            settings['base_url'] = LEGACY_BASE_URL
        if not settings['model']:
            settings['model'] = LEGACY_MODEL
    return settings


def make_logo(size=64):
    """Render a crisp Y speech-ribbon mark; keep small tray icons monochrome."""
    from PIL import Image, ImageDraw
    palette = PALETTE
    image = Image.new('RGBA', (256, 256))
    draw = ImageDraw.Draw(image)
    color = palette['accent']
    draw.rounded_rectangle((0, 0, 255, 255), radius=54, fill=color)
    draw.polygon([(44, 52), (116, 91), (116, 153), (44, 114)], fill='white')
    draw.polygon([(136, 91), (212, 52), (212, 114), (166, 139),
                  (166, 181), (100, 216), (100, 173), (136, 153)], fill='white')
    return image.resize((size, size), Image.Resampling.LANCZOS)

LIGHT_PALETTE = PALETTE.copy()
DARK_PALETTE = dict(bg='#202020', surface='#2c2c2c', sidebar='#252525',
                    text='#eeeeee', muted='#b0b0b0', faint='#8a8a8a', border='#454545',
                    field_border='#666666', accent='#dddddd',
                    selection='#555555', on_accent='#202020')
