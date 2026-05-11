# -*- mode: python ; coding: utf-8 -*-
# Spec file para PyInstaller – Sistema Forestal ETFNM
# Genera una carpeta portable (--onedir) lista para USB.
# noarchive=True: todos los .py van al disco (evita problemas de Cython inter-módulo)

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_all
import sys, os

block_cipher = None

# ── Datos empaquetados ──────────────────────────────────────────────────────
datas = []
binaries = []

# PyQt6 / WebEngine
try:
    datas += collect_data_files('PyQt6', includes=['**/*.pak', '**/*.dat',
                                                    '**/*.bin', '**/*.json',
                                                    '**/*.js'])
except Exception:
    pass

# GIS packages – collect_all garantiza módulos + datos + binarios
for pkg in ('pyogrio', 'pyproj', 'geopandas', 'shapely'):
    try:
        _d, _b, _h = collect_all(pkg)
        datas    += _d
        binaries += _b
    except Exception:
        pass

# Datos de otros paquetes
for pkg in ('pandas', 'matplotlib', 'reportlab', 'folium', 'certifi'):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

# DLLs extra (por si collect_all no las capturó)
for pkg in ('pyogrio', 'pyproj', 'shapely', 'numpy', 'pandas'):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

# pyogrio.libs viene como carpeta hermana – la añadimos explícitamente
_pyogrio_libs = os.path.join(
    sys.prefix, 'Lib', 'site-packages', 'pyogrio.libs'
)
if os.path.isdir(_pyogrio_libs):
    for _f in os.listdir(_pyogrio_libs):
        _fp = os.path.join(_pyogrio_libs, _f)
        if os.path.isfile(_fp):
            binaries.append((_fp, 'pyogrio.libs'))

# pyogrio Cython .pyd – añadir explícitamente porque collect_all puede omitir
# _geometry.pyd (solo referenciado a nivel C por _io.pyd, no desde Python)
_pyogrio_dir = os.path.join(sys.prefix, 'Lib', 'site-packages', 'pyogrio')
for _pyd in ('_geometry', '_err', '_io', '_ogr', '_vsi'):
    _fp = None
    for _f in os.listdir(_pyogrio_dir):
        if _f.startswith(_pyd) and _f.endswith('.pyd'):
            _fp = os.path.join(_pyogrio_dir, _f)
            break
    if _fp:
        binaries.append((_fp, 'pyogrio'))

# ── Imports ocultos ─────────────────────────────────────────────────────────
hiddenimports = [
    # Qt WebEngine
    'PyQt6.QtWebEngineWidgets',
    'PyQt6.QtWebEngineCore',
    'PyQt6.QtWebEngineQuick',
    'PyQt6.QtWebChannel',
    # Core Qt
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtPrintSupport',
    # Datos
    'sqlite3',
    'pandas',
    'openpyxl',
    'openpyxl.styles',
    'openpyxl.utils',
    'reportlab',
    'reportlab.pdfgen.canvas',
    'reportlab.lib.pagesizes',
    'reportlab.lib.styles',
    'reportlab.platypus',
    'matplotlib',
    'matplotlib.pyplot',
    'matplotlib.backends.backend_pdf',
    'requests',
    'folium',
    # GIS
    'geopandas',
    'pyproj',
    'pyogrio',
    'pyogrio._env',
    'pyogrio._err',
    'pyogrio._io',
    'pyogrio._ogr',
    'pyogrio._geometry',
    'pyogrio._vsi',
    'pyogrio.core',
    'pyogrio.raw',
    'pyogrio.util',
    'pyogrio.errors',
    'pyogrio.geopandas',
    'shapely',
    'shapely.geometry',
    # Estándar
    'unicodedata', 'json', 'csv', 'zipfile', 'tempfile',
    'logging', 'shutil', 'copy', 'math', 'datetime',
    're', 'io', 'struct', 'threading', 'queue',
]

a = Analysis(
    ['app.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['pyi_rth_gdal.py'],
    excludes=['tkinter', 'test', 'unittest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=True,   # ← archivos .py en disco, NO en .pyz (fix para Cython)
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SistemaForestal',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # icon='Assets/icono.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SistemaForestal',
)


# ── Datos empaquetados dentro de _internal ──────────────────────────────────
datas = []

try:
    datas += collect_data_files('PyQt6', includes=['**/*.pak', '**/*.dat',
                                                    '**/*.bin', '**/*.json',
                                                    '**/*.js'])
except Exception:
    pass

try:
    datas += collect_data_files('PyQt6.Qt6', subdir='translations')
    datas += collect_data_files('PyQt6.Qt6', subdir='resources')
except Exception:
    pass

for pkg in ('geopandas', 'pyproj', 'pyogrio', 'shapely', 'pandas', 'matplotlib',
            'reportlab', 'folium'):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

# ── Binarios extra (DLLs de GDAL, PROJ, etc.) ──────────────────────────────
binaries = []
for pkg in ('pyogrio', 'pyproj', 'shapely', 'numpy', 'pandas'):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

# ── Imports ocultos ─────────────────────────────────────────────────────────
hiddenimports = [
    # Qt WebEngine
    'PyQt6.QtWebEngineWidgets',
    'PyQt6.QtWebEngineCore',
    'PyQt6.QtWebEngineQuick',
    'PyQt6.QtWebChannel',
    # Core
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtPrintSupport',
    # Datos
    'sqlite3',
    'pandas',
    'openpyxl',
    'openpyxl.styles',
    'openpyxl.utils',
    'reportlab',
    'reportlab.pdfgen.canvas',
    'reportlab.lib.pagesizes',
    'reportlab.lib.styles',
    'reportlab.platypus',
    'matplotlib',
    'matplotlib.pyplot',
    'matplotlib.backends.backend_pdf',
    'requests',
    'folium',
    # GIS
    'geopandas',
    'pyproj',
    'pyogrio',
    'pyogrio._env',
    'shapely',
    'shapely.geometry',
    # Estándar
    'unicodedata',
    'json',
    'csv',
    'zipfile',
    'tempfile',
    'logging',
    'shutil',
    'copy',
    'math',
    'datetime',
    're',
    'io',
    'struct',
    'threading',
    'queue',
]

a = Analysis(
    ['app.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['pyi_rth_gdal.py'],
    excludes=['tkinter', 'test', 'unittest'],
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
    name='SistemaForestal',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX puede romper DLLs de Qt – mejor desactivado
    console=False,      # Sin ventana de consola negra
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # icon='Assets/icono.ico',  # Descomentar si conviertes el PNG a ICO
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SistemaForestal',
)
