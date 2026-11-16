# Repository Guidelines

Yike (译刻) is a macOS-only Python 3.11+ translator using Tkinter and PyObjC. Keep only the monochrome minimal design. The approved SVG references live in `design/`.

`translator.py` contains configuration, requests, macOS clipboard/selection integration, global gestures, menu bar and translation popup. `yike_ui.py` contains sidebar settings, `yike_widgets.py` shared controls, and `yike_theme.py` the single palette, logo and legacy configuration parser. `assets/` holds SVG, PNG and ICNS icons. Avoid reintroducing screenshot glass rendering, alternate themes or non-macOS platform branches.

Use four spaces, snake_case functions, PascalCase classes and UPPER_SNAKE_CASE constants. Keep changes focused. Add unittest regression tests for changed behavior. Run `.venv-mac/bin/python -m unittest discover -s tests -v` and `.venv-mac/bin/python -m pip check`. Mock network requests and startup registration; use temporary configs. Manually verify affected UI and system integrations. `start.command` runs the app and `build-mac.sh` packages with py2app.

Never commit actual `translator_config.ini`, credentials, selected text, environments or build outputs. Preserve old macOS configuration and LaunchAgent identifiers for migration. Review staged changes before committing. Do not commit, push or publish unless requested. Follow README and CONTRIBUTING.md for setup and verification.
