"""
historial.py — Historial de cambios con deshacer / rehacer por estudio.

Uso desde las vistas:
    from historial import gestor
    gestor.registrar_cambio(self.estudio_id, "Descripción del cambio")

Uso desde app.py:
    gestor.on_cambio = self.actualizar_barra_historial
    gestor.deshacer(estudio_id)
    gestor.rehacer(estudio_id)
    gestor.obtener_historial_log(estudio_id)  → [(id, timestamp, desc), ...]
    gestor.restaurar_desde_log(estudio_id, historial_id)
"""

import json
from database import conectar

MAX_HISTORIAL = 30  # snapshots máximos almacenados en tabla por estudio


# ── Helpers de bajo nivel ──────────────────────────────────────────────────────

def _crear_tabla(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS historial_cambios (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            estudio_id    INTEGER NOT NULL,
            timestamp     TEXT    DEFAULT (datetime('now','localtime')),
            descripcion   TEXT,
            snapshot_json TEXT    NOT NULL
        )
    """)
    conn.commit()


def _snapshot(conn, estudio_id):
    """Captura el estado completo de las capturas del estudio como JSON."""
    c = conn.cursor()
    c.execute("SELECT * FROM captura_encabezado WHERE estudio_id=?", (estudio_id,))
    enc_cols = [d[0] for d in c.description]
    encabezados = [dict(zip(enc_cols, row)) for row in c.fetchall()]

    enc_ids = tuple(e["id"] for e in encabezados)
    filas, flora = [], []
    if enc_ids:
        ph = ",".join("?" * len(enc_ids))
        c.execute(f"SELECT * FROM captura_fila WHERE captura_id IN ({ph})", enc_ids)
        fc = [d[0] for d in c.description]
        filas = [dict(zip(fc, row)) for row in c.fetchall()]

        c.execute(
            f"SELECT * FROM captura_flora_asociada WHERE captura_id IN ({ph})", enc_ids
        )
        fl_c = [d[0] for d in c.description]
        flora = [dict(zip(fl_c, row)) for row in c.fetchall()]

    return json.dumps(
        {"encabezados": encabezados, "filas": filas, "flora": flora},
        default=str,
    )


def _aplicar_snapshot(conn, estudio_id, snap_json):
    """Restaura el estudio a partir de un JSON de snapshot."""
    snap = json.loads(snap_json)
    c = conn.cursor()

    # Obtener IDs actuales para limpiar hijos primero
    c.execute("SELECT id FROM captura_encabezado WHERE estudio_id=?", (estudio_id,))
    enc_ids = tuple(r[0] for r in c.fetchall())
    if enc_ids:
        ph = ",".join("?" * len(enc_ids))
        c.execute(f"DELETE FROM captura_fila WHERE captura_id IN ({ph})", enc_ids)
        c.execute(
            f"DELETE FROM captura_flora_asociada WHERE captura_id IN ({ph})", enc_ids
        )
    c.execute("DELETE FROM captura_encabezado WHERE estudio_id=?", (estudio_id,))

    # Re-insertar desde el snapshot
    for enc in snap.get("encabezados", []):
        cols = ", ".join(f'"{k}"' for k in enc)
        vals = ", ".join("?" * len(enc))
        c.execute(
            f"INSERT OR REPLACE INTO captura_encabezado ({cols}) VALUES ({vals})",
            list(enc.values()),
        )
    for fila in snap.get("filas", []):
        cols = ", ".join(f'"{k}"' for k in fila)
        vals = ", ".join("?" * len(fila))
        c.execute(
            f"INSERT OR REPLACE INTO captura_fila ({cols}) VALUES ({vals})",
            list(fila.values()),
        )
    for fl in snap.get("flora", []):
        cols = ", ".join(f'"{k}"' for k in fl)
        vals = ", ".join("?" * len(fl))
        c.execute(
            f"INSERT OR REPLACE INTO captura_flora_asociada ({cols}) VALUES ({vals})",
            list(fl.values()),
        )
    conn.commit()


# ── GestorHistorial ────────────────────────────────────────────────────────────

class GestorHistorial:
    """
    Gestiona pilas en memoria para deshacer/rehacer
    y un log persistente en la BD para el historial completo.
    """

    def __init__(self):
        # estudio_id → [(descripcion, snap_json), ...]
        self._undo: dict[int, list] = {}
        self._redo: dict[int, list] = {}
        # Callback notificado tras cada cambio de estado (para actualizar toolbar)
        self.on_cambio = None

    # ── Registro de cambios ──────────────────────────────────────────────────

    def registrar_cambio(self, estudio_id: int, descripcion: str = "Cambio"):
        """
        Toma un snapshot del estado ACTUAL del estudio (antes de aplicar el cambio)
        y lo guarda en la pila de deshacer y en el log persistente.
        Llamar justo ANTES de cualquier operación de guardado.
        """
        conn = conectar()
        try:
            _crear_tabla(conn)
            snap = _snapshot(conn, estudio_id)

            pila = self._undo.setdefault(estudio_id, [])
            pila.append((descripcion, snap))
            if len(pila) > MAX_HISTORIAL:
                pila.pop(0)

            # Limpiar redo al registrar un nuevo cambio
            self._redo[estudio_id] = []

            # Log persistente
            conn.execute(
                "INSERT INTO historial_cambios (estudio_id, descripcion, snapshot_json) "
                "VALUES (?,?,?)",
                (estudio_id, descripcion, snap),
            )
            # Podar entradas antiguas
            conn.execute(
                """
                DELETE FROM historial_cambios
                WHERE estudio_id=? AND id NOT IN (
                    SELECT id FROM historial_cambios
                    WHERE estudio_id=?
                    ORDER BY id DESC
                    LIMIT ?
                )
                """,
                (estudio_id, estudio_id, MAX_HISTORIAL),
            )
            conn.commit()
        finally:
            conn.close()

        if self.on_cambio:
            self.on_cambio()

    # ── Consultas de estado ──────────────────────────────────────────────────

    def puede_deshacer(self, estudio_id: int) -> bool:
        return bool(self._undo.get(estudio_id))

    def puede_rehacer(self, estudio_id: int) -> bool:
        return bool(self._redo.get(estudio_id))

    def n_deshacer(self, estudio_id: int) -> int:
        return len(self._undo.get(estudio_id, []))

    def n_rehacer(self, estudio_id: int) -> int:
        return len(self._redo.get(estudio_id, []))

    # ── Deshacer / Rehacer ───────────────────────────────────────────────────

    def deshacer(self, estudio_id: int):
        """
        Deshace el último cambio.
        El estado actual se guarda en la pila de rehacer.
        Devuelve la descripción del cambio deshecho, o None si no hay nada.
        """
        pila = self._undo.get(estudio_id, [])
        if not pila:
            return None
        desc, snap_before = pila.pop()

        conn = conectar()
        try:
            _crear_tabla(conn)
            snap_current = _snapshot(conn, estudio_id)
            self._redo.setdefault(estudio_id, []).append((desc, snap_current))
            _aplicar_snapshot(conn, estudio_id, snap_before)
        finally:
            conn.close()

        if self.on_cambio:
            self.on_cambio()
        return desc

    def rehacer(self, estudio_id: int):
        """
        Rehace el último cambio deshecho.
        El estado actual se guarda de vuelta en la pila de deshacer.
        Devuelve la descripción del cambio rehecho, o None si no hay nada.
        """
        pila = self._redo.get(estudio_id, [])
        if not pila:
            return None
        desc, snap_after = pila.pop()

        conn = conectar()
        try:
            _crear_tabla(conn)
            snap_current = _snapshot(conn, estudio_id)
            self._undo.setdefault(estudio_id, []).append((desc, snap_current))
            _aplicar_snapshot(conn, estudio_id, snap_after)
        finally:
            conn.close()

        if self.on_cambio:
            self.on_cambio()
        return desc

    # ── Historial log ────────────────────────────────────────────────────────

    def obtener_historial_log(self, estudio_id: int) -> list:
        """Devuelve [(id, timestamp, descripcion)] más reciente primero."""
        conn = conectar()
        try:
            _crear_tabla(conn)
            c = conn.cursor()
            c.execute(
                "SELECT id, timestamp, descripcion FROM historial_cambios "
                "WHERE estudio_id=? ORDER BY id DESC",
                (estudio_id,),
            )
            return c.fetchall()
        finally:
            conn.close()

    def restaurar_desde_log(self, estudio_id: int, historial_id: int) -> bool:
        """
        Restaura el estudio a una entrada específica del historial log.
        El estado actual queda disponible como nuevo paso de deshacer.
        """
        conn = conectar()
        try:
            _crear_tabla(conn)
            c = conn.cursor()
            c.execute(
                "SELECT snapshot_json, descripcion FROM historial_cambios "
                "WHERE id=? AND estudio_id=?",
                (historial_id, estudio_id),
            )
            row = c.fetchone()
            if not row:
                return False
            snap_json, desc = row
            snap_current = _snapshot(conn, estudio_id)
            self._undo.setdefault(estudio_id, []).append(
                (f"Antes de restaurar «{desc}»", snap_current)
            )
            self._redo[estudio_id] = []
            _aplicar_snapshot(conn, estudio_id, snap_json)
            return True
        finally:
            conn.close()

    # ── Limpieza al cambiar de estudio ───────────────────────────────────────

    def limpiar_pilas(self, estudio_id: int):
        """Vacía las pilas en memoria al cerrar o cambiar de estudio."""
        self._undo.pop(estudio_id, None)
        self._redo.pop(estudio_id, None)
        if self.on_cambio:
            self.on_cambio()


# ── Instancia global ───────────────────────────────────────────────────────────
gestor = GestorHistorial()
