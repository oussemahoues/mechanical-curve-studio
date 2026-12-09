# PyInstaller 6.x one-directory Windows console build. External examples are
# copied beside the executable by build_windows.py; keep the complete folder.
from pathlib import Path

root = Path(SPECPATH).resolve()
a = Analysis(
    [str(root / 'standalone.py')],
    pathex=[str(root)],
    binaries=[], datas=[],
    hiddenimports=['matplotlib.backends.backend_agg', 'matplotlib.backends.backend_svg'],
    hookspath=[],
    hooksconfig={'matplotlib': {'backends': ['Agg']}},
    runtime_hooks=[], excludes=[], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='MechanicalCurveStudio', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=True, contents_directory='_internal',
)
coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False, name='MechanicalCurveStudio',
)
