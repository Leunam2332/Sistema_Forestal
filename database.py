import sqlite3
import os
import sys
import json
import logging
import shutil
from datetime import datetime

# Directorio base: junto al exe cuando está empaquetado, junto a este archivo en desarrollo
_BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(_BASE, "data", "estudios.db")
BACKUP_DIR = os.path.join(_BASE, "data", "backups")
MAX_BACKUPS = 20

# ── Bandera interna: evitar llamar crear_tablas() más de una vez por sesión
_tablas_creadas = False

logger = logging.getLogger(__name__)


def _nombre_seguro_backup(valor):
    texto = str(valor or "backup").strip()
    limpio = []
    for ch in texto:
        if ch.isalnum() or ch in ("-", "_"):
            limpio.append(ch)
        elif ch.isspace():
            limpio.append("_")
    resultado = "".join(limpio).strip("_")
    return (resultado or "backup")[:40]


def _purgar_backups_antiguos(max_backups=MAX_BACKUPS, preservar=None):
    if not os.path.isdir(BACKUP_DIR):
        return
    preservar_abs = os.path.abspath(preservar) if preservar else None
    backups = [
        os.path.join(BACKUP_DIR, nombre)
        for nombre in os.listdir(BACKUP_DIR)
        if nombre.lower().endswith(".db")
    ]
    backups.sort(key=lambda ruta: os.path.getmtime(ruta), reverse=True)
    candidatos = [ruta for ruta in backups if os.path.abspath(ruta) != preservar_abs]
    total = len(backups)
    for ruta in reversed(candidatos):
        if total <= max_backups:
            break
        try:
            os.remove(ruta)
            total -= 1
        except OSError:
            logger.warning("No se pudo eliminar backup antiguo: %s", ruta, exc_info=True)


def crear_backup(etiqueta="manual", max_backups=MAX_BACKUPS):
    """Crea una copia restaurable de la base de datos actual y devuelve su ruta."""
    if not os.path.exists(DB_PATH) or os.path.getsize(DB_PATH) == 0:
        return None

    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    nombre = f"{timestamp}_{_nombre_seguro_backup(etiqueta)}.db"
    destino = os.path.join(BACKUP_DIR, nombre)

    origen = sqlite3.connect(DB_PATH)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()

    _purgar_backups_antiguos(max_backups)
    return destino


def _crear_backup_sin_purgar(etiqueta):
    return crear_backup(etiqueta=etiqueta, max_backups=10_000)


def crear_backup_manual(etiqueta="manual"):
    return crear_backup(etiqueta=etiqueta)


def _crear_backup_automatico():
    try:
        crear_backup(etiqueta="auto_antes_de_cambio")
    except Exception:
        logger.warning("No se pudo crear backup automatico antes del cambio.", exc_info=True)


def listar_backups():
    if not os.path.isdir(BACKUP_DIR):
        return []

    backups = []
    for nombre in os.listdir(BACKUP_DIR):
        ruta = os.path.join(BACKUP_DIR, nombre)
        if not os.path.isfile(ruta) or not nombre.lower().endswith(".db"):
            continue
        stat = os.stat(ruta)
        backups.append({
            "nombre": nombre,
            "ruta": ruta,
            "fecha": datetime.fromtimestamp(stat.st_mtime),
            "tamano": stat.st_size,
        })
    backups.sort(key=lambda item: item["fecha"], reverse=True)
    return backups


def _json_o_default(valor, default):
    if not valor:
        return default
    try:
        return json.loads(valor)
    except (TypeError, json.JSONDecodeError):
        logger.warning("JSON invalido en base de datos; se usara valor por defecto.", exc_info=True)
        return default


def _validar_backup_sqlite(ruta_backup):
    conn = sqlite3.connect(ruta_backup)
    try:
        resultado = conn.execute("PRAGMA integrity_check").fetchone()
    finally:
        conn.close()
    if not resultado or resultado[0] != "ok":
        detalle = resultado[0] if resultado else "sin respuesta de SQLite"
        raise sqlite3.DatabaseError(f"El backup seleccionado no paso la validacion: {detalle}")


def restaurar_backup(ruta_backup):
    """Restaura la base de datos desde un backup existente."""
    if not ruta_backup or not os.path.isfile(ruta_backup):
        raise FileNotFoundError("No se encontro el archivo de backup seleccionado.")

    ruta_backup = os.path.abspath(ruta_backup)
    backup_dir_abs = os.path.abspath(BACKUP_DIR)
    if os.path.commonpath([backup_dir_abs, ruta_backup]) != backup_dir_abs:
        raise ValueError("El backup seleccionado no pertenece a la carpeta de backups del sistema.")

    _validar_backup_sqlite(ruta_backup)
    _crear_backup_sin_purgar(etiqueta="auto_antes_de_restaurar")

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    for sufijo in ("-wal", "-shm"):
        auxiliar = DB_PATH + sufijo
        if os.path.exists(auxiliar):
            os.remove(auxiliar)
    shutil.copy2(ruta_backup, DB_PATH)

    global _tablas_creadas
    _tablas_creadas = False
    crear_tablas()
    _purgar_backups_antiguos(preservar=ruta_backup)


def _sql_modifica_datos(sql):
    sentencia = " ".join(str(sql or "").lstrip().split()).upper()
    if not sentencia:
        return False
    if sentencia.startswith(("INSERT ", "UPDATE ", "DELETE ", "REPLACE ")):
        return "SQLITE_" not in sentencia and "SQLITE_SEQUENCE" not in sentencia
    return False


class BackupCursor(sqlite3.Cursor):
    def execute(self, sql, parameters=()):
        if _sql_modifica_datos(sql):
            self.connection._crear_backup_si_necesario()
        return super().execute(sql, parameters)

    def executemany(self, sql, seq_of_parameters):
        if _sql_modifica_datos(sql):
            self.connection._crear_backup_si_necesario()
        return super().executemany(sql, seq_of_parameters)


class BackupConnection(sqlite3.Connection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._backup_creado_en_conexion = False
        self._suspender_backup = False

    def cursor(self, *args, **kwargs):
        kwargs.setdefault("factory", BackupCursor)
        return super().cursor(*args, **kwargs)

    def _crear_backup_si_necesario(self):
        if getattr(self, "_suspender_backup", False) or self._backup_creado_en_conexion:
            return
        self._backup_creado_en_conexion = True
        _crear_backup_automatico()


def conectar():
    """Abre conexión SQLite con PRAGMAs de rendimiento aplicados."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, factory=BackupConnection)
    conn.execute("PRAGMA foreign_keys=ON")
    # Rendimiento: WAL permite lecturas y escrituras simultáneas sin bloqueo
    conn.execute("PRAGMA journal_mode=WAL")
    # NORMAL: seguro y más rápido que FULL (que hace fsync en cada commit)
    conn.execute("PRAGMA synchronous=NORMAL")
    # Caché de 10 000 páginas (~40 MB) en lugar de las 2 000 por defecto
    conn.execute("PRAGMA cache_size=10000")
    # Tablas temporales en memoria en lugar de disco
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


def _normalizar_float(valor, decimales=6):
    """Normaliza numeros guardados como texto para comparaciones tolerantes."""
    if valor in (None, ""):
        return None
    try:
        return round(float(str(valor).strip().replace(",", "")), decimales)
    except (TypeError, ValueError):
        return None


def verificar_bd():
    """Verifica que la BD sea accesible y las tablas estén creadas.

    Retorna (True, None) si todo está bien,
    o (False, mensaje_de_error) si hay un problema.
    """
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = conectar()
        conn.execute("SELECT 1")
        conn.close()
        crear_tablas()          # inicializa esquema si es primera vez
        return True, None
    except sqlite3.DatabaseError as e:
        return False, (
            f"La base de datos está dañada o inaccesible.\n\n"
            f"Archivo: {DB_PATH}\n\nDetalle: {e}"
        )
    except PermissionError as e:
        return False, (
            f"Sin permisos para acceder a la base de datos.\n\n"
            f"Archivo: {DB_PATH}\n\nDetalle: {e}"
        )
    except Exception as e:
        return False, f"Error al inicializar la base de datos:\n{e}"


def crear_tablas():
    """Crea las tablas si no existen. Solo ejecuta el schema real la primera vez por sesión."""
    global _tablas_creadas
    if _tablas_creadas:
        return

    conn = conectar()
    conn._suspender_backup = True
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS estudios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT,
        superficie REAL,
        coord_norte REAL,
        coord_sur REAL,
        coord_este REAL,
        coord_oeste REAL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS especies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        estudio_id INTEGER,
        nombre TEXT,
        nombre_cientifico TEXT,
        FOREIGN KEY(estudio_id) REFERENCES estudios(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rodales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        estudio_id INTEGER,
        nombre TEXT,
        superficie REAL,
        FOREIGN KEY(estudio_id) REFERENCES estudios(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subrodales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rodal_id INTEGER,
        nombre TEXT,
        superficie REAL,
        FOREIGN KEY(rodal_id) REFERENCES rodales(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS captura_encabezado (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        estudio_id INTEGER,
        fecha TEXT,
        altitud TEXT,
        sitio_plano TEXT,
        coord_y TEXT,
        sitio_gps TEXT,
        coord_x TEXT,
        paraje TEXT,
        responsable TEXT,
        erosion TEXT,
        exposicion TEXT,
        vegetacion TEXT,
        tipo_suelo TEXT,
        pendiente TEXT,
        rodal TEXT,
        sub_rodal TEXT,
        gps_utilizado TEXT,
        FOREIGN KEY(estudio_id) REFERENCES estudios(id)
    )
    """)

    cursor.execute("PRAGMA table_info(captura_encabezado)")
    columnas_captura = [fila[1] for fila in cursor.fetchall()]
    if "sub_rodal" not in columnas_captura:
        cursor.execute("ALTER TABLE captura_encabezado ADD COLUMN sub_rodal TEXT")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS captura_fila (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        captura_id INTEGER,
        numero TEXT,
        nombre_comun TEXT,
        nombre_cientifico TEXT,
        altura_promedio TEXT,
        cob_ns TEXT,
        cob_eo TEXT,
        cobertura_promedio TEXT,
        cladodios_raquetas TEXT,
        diametro_normal TEXT,
        diametro_basal TEXT,
        no_conos TEXT,
        no_raquetas TEXT,
        porcentaje_plaga TEXT,
        estado TEXT,
        inventario_nombre TEXT,
        inventario_cientifico TEXT,
        comentarios TEXT,
        FOREIGN KEY(captura_id) REFERENCES captura_encabezado(id)
    )
    """)

    cursor.execute("PRAGMA table_info(captura_fila)")
    columnas_captura_fila = [fila[1] for fila in cursor.fetchall()]
    extras_captura_fila = [
        ("cobertura_promedio", "TEXT"),
        ("cladodios_raquetas", "TEXT"),
        ("porcentaje_plaga", "TEXT")
    ]
    for nombre_col, tipo in extras_captura_fila:
        if nombre_col not in columnas_captura_fila:
            cursor.execute(f"ALTER TABLE captura_fila ADD COLUMN {nombre_col} {tipo}")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS captura_flora_asociada (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        captura_id INTEGER,
        especie TEXT,
        nombre_comun_region TEXT,
        nombre_cientifico TEXT,
        especie_con_autoridad TEXT,
        familia TEXT,
        nom_059 TEXT,
        uicn TEXT,
        cites TEXT,
        FOREIGN KEY(captura_id) REFERENCES captura_encabezado(id)
    )
    """)

    cursor.execute("PRAGMA table_info(captura_flora_asociada)")
    columnas_flora = [fila[1] for fila in cursor.fetchall()]
    extras_flora = [
        ("nombre_comun_region", "TEXT"),
        ("nombre_cientifico", "TEXT"),
        ("especie_con_autoridad", "TEXT"),
        ("familia", "TEXT"),
        ("nom_059", "TEXT"),
        ("uicn", "TEXT"),
        ("cites", "TEXT"),
        ("nombre_cientifico_gbif", "TEXT"),
        ("orden", "TEXT"),
        ("genero", "TEXT"),
    ]
    for nombre_col, tipo in extras_flora:
        if nombre_col not in columnas_flora:
            cursor.execute(f"ALTER TABLE captura_flora_asociada ADD COLUMN {nombre_col} {tipo}")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS estudio_capas_gis (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        estudio_id INTEGER,
        categoria TEXT,
        nombre TEXT,
        archivo_origen TEXT,
        geojson TEXT,
        geometry_type TEXT,
        fill_color TEXT,
        outline_color TEXT,
        opacity INTEGER,
        line_width REAL,
        fill_pattern TEXT DEFAULT 'solid',
        outline_style TEXT DEFAULT 'solid',
        FOREIGN KEY(estudio_id) REFERENCES estudios(id)
    )
    """)

    cursor.execute("PRAGMA table_info(estudio_capas_gis)")
    columnas_capas = [fila[1] for fila in cursor.fetchall()]
    extras_capas = [
        ("categoria", "TEXT"),
        ("nombre", "TEXT"),
        ("archivo_origen", "TEXT"),
        ("geojson", "TEXT"),
        ("geometry_type", "TEXT"),
        ("fill_color", "TEXT"),
        ("outline_color", "TEXT"),
        ("opacity", "INTEGER"),
        ("line_width", "REAL"),
        ("fill_pattern", "TEXT DEFAULT 'solid'"),
        ("outline_style", "TEXT DEFAULT 'solid'")
    ]
    for nombre_col, tipo in extras_capas:
        if nombre_col not in columnas_capas:
            cursor.execute(f"ALTER TABLE estudio_capas_gis ADD COLUMN {nombre_col} {tipo}")

    cursor.execute("PRAGMA table_info(estudios)")
    columnas = [fila[1] for fila in cursor.fetchall()]
    extras = [
        ("coord_norte", "REAL"),
        ("coord_sur", "REAL"),
        ("coord_este", "REAL"),
        ("coord_oeste", "REAL"),
        ("ruta_proyecto", "TEXT"),
        ("shp_vegetacion", "TEXT"),
    ]
    for nombre_col, tipo in extras:
        if nombre_col not in columnas:
            cursor.execute(f"ALTER TABLE estudios ADD COLUMN {nombre_col} {tipo}")

    indices = [
        "CREATE INDEX IF NOT EXISTS idx_especies_estudio ON especies(estudio_id)",
        "CREATE INDEX IF NOT EXISTS idx_rodales_estudio ON rodales(estudio_id)",
        "CREATE INDEX IF NOT EXISTS idx_subrodales_rodal ON subrodales(rodal_id)",
        "CREATE INDEX IF NOT EXISTS idx_captura_enc_estudio ON captura_encabezado(estudio_id)",
        "CREATE INDEX IF NOT EXISTS idx_captura_enc_sitio ON captura_encabezado(estudio_id, sitio_plano)",
        "CREATE INDEX IF NOT EXISTS idx_captura_enc_coords ON captura_encabezado(estudio_id, coord_x, coord_y)",
        "CREATE INDEX IF NOT EXISTS idx_captura_fila_captura ON captura_fila(captura_id)",
        "CREATE INDEX IF NOT EXISTS idx_captura_fila_nombre ON captura_fila(nombre_comun)",
        "CREATE INDEX IF NOT EXISTS idx_flora_captura ON captura_flora_asociada(captura_id)",
        "CREATE INDEX IF NOT EXISTS idx_capas_estudio ON estudio_capas_gis(estudio_id)",
    ]
    for sql in indices:
        cursor.execute(sql)

    cursor.execute("""
        DELETE FROM captura_flora_asociada
        WHERE captura_id IS NULL
           OR captura_id NOT IN (SELECT id FROM captura_encabezado)
    """)
    cursor.execute("""
        DELETE FROM captura_fila
        WHERE captura_id IS NULL
           OR captura_id NOT IN (SELECT id FROM captura_encabezado)
    """)
    cursor.execute("""
        DELETE FROM captura_encabezado
        WHERE estudio_id IS NULL
           OR estudio_id NOT IN (SELECT id FROM estudios)
    """)
    cursor.execute("""
        DELETE FROM estudio_capas_gis
        WHERE estudio_id IS NULL
           OR estudio_id NOT IN (SELECT id FROM estudios)
    """)

    conn.commit()
    conn.close()
    _tablas_creadas = True


def guardar_estudio(nombre, superficie, especies=None, rodales=None, coordenadas=None, ruta_proyecto=None):
    crear_tablas()

    conn = conectar()
    try:
        cursor = conn.cursor()

        coord_norte = None
        coord_sur = None
        coord_este = None
        coord_oeste = None

        if coordenadas:
            try:
                coord_norte = float(coordenadas.get("N")) if coordenadas.get("N") not in (None, "") else None
            except (TypeError, ValueError):
                coord_norte = None
            try:
                coord_sur = float(coordenadas.get("S")) if coordenadas.get("S") not in (None, "") else None
            except (TypeError, ValueError):
                coord_sur = None
            try:
                coord_este = float(coordenadas.get("E")) if coordenadas.get("E") not in (None, "") else None
            except (TypeError, ValueError):
                coord_este = None
            try:
                coord_oeste = float(coordenadas.get("O")) if coordenadas.get("O") not in (None, "") else None
            except (TypeError, ValueError):
                coord_oeste = None

        cursor.execute("""
        INSERT INTO estudios (nombre, superficie, coord_norte, coord_sur, coord_este, coord_oeste, ruta_proyecto)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (nombre, superficie, coord_norte, coord_sur, coord_este, coord_oeste, ruta_proyecto))

        id_estudio = cursor.lastrowid

        if especies:
            for especie in especies:
                cursor.execute(
                    "INSERT INTO especies (estudio_id, nombre, nombre_cientifico) VALUES (?, ?, ?)",
                    (id_estudio, especie.get("nombre"), especie.get("cientifico"))
                )

        if rodales:
            for rodal in rodales:
                cursor.execute(
                    "INSERT INTO rodales (estudio_id, nombre, superficie) VALUES (?, ?, ?)",
                    (id_estudio, rodal.get("nombre"), rodal.get("superficie"))
                )
                rodal_id = cursor.lastrowid
                for subrodal in rodal.get("subrodales", []):
                    cursor.execute(
                        "INSERT INTO subrodales (rodal_id, nombre, superficie) VALUES (?, ?, ?)",
                        (rodal_id, subrodal.get("nombre"), subrodal.get("superficie"))
                    )

        conn.commit()
        return id_estudio
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def guardar_captura(estudio_id, encabezado=None, filas=None):
    crear_tablas()
    encabezado = encabezado or {}
    filas = filas or []
    conn = conectar()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO captura_encabezado (estudio_id, fecha, altitud, sitio_plano, coord_y, sitio_gps, coord_x, paraje, responsable, erosion, exposicion, vegetacion, tipo_suelo, pendiente, rodal, sub_rodal, gps_utilizado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                estudio_id,
                encabezado.get("fecha"),
                encabezado.get("altitud"),
                encabezado.get("sitio_plano"),
                encabezado.get("coord_y"),
                encabezado.get("sitio_gps"),
                encabezado.get("coord_x"),
                encabezado.get("paraje"),
                encabezado.get("responsable"),
                encabezado.get("erosion"),
                encabezado.get("exposicion"),
                encabezado.get("vegetacion"),
                encabezado.get("tipo_suelo"),
                encabezado.get("pendiente"),
                encabezado.get("rodal"),
                encabezado.get("sub_rodal"),
                encabezado.get("gps_utilizado")
            )
        )
        captura_id = cursor.lastrowid

        if filas:
            for fila in filas:
                cursor.execute(
                    "INSERT INTO captura_fila (captura_id, numero, nombre_comun, nombre_cientifico, altura_promedio, cob_ns, cob_eo, cobertura_promedio, cladodios_raquetas, diametro_normal, diametro_basal, no_conos, no_raquetas, porcentaje_plaga, estado, inventario_nombre, inventario_cientifico, comentarios) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        captura_id,
                        fila.get("numero"),
                        fila.get("nombre_comun"),
                        fila.get("nombre_cientifico"),
                        fila.get("altura_promedio"),
                        fila.get("cob_ns"),
                        fila.get("cob_eo"),
                        fila.get("cobertura_promedio"),
                        fila.get("cladodios_raquetas"),
                        fila.get("diametro_normal"),
                        fila.get("diametro_basal"),
                        fila.get("no_conos"),
                        fila.get("no_raquetas"),
                        fila.get("porcentaje_plaga"),
                        fila.get("estado"),
                        fila.get("inventario_nombre"),
                        fila.get("inventario_cientifico"),
                        fila.get("comentarios")
                    )
                )

        conn.commit()
        return captura_id
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def guardar_flora_asociada(captura_id, flora_list=None):
    """Guarda las especies de flora asociada para una captura (solo campo especie)"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        if flora_list:
            for especie in flora_list:
                if especie.strip():  # Solo guardar si no está vacío
                    cursor.execute(
                        "INSERT INTO captura_flora_asociada (captura_id, especie) VALUES (?, ?)",
                        (captura_id, especie.strip())
                    )
        conn.commit()
    finally:
        conn.close()


def guardar_flora_asociada_completa(captura_id, flora_items):
    """Guarda flora asociada con todos sus campos (para importación desde CSV/Excel)."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        for item in flora_items:
            especie = (item.get("especie") or "").strip()
            if not especie:
                continue
            cursor.execute(
                """INSERT INTO captura_flora_asociada
               (captura_id, especie, nombre_comun_region, nombre_cientifico,
                especie_con_autoridad, familia, nom_059, uicn, cites)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    captura_id,
                    especie,
                    (item.get("nombre_comun_region") or "").strip(),
                    (item.get("nombre_cientifico") or "").strip(),
                    (item.get("especie_con_autoridad") or "").strip(),
                    (item.get("familia") or "").strip(),
                    (item.get("nom_059") or "").strip(),
                    (item.get("uicn") or "").strip(),
                    (item.get("cites") or "").strip(),
                )
            )
        conn.commit()
    finally:
        conn.close()


def importar_capturas_batch(estudio_id, grupos_especies, grupos_flora, omitir_duplicados=False):
    """Importa múltiples capturas en una sola transacción (alto rendimiento).

    grupos_especies: list of {"encabezado": dict, "filas": [dict]}
    grupos_flora:    list of {"encabezado": dict, "flora": [dict]}
    omitir_duplicados: si True, omite sitios que ya existen (mismo estudio_id+rodal+sitio_plano+fecha)
                       y omite especies/flora duplicadas dentro del mismo sitio.
    Retorna dict {"insertados": int, "omitidos": int}.
    """
    crear_tablas()
    conn = conectar()
    cursor = conn.cursor()

    insertados = 0
    omitidos   = 0

    def _sitio_existente(estudio_id, rodal, sitio_plano, fecha):
        """Devuelve el captura_id si ya existe, o None."""
        cursor.execute(
            "SELECT id FROM captura_encabezado "
            "WHERE estudio_id=? AND rodal=? AND sitio_plano=? AND fecha=? LIMIT 1",
            (estudio_id, rodal or "", sitio_plano or "", fecha or ""),
        )
        row = cursor.fetchone()
        return row[0] if row else None

    def _especie_existente(captura_id, nombre_comun, estado):
        cursor.execute(
            "SELECT id FROM captura_fila "
            "WHERE captura_id=? AND nombre_comun=? AND estado=? LIMIT 1",
            (captura_id, nombre_comun or "", estado or ""),
        )
        return cursor.fetchone() is not None

    def _flora_existente(captura_id, especie):
        cursor.execute(
            "SELECT id FROM captura_flora_asociada "
            "WHERE captura_id=? AND especie=? LIMIT 1",
            (captura_id, especie or ""),
        )
        return cursor.fetchone() is not None

    try:
        cursor.execute("BEGIN")

        for grupo in grupos_especies:
            enc = grupo["encabezado"]

            # ── Detección de duplicados (encabezado) ──────────────────────
            captura_id = None
            if omitir_duplicados:
                captura_id = _sitio_existente(
                    estudio_id,
                    enc.get("rodal", ""),
                    enc.get("sitio_plano", ""),
                    enc.get("fecha", ""),
                )

            if captura_id is None:
                cursor.execute(
                    "INSERT INTO captura_encabezado "
                    "(estudio_id, fecha, altitud, sitio_plano, coord_y, sitio_gps, coord_x, "
                    "paraje, responsable, erosion, exposicion, vegetacion, tipo_suelo, "
                    "pendiente, rodal, sub_rodal, gps_utilizado) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        estudio_id,
                        enc.get("fecha"), enc.get("altitud"), enc.get("sitio_plano"),
                        enc.get("coord_y"), enc.get("sitio_gps"), enc.get("coord_x"),
                        enc.get("paraje"), enc.get("responsable"), enc.get("erosion"),
                        enc.get("exposicion"), enc.get("vegetacion"), enc.get("tipo_suelo"),
                        enc.get("pendiente"), enc.get("rodal"), enc.get("sub_rodal"),
                        enc.get("gps_utilizado"),
                    )
                )
                captura_id = cursor.lastrowid

            for f in grupo["filas"]:
                if omitir_duplicados and _especie_existente(
                    captura_id, f.get("nombre_comun", ""), f.get("estado", "")
                ):
                    omitidos += 1
                    continue
                cursor.execute(
                    "INSERT INTO captura_fila "
                    "(captura_id, numero, nombre_comun, nombre_cientifico, altura_promedio, "
                    "cob_ns, cob_eo, cobertura_promedio, cladodios_raquetas, diametro_normal, "
                    "diametro_basal, no_conos, no_raquetas, porcentaje_plaga, estado) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        captura_id,
                        f.get("numero"), f.get("nombre_comun"), f.get("nombre_cientifico"),
                        f.get("altura_promedio"), f.get("cob_ns"), f.get("cob_eo"),
                        f.get("cobertura_promedio"), f.get("cladodios_raquetas"),
                        f.get("diametro_normal"), f.get("diametro_basal"),
                        f.get("no_conos"), f.get("no_raquetas"),
                        f.get("porcentaje_plaga"), f.get("estado"),
                    )
                )
                insertados += 1

        for grupo in grupos_flora:
            enc = grupo["encabezado"]

            # ── Detección de duplicados (encabezado) ──────────────────────
            captura_id = None
            if omitir_duplicados:
                captura_id = _sitio_existente(
                    estudio_id,
                    enc.get("rodal", ""),
                    enc.get("sitio_plano", ""),
                    enc.get("fecha", ""),
                )

            if captura_id is None:
                cursor.execute(
                    "INSERT INTO captura_encabezado "
                    "(estudio_id, fecha, altitud, sitio_plano, coord_y, sitio_gps, coord_x, "
                    "paraje, responsable, erosion, exposicion, vegetacion, tipo_suelo, "
                    "pendiente, rodal, sub_rodal, gps_utilizado) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        estudio_id,
                        enc.get("fecha"), enc.get("altitud"), enc.get("sitio_plano"),
                        enc.get("coord_y"), enc.get("sitio_gps"), enc.get("coord_x"),
                        enc.get("paraje"), enc.get("responsable"), enc.get("erosion"),
                        enc.get("exposicion"), enc.get("vegetacion"), enc.get("tipo_suelo"),
                        enc.get("pendiente"), enc.get("rodal"), enc.get("sub_rodal"),
                        enc.get("gps_utilizado"),
                    )
                )
                captura_id = cursor.lastrowid

            for item in grupo["flora"]:
                especie = (item.get("especie") or "").strip()
                if not especie:
                    continue
                if omitir_duplicados and _flora_existente(captura_id, especie):
                    omitidos += 1
                    continue
                cursor.execute(
                    "INSERT INTO captura_flora_asociada "
                    "(captura_id, especie, nombre_comun_region, nombre_cientifico, "
                    "especie_con_autoridad, familia, nom_059, uicn, cites) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        captura_id, especie,
                        (item.get("nombre_comun_region") or "").strip(),
                        (item.get("nombre_cientifico") or "").strip(),
                        (item.get("especie_con_autoridad") or "").strip(),
                        (item.get("familia") or "").strip(),
                        (item.get("nom_059") or "").strip(),
                        (item.get("uicn") or "").strip(),
                        (item.get("cites") or "").strip(),
                    )
                )
                insertados += 1

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {"insertados": insertados, "omitidos": omitidos}


def obtener_parajes_bd():
    """Devuelve lista ordenada de parajes únicos registrados en captura_encabezado."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT DISTINCT paraje FROM captura_encabezado "
            "WHERE paraje IS NOT NULL AND paraje != '' AND paraje != '-' "
            "ORDER BY paraje COLLATE NOCASE"
        )
        return [row[0] for row in cursor.fetchall()]
    except Exception:
        return []
    finally:
        conn.close()


def obtener_capturas_con_filas(estudio_id=None):
    """Obtiene todas las capturas combinadas con sus filas de registros, opcionalmente filtradas por estudio"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        query = """
            SELECT 
                ce.id as captura_id,
                e.nombre as estudio,
                ce.fecha,
                ce.rodal,
                ce.sub_rodal,
                ce.sitio_plano,
                ce.sitio_gps,
                ce.coord_x,
                ce.coord_y,
                ce.altitud,
                ce.paraje,
                ce.erosion,
                ce.exposicion,
                ce.pendiente,
                ce.vegetacion,
                ce.gps_utilizado,
                ce.responsable,
                cf.numero,
                cf.nombre_comun,
                cf.nombre_cientifico,
                cf.altura_promedio,
                cf.cob_ns,
                cf.cob_eo,
                cf.cobertura_promedio,
                cf.cladodios_raquetas,
                cf.estado,
                cf.diametro_normal,
                cf.diametro_basal,
                cf.no_conos,
                cf.porcentaje_plaga,
                cf.id as fila_id
            FROM captura_encabezado ce
            LEFT JOIN captura_fila cf ON ce.id = cf.captura_id
            LEFT JOIN estudios e ON ce.estudio_id = e.id
        """
        
        params = []
        if estudio_id is not None:
            query += " WHERE ce.estudio_id = ?"
            params.append(estudio_id)
        
        query += " ORDER BY ce.id DESC, cf.id ASC"
        
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_capturas_filtradas(fecha=None, rodal=None, sitio_plano=None, nombre_comun=None, responsable=None, estudio_id=None):
    """Obtiene capturas filtradas por criterios de búsqueda"""
    crear_tablas()

    query = """
        SELECT 
            ce.id as captura_id,
            cf.id as fila_id,
            e.nombre as estudio,
            ce.fecha,
            ce.rodal,
            ce.sub_rodal,
            ce.sitio_plano,
            ce.sitio_gps,
            ce.coord_x,
            ce.coord_y,
            ce.altitud,
            ce.paraje,
            ce.erosion,
            ce.exposicion,
            ce.pendiente,
            ce.vegetacion,
            ce.gps_utilizado,
            ce.responsable,
            cf.numero,
            cf.nombre_comun,
            cf.nombre_cientifico,
            cf.altura_promedio,
            cf.cob_ns,
            cf.cob_eo,
            cf.cobertura_promedio,
            cf.cladodios_raquetas,
            cf.estado,
            cf.diametro_normal,
            cf.diametro_basal,
            cf.no_conos,
            cf.porcentaje_plaga
        FROM captura_encabezado ce
        LEFT JOIN captura_fila cf ON ce.id = cf.captura_id
        LEFT JOIN estudios e ON ce.estudio_id = e.id
        WHERE 1=1
    """
    
    params = []
    
    if estudio_id is not None:
        query += " AND ce.estudio_id = ?"
        params.append(estudio_id)
    if fecha:
        query += " AND ce.fecha LIKE ?"
        params.append(f"%{fecha}%")
    if rodal:
        query += " AND ce.rodal LIKE ?"
        params.append(f"%{rodal}%")
    if sitio_plano:
        query += " AND ce.sitio_plano LIKE ?"
        params.append(f"%{sitio_plano}%")
    if nombre_comun:
        query += " AND cf.nombre_comun LIKE ?"
        params.append(f"%{nombre_comun}%")
    if responsable:
        query += " AND ce.responsable LIKE ?"
        params.append(f"%{responsable}%")
    
    query += " ORDER BY ce.id DESC, cf.id ASC"
    
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_flora_con_datos(estudio_id=None):
    """Obtiene todos los datos de flora asociada combinados con datos del sitio, opcionalmente filtrados por estudio"""
    crear_tablas()

    query = """
        SELECT 
            cfa.id as flora_id,
            ce.id as captura_id,
            e.nombre as estudio,
            ce.fecha,
            ce.rodal,
            ce.sub_rodal,
            ce.sitio_plano,
            ce.sitio_gps,
            ce.coord_x,
            ce.coord_y,
            ce.altitud,
            ce.paraje,
            ce.erosion,
            ce.exposicion,
            ce.pendiente,
            ce.vegetacion,
            ce.gps_utilizado,
            ce.responsable,
            cfa.especie,
            cfa.nombre_comun_region,
            cfa.nombre_cientifico,
            cfa.especie_con_autoridad,
            cfa.familia,
            cfa.nom_059,
            cfa.uicn,
            cfa.cites,
            cfa.nombre_cientifico_gbif,
            cfa.orden,
            cfa.genero
        FROM captura_flora_asociada cfa
        LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
        LEFT JOIN estudios e ON ce.estudio_id = e.id
    """

    params = []
    if estudio_id is not None:
        query += " WHERE ce.estudio_id = ?"
        params.append(estudio_id)

    query += " ORDER BY ce.id DESC, cfa.id ASC"
    
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_flora_filtrada(fecha=None, rodal=None, sitio_plano=None, especie=None, responsable=None, estudio_id=None):
    """Busca registros de flora asociada según filtros"""
    crear_tablas()

    query = """
        SELECT 
            cfa.id as flora_id,
            ce.id as captura_id,
            e.nombre as estudio,
            ce.fecha,
            ce.rodal,
            ce.sub_rodal,
            ce.sitio_plano,
            ce.sitio_gps,
            ce.coord_x,
            ce.coord_y,
            ce.altitud,
            ce.paraje,
            ce.erosion,
            ce.exposicion,
            ce.pendiente,
            ce.vegetacion,
            ce.gps_utilizado,
            ce.responsable,
            cfa.especie,
            cfa.nombre_comun_region,
            cfa.nombre_cientifico,
            cfa.especie_con_autoridad,
            cfa.familia,
            cfa.nom_059,
            cfa.uicn,
            cfa.cites
        FROM captura_flora_asociada cfa
        LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
        LEFT JOIN estudios e ON ce.estudio_id = e.id
        WHERE 1=1
    """

    params = []

    if fecha:
        query += " AND ce.fecha LIKE ?"
        params.append(f"%{fecha}%")
    if rodal:
        query += " AND ce.rodal LIKE ?"
        params.append(f"%{rodal}%")
    if sitio_plano:
        query += " AND ce.sitio_plano LIKE ?"
        params.append(f"%{sitio_plano}%")
    if especie:
        query += " AND (cfa.especie LIKE ? OR cfa.nombre_comun_region LIKE ? OR cfa.nombre_cientifico LIKE ? OR cfa.especie_con_autoridad LIKE ?)"
        params.extend([f"%{especie}%"] * 4)
    if responsable:
        query += " AND ce.responsable LIKE ?"
        params.append(f"%{responsable}%")

    if estudio_id:
        query += " AND ce.estudio_id = ?"
        params.append(estudio_id)
    query += " ORDER BY ce.id DESC, cfa.id ASC"

    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def actualizar_flora_asociada(flora_id, datos):
    """Actualiza un registro de flora asociada"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE captura_flora_asociada
            SET especie=?, nombre_comun_region=?, nombre_cientifico=?,
                familia=?, nom_059=?, uicn=?, cites=?, nombre_cientifico_gbif=?,
                orden=?, genero=?
            WHERE id=?
        """, (
            datos.get("especie"),
            datos.get("nombre_comun_region"),
            datos.get("nombre_cientifico"),
            datos.get("familia"),
            datos.get("nom_059"),
            datos.get("uicn"),
            datos.get("cites"),
            datos.get("nombre_cientifico_gbif"),
            datos.get("orden"),
            datos.get("genero"),
            flora_id
        ))
        conn.commit()
    finally:
        conn.close()


def _normalizar_especie(texto):
    """Normaliza texto de especie: minúsculas, sin acentos, sin espacios extremos."""
    import unicodedata
    if not texto:
        return ""
    texto = texto.strip().lower()
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def buscar_valores_flora_por_especie(especie_texto, estudio_id=None):
    """
    Retorna todos los registros de flora cuya especie coincida (normalizada).
    Resultado: lista de (flora_id, nombre_comun_region, nombre_cientifico).
    """
    especie_norm = _normalizar_especie(especie_texto)
    if not especie_norm:
        return []

    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        if estudio_id is not None:
            cursor.execute("""
                SELECT cfa.id, cfa.especie, cfa.nombre_comun_region, cfa.nombre_cientifico
                FROM captura_flora_asociada cfa
                LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
                WHERE ce.estudio_id = ?
            """, (estudio_id,))
        else:
            cursor.execute(
                "SELECT id, especie, nombre_comun_region, nombre_cientifico FROM captura_flora_asociada"
            )

        registros = cursor.fetchall()
    finally:
        conn.close()

    return [
        (fid, ncr, nc)
        for fid, esp, ncr, nc in registros
        if _normalizar_especie(esp) == especie_norm
    ]


def propagar_flora_por_especie(especie_texto, campo, valor, excluir_ids=None, estudio_id=None):
    """
    Actualiza 'campo' en todos los registros de flora con la misma especie normalizada.
    campo: 'nombre_comun_region' o 'nombre_cientifico'
    excluir_ids: set/list de flora_ids a no tocar (ya actualizados)
    Retorna lista de flora_ids actualizados.
    """
    if campo not in ("nombre_comun_region", "nombre_cientifico"):
        return []

    especie_norm = _normalizar_especie(especie_texto)
    if not especie_norm:
        return []

    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        if estudio_id is not None:
            cursor.execute("""
                SELECT cfa.id, cfa.especie
                FROM captura_flora_asociada cfa
                LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
                WHERE ce.estudio_id = ?
            """, (estudio_id,))
        else:
            cursor.execute("SELECT id, especie FROM captura_flora_asociada")

        registros = cursor.fetchall()
        excluir = set(excluir_ids or [])

        ids_actualizar = [
            fid for fid, esp in registros
            if _normalizar_especie(esp) == especie_norm and fid not in excluir
        ]

        if ids_actualizar:
            placeholders = ",".join("?" * len(ids_actualizar))
            cursor.execute(
                f"UPDATE captura_flora_asociada SET {campo} = ? WHERE id IN ({placeholders})",
                [valor] + ids_actualizar
            )
            conn.commit()

        return ids_actualizar
    finally:
        conn.close()


def propagar_gbif_por_nombre_cientifico(nombre_cientifico, gbif_campos, excluir_ids=None, estudio_id=None):
    """
    Actualiza los campos GBIF (nombre_cientifico_gbif, orden, familia, genero) en todos
    los registros de flora que compartan el mismo nombre_cientifico (normalizado).
    gbif_campos: dict con claves nombre_cientifico_gbif, orden, familia, genero.
    Retorna lista de flora_ids actualizados.
    """
    campos_validos = ("nombre_cientifico_gbif", "orden", "familia", "genero", "uicn", "nom_059")
    campos_actualizar = {k: v for k, v in gbif_campos.items() if k in campos_validos}
    if not campos_actualizar:
        return []

    nc_norm = _normalizar_especie(nombre_cientifico)
    if not nc_norm:
        return []

    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        if estudio_id is not None:
            cursor.execute("""
                SELECT cfa.id, cfa.nombre_cientifico
                FROM captura_flora_asociada cfa
                LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
                WHERE ce.estudio_id = ?
            """, (estudio_id,))
        else:
            cursor.execute("SELECT id, nombre_cientifico FROM captura_flora_asociada")

        registros = cursor.fetchall()
        excluir = set(excluir_ids or [])

        ids_actualizar = [
            fid for fid, nc in registros
            if _normalizar_especie(nc) == nc_norm and fid not in excluir
        ]

        if ids_actualizar:
            set_clause = ", ".join(f"{k} = ?" for k in campos_actualizar)
            placeholders = ",".join("?" * len(ids_actualizar))
            valores = list(campos_actualizar.values()) + ids_actualizar
            cursor.execute(
                f"UPDATE captura_flora_asociada SET {set_clause} WHERE id IN ({placeholders})",
                valores
            )
            conn.commit()

        return ids_actualizar
    finally:
        conn.close()


def guardar_gbif_en_flora(flora_id, gbif_campos):
    """
    Actualiza solo los campos GBIF de un registro de flora sin tocar los demás.
    gbif_campos puede contener: nombre_cientifico_gbif, orden, familia, genero, uicn, nom_059, nombre_cientifico.
    """
    campos_validos = {"nombre_cientifico_gbif", "orden", "familia", "genero", "uicn", "nom_059", "nombre_cientifico", "nombre_comun_region"}
    campos = {k: v for k, v in gbif_campos.items() if k in campos_validos}
    if not campos:
        return
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        set_clause = ", ".join(f"{k} = ?" for k in campos)
        cursor.execute(
            f"UPDATE captura_flora_asociada SET {set_clause} WHERE id = ?",
            list(campos.values()) + [flora_id],
        )
        conn.commit()
    finally:
        conn.close()


def actualizar_nom_059_flora(flora_id, nom_059):
    """Actualiza únicamente el campo nom_059 de un registro de flora asociada."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE captura_flora_asociada SET nom_059 = ? WHERE id = ?",
            (nom_059, flora_id),
        )
        conn.commit()
    finally:
        conn.close()


def propagar_gbif_por_especie(especie, campos_dict, excluir_ids=None, estudio_id=None):
    """
    Actualiza múltiples campos en todos los registros con la misma especie normalizada.
    campos_dict puede contener: nombre_cientifico, nombre_cientifico_gbif, orden, familia, genero, uicn, nom_059, cites.
    Retorna lista de flora_ids actualizados.
    """
    campos_validos = {
        "nombre_cientifico", "nombre_cientifico_gbif", "orden", "familia",
        "genero", "uicn", "nom_059", "cites", "nombre_comun_region",
    }
    campos = {k: v for k, v in campos_dict.items() if k in campos_validos}
    if not campos:
        return []
    esp_norm = _normalizar_especie(especie)
    if not esp_norm:
        return []
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        if estudio_id is not None:
            cursor.execute("""
                SELECT cfa.id, cfa.especie
                FROM captura_flora_asociada cfa
                LEFT JOIN captura_encabezado ce ON cfa.captura_id = ce.id
                WHERE ce.estudio_id = ?
            """, (estudio_id,))
        else:
            cursor.execute("SELECT id, especie FROM captura_flora_asociada")
        registros = cursor.fetchall()
        excluir = set(excluir_ids or [])
        ids_actualizar = [
            fid for fid, esp in registros
            if _normalizar_especie(esp) == esp_norm and fid not in excluir
        ]
        if ids_actualizar:
            set_clause = ", ".join(f"{k} = ?" for k in campos)
            placeholders = ",".join("?" * len(ids_actualizar))
            cursor.execute(
                f"UPDATE captura_flora_asociada SET {set_clause} WHERE id IN ({placeholders})",
                list(campos.values()) + ids_actualizar,
            )
            conn.commit()
        return ids_actualizar
    finally:
        conn.close()


def obtener_estadisticas_sitios(estudio_id=None):
    """Obtiene estadísticas de sitios muestreados por día, rodal y responsable.
    Solo cuenta sitios que tienen al menos una especie registrada en BD Especies de Interés."""
    crear_tablas()

    query = """
        SELECT 
            ce.fecha,
            ce.rodal,
            ce.responsable,
            COUNT(DISTINCT ce.coord_x || ',' || ce.coord_y) as sitios_por_dia_rodal,
            GROUP_CONCAT(DISTINCT ce.coord_x || ',' || ce.coord_y) as coordenadas
        FROM captura_encabezado ce
        LEFT JOIN estudios e ON ce.estudio_id = e.id
        WHERE EXISTS (SELECT 1 FROM captura_fila cf WHERE cf.captura_id = ce.id)
    """

    params = []
    if estudio_id is not None:
        query += " AND ce.estudio_id = ?"
        params.append(estudio_id)

    query += """
        GROUP BY ce.fecha, ce.rodal, ce.responsable
        ORDER BY ce.fecha DESC, ce.rodal ASC
    """

    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_datos_mapa_estudio(estudio_id):
    """Obtiene datos de coordenadas y límites para el mapa del estudio"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT coord_norte, coord_sur, coord_este, coord_oeste FROM estudios WHERE id = ?",
            (estudio_id,)
        )
        estudio = cursor.fetchone()
        limites = {
            "norte": estudio[0] if estudio else None,
            "sur": estudio[1] if estudio else None,
            "este": estudio[2] if estudio else None,
            "oeste": estudio[3] if estudio else None,
        }

        cursor.execute(
            """
            SELECT fecha, rodal, responsable, sitio_plano, coord_x, coord_y
            FROM captura_encabezado
            WHERE estudio_id = ? AND coord_x NOT IN ('', '-') AND coord_y NOT IN ('', '-')
            ORDER BY fecha ASC
            """,
            (estudio_id,)
        )
        filas = cursor.fetchall()
    finally:
        conn.close()

    puntos = []
    for fila in filas:
        try:
            coord_x = float(fila[4])
            coord_y = float(fila[5])
        except (TypeError, ValueError):
            continue

        puntos.append({
            "fecha": fila[0],
            "rodal": fila[1],
            "responsable": fila[2],
            "sitio": fila[3],
            "coord_x": coord_x,
            "coord_y": coord_y
        })

    return {
        "limites": limites,
        "puntos": puntos
    }


def existe_sitio_por_coordenadas(estudio_id, coord_x, coord_y, rodal=None, sitio_plano=None, fecha=None):
    """Revisa si ya existe un sitio con las mismas coordenadas, rodal, sitio plano y fecha en el estudio."""
    crear_tablas()
    x_norm = _normalizar_float(coord_x)
    y_norm = _normalizar_float(coord_y)
    if x_norm is None or y_norm is None:
        return False

    conn = conectar()
    try:
        cursor = conn.cursor()
        params = [estudio_id]
        cond_extra = ""
        if rodal is not None:
            cond_extra += "\n          AND rodal = ?"
            params.append(rodal or "")
        if sitio_plano is not None:
            cond_extra += "\n          AND sitio_plano = ?"
            params.append(sitio_plano or "")
        if fecha is not None:
            cond_extra += "\n          AND fecha = ?"
            params.append(fecha or "")
        cursor.execute(
            f"""
            SELECT coord_x, coord_y
            FROM captura_encabezado
            WHERE estudio_id = ?
              AND coord_x NOT IN ('', '-')
              AND coord_y NOT IN ('', '-'){cond_extra}
            """,
            params
        )
        return any(
            _normalizar_float(x) == x_norm and _normalizar_float(y) == y_norm
            for x, y in cursor.fetchall()
        )
    finally:
        conn.close()


def obtener_sitio_por_coordenadas(estudio_id, coord_x, coord_y, rodal=None, sitio_plano=None, fecha=None):
    """Devuelve el dict del primer registro con esas coordenadas, rodal, sitio plano y fecha, o None si no existe."""
    crear_tablas()
    x_norm = _normalizar_float(coord_x)
    y_norm = _normalizar_float(coord_y)
    if x_norm is None or y_norm is None:
        return None

    conn = conectar()
    try:
        cursor = conn.cursor()
        params = [estudio_id]
        cond_extra = ""
        if rodal is not None:
            cond_extra += "\n          AND rodal = ?"
            params.append(rodal or "")
        if sitio_plano is not None:
            cond_extra += "\n          AND sitio_plano = ?"
            params.append(sitio_plano or "")
        if fecha is not None:
            cond_extra += "\n          AND fecha = ?"
            params.append(fecha or "")
        cursor.execute(
            f"""
            SELECT id, fecha, sitio_plano, rodal, coord_y, coord_x, responsable
            FROM captura_encabezado
            WHERE estudio_id = ?
              AND coord_x NOT IN ('', '-')
              AND coord_y NOT IN ('', '-'){cond_extra}
            """,
            params
        )
        for row in cursor.fetchall():
            rid, f_fecha, f_sitio, f_rodal, cy, cx, responsable = row
            if _normalizar_float(cx) == x_norm and _normalizar_float(cy) == y_norm:
                return {
                    "id": rid,
                    "fecha": f_fecha or "-",
                    "sitio_plano": f_sitio or "-",
                    "rodal": f_rodal or "-",
                    "coord_y": cy or "-",
                    "coord_x": cx or "-",
                    "responsable": responsable or "-",
                }
        return None
    finally:
        conn.close()


def eliminar_flora_registro(flora_id):
    """Elimina un único registro de flora asociada por su id."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM captura_flora_asociada WHERE id = ?", (flora_id,))
        conn.commit()
    finally:
        conn.close()


def eliminar_fila_especie(fila_id):
    """Elimina una fila específica de especie"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM captura_fila WHERE id = ?", (fila_id,))
        conn.commit()
    finally:
        conn.close()


def agregar_fila_especie(captura_id, datos_fila):
    """Inserta una nueva fila de especie en un encabezado de captura existente."""
    crear_tablas()
    conn = conectar()
    cursor = conn.cursor()
    try:
        cob_ns  = datos_fila.get("cob_ns") or None
        cob_eo  = datos_fila.get("cob_eo") or None
        cob_prom = None
        if cob_ns and cob_eo:
            try:
                cob_prom = str(round((float(cob_ns) + float(cob_eo)) / 2, 1))
            except (ValueError, TypeError):
                pass
        cursor.execute(
            "INSERT INTO captura_fila (captura_id, numero, nombre_comun, nombre_cientifico, "
            "altura_promedio, cob_ns, cob_eo, cobertura_promedio, cladodios_raquetas, "
            "diametro_normal, diametro_basal, no_conos, porcentaje_plaga, estado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                captura_id,
                datos_fila.get("numero"),
                datos_fila.get("nombre_comun"),
                datos_fila.get("nombre_cientifico"),
                datos_fila.get("altura_promedio"),
                cob_ns, cob_eo, cob_prom,
                datos_fila.get("cladodios_raquetas"),
                datos_fila.get("diametro_normal"),
                datos_fila.get("diametro_basal"),
                datos_fila.get("no_conos"),
                datos_fila.get("porcentaje_plaga"),
                datos_fila.get("estado"),
            )
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def eliminar_captura_completa(captura_id):
    """Elimina una captura completa (encabezado + filas + flora)"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM captura_flora_asociada WHERE captura_id = ?", (captura_id,))
        cursor.execute("DELETE FROM captura_fila WHERE captura_id = ?", (captura_id,))
        cursor.execute("DELETE FROM captura_encabezado WHERE id = ?", (captura_id,))
        conn.commit()
    finally:
        conn.close()


def actualizar_responsable(captura_id, responsable):
    """Actualiza únicamente el campo responsable de un encabezado de captura."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE captura_encabezado SET responsable=? WHERE id=?",
            (responsable, captura_id)
        )
        conn.commit()
    finally:
        conn.close()


def actualizar_captura_fila(fila_id, datos):
    """Actualiza un registro de captura_fila"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE captura_fila 
            SET numero=?, nombre_comun=?, nombre_cientifico=?, altura_promedio=?, 
                cob_ns=?, cob_eo=?, cobertura_promedio=?, cladodios_raquetas=?, 
                estado=?, diametro_normal=?, diametro_basal=?, no_conos=?, porcentaje_plaga=?
            WHERE id=?
        """, (
            datos.get("numero"),
            datos.get("nombre_comun"),
            datos.get("nombre_cientifico"),
            datos.get("altura_promedio"),
            datos.get("cob_ns"),
            datos.get("cob_eo"),
            datos.get("cobertura_promedio"),
            datos.get("cladodios_raquetas"),
            datos.get("estado"),
            datos.get("diametro_normal"),
            datos.get("diametro_basal"),
            datos.get("no_conos"),
            datos.get("porcentaje_plaga"),
            fila_id
        ))
        conn.commit()
    finally:
        conn.close()


def renombrar_especie_en_estudio(estudio_id, nombre_viejo, nombre_nuevo):
    """Renombra nombre_comun de nombre_viejo a nombre_nuevo en todos los
    registros del estudio. Devuelve el número de filas actualizadas."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE captura_fila
            SET nombre_comun = ?
            WHERE nombre_comun = ?
              AND captura_id IN (
                SELECT id FROM captura_encabezado WHERE estudio_id = ?
              )
        """, (nombre_nuevo, nombre_viejo, estudio_id))
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def actualizar_datos_generales_sitio(estudio_id, sitio_plano, coord_x, coord_y, datos):
    """Actualiza paraje, erosion, exposicion, pendiente, vegetacion y gps_utilizado para todos los
    registros del mismo sitio (mismo estudio_id, sitio_plano y coordenadas)."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE captura_encabezado
            SET paraje=?, erosion=?, exposicion=?, pendiente=?, vegetacion=?, gps_utilizado=?
            WHERE estudio_id=? AND sitio_plano=? AND coord_x=? AND coord_y=?
        """, (
            datos.get("paraje"),
            datos.get("erosion"),
            datos.get("exposicion"),
            datos.get("pendiente"),
            datos.get("vegetacion"),
            datos.get("gps_utilizado"),
            estudio_id,
            sitio_plano,
            coord_x,
            coord_y,
        ))
        conn.commit()
    finally:
        conn.close()


def actualizar_captura_encabezado(captura_id, datos):
    """Actualiza los datos generales de una captura"""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE captura_encabezado 
            SET fecha=?, altitud=?, sitio_plano=?, coord_y=?, sitio_gps=?, coord_x=?, 
                paraje=?, responsable=?, erosion=?, exposicion=?, vegetacion=?, 
                tipo_suelo=?, pendiente=?, rodal=?, sub_rodal=?, gps_utilizado=?
            WHERE id=?
        """, (
            datos.get("fecha"),
            datos.get("altitud"),
            datos.get("sitio_plano"),
            datos.get("coord_y"),
            datos.get("sitio_gps"),
            datos.get("coord_x"),
            datos.get("paraje"),
            datos.get("responsable"),
            datos.get("erosion"),
            datos.get("exposicion"),
            datos.get("vegetacion"),
            datos.get("tipo_suelo"),
            datos.get("pendiente"),
            datos.get("rodal"),
            datos.get("sub_rodal"),
            datos.get("gps_utilizado"),
            captura_id
        ))
        conn.commit()
    finally:
        conn.close()


def actualizar_estudio(estudio_id, superficie, especies=None, rodales=None):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE estudios SET superficie = ? WHERE id = ?",
            (superficie, estudio_id)
        )

        cursor.execute(
            "DELETE FROM especies WHERE estudio_id = ?",
            (estudio_id,)
        )

        cursor.execute(
            "SELECT id FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )
        rodales_ids = [fila[0] for fila in cursor.fetchall()]
        if rodales_ids:
            cursor.executemany(
                "DELETE FROM subrodales WHERE rodal_id = ?",
                [(rodal_id,) for rodal_id in rodales_ids]
            )

        cursor.execute(
            "DELETE FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )

        if especies:
            for especie in especies:
                cursor.execute(
                    "INSERT INTO especies (estudio_id, nombre, nombre_cientifico) VALUES (?, ?, ?)",
                    (estudio_id, especie.get("nombre"), especie.get("cientifico"))
                )

        if rodales:
            for rodal in rodales:
                cursor.execute(
                    "INSERT INTO rodales (estudio_id, nombre, superficie) VALUES (?, ?, ?)",
                    (estudio_id, rodal.get("nombre"), rodal.get("superficie"))
                )
                rodal_id = cursor.lastrowid
                for subrodal in rodal.get("subrodales", []):
                    cursor.execute(
                        "INSERT INTO subrodales (rodal_id, nombre, superficie) VALUES (?, ?, ?)",
                        (rodal_id, subrodal.get("nombre"), subrodal.get("superficie"))
                    )

        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def eliminar_estudio(estudio_id):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM captura_encabezado WHERE estudio_id = ?",
            (estudio_id,)
        )
        captura_ids = [fila[0] for fila in cursor.fetchall()]
        if captura_ids:
            cursor.executemany(
                "DELETE FROM captura_flora_asociada WHERE captura_id = ?",
                [(captura_id,) for captura_id in captura_ids]
            )
            cursor.executemany(
                "DELETE FROM captura_fila WHERE captura_id = ?",
                [(captura_id,) for captura_id in captura_ids]
            )
            cursor.executemany(
                "DELETE FROM captura_encabezado WHERE id = ?",
                [(captura_id,) for captura_id in captura_ids]
            )

        cursor.execute(
            "DELETE FROM estudio_capas_gis WHERE estudio_id = ?",
            (estudio_id,)
        )

        cursor.execute(
            "SELECT id FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )
        rodal_ids = [fila[0] for fila in cursor.fetchall()]

        if rodal_ids:
            cursor.executemany(
                "DELETE FROM subrodales WHERE rodal_id = ?",
                [(rodal_id,) for rodal_id in rodal_ids]
            )

        cursor.execute(
            "DELETE FROM especies WHERE estudio_id = ?",
            (estudio_id,)
        )
        cursor.execute(
            "DELETE FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )
        cursor.execute(
            "DELETE FROM estudios WHERE id = ?",
            (estudio_id,)
        )

        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()


def resetear_secuencias_ids():
    """Resetea los contadores AUTOINCREMENT de las tablas de captura al
    máximo ID actual de cada tabla (o a 0 si está vacía).
    Después de llamar a esta función, el próximo ID insertado será
    max_actual + 1, es decir, 1 si la tabla está completamente vacía."""
    conn = conectar()
    try:
        cursor = conn.cursor()
        tablas = ["captura_encabezado", "captura_fila", "captura_flora_asociada"]
        for tabla in tablas:
            cursor.execute(f"SELECT MAX(id) FROM {tabla}")
            fila = cursor.fetchone()
            max_id = fila[0] if fila and fila[0] is not None else 0
            if max_id == 0:
                cursor.execute("DELETE FROM sqlite_sequence WHERE name = ?", (tabla,))
            else:
                cursor.execute(
                    "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?) "
                    "ON CONFLICT(name) DO UPDATE SET seq = excluded.seq",
                    (tabla, max_id)
                )
        conn.commit()
    finally:
        conn.close()


def obtener_ultimo_estudio():
    crear_tablas()

    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, nombre, superficie, coord_norte, coord_sur, coord_este, coord_oeste FROM estudios ORDER BY id DESC LIMIT 1"
        )
        fila = cursor.fetchone()

        if not fila:
            return None

        estudio_id = fila[0]
        datos = {
            "id_estudio": estudio_id,
            "nombre": fila[1],
            "superficie": fila[2],
            "coordenadas": {
                "N": fila[3],
                "S": fila[4],
                "E": fila[5],
                "O": fila[6]
            }
        }

        cursor.execute(
            "SELECT nombre, nombre_cientifico FROM especies WHERE estudio_id = ?",
            (estudio_id,)
        )
        especies = []
        for nombre, nombre_cientifico in cursor.fetchall():
            especies.append({"nombre": nombre, "cientifico": nombre_cientifico})
        datos["especies"] = especies

        cursor.execute(
            "SELECT id, nombre, superficie FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )
        rodales = []
        for rodal_id, nombre, superficie in cursor.fetchall():
            cursor.execute(
                "SELECT nombre, superficie FROM subrodales WHERE rodal_id = ?",
                (rodal_id,)
            )
            subrodales = [
                {"nombre": r[0], "superficie": r[1]}
                for r in cursor.fetchall()
            ]
            rodales.append({
                "nombre": nombre,
                "superficie": superficie,
                "subrodales": subrodales
            })
        datos["rodales"] = rodales

        return datos
    finally:
        conn.close()


def obtener_datos_premuestreo(estudio_id, nombre_comun, estadio=None):
    """
    Devuelve filas de BD Especies para una especie y estadio dados.
    Cada fila: (sitio_plano, rodal, sub_rodal, cladodios_raquetas, estado)
    estadio=None  → sin filtro por estado
    estadio="Adulto"|"Juvenil"|"Renuevo" → filtra por cf.estado LIKE '%<estadio>%'
    """
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        query = """
            SELECT
                ce.sitio_plano,
                ce.rodal,
                ce.sub_rodal,
                cf.cladodios_raquetas,
                cf.estado
            FROM captura_encabezado ce
            JOIN captura_fila cf ON cf.captura_id = ce.id
            WHERE ce.estudio_id = ?
              AND LOWER(cf.nombre_comun) = LOWER(?)
        """
        params = [estudio_id, nombre_comun]
        if estadio:
            if str(estadio).strip().lower() == "adulto":
                query += " AND LOWER(cf.estado) IN ('adulto', 'aprovechable')"
            else:
                query += " AND LOWER(cf.estado) LIKE LOWER(?)"
                params.append(f"%{estadio}%")
        query += " ORDER BY ce.sitio_plano ASC, ce.rodal ASC"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_premuestreo_completo(estudio_id, nombre_comun, rodal=None, sub_rodal=None, estadio=None):
    """
    Devuelve una fila por sitio (GROUP BY ce.id) con el conteo de individuos.
    Cada fila: (sitio_plano, rodal, sub_rodal, num_individuos, cladodios_raquetas, estado, coord_x, coord_y, altitud)
    - num_individuos: COUNT de filas capturadas para esa especie en ese sitio.
    - cladodios_raquetas: MAX del campo (util cuando se capturo un valor numerico agregado).
    Se puede filtrar opcionalmente por rodal, sub_rodal y/o estadio.
    """
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        query = """
            SELECT
                ce.sitio_plano,
                ce.rodal,
                ce.sub_rodal,
                CAST(SUM(COALESCE(CAST(cf.numero AS REAL), 0)) AS INTEGER) AS num_individuos,
                MAX(cf.cladodios_raquetas) AS cladodios_raquetas,
                MAX(cf.estado)           AS estado,
                ce.coord_x,
                ce.coord_y,
                ce.altitud
            FROM captura_encabezado ce
            JOIN captura_fila cf ON cf.captura_id = ce.id
            WHERE ce.estudio_id = ?
              AND LOWER(cf.nombre_comun) = LOWER(?)
        """
        params = [estudio_id, nombre_comun]
        if rodal:
            query += " AND LOWER(ce.rodal) = LOWER(?)"
            params.append(rodal)
        if sub_rodal:
            query += " AND LOWER(ce.sub_rodal) = LOWER(?)"
            params.append(sub_rodal)
        if estadio:
            if str(estadio).strip().lower() == "adulto":
                query += " AND LOWER(cf.estado) IN ('adulto', 'aprovechable')"
            else:
                query += " AND LOWER(cf.estado) LIKE LOWER(?)"
                params.append(f"%{estadio}%")
        query += " GROUP BY ce.id ORDER BY CAST(ce.sitio_plano AS INTEGER) ASC, ce.sitio_plano ASC"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        conn.close()


def obtener_registros_existencias_estudio(estudio_id, nombre_comun, estadio=None):
    """Devuelve registros detallados de existencias desde la BD del estudio activo."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        query = """
            SELECT
                ce.id,
                ce.rodal,
                ce.sub_rodal,
                ce.sitio_plano,
                ce.altitud,
                ce.coord_x,
                ce.coord_y,
                cf.nombre_comun,
                cf.nombre_cientifico,
                cf.numero,
                cf.altura_promedio,
                cf.cob_ns,
                cf.cob_eo,
                cf.cobertura_promedio,
                cf.cladodios_raquetas,
                cf.estado,
                cf.diametro_normal,
                cf.diametro_basal,
                cf.no_conos,
                cf.porcentaje_plaga
            FROM captura_encabezado ce
            JOIN captura_fila cf ON cf.captura_id = ce.id
            WHERE ce.estudio_id = ?
              AND LOWER(cf.nombre_comun) = LOWER(?)
        """
        params = [estudio_id, nombre_comun]
        if estadio:
            if str(estadio).strip().lower() == "adulto":
                query += " AND LOWER(cf.estado) IN ('adulto', 'aprovechable')"
            else:
                query += " AND LOWER(cf.estado) LIKE LOWER(?)"
                params.append(f"%{estadio}%")
        query += """
            ORDER BY
                CAST(ce.sitio_plano AS INTEGER) ASC,
                ce.sitio_plano ASC,
                CASE LOWER(cf.estado)
                    WHEN 'adulto' THEN 0
                    WHEN 'aprovechable' THEN 0
                    WHEN 'juvenil' THEN 1
                    WHEN 'renuevo' THEN 2
                    ELSE 9
                END,
                cf.id ASC
        """
        cursor.execute(query, params)
        filas = cursor.fetchall()
    finally:
        conn.close()

    registros = []
    for fila in filas:
        (
            captura_enc_id, rodal, sub_rodal, sitio, altitud, coord_x, coord_y,
            nombre, cientifico, numero, alt_prom, cob_ns, cob_eo,
            cob_prom, cladodios, estado, diam_normal, diam_basal,
            conos, plaga,
        ) = fila
        registros.append({
            "captura_enc_id": captura_enc_id,
            "rodal": str(rodal or ""),
            "sub_rodal": str(sub_rodal or ""),
            "sitio": str(sitio or ""),
            "altitud": str(altitud or ""),
            "coord_x": str(coord_x or ""),
            "coord_y": str(coord_y or ""),
            "nombre_comun": str(nombre or nombre_comun),
            "nombre_cientifico": str(cientifico or ""),
            "num_indv": str(numero or ""),
            "alt_prom": str(alt_prom or ""),
            "cob_ns": str(cob_ns or ""),
            "cob_eo": str(cob_eo or ""),
            "cob_prom": str(cob_prom or ""),
            "cladodios": str(cladodios or ""),
            "estadio": str(estado or ""),
            "diam_normal": str(diam_normal or ""),
            "diam_basal": str(diam_basal or ""),
            "conos": str(conos or ""),
            "plaga": str(plaga or ""),
        })
    return registros


# ---------------------------------------------------------------------------
# Lectura de datos de premuestreo desde archivos CSV de especies de interes
# ---------------------------------------------------------------------------
_CSV_DIR = os.path.join(_BASE, "datos", "BD_Especies_Interes")

# Mapeo: clave de ESPECIE_MAP → nombre de archivo CSV
_CSV_ESPECIE_FILENAME = {
    "Hojasen":       "Hojasén.csv",
    "Maguey aspero": "Maguey áspero.csv",
    "Lechuguilla":   "Lechuguilla.csv",
    "Nopal rastrero":"Nopal rastrero.csv",
    "Pino pionero":  "Pino piñonero.csv",
}


def leer_premuestreo_csv(nombre_comun, estadio=None):
    """
    Lee datos de premuestreo desde el CSV de la especie indicada.
    Retorna lista de tuplas con el mismo formato que obtener_premuestreo_completo:
      (sitio_plano, rodal, sub_rodal, num_individuos, cladodios_raquetas,
       estado, coord_x, coord_y, altitud)
    Si la especie no tiene archivo CSV asociado devuelve lista vacía.
    """
    import csv as _csv

    fname = _CSV_ESPECIE_FILENAME.get(nombre_comun)
    if not fname:
        return []
    fpath = os.path.join(_CSV_DIR, fname)
    if not os.path.exists(fpath):
        return []

    all_rows = []
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(fpath, encoding=enc, newline="") as f:
                all_rows = list(_csv.reader(f))
            break
        except UnicodeDecodeError:
            continue
    if len(all_rows) < 2:
        return []

    header = [h.strip() for h in all_rows[0]]

    def _col(*names):
        for name in names:
            for i, h in enumerate(header):
                if h.lower() == name.lower():
                    return i
        return None

    idx_sitio   = _col("Sitio Plano")
    idx_rodal   = _col("Rodal")
    idx_sub     = _col("Sub-Rodal", "SubRodal", "Sub Rodal")
    idx_cx      = _col("Coordenada X", "Coord X")
    idx_cy      = _col("Coordenada Y", "Coord Y")
    idx_alt     = _col("Altura")
    idx_indv    = _col("No. Indv", "No.Indv", "No. De Individuos")
    idx_estadio = _col("Estadio")
    idx_clad    = _col("Cladodios/Raquetas", "Cladodios")

    if idx_sitio is None:
        return []

    seen: dict = {}
    for row in all_rows[1:]:
        if not row:
            continue

        def _get(idx, default=""):
            if idx is None or idx >= len(row):
                return default
            return row[idx].strip()

        est_val = _get(idx_estadio)

        # Filtrar por estadio si se especifica (tolerante a mayusculas/minusculas)
        if estadio:
            if estadio.lower() not in est_val.lower() and est_val.lower() not in estadio.lower():
                continue

        sitio = _get(idx_sitio)
        if not sitio or sitio == "-":
            continue

        rodal  = _get(idx_rodal)
        sub    = _get(idx_sub)
        cx     = _get(idx_cx)
        cy     = _get(idx_cy)
        alt    = _get(idx_alt)
        clad   = _get(idx_clad, "-")

        indv_raw = _get(idx_indv, "0")
        try:
            num_ind = int(float(indv_raw)) if indv_raw and indv_raw != "-" else 0
        except (ValueError, TypeError):
            num_ind = 0

        if sitio in seen:
            # mismo sitio con mismo estadio: acumular
            prev = seen[sitio]
            seen[sitio] = (sitio, prev[1], prev[2], prev[3] + num_ind,
                           prev[4], prev[5], prev[6], prev[7], prev[8])
        else:
            seen[sitio] = (sitio, rodal, sub, num_ind, clad, est_val, cx, cy, alt)

    result = list(seen.values())

    def _sort_key(t):
        try:
            return (0, int(t[0]))
        except (ValueError, TypeError):
            return (1, t[0])

    result.sort(key=_sort_key)
    return result


def leer_todos_registros_csv(nombre_comun):
    """
    Lee TODOS los registros del CSV de la especie sin agrupar por sitio.
    Devuelve lista de dicts con todos los campos disponibles.
    Ordenados por sitio_plano ASC, luego estadio (Adulto/Aprovechable → Juvenil → Renuevo).
    """
    import csv as _csv

    fname = _CSV_ESPECIE_FILENAME.get(nombre_comun)
    if not fname:
        return []
    fpath = os.path.join(_CSV_DIR, fname)
    if not os.path.exists(fpath):
        return []

    all_rows = []
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(fpath, encoding=enc, newline="") as f:
                reader = _csv.DictReader(f)
                all_rows = [dict(r) for r in reader]
            break
        except UnicodeDecodeError:
            continue
    if not all_rows:
        return []

    # Normalizar claves y valores
    cleaned = []
    for r in all_rows:
        cleaned.append({
            k.strip().lstrip("\ufeff"): (v.strip() if isinstance(v, str) else (v or ""))
            for k, v in r.items()
        })
    all_rows = cleaned

    _ESTADIO_ORDER = {"adulto": 0, "aprovechable": 0, "juvenil": 1, "renuevo": 2}

    def _sort_key(row):
        sitio = row.get("Sitio Plano", "") or ""
        try:
            s_key = (0, int(sitio))
        except (ValueError, TypeError):
            s_key = (1, str(sitio))
        est = str(row.get("Estadio", "") or "").lower()
        e_key = _ESTADIO_ORDER.get(est, 9)
        return (*s_key, e_key)

    all_rows.sort(key=_sort_key)

    result = []
    for r in all_rows:
        def _g(*keys, _r=r):
            for k in keys:
                v = _r.get(k, "") or ""
                if isinstance(v, str):
                    v = v.strip()
                if v and v != "-":
                    return v
            return ""

        result.append({
            "rodal":             _g("Rodal"),
            "sub_rodal":         _g("Sub-Rodal"),
            "sitio":             _g("Sitio Plano"),
            "altitud":           _g("Altura"),
            "coord_x":           _g("Coordenada X"),
            "coord_y":           _g("Coordenada Y"),
            "nombre_comun":      _g("Nombre Común", "Nombre Comun"),
            "nombre_cientifico": _g("Nombre Científico", "Nombre Cientifico"),
            "num_indv":          _g("No. Indv"),
            "alt_prom":          _g("Alt. Promedio"),
            "cob_ns":            _g("Cob. (N-S)"),
            "cob_eo":            _g("Cob. (E-O)"),
            "cob_prom":          _g("Cob. Promedio"),
            "cladodios":         _g("Cladodios/Raquetas"),
            "estadio":           _g("Estadio"),
            "diam_normal":       _g("Diámetro Normal", "Diametro Normal"),
            "diam_basal":        _g("Diámetro Basal", "Diametro Basal"),
            "conos":             _g("Conos/Piñas", "Conos/Pinas"),
            "plaga":             _g("% Plaga"),
        })
    return result


# ---------------------------------------------------------------------------
# Lectura de datos de premuestreo desde el Excel de campo
# ---------------------------------------------------------------------------

# Mapeo: clave de ESPECIE_MAP → nombre de hoja en el Excel
_EXCEL_HOJA_MAP = {
    "Candelilla":    "Base_de_Datos_solo_Candelilla",
    "Cortadillo":    "Base_de_Datos_solo_Cortadillo",
    "Gobernadora":   "Base_Datos_solo_Gobernadora",
    "Hojasen":       "Base_Datos_solo_Hojasén",
    "Lechuguilla":   "Base_de_Datos_solo_Lechuguilla",
    "Maguey aspero": "Base_Datos_solo_Maguey",
    "Maguey liso":   "Base_Datos_solo_Maguey_salmiana",
    "Mariola":       "Base_de_Datos_Solo_Mariola",
    "Nopal rastrero":"Base_de_Datos_Solo_Nopal",
    "Oregano":       "Base_de_Datos_Solo_Oregano",
    "Pino pionero":  "Base_de_Datos_Pino_piñonero Fin",
    "S. de drago":   "Base_de_Datos_Solo_S_de_Drago",
    "Sotol":         "Base_de_Datos_Solo_Sotol",
}

# Cache en memoria: {hoja_nombre: [rows]}  y  ruta del Excel
_excel_raw_cache: dict = {}
_excel_path_cache = None


def _buscar_excel_bd():
    """Devuelve la ruta del Excel de campo o None si no se encuentra."""
    global _excel_path_cache
    if _excel_path_cache and os.path.exists(_excel_path_cache):
        return _excel_path_cache

    # Buscar ruta guardada en archivo de configuracion
    config_path = os.path.join(_BASE, "data", "excel_bd_path.txt")
    if os.path.exists(config_path):
        try:
            with open(config_path, encoding="utf-8") as _f:
                _p = _f.read().strip()
            if os.path.exists(_p):
                _excel_path_cache = _p
                return _p
        except Exception:
            pass

    # Buscar en ubicaciones comunes
    candidatos = [
        os.path.join(os.path.expanduser("~"), "Desktop",
                     "Base datos campo version M.xlsm"),
        os.path.join(_BASE, "datos", "Base datos campo version M.xlsm"),
        os.path.join(_BASE, "Base datos campo version M.xlsm"),
    ]
    for _c in candidatos:
        if os.path.exists(_c):
            _excel_path_cache = _c
            try:
                os.makedirs(os.path.dirname(config_path), exist_ok=True)
                with open(config_path, "w", encoding="utf-8") as _f:
                    _f.write(_c)
            except Exception:
                pass
            return _c
    return None


def _leer_hoja_excel_raw(hoja_nombre):
    """Lee todas las filas de una hoja del Excel. Usa cache en memoria."""
    global _excel_raw_cache
    if hoja_nombre in _excel_raw_cache:
        return _excel_raw_cache[hoja_nombre]

    excel_path = _buscar_excel_bd()
    if not excel_path:
        _excel_raw_cache[hoja_nombre] = []
        return []

    try:
        import openpyxl as _xl
        wb = _xl.load_workbook(excel_path, read_only=True,
                               data_only=True, keep_vba=False)
        if hoja_nombre not in wb.sheetnames:
            wb.close()
            _excel_raw_cache[hoja_nombre] = []
            return []
        ws = wb[hoja_nombre]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
        _excel_raw_cache[hoja_nombre] = rows
        return rows
    except Exception:
        _excel_raw_cache[hoja_nombre] = []
        return []


def leer_premuestreo_excel(nombre_comun, estadio=None):
    """
    Lee datos de premuestreo desde el Excel de campo para la especie indicada.
    Retorna lista de tuplas con el mismo formato que obtener_premuestreo_completo
    y leer_premuestreo_csv:
      (sitio_plano, rodal, sub_rodal, num_individuos, cladodios_raquetas,
       estado, coord_x, coord_y, altitud)
    """
    hoja_nombre = _EXCEL_HOJA_MAP.get(nombre_comun)
    if not hoja_nombre:
        return []

    all_rows = _leer_hoja_excel_raw(hoja_nombre)
    if not all_rows:
        return []

    # Localizar la fila de encabezado: primera fila con "rodal" Y "sitio"
    header_row = None
    header_idx = 0
    for i, row in enumerate(all_rows[:15]):
        if not row:
            continue
        strs = [str(v).strip().lower() for v in row if v is not None]
        if any("rodal" in s for s in strs) and any("sitio" in s for s in strs):
            header_row = [str(v).strip() if v is not None else "" for v in row]
            header_idx = i
            break
    if header_row is None:
        return []

    def _col(*names):
        # Coincidencia exacta primero
        for name in names:
            for i, h in enumerate(header_row):
                if h.lower() == name.lower():
                    return i
        # Coincidencia parcial (name esta contenido en h)
        for name in names:
            for i, h in enumerate(header_row):
                if h and name.lower() in h.lower():
                    return i
        return None

    idx_sitio = _col("No. Sitio Plano", "Sitio Plano", "Sitio")
    idx_rodal = _col("Rodal")
    idx_sub   = _col("Sub-Rodal", "Sub Rodal", "SubRodal")
    idx_cx    = _col("Coordenada X", "Coord X")
    idx_cy    = _col("Coordenada Y", "Coord Y")
    idx_alt   = _col("Altitud")
    idx_indv  = _col("No. De Individuos", "Total_Individuos")
    idx_estat = _col("Estadio")
    # Raquetas/conos: solo para Nopal y Pino
    idx_clad  = _col("No. De Conos", "Total_Conos", "Cladodios/Raquetas")

    if idx_sitio is None or idx_indv is None:
        return []

    seen: dict = {}

    for row in all_rows[header_idx + 1:]:
        if not row or not any(v is not None for v in row):
            continue

        def _get(idx, default=""):
            if idx is None or idx >= len(row) or row[idx] is None:
                return default
            return str(row[idx]).strip()

        sitio = _get(idx_sitio)
        if not sitio or sitio in ("-", "None", ""):
            continue
        # Omitir filas de tabla de analisis (sitio no es numerico)
        try:
            float(sitio)
        except (ValueError, TypeError):
            continue

        est_val = _get(idx_estat, "Adulto") or "Adulto"

        # Filtrar por estadio
        if estadio:
            if estadio.lower() not in est_val.lower() and est_val.lower() not in estadio.lower():
                continue

        rodal = _get(idx_rodal, "-")
        sub   = _get(idx_sub, "")
        cx    = _get(idx_cx, "-")
        cy    = _get(idx_cy, "-")
        alt   = _get(idx_alt, "-")
        clad  = _get(idx_clad, "-") if idx_clad is not None else "-"

        indv_raw = _get(idx_indv, "0")
        try:
            num_ind = int(float(indv_raw)) if indv_raw and indv_raw != "-" else 0
        except (ValueError, TypeError):
            num_ind = 0

        if sitio in seen:
            prev = seen[sitio]
            seen[sitio] = (sitio, prev[1], prev[2], prev[3] + num_ind,
                           prev[4], prev[5], prev[6], prev[7], prev[8])
        else:
            seen[sitio] = (sitio, rodal, sub, num_ind, clad, est_val, cx, cy, alt)

    result = list(seen.values())

    def _sort_key(t):
        try:
            return (0, int(t[0]))
        except (ValueError, TypeError):
            return (1, str(t[0]))

    result.sort(key=_sort_key)
    return result


def obtener_rodales_estudio(estudio_id):
    """Devuelve lista de {nombre, superficie, subrodales:[{nombre, superficie}]}."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, nombre, superficie FROM rodales WHERE estudio_id = ? ORDER BY id",
            (estudio_id,),
        )
        rodales = []
        for rid, nombre, sup in cursor.fetchall():
            cursor.execute(
                "SELECT nombre, superficie FROM subrodales WHERE rodal_id = ? ORDER BY id",
                (rid,),
            )
            rodales.append({
                "nombre": nombre,
                "superficie": sup,
                "subrodales": [{"nombre": sn, "superficie": ss} for sn, ss in cursor.fetchall()],
            })
        return rodales
    finally:
        conn.close()


def listar_estudios():
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, nombre, superficie FROM estudios ORDER BY id DESC"
        )
        filas = cursor.fetchall()
    finally:
        conn.close()

    return [
        {"id_estudio": fila[0], "nombre": fila[1], "superficie": fila[2]}
        for fila in filas
    ]


def obtener_estudio_por_id(estudio_id):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, nombre, superficie, coord_norte, coord_sur, coord_este, coord_oeste, ruta_proyecto FROM estudios WHERE id = ?",
            (estudio_id,)
        )
        fila = cursor.fetchone()

        if not fila:
            return None

        datos = {
            "id_estudio": fila[0],
            "nombre": fila[1],
            "superficie": fila[2],
            "coordenadas": {
                "N": fila[3],
                "S": fila[4],
                "E": fila[5],
                "O": fila[6]
            },
            "ruta_proyecto": fila[7],
        }

        cursor.execute(
            "SELECT nombre, nombre_cientifico FROM especies WHERE estudio_id = ?",
            (estudio_id,)
        )
        datos["especies"] = [
            {"nombre": nombre, "cientifico": cientifico}
            for nombre, cientifico in cursor.fetchall()
        ]

        cursor.execute(
            "SELECT id, nombre, superficie FROM rodales WHERE estudio_id = ?",
            (estudio_id,)
        )
        rodales = []
        for rodal_id, nombre, superficie in cursor.fetchall():
            cursor.execute(
                "SELECT nombre, superficie FROM subrodales WHERE rodal_id = ?",
                (rodal_id,)
            )
            subrodales = [
                {"nombre": sub_nombre, "superficie": sub_superficie}
                for sub_nombre, sub_superficie in cursor.fetchall()
            ]
            rodales.append({
                "nombre": nombre,
                "superficie": superficie,
                "subrodales": subrodales
            })
        datos["rodales"] = rodales

        cursor.execute(
            """
            SELECT id, categoria, nombre, archivo_origen, geojson, geometry_type, fill_color, outline_color, opacity, line_width
            FROM estudio_capas_gis
            WHERE estudio_id = ?
            ORDER BY categoria ASC, id ASC
            """,
            (estudio_id,)
        )
        datos["capas_gis"] = [
            {
                "id": capa_id,
                "categoria": categoria,
                "nombre": nombre,
                "archivo_origen": archivo_origen,
                "geojson": _json_o_default(geojson, {}),
                "geometry_type": geometry_type,
                "fill_color": fill_color,
                "outline_color": outline_color,
                "opacity": opacity,
                "line_width": line_width,
            }
            for capa_id, categoria, nombre, archivo_origen, geojson, geometry_type, fill_color, outline_color, opacity, line_width in cursor.fetchall()
        ]

        return datos
    finally:
        conn.close()


def guardar_capa_gis_estudio(estudio_id, categoria, nombre, archivo_origen, geojson, geometry_type, fill_color, outline_color, opacity=45, line_width=2.0, fill_pattern='solid', outline_style='solid'):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO estudio_capas_gis (
                estudio_id, categoria, nombre, archivo_origen, geojson, geometry_type,
                fill_color, outline_color, opacity, line_width, fill_pattern, outline_style
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                estudio_id,
                categoria,
                nombre,
                archivo_origen,
                json.dumps(geojson, ensure_ascii=False),
                geometry_type,
                fill_color,
                outline_color,
                opacity,
                line_width,
                fill_pattern,
                outline_style,
            )
        )
        capa_id = cursor.lastrowid
        conn.commit()
        return capa_id
    finally:
        conn.close()


def obtener_capas_gis_estudio(estudio_id):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, categoria, nombre, archivo_origen, geojson, geometry_type, fill_color, outline_color, opacity, line_width, fill_pattern, outline_style
            FROM estudio_capas_gis
            WHERE estudio_id = ?
            ORDER BY categoria ASC, id ASC
            """,
            (estudio_id,)
        )
        filas = cursor.fetchall()
    finally:
        conn.close()
    return [
        {
            "id": capa_id,
            "categoria": categoria,
            "nombre": nombre,
            "archivo_origen": archivo_origen,
            "geojson": _json_o_default(geojson, {}),
            "geometry_type": geometry_type,
            "fill_color": fill_color or "#4E79A7",
            "outline_color": outline_color or "#2F3E46",
            "opacity": opacity if opacity is not None else 45,
            "line_width": line_width if line_width is not None else 2.0,
            "fill_pattern": fill_pattern or "solid",
            "outline_style": outline_style or "solid",
        }
        for capa_id, categoria, nombre, archivo_origen, geojson, geometry_type, fill_color, outline_color, opacity, line_width, fill_pattern, outline_style in filas
    ]


def actualizar_estilo_capa_gis(capa_id, fill_color=None, outline_color=None, opacity=None, line_width=None, fill_pattern=None, outline_style=None):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        campos = []
        valores = []
        if fill_color is not None:
            campos.append("fill_color = ?")
            valores.append(fill_color)
        if outline_color is not None:
            campos.append("outline_color = ?")
            valores.append(outline_color)
        if opacity is not None:
            campos.append("opacity = ?")
            valores.append(opacity)
        if line_width is not None:
            campos.append("line_width = ?")
            valores.append(line_width)
        if fill_pattern is not None:
            campos.append("fill_pattern = ?")
            valores.append(fill_pattern)
        if outline_style is not None:
            campos.append("outline_style = ?")
            valores.append(outline_style)
        if not campos:
            return
        valores.append(capa_id)
        cursor.execute(f"UPDATE estudio_capas_gis SET {', '.join(campos)} WHERE id = ?", valores)
        conn.commit()
    finally:
        conn.close()


def eliminar_capa_gis(capa_id):
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM estudio_capas_gis WHERE id = ?", (capa_id,))
        conn.commit()
    finally:
        conn.close()


def obtener_shp_vegetacion(estudio_id):
    """Devuelve la lista de rutas SHP de vegetación asociadas al estudio (hasta 5)."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT shp_vegetacion FROM estudios WHERE id = ?", (estudio_id,))
        fila = cursor.fetchone()
    finally:
        conn.close()
    if not fila or not fila[0]:
        return []
    val = fila[0]
    # Compatibilidad: si es string plano (versión anterior), convertir a lista
    parsed = _json_o_default(val, val)
    if isinstance(parsed, list):
        return [r for r in parsed if r]
    return [str(parsed)] if parsed else []


def guardar_shp_vegetacion(estudio_id, rutas):
    """Guarda la lista de rutas SHP de vegetación (lista de strings o None para limpiar)."""
    crear_tablas()
    conn = conectar()
    try:
        cursor = conn.cursor()
        if not rutas:
            valor = None
        elif isinstance(rutas, list):
            limpia = [r for r in rutas if r]
            valor = json.dumps(limpia, ensure_ascii=False) if limpia else None
        else:
            valor = json.dumps([str(rutas)], ensure_ascii=False)
        cursor.execute(
            "UPDATE estudios SET shp_vegetacion = ? WHERE id = ?",
            (valor, estudio_id)
        )
        conn.commit()
    finally:
        conn.close()


# 🔥 PRUEBA OPCIONAL (puedes borrarla después)
