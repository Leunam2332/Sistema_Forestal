# Runtime hook: añade directorios de DLLs de pyogrio/pyproj/shapely al PATH
# para que GDAL y sus dependencias se encuentren en el portable.
import os
import sys

if getattr(sys, 'frozen', False):
    _base = sys._MEIPASS

    # Carpetas de DLLs conocidas (junto a _internal/)
    _lib_dirs = [
        'pyogrio.libs',
        'pyproj.libs',
        'shapely.libs',
        'numpy.libs',
        'pandas.libs',
        'pyarrow.libs',
    ]
    for _d in _lib_dirs:
        _full = os.path.join(_base, _d)
        if os.path.isdir(_full):
            try:
                os.add_dll_directory(_full)
            except Exception:
                pass
            os.environ['PATH'] = _full + os.pathsep + os.environ.get('PATH', '')

    # Raíz de _MEIPASS (Qt DLLs y otros)
    try:
        os.add_dll_directory(_base)
    except Exception:
        pass

    # Variables de entorno para GDAL/PROJ (pyogrio las incluye en su paquete)
    _pyogrio_dir = os.path.join(_base, 'pyogrio')
    if os.path.isdir(os.path.join(_pyogrio_dir, 'gdal_data')):
        os.environ.setdefault('GDAL_DATA', os.path.join(_pyogrio_dir, 'gdal_data'))
    if os.path.isdir(os.path.join(_pyogrio_dir, 'proj_data')):
        os.environ.setdefault('PROJ_DATA', os.path.join(_pyogrio_dir, 'proj_data'))
        os.environ.setdefault('PROJ_LIB',  os.path.join(_pyogrio_dir, 'proj_data'))

