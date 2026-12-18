# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 4.0 spec: Pokémon Expansion 存档编辑器 V1.0.0
block_cipher = None

APP_NAME = 'Pokémon Expansion 存档编辑器 V1.0.0'

a = Analysis(
    ['Edit.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('names', 'names'),
        ('profiles', 'profiles'),
        ('growth_curves.json', '.'),
        ('icon.ico', '.'),
    ],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        'PyQt5.QtWebEngineWidgets', 'PyQt5.QtWebEngineCore', 'PyQt5.QtWebEngine',
        'PyQt5.QtQml', 'PyQt5.QtQuick', 'PyQt5.QtQuickWidgets',
        'PyQt5.QtMultimedia', 'PyQt5.QtMultimediaWidgets',
        'PyQt5.QtSql', 'PyQt5.QtTest', 'PyQt5.QtDesigner',
        'PyQt5.QtHelp', 'PyQt5.QtBluetooth', 'PyQt5.QtNfc',
        'PyQt5.QtPositioning', 'PyQt5.QtSensors', 'PyQt5.QtSerialPort',
        'PyQt5.QtWebSockets', 'PyQt5.QtWebChannel', 'PyQt5.QtXml',
        'PyQt5.QtSvg', 'PyQt5.QtOpenGL', 'PyQt5.QtPrintSupport',
        'tkinter', 'unittest', 'pydoc', 'doctest', 'test',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='icon.ico',
    version='file_version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

