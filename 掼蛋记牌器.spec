# -*- mode: python ; coding: utf-8 -*-
# 打包配置。用法：python -s -m PyInstaller --noconfirm 掼蛋记牌器.spec
# （-s 很重要：不读用户目录里的 Python 包，只用 poker 环境自己的）

import glob
import os
import sys

# conda 的 _ctypes.pyd 依赖 Library\bin 里的 ffi*.dll，PyInstaller 不会自动带上，
# 缺了就会报 “DLL load failed while importing _ctypes”。
extra_bins = [(p, '.') for p in glob.glob(os.path.join(sys.prefix, 'Library', 'bin', 'ffi*.dll'))]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=extra_bins,
    datas=[('assets/templates', 'assets/templates'), ('assets/icon.ico', 'assets')],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtPdf', 'PySide6.QtQml',
              'PySide6.QtQuick', 'PySide6.QtNetwork', 'win32gui', 'win32api', 'mss',
              'pytest', 'tkinter'],
    noarchive=False,
)

# Anaconda 的 PATH 里有旧版 ICU（icuuc.dll / icudt58.dll）。打包时会被一起带进去，
# 运行时 Qt6Core 会加载到这个旧版，报错“DLL load failed while importing QtWidgets: 找不到指定的程序”。
# 去掉以后，Qt 会用 Windows 自带的 System32\icuuc.dll。
a.binaries = [b for b in a.binaries if not b[0].lower().startswith('icu')]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='掼蛋记牌器',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon='assets/icon.ico',
)
