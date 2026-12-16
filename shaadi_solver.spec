# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

datas = [("frontend/dist", "frontend/dist")]
if os.path.isdir("assets"):
    datas.append(("assets", "assets"))

binaries = []
hiddenimports = ["pydantic", "pydantic_core", "shadhi_solver"]

for pkg in ("webview", "clr_loader", "pythonnet"):
    pkg_datas, pkg_binaries, pkg_hiddenimports = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hiddenimports

icon_path = None
for candidate in ("assets/shaadi_solver.ico", "frontend/dist/favicon.ico", "frontend/favicon.ico"):
    if os.path.isfile(candidate):
        icon_path = candidate
        break

a = Analysis(
    ["src/shadhi_solver/desktop_app.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ShaadiSeatingSolver",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ShaadiSeatingSolver",
)
