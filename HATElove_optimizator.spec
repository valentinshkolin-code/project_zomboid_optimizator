# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['pz_optimizer.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('ReShade_Setup_6.8.0.exe', '.'),
        ('valentin_shader.ini', '.'),
        ('raccoon.png', '.'),
        ('app.ico', '.'),
        ('fm02qaupic3.webp', '.'),
        ('viewpoint-live.properties', '.'),
        ('launcher_assets', 'launcher_assets'),
    ],
    hiddenimports=['afterlight_launcher', 'certifi'],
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
    a.binaries,
    a.datas,
    [],
    name='HATElove_optimizator',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='app.ico',
    version='version_info.txt',
)
