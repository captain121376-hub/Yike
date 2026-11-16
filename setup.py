#!/usr/bin/env python3
"""py2app 打包配置：把 translator.py 打成 macOS 原生 .app。"""

from setuptools import setup
from pathlib import Path
from py2app import build_app

# Python framework distributions can contain static stubs. They are link-time
# artifacts, not runtime libraries, and codesign rejects them inside frameworks.
_original_codesign = build_app.codesign_adhoc


def _sign_runtime_bundle(bundle):
    for stub in (Path(bundle) / 'Contents' / 'Frameworks').rglob('*stub.a'):
        stub.unlink()
    _original_codesign(bundle)


build_app.codesign_adhoc = _sign_runtime_bundle


APP = ['translator.py']

OPTIONS = {
    'argv_emulation': False,
    'iconfile': 'assets/yike-minimal.icns',
    # 动态 import 的包，py2app 静态分析可能漏掉，显式带上。
    'packages': ['pystray', 'edge_tts', 'pynput', 'pyperclip', 'PIL', 'requests'],
    'includes': [
        'pystray._darwin',
        'aiohttp',
        'edge_tts.communicate',
        'edge_tts.util',
        'pynput.keyboard._darwin',
        'pynput.mouse._darwin',
        # Python 3.15 中 math 模块在运行时动态 import 的整数数学扩展，
        # py2app 静态分析漏掉，需显式带上。
        '_math_integer',
    ],
    'resources': ['assets'],
    'excludes': ['pytest', 'unittest'],
    'plist': {
        'CFBundleName': 'Yike',
        'CFBundleDisplayName': '译刻 Yike',
        'CFBundleIdentifier': 'com.doublectrl.translator',
        'CFBundleShortVersionString': '1.0.1',
        'CFBundleVersion': '1.0.1',
        'LSMinimumSystemVersion': '11.0',
        # 作为菜单栏应用运行（无 Dock 图标，符合托盘应用定位）
        'LSUIElement': True,
        'NSAppleEventsUsageDescription':
            '译刻 Yike 需要控制其他应用以读取选中文本。',
    },
}

setup(
    name='Yike',
    app=APP,
    options={'py2app': OPTIONS},
)
