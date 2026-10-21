# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec — builds a single portable PC-Activity-Tracker.exe."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

# SPECPATH is the directory containing this spec file (packaging/).
root = Path(SPECPATH).parent

datas = [(str(root / "dashboard"), "dashboard")]
# pywebview injects these JS assets at runtime (they are data, not Python).
datas += collect_data_files("webview", subdir="js")

hiddenimports = [
    "pystray._win32",
    # pywebview's Windows backend + renderer are imported dynamically.
    "webview.platforms.winforms",
    "webview.platforms.edgechromium",
    "webview.platforms.win32",
]

block_cipher = None

a = Analysis(
    [str(root / "app.py")],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="PC-Activity-Tracker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(root / "packaging" / "icon.ico"),
)
