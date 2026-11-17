#!/bin/bash
# Build an isolated, locally signed macOS app and DMG.
set -euo pipefail
cd "$(dirname "$0")"
PY=".venv-mac/bin/python"
APP="releases/macos/Yike.app"
"$PY" setup.py py2app --dist-dir releases/macos --bdist-base build-macos
# Some framework distributions bundle static stubs that cannot be signed.
find "$APP/Contents/Frameworks" -name '*stub.a' -delete
# Prefer a stable local identity when exactly one is available. Never publish.
SIGN_IDENTITY="${YIKE_CODESIGN_IDENTITY:-}"
if [ -z "$SIGN_IDENTITY" ]; then
    IDENTITIES="$(security find-identity -v -p codesigning | sed -n 's/.*) \([A-F0-9]\{40\}\) ".*/\1/p')"
    if [ "$(echo "$IDENTITIES" | sed '/^$/d' | wc -l | tr -d ' ')" = "1" ]; then
        SIGN_IDENTITY="$IDENTITIES"
    else
        SIGN_IDENTITY="-"
    fi
fi
codesign --force --deep --sign "$SIGN_IDENTITY" "$APP"
codesign --verify --deep --strict "$APP"
STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT
cp -R "$APP" "$STAGING/"
ln -s /Applications "$STAGING/Applications"
hdiutil create -volname "Yike" -srcfolder "$STAGING" -ov -format UDZO releases/macos/Yike.dmg
echo "构建完成: $APP"
