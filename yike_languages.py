"""Common language choices shared by the editor, popup and requests."""
LANGUAGES = {'zh': '中文', 'en': '英语', 'ja': '日语', 'ko': '韩语',
             'fr': '法语', 'de': '德语', 'es': '西班牙语', 'ru': '俄语', 'pt': '葡萄牙语'}


def resolve_languages(text, source, target, detect):
    detected = detect(text)
    actual_source = detected if source == 'auto' else source
    actual_target = ('en' if actual_source == 'zh' else 'zh') if target == 'auto' else target
    return actual_source, actual_target


def translation_prompt(text, source, target, detect):
    _, resolved = resolve_languages(text, source, target, detect)
    origin = '自动识别原文语言' if source == 'auto' else f'原文语言为{LANGUAGES[source]}'
    return f'{origin}，请翻译成{LANGUAGES[resolved]}，只输出译文，保留分段和格式：\n{text}'
