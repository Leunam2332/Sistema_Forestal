"""
Estimacion de Existencias — Registros de campo por especie.
Vista de consulta de todos los datos levantados en premuestreo.
"""
import math
from collections import defaultdict

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QTabWidget, QFrame, QButtonGroup, QScrollArea, QComboBox,
    QDoubleSpinBox, QSpinBox, QSizePolicy,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from database import (
    obtener_premuestreo_completo, obtener_rodales_estudio,
    obtener_registros_existencias_estudio,
)
from formulas_existencias import (
    calcular_candelilla, calcular_cortadillo, calcular_gobernadora,
    calcular_hojasen, calcular_lechuguilla, calcular_maguey_aspero,
    calcular_maguey_liso, calcular_mariola, calcular_nopal_rastrero,
    calcular_oregano, calcular_pino_pionero, calcular_sangre_de_grado,
    calcular_sotol,
)
from vistas.calculadora_muestreo import ESPECIES_CONFIG, ESPECIE_MAP, _normalizar

_CALC_MAP = {
    "Candelilla":      calcular_candelilla,
    "Cortadillo":      calcular_cortadillo,
    "Gobernadora":     calcular_gobernadora,
    "Hojasén":         calcular_hojasen,
    "Lechuguilla":     calcular_lechuguilla,
    "Maguey áspero":   calcular_maguey_aspero,
    "Maguey liso":     calcular_maguey_liso,
    "Mariola":         calcular_mariola,
    "Nopal rastrero":  calcular_nopal_rastrero,
    "Orégano":         calcular_oregano,
    "Pino piñonero":   calcular_pino_pionero,
    "S. de grado":     calcular_sangre_de_grado,
    "Sangre de grado": calcular_sangre_de_grado,
    "Sotol":           calcular_sotol,
}

# ---------------------------------------------------------------------------
# Columnas por tipo de especie  (etiqueta_header, clave_en_dict)
# ---------------------------------------------------------------------------
_COLS_ESTANDAR = [
    ("Rodal",               "rodal"),
    ("Sub-Rodal",           "sub_rodal"),
    ("No. Sitio",           "sitio"),
    ("Altitud",             "altitud"),
    ("Coord. X",            "coord_x"),
    ("Coord. Y",            "coord_y"),
    ("Nombre Común",        "nombre_comun"),
    ("Nombre Científico",   "nombre_cientifico"),
    ("No. Individuos",      "num_indv"),
    ("Alt. Prom. (cm)",     "alt_prom"),
    ("Cob. N-S (cm)",       "cob_ns"),
    ("Cob. E-O (cm)",       "cob_eo"),
    ("Cob. Promedio",       "cob_prom"),
    ("Estadio",             "estadio"),
]

_COLS_NOPAL = [
    ("Rodal",               "rodal"),
    ("Sub-Rodal",           "sub_rodal"),
    ("No. Sitio",           "sitio"),
    ("Altitud",             "altitud"),
    ("Coord. X",            "coord_x"),
    ("Coord. Y",            "coord_y"),
    ("Nombre Común",        "nombre_comun"),
    ("Nombre Científico",   "nombre_cientifico"),
    ("No. Individuos",      "num_indv"),
    ("Alt. Prom. (cm)",     "alt_prom"),
    ("Cob. N-S (cm)",       "cob_ns"),
    ("Cob. E-O (cm)",       "cob_eo"),
    ("Cob. Promedio",       "cob_prom"),
    ("Cladodios/Raquetas",  "cladodios"),
    ("Estadio",             "estadio"),
]

_COLS_PINO = [
    ("Rodal",               "rodal"),
    ("Sub-Rodal",           "sub_rodal"),
    ("No. Sitio",           "sitio"),
    ("Altitud",             "altitud"),
    ("Coord. X",            "coord_x"),
    ("Coord. Y",            "coord_y"),
    ("Nombre Común",        "nombre_comun"),
    ("Nombre Científico",   "nombre_cientifico"),
    ("No. Individuos",      "num_indv"),
    ("Alt. Prom. (cm)",     "alt_prom"),
    ("Diám. Normal",        "diam_normal"),
    ("Diám. Basal",         "diam_basal"),
    ("Cob. Promedio",       "cob_prom"),
    ("No. Conos",           "conos"),
    ("% Plaga",             "plaga"),
    ("Estadio",             "estadio"),
]

# Colores de franja alternados cada 3 filas
_BG_A = QColor("#ffffff")
_BG_B = QColor("#dce8f7")


def _cols_para_especie(especie: str):
    if especie == "Nopal rastrero":
        return _COLS_NOPAL
    if especie == "Pino pionero":
        return _COLS_PINO
    return _COLS_ESTANDAR


def _tuple_a_dict(especie: str, cientifico: str, tupla):
    """Convierte la 9-tupla de obtener_premuestreo_completo a dict de registro."""
    sitio_plano, rodal, sub_rodal, num_ind, cladodios, estado, coord_x, coord_y, altitud = tupla
    return {
        "rodal":             str(rodal or ""),
        "sub_rodal":         str(sub_rodal or ""),
        "sitio":             str(sitio_plano or ""),
        "altitud":           str(altitud or ""),
        "coord_x":           str(coord_x or ""),
        "coord_y":           str(coord_y or ""),
        "nombre_comun":      especie,
        "nombre_cientifico": cientifico,
        "num_indv":          str(num_ind if num_ind else ""),
        "alt_prom":          "",
        "cob_ns":            "",
        "cob_eo":            "",
        "cob_prom":          "",
        "cladodios":         str(cladodios or ""),
        "estadio":           str(estado or ""),
        "diam_normal":       "",
        "diam_basal":        "",
        "conos":             "",
        "plaga":             "",
    }


# ---------------------------------------------------------------------------
_ESTADIOS_FILTER = ["Todos", "Adulto", "Juvenil", "Renuevo"]


def _match_estadio(rec: dict, filtro: str) -> bool:
    """True si el registro coincide con el filtro de estadio."""
    val = (rec.get("estadio") or "").strip().lower()
    if filtro.lower() == "adulto":
        return val in ("adulto", "aprovechable")
    return val == filtro.lower()


# ---------------------------------------------------------------------------
# Resumen por rodal / sub-rodal
# ---------------------------------------------------------------------------
_ESTADIOS_RESUMEN = [
    ("Adulto",  "Adultos",  ["adulto", "aprovechable"]),
    ("Juvenil", "Juvenil",  ["juvenil"]),
    ("Renuevo", "Renuevo",  ["renuevo"]),
]

_STYLE_RES_HDR = (
    "QTableWidget{border:none;background:white;gridline-color:#eef0f4;}"
    "QHeaderView::section{background:#263d54;color:white;padding:5px 4px;"
    "font-size:11px;font-weight:bold;border:none;}"
    "QTableWidget::item{color:black;padding:3px 6px;}"
    "QTableWidget::item:selected{background:#e67e22;color:white;}"
)
_STYLE_SUP_HDR = (
    "QTableWidget{border:none;background:white;}"
    "QHeaderView::section{background:#1e2d3d;color:white;padding:4px;"
    "font-size:11px;font-weight:bold;border:none;}"
    "QTableWidget::item{color:black;padding:2px 6px;}"
)
_ROW_COLORS = [
    QColor("#d5e8d4"), QColor("#dae8fc"), QColor("#fff2cc"),
    QColor("#f8cecc"), QColor("#e1d5e7"),
]


def _agrupar_por_rodal(registros: list, estadio_vals: list) -> dict:
    """dict: {rodal: (ind_totales, n_registros, ind_prom, ind_prom_floor)}"""
    data: dict = defaultdict(lambda: {"total": 0.0, "n": 0})
    for r in registros:
        if (r.get("estadio") or "").strip().lower() not in estadio_vals:
            continue
        rodal = _normalizar_rodal(r.get("rodal") or "Único")
        try:
            ind = float(r.get("num_indv") or 0)
        except (ValueError, TypeError):
            ind = 0.0
        data[rodal]["total"] += ind
        data[rodal]["n"] += 1
    result = {}
    for rodal, d in data.items():
        total = d["total"]
        n = d["n"] if d["n"] else 1
        prom = total / n
        result[rodal] = (total, n, prom, math.floor(prom))
    return result


def _normalizar_rodal(valor):
    return (
        str(valor or "")
        .lower()
        .replace("rodal", "")
        .replace(" ", "")
        .strip()
    )


def _get_agrupado_rodal(agrupado: dict, rodal: str):
    """Obtiene un rodal del agrupado usando comparación normalizada."""
    if rodal in agrupado:
        return agrupado[rodal]
    rodal_norm = _normalizar_rodal(rodal)
    if rodal_norm in agrupado:
        return agrupado[rodal_norm]
    for key, value in agrupado.items():
        if _normalizar_rodal(key) == rodal_norm:
            return value
    return None


def _normalizar_subrodal(valor: str) -> str:
    """Normaliza sub-rodal a su número base.

    Acepta: "1", "01", "Sub 1", "Sub-1", "Subrodal 1",
            "R4 - Sub 1", "R4-Sub1", "Sub-Rodal 1", etc.
    Retorna siempre el número como string, ej: "1", "2", "3"
    """
    import re
    v = str(valor or "").strip().lower()
    if not v:
        return ""
    # Eliminar prefijos de rodal: "r4 -", "rodal 4 -", etc.
    v = re.sub(r'^r\d+[\s\-_]+', '', v).strip()
    v = re.sub(r'^rodal[\s\-_]?\d+[\s\-_]+', '', v).strip()
    # Eliminar prefijos de sub-rodal
    v = re.sub(
        r'^(sub[\s\-_]?rodal?[\s\-_]?|sub[\s\-_]?)', '', v
    ).strip()
    # Si lo que queda es un número, devolverlo sin ceros a la izquierda
    if v.isdigit():
        return str(int(v))
    # Intentar extraer el último número del string
    nums = re.findall(r'\d+', v)
    if nums:
        return str(int(nums[-1]))
    return v


def _agrupar_por_subrodal(registros: list, rodal_sel: str,
                          estadio_vals: list) -> dict:
    """Agrupa registros por sub-rodal dentro de un rodal dado.

    Acepta sub_rodal en cualquier formato: "1", "Sub-1", "Subrodal 1", etc.
    El resultado usa el valor normalizado como clave.
    """
    # Normalizar el rodal seleccionado para comparación
    rodal_sel_norm = _normalizar_rodal(rodal_sel)

    data: dict = defaultdict(lambda: {"total": 0.0, "n": 0})
    for r in registros:
        est_raw = (r.get("estadio") or "").strip()
        est_val = est_raw.lower()
        # Normalizar acentos y variantes
        est_norm = (
            est_val
            .replace("é", "e")
            .replace("á", "a")
            .replace("ó", "o")
            .replace("ú", "u")
            .replace("í", "i")
        )
        # Aceptar si coincide en cualquier forma
        if estadio_vals:
            _acepta = (
                est_val in estadio_vals or
                est_norm in estadio_vals or
                est_raw in estadio_vals
            )
            if not _acepta:
                continue
        rodal_rec_raw = str(r.get("rodal") or "").strip()
        rodal_rec_norm = rodal_rec_raw.lower().strip()
        # Extraer solo dígitos para comparación numérica
        import re as _re
        rodal_rec_num = _re.sub(r'[^0-9]', '', rodal_rec_norm).strip()
        rodal_sel_num = _re.sub(r'[^0-9]', '', rodal_sel_norm).strip()
        # Coincidencia exacta, normalizada, o numérica
        _coincide_rodal = (
            rodal_rec_norm == rodal_sel_norm or
            (rodal_rec_num and rodal_sel_num and
             rodal_rec_num == rodal_sel_num) or
            rodal_rec_raw.strip() == str(rodal_sel).strip()
        )
        if not _coincide_rodal:
            continue
        sub_raw = str(r.get("sub_rodal") or "").strip()
        if not sub_raw or sub_raw == "-":
            continue
        sub_norm = _normalizar_subrodal(sub_raw)
        if not sub_norm or sub_norm == "-":
            continue
        try:
            ind = float(r.get("num_indv") or 0)
        except (ValueError, TypeError):
            ind = 0.0
        data[sub_norm]["total"] += ind
        data[sub_norm]["n"] += 1
    result = {}
    for sub, d in data.items():
        total = d["total"]
        n = d["n"] if d["n"] else 1
        prom = total / n
        result[sub] = (total, n, prom, math.floor(prom))
    return result


_COLS_RESUMEN_HDR = [
    "Ind. Totales",
    "Ind. Prom. x Sitio",
    "Ind. Prom. redondeado ↓",
]


def ajustar_tabla(tbl: QTableWidget):
    """Ajusta la tabla para mostrar todo el contenido sin scroll interno."""
    tbl.resizeColumnsToContents()
    tbl.resizeRowsToContents()
    tbl.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    height = tbl.verticalHeader().length() + tbl.horizontalHeader().height()
    tbl.setFixedHeight(max(height + 4, 40))


def _crear_card(titulo: str, tabla: QTableWidget, color: str) -> QFrame:
    """Envuelve una tabla en un contenedor tipo card con encabezado de color."""
    frame = QFrame()
    frame.setStyleSheet(
        "QFrame{background:white;border-radius:8px;border:1px solid #d0d7e2;}"
    )
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lbl = QLabel(f"  {titulo}")
    lbl.setFixedHeight(28)
    lbl.setStyleSheet(
        f"QLabel{{background:{color};color:white;font-weight:bold;"
        f"padding:0 8px;border-radius:7px 7px 0 0;font-size:11px;}}"
    )
    lay.addWidget(lbl)
    lay.addWidget(tabla)
    return frame


def _make_v_resumen_table(col0: str) -> QTableWidget:
    """Vertical: filas = rodales/sub-rodales, columnas = métricas."""
    tbl = QTableWidget(0, 4)
    tbl.setHorizontalHeaderLabels([col0] + _COLS_RESUMEN_HDR)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.horizontalHeader().setSectionResizeMode(
        QHeaderView.ResizeMode.Stretch)
    tbl.verticalHeader().setVisible(False)
    tbl.setStyleSheet(_STYLE_RES_HDR)
    tbl.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return tbl


def _fill_v_resumen_table(tbl: QTableWidget, keys: list, agrupado: dict):
    """Rellena la tabla vertical: una fila por rodal/sub-rodal."""
    tbl.setRowCount(0)
    for i, key in enumerate(keys):
        tbl.insertRow(i)
        bg = _ROW_COLORS[i % len(_ROW_COLORS)]
        agrupado_key = agrupado.get(key)
        if agrupado_key is None:
            key_norm_rodal = _normalizar_rodal(key)
            key_norm_sub = _normalizar_subrodal(key)
            for gk, gv in agrupado.items():
                if (
                    _normalizar_rodal(gk) == key_norm_rodal
                    or _normalizar_subrodal(gk) == key_norm_sub
                ):
                    agrupado_key = gv
                    break
        if agrupado_key:
            total, _, prom, prom_floor = agrupado_key
            vals = [str(key), f"{int(total):,}", f"{prom:.2f}", str(prom_floor)]
        else:
            vals = [str(key), "0", "—", "0"]
        for j, v in enumerate(vals):
            item = QTableWidgetItem(v)
            item.setBackground(bg)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if j > 0:
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            tbl.setItem(i, j, item)
    if tbl.rowCount() > 0:
        ajustar_tabla(tbl)


def _make_h_resumen_table() -> QTableWidget:
    """Horizontal: filas = métricas, columnas = rodales/sub-rodales."""
    tbl = QTableWidget(len(_COLS_RESUMEN_HDR), 0)
    tbl.setVerticalHeaderLabels(_COLS_RESUMEN_HDR)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    tbl.verticalHeader().setVisible(True)
    tbl.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    tbl.setStyleSheet(_STYLE_RES_HDR)
    tbl.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return tbl


def _fill_h_resumen_table(tbl: QTableWidget, keys: list, agrupado: dict):
    """Rellena la tabla horizontal: una columna por rodal/sub-rodal."""
    tbl.setColumnCount(len(keys))
    tbl.setHorizontalHeaderLabels([str(k) for k in keys])
    for j, key in enumerate(keys):
        bg = _ROW_COLORS[j % len(_ROW_COLORS)]
        agrupado_key = agrupado.get(key)
        if agrupado_key is None:
            key_norm_rodal = _normalizar_rodal(key)
            key_norm_sub = _normalizar_subrodal(key)
            for gk, gv in agrupado.items():
                if (
                    _normalizar_rodal(gk) == key_norm_rodal
                    or _normalizar_subrodal(gk) == key_norm_sub
                ):
                    agrupado_key = gv
                    break
        if agrupado_key:
            total, _, prom, prom_floor = agrupado_key
            vals = [f"{int(total):,}", f"{prom:.2f}", str(prom_floor)]
        else:
            vals = ["0", "—", "0"]
        for i, v in enumerate(vals):
            item = QTableWidgetItem(v)
            item.setBackground(bg)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            tbl.setItem(i, j, item)
    ajustar_tabla(tbl)


# ---------------------------------------------------------------------------
_COLORS_EST_HDR = {
    "Adulto":  "#27ae60",
    "Juvenil": "#2980b9",
    "Renuevo": "#8e44ad",
}

_ESPECIES_SIN_ESTADIO_NORM = {
    _normalizar("Sangre de grado"),
    _normalizar("S. de grado"),
    _normalizar("Jatropha dioica"),
    _normalizar("Pino piñonero"),
    _normalizar("Pinus cembroides"),
    _normalizar("Sotol"),
    _normalizar("Dasylirion cendrosanum"),
}


def _es_especie_sin_estadio(nombre_comun: str, nombre_cientifico: str) -> bool:
    return (
        _normalizar(nombre_comun or "") in _ESPECIES_SIN_ESTADIO_NORM
        or _normalizar(nombre_cientifico or "") in _ESPECIES_SIN_ESTADIO_NORM
    )


class _DatosPrincipalesWidget(QWidget):
    """Panel colapsable: superficie por rodal + tablas horizontales por estadio."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._registros: list = []
        self._rodales:   list = []
        self._rodales_sel: set = set()
        self._h_tables: dict[str, QTableWidget] = {}
        self._modo_sin_estadio = False
        self._build_ui()

    def set_modo_sin_estadio(self, enabled: bool):
        self._modo_sin_estadio = bool(enabled)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 6, 0, 0)
        root.setSpacing(0)

        self._btn = QPushButton("▼   Datos principales — por Rodal")
        self._btn.setCheckable(True)
        self._btn.setChecked(True)
        self._btn.setFixedHeight(34)
        self._btn.setStyleSheet(
            "QPushButton{background:#1e4d6b;color:white;border-radius:6px;"
            "text-align:left;padding:0 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#265f84;}"
        )
        self._btn.clicked.connect(self._toggle)
        root.addWidget(self._btn)

        self._content = QFrame()
        self._content.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;"
            "border-top:none;border-radius:0 0 8px 8px;}"
        )
        c_lay = QVBoxLayout(self._content)
        c_lay.setContentsMargins(14, 10, 14, 14)
        c_lay.setSpacing(10)

        # ── Superficie horizontal (rodales como columnas) ────────────────
        self._tbl_sup = QTableWidget(2, 0)
        self._tbl_sup.setVerticalHeaderLabels(["Sup. (Ha)", "Incluir"])
        self._tbl_sup.verticalHeader().setVisible(True)
        self._tbl_sup.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_sup.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self._tbl_sup.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_sup.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_sup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_sup.setStyleSheet(_STYLE_SUP_HDR)
        self._tbl_sup.cellChanged.connect(self._on_check_changed)
        c_lay.addWidget(
            _crear_card("Superficie por Rodal — marque los rodales a incluir",
                        self._tbl_sup, "#1e4d6b")
        )

        # ── Las 3 tablas de estadio en una fila ─────────────────────────
        tables_row = QHBoxLayout()
        tables_row.setSpacing(8)
        for key, label, _ in _ESTADIOS_RESUMEN:
            tbl = _make_v_resumen_table("Rodal")
            card = _crear_card(label, tbl, _COLORS_EST_HDR.get(key, "#263d54"))
            tables_row.addWidget(card)
            self._h_tables[key] = tbl

        c_lay.addLayout(tables_row)
        root.addWidget(self._content)

    def _toggle(self, checked: bool):
        self._content.setVisible(checked)
        self._btn.setText(
            "▼   Datos principales — por Rodal" if checked
            else "▶   Datos principales — por Rodal"
        )

    def set_datos(self, registros: list, rodales: list, sup_total):
        self._registros   = registros
        self._rodales     = rodales
        self._rodales_sel = {r["nombre"] for r in rodales}
        self._poblar_sup()
        self._recalcular()

    def _poblar_sup(self):
        tbl = self._tbl_sup
        tbl.blockSignals(True)
        n = len(self._rodales)
        tbl.setColumnCount(n)
        tbl.setHorizontalHeaderLabels([str(r["nombre"]) for r in self._rodales])
        for j, r in enumerate(self._rodales):
            sup_val = r.get("superficie") or 0
            item_sup = QTableWidgetItem(f"{sup_val:,.2f}")
            item_sup.setFlags(item_sup.flags() & ~Qt.ItemFlag.ItemIsEditable)
            tbl.setItem(0, j, item_sup)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked)
            tbl.setItem(1, j, chk)
        tbl.blockSignals(False)
        ajustar_tabla(tbl)

    def _on_check_changed(self, row: int, col: int):
        if row != 1:
            return
        hdr_item = self._tbl_sup.horizontalHeaderItem(col)
        chk_item = self._tbl_sup.item(row, col)
        if hdr_item and chk_item:
            nombre = hdr_item.text()
            if chk_item.checkState() == Qt.CheckState.Checked:
                self._rodales_sel.add(nombre)
            else:
                self._rodales_sel.discard(nombre)
            self._recalcular()

    def _recalcular(self):
        orden = [
            r["nombre"]
            for r in self._rodales
            if r["nombre"] in self._rodales_sel
        ]
        vals_todos = ["-"] if self._modo_sin_estadio else [
            "adulto", "aprovechable", "juvenil", "renuevo"]

        if self._modo_sin_estadio:
            agrupado = _agrupar_por_rodal(self._registros, ["-"])
            _fill_v_resumen_table(
                self._h_tables["Adulto"], orden, agrupado)
            self._h_tables["Juvenil"].parentWidget().setVisible(False)
            self._h_tables["Renuevo"].parentWidget().setVisible(False)
            for card_widget in self._content.findChildren(QFrame):
                lbl = card_widget.findChild(QLabel)
                if lbl and ("Adultos" in (lbl.text() or "") or
                            "General" in (lbl.text() or "")):
                    lbl.setText("  General")
                    lbl.setStyleSheet(
                        "QLabel{background:#1e4d6b;color:white;"
                        "font-weight:bold;padding:0 8px;"
                        "border-radius:7px 7px 0 0;font-size:11px;}"
                    )
                    break
        else:
            for key, label, vals in _ESTADIOS_RESUMEN:
                self._h_tables[key].parentWidget().setVisible(True)
            for key, _, vals in _ESTADIOS_RESUMEN:
                agrupado = _agrupar_por_rodal(
                    self._registros, vals)
                _fill_v_resumen_table(
                    self._h_tables[key], orden, agrupado)


# ---------------------------------------------------------------------------
class _SubRodalizacionWidget(QWidget):
    """Panel colapsable: sub-rodal por rodal con tablas horizontales."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._registros: list = []
        self._rodales:   list = []
        self._h_tables: dict[str, QTableWidget] = {}
        self._modo_sin_estadio = False
        self._build_ui()

    def set_modo_sin_estadio(self, enabled: bool):
        self._modo_sin_estadio = bool(enabled)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 6, 0, 0)
        root.setSpacing(0)

        self._btn = QPushButton("▼   Sub-rodalizacion — por Sub-Rodal")
        self._btn.setCheckable(True)
        self._btn.setChecked(True)
        self._btn.setFixedHeight(34)
        self._btn.setStyleSheet(
            "QPushButton{background:#1e4d6b;color:white;border-radius:6px;"
            "text-align:left;padding:0 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#265f84;}"
        )
        self._btn.clicked.connect(self._toggle)
        root.addWidget(self._btn)

        self._content = QFrame()
        self._content.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;"
            "border-top:none;border-radius:0 0 8px 8px;}"
        )
        c_lay = QVBoxLayout(self._content)
        c_lay.setContentsMargins(14, 10, 14, 14)
        c_lay.setSpacing(10)

        hrow = QHBoxLayout()
        lbl_sel = QLabel("Seleccionar Rodal:")
        lbl_sel.setStyleSheet("font-size:12px;font-weight:bold;color:#1e2d3d;")
        hrow.addWidget(lbl_sel)
        self.cmb_rodal = QComboBox()
        self.cmb_rodal.setFixedWidth(200)
        self.cmb_rodal.setStyleSheet(
            "QComboBox{background:white;color:black;border:1px solid #b0c4de;"
            "border-radius:4px;padding:4px 8px;font-size:12px;}"
            "QComboBox QAbstractItemView{color:black;background:white;"
            "selection-background-color:#e67e22;selection-color:white;}"
            "QComboBox::drop-down{border:none;}"
        )
        self.cmb_rodal.currentIndexChanged.connect(self._recalcular)
        hrow.addWidget(self.cmb_rodal)
        hrow.addStretch()
        c_lay.addLayout(hrow)

        # Card for sub-rodal surface table (title label stored as _lbl_sub to allow dynamic update)
        _card_sub = QFrame()
        _card_sub.setStyleSheet(
            "QFrame{background:white;border-radius:8px;border:1px solid #d0d7e2;}"
        )
        _card_sub_lay = QVBoxLayout(_card_sub)
        _card_sub_lay.setContentsMargins(0, 0, 0, 0)
        _card_sub_lay.setSpacing(0)
        self._lbl_sub = QLabel("  Sub-Rodales")
        self._lbl_sub.setFixedHeight(28)
        self._lbl_sub.setStyleSheet(
            "QLabel{background:#1e4d6b;color:white;font-weight:bold;"
            "padding:0 8px;border-radius:7px 7px 0 0;font-size:11px;}"
        )
        _card_sub_lay.addWidget(self._lbl_sub)

        self._tbl_sup_sub = QTableWidget(0, 2)
        self._tbl_sup_sub.setHorizontalHeaderLabels(["Sub-Rodal", "Superficie (Ha)"])
        self._tbl_sup_sub.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_sup_sub.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_sup_sub.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch)
        self._tbl_sup_sub.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_sup_sub.verticalHeader().setVisible(False)
        self._tbl_sup_sub.setStyleSheet(_STYLE_SUP_HDR)
        _card_sub_lay.addWidget(self._tbl_sup_sub)
        c_lay.addWidget(_card_sub)

        tables_row_sub = QHBoxLayout()
        tables_row_sub.setSpacing(8)

        for key, label, _ in _ESTADIOS_RESUMEN:
            tbl = _make_v_resumen_table("Sub-Rodal")
            card = _crear_card(label, tbl, _COLORS_EST_HDR.get(key, "#263d54"))
            tables_row_sub.addWidget(card)
            self._h_tables[key] = tbl

        c_lay.addLayout(tables_row_sub)
        root.addWidget(self._content)

    def _toggle(self, checked: bool):
        self._content.setVisible(checked)
        self._btn.setText(
            "▼   Sub-rodalizacion — por Sub-Rodal" if checked
            else "▶   Sub-rodalizacion — por Sub-Rodal"
        )

    def set_datos(self, registros: list, rodales: list):
        self._registros = registros
        self._rodales   = rodales
        self.cmb_rodal.blockSignals(True)
        self.cmb_rodal.clear()
        for r in rodales:
            self.cmb_rodal.addItem(str(r["nombre"]))
        self.cmb_rodal.blockSignals(False)
        # Verificar sub-rodales directamente en los registros
        # (fuente de verdad, independiente de lo que diga self._rodales)
        vals_check = ["-"] if self._modo_sin_estadio else [
            "adulto", "aprovechable", "juvenil", "renuevo"]
        tiene_algún_subrodal = False
        for r in self._rodales:
            rd_nombre = str(r["nombre"])
            agr_check = _agrupar_por_subrodal(
                registros, rd_nombre, vals_check)
            if agr_check:
                tiene_algún_subrodal = True
                break
        # También verificar si algún registro tiene sub_rodal
        # directamente (por si el nombre del rodal no coincide)
        if not tiene_algún_subrodal:
            for rec in registros:
                sub = str(rec.get("sub_rodal") or "").strip()
                if sub and sub not in ("-", "0", ""):
                    tiene_algún_subrodal = True
                    break
        self.setVisible(tiene_algún_subrodal)
        if tiene_algún_subrodal:
            # Seleccionar el primer rodal que tenga sub-rodales
            for i, r in enumerate(self._rodales):
                rd_nombre = str(r["nombre"])
                agr_check = _agrupar_por_subrodal(
                    registros, rd_nombre, vals_check)
                if agr_check:
                    self.cmb_rodal.blockSignals(True)
                    self.cmb_rodal.setCurrentIndex(i)
                    self.cmb_rodal.blockSignals(False)
                    break
            self._recalcular()

    def _recalcular(self):
        idx = self.cmb_rodal.currentIndex()
        if idx < 0 or idx >= len(self._rodales):
            self.setVisible(False)
            return
        rodal_obj = self._rodales[idx]
        rodal_sel = str(rodal_obj["nombre"])

        # Obtener sub-rodales desde los propios registros (fuente de verdad)
        vals_todos = ["-"] if self._modo_sin_estadio else [
            "adulto", "aprovechable", "juvenil", "renuevo"]
        all_agr = _agrupar_por_subrodal(
            self._registros, rodal_sel, vals_todos)

        # Construir orden combinando sub-rodales definidos y encontrados
        subrodales = rodal_obj.get("subrodales", [])
        orden_base = [str(sr["nombre"]) for sr in subrodales]
        subrodales_en_registros = list(all_agr.keys())
        orden = []
        ya_incluidos_norm = set()
        reg_por_norm = {
            _normalizar_subrodal(nr): nr
            for nr in subrodales_en_registros
            if _normalizar_subrodal(nr)
        }

        for nombre_def in orden_base:
            norm_def = _normalizar_subrodal(nombre_def)
            if norm_def and norm_def in reg_por_norm and norm_def not in ya_incluidos_norm:
                orden.append(reg_por_norm[norm_def])
                ya_incluidos_norm.add(norm_def)
            elif norm_def and norm_def not in ya_incluidos_norm:
                orden.append(nombre_def)
                ya_incluidos_norm.add(norm_def)

        for nombre_reg in subrodales_en_registros:
            norm_reg = _normalizar_subrodal(nombre_reg)
            if norm_reg and norm_reg not in ya_incluidos_norm:
                orden.append(nombre_reg)
                ya_incluidos_norm.add(norm_reg)

        if not orden:
            orden = sorted(subrodales_en_registros)

        # Si no hay sub-rodales para este rodal, mostrar mensaje
        # pero NO ocultar el panel (el usuario puede cambiar de rodal)
        if not orden:
            # Limpiar tablas y mostrar mensaje
            self._lbl_sub.setText(
                f"  Rodal {rodal_sel} — sin sub-rodales definidos")
            self._tbl_sup_sub.setRowCount(0)
            for key in self._h_tables:
                self._h_tables[key].setRowCount(0)
                self._h_tables[key].parentWidget().setVisible(True)
            return

        # Hay sub-rodales: mostrar panel y actualizar título
        self.setVisible(True)
        self._lbl_sub.setText(f"  Sub-Rodales del Rodal {rodal_sel}")

        # Poblar tabla de superficies de sub-rodales
        tbl_sup = self._tbl_sup_sub
        tbl_sup.setRowCount(0)
        orden_norm = {
            _normalizar_subrodal(x)
            for x in orden
            if _normalizar_subrodal(x)
        }
        regs_norm = {
            _normalizar_subrodal(x)
            for x in subrodales_en_registros
            if _normalizar_subrodal(x)
        }
        for i, sr in enumerate(subrodales):
            # Solo mostrar sub-rodales que tienen datos en registros
            nombre_sr = str(sr["nombre"])
            norm_sr = _normalizar_subrodal(nombre_sr)
            encontrado_en_reg = norm_sr in regs_norm
            if not encontrado_en_reg and norm_sr not in orden_norm:
                continue
            row = tbl_sup.rowCount()
            tbl_sup.insertRow(row)
            tbl_sup.setItem(row, 0, QTableWidgetItem(nombre_sr))
            sup_val = sr.get("superficie") or 0
            tbl_sup.setItem(
                row, 1, QTableWidgetItem(f"{sup_val:,.2f}"))
        # Si no se encontraron sub-rodales en la tabla de definición,
        # agregar los encontrados en registros con superficie 0
        if tbl_sup.rowCount() == 0:
            for i, sr_name in enumerate(orden):
                tbl_sup.insertRow(i)
                tbl_sup.setItem(i, 0, QTableWidgetItem(sr_name))
                tbl_sup.setItem(i, 1, QTableWidgetItem("—"))
        if tbl_sup.rowCount() > 0:
            ajustar_tabla(tbl_sup)

        # Poblar tablas de estadios con filas = sub-rodales
        if self._modo_sin_estadio:
            agrupado = _agrupar_por_subrodal(self._registros, rodal_sel, ["-"])
            _fill_v_resumen_table(
                self._h_tables["Adulto"], orden, agrupado)
            self._h_tables["Juvenil"].parentWidget().setVisible(False)
            self._h_tables["Renuevo"].parentWidget().setVisible(False)
            for card_widget in self._content.findChildren(QFrame):
                lbl = card_widget.findChild(QLabel)
                if lbl and ("Adultos" in (lbl.text() or "") or
                            "General" in (lbl.text() or "")):
                    lbl.setText("  General")
                    lbl.setStyleSheet(
                        "QLabel{background:#1e4d6b;color:white;"
                        "font-weight:bold;padding:0 8px;"
                        "border-radius:7px 7px 0 0;font-size:11px;}"
                    )
                    break
        else:
            for key, label, vals in _ESTADIOS_RESUMEN:
                self._h_tables[key].parentWidget().setVisible(True)
            for key, _, vals in _ESTADIOS_RESUMEN:
                agrupado = _agrupar_por_subrodal(
                    self._registros, rodal_sel, vals)
                _fill_v_resumen_table(
                    self._h_tables[key], orden, agrupado)


# ---------------------------------------------------------------------------
class ExistenciasWidget(QWidget):
    """Vista de consulta de registros de campo para una especie."""

    def __init__(self, especie: str, cientifico: str, estadio_inicial: str = None,
                 parent=None):
        super().__init__(parent)
        self.especie           = especie
        self.cientifico        = cientifico
        self._sin_estadio      = _es_especie_sin_estadio(especie, cientifico)
        self._estadio_inicial  = estadio_inicial  # "Adulto", "Juvenil" o None
        self._estudio_id       = None
        self._cols             = _cols_para_especie(especie)
        self._todos_registros  = []
        self._filtro_actual    = estadio_inicial  # None => Todos
        self._rodales:   list  = []
        self._sup_total        = None
        self._build_ui()
        # marca el boton inicial
        self._set_boton_activo(self._filtro_actual)
        self._actualizar_controles_estadio()

    # -- Construccion de UI ---------------------------------------------------
    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        # ── Header ──────────────────────────────────────────────────────────
        hdr = QFrame()
        hdr.setFixedHeight(52)
        hdr.setStyleSheet("background:#1e2d3d;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)

        lbl_t = QLabel(f"  {self.especie}")
        lbl_t.setStyleSheet("color:white; font-size:14px; font-weight:bold;")
        hl.addWidget(lbl_t)

        lbl_c = QLabel(f"<i>{self.cientifico}</i>")
        lbl_c.setStyleSheet("color:#a0c4b8; font-size:12px; padding-left:10px;")
        hl.addWidget(lbl_c)
        hl.addStretch()

        # Badges de conteo en el header
        _badge = (
            "font-size:11px; font-weight:bold; padding:3px 11px;"
            "border-radius:5px; margin-left:6px;"
        )
        self.lbl_total   = QLabel("Total: —")
        self.lbl_adultos = QLabel("Adultos: —")
        self.lbl_juvenil = QLabel("Juvenil: —")
        self.lbl_renuevo = QLabel("Renuevo: —")
        self.lbl_total.setStyleSheet(_badge + "background:#34495e; color:white;")
        self.lbl_adultos.setStyleSheet(_badge + "background:#27ae60; color:white;")
        self.lbl_juvenil.setStyleSheet(_badge + "background:#2980b9; color:white;")
        self.lbl_renuevo.setStyleSheet(_badge + "background:#8e44ad; color:white;")
        for lbl in (self.lbl_total, self.lbl_adultos, self.lbl_juvenil, self.lbl_renuevo):
            hl.addWidget(lbl)

        main.addWidget(hdr)

        # ── Sub-ventanas internas por categoría ──────────────────────────────
        self._sub_tabs = QTabWidget()
        self._sub_tabs.setStyleSheet("""
            QTabWidget::pane { border:none; background:#f0f4f8; }
            QTabBar::tab {
                background:#2c4a63; color:#cde8e0;
                padding:7px 16px;
                border-top-left-radius:6px; border-top-right-radius:6px;
                margin-right:2px; font-size:11px;
            }
            QTabBar::tab:selected { background:#e67e22; color:white; font-weight:bold; }
            QTabBar::tab:hover    { background:#2e4f6a; color:white; }
        """)
        self._sub_tabs.addTab(self._build_tab_registros(),   "  Registros de campo  ")
        self._sub_tabs.addTab(self._build_tab_datos_rodal(), "  Datos por Rodal / Sub-Rodal  ")
        self._sub_tabs.addTab(self._build_tab_analisis_aprov(), "  Análisis aprovechamiento  ")
        self._sub_tabs.addTab(
            self._build_tab_planta_aprovechable(),
            "  Planta aprovechable  "
        )
        self._sub_tabs.addTab(
            self._build_tab_biomasa(),
            "  Biomasa aprovechable  "
        )
        _tiene_calc = self._get_calc_func() is not None
        for idx in range(4, self._sub_tabs.count()):
            self._sub_tabs.setTabEnabled(idx, _tiene_calc)
            if not _tiene_calc:
                self._sub_tabs.setTabToolTip(
                    idx, "No hay fórmula definida para esta especie.")
        main.addWidget(self._sub_tabs, 1)

    def _actualizar_controles_estadio(self):
        if not self._sin_estadio:
            return
        self._filtro_actual = None
        for label, btn in self._filter_buttons.items():
            if label == "Todos":
                btn.setText("Todos (-)")
                btn.setEnabled(True)
            else:
                btn.setEnabled(False)
                btn.setChecked(False)
                btn.setToolTip("No aplica para esta especie")

    def _rodales_seleccionados(self) -> list:
        """Retorna rodales marcados en Datos principales (mismo orden original)."""
        sel = getattr(getattr(self, "_tab_datos", None), "_rodales_sel", None)
        if sel is None:
            return list(self._rodales)
        return [
            r for r in self._rodales
            if str(r.get("nombre", "")) in sel
        ]

    def _on_rodales_seleccion_changed(self, row: int, col: int):
        if row != 1:
            return
        self._recalcular_analisis_aprov()
        self._recalcular_planta_aprovechable()
        self._recalcular_biomasa()

    def _obtener_estadio_aprovechable(self):
        """Retorna el estadio base para cálculos aprovechables."""
        if self._sin_estadio:
            return "sin_estadio"
        if _normalizar(self.especie) in {
            _normalizar("Maguey áspero"),
            _normalizar("Maguey liso"),
        }:
            return "juvenil"
        if (
            _normalizar(self.especie) == _normalizar("Lechuguilla")
            and (self._estadio_inicial or "").strip().lower() == "juvenil"
        ):
            return "juvenil"
        return "adulto_aprovechable"

    def _obtener_estadios_aprovechables(self) -> list[str]:
        estadio = self._obtener_estadio_aprovechable()
        if estadio == "sin_estadio":
            return ["-"]
        if estadio == "juvenil":
            return ["juvenil"]
        return ["adulto", "aprovechable"]

    def _obtener_label_aprovechable(self) -> str:
        if self._obtener_estadio_aprovechable() == "juvenil":
            return "Juvenil Aprovechable"
        return "Aprovechable"

    # -- Sub-ventana: Registros de campo --------------------------------------
    def _build_tab_registros(self) -> QWidget:
        """Pestaña con controles de filtro y tabla completa de registros."""
        page = QWidget()
        page.setStyleSheet("background:#f0f4f8;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 10, 14, 14)
        lay.setSpacing(8)

        # Controles: cargar + filtros
        ctrl_frame = QFrame()
        ctrl_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        ctrl_row = QHBoxLayout(ctrl_frame)
        ctrl_row.setContentsMargins(12, 8, 12, 8)
        ctrl_row.setSpacing(8)

        self.btn_cargar = QPushButton("  Cargar datos de campo")
        self.btn_cargar.setFixedHeight(32)
        self.btn_cargar.setStyleSheet(
            "QPushButton{background:#e67e22;color:white;border-radius:6px;"
            "padding:4px 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#ca6f1e;}"
        )
        self.btn_cargar.clicked.connect(self._cargar_datos)
        ctrl_row.addWidget(self.btn_cargar)

        _sep = QFrame()
        _sep.setFrameShape(QFrame.Shape.VLine)
        _sep.setStyleSheet("color:#d0d7e2;")
        ctrl_row.addWidget(_sep)

        lbl_filtro = QLabel("Filtrar por estadio:")
        lbl_filtro.setStyleSheet(
            "color:#2c3e50; font-size:11px; font-weight:bold;"
        )
        ctrl_row.addWidget(lbl_filtro)

        _btn_style_off = (
            "QPushButton{background:#dce8f7;color:#1e2d3d;border-radius:5px;"
            "padding:4px 11px;font-size:11px;font-weight:bold;"
            "border:1px solid #b0c4de;}"
            "QPushButton:hover{background:#b8d0ec;}"
        )
        _btn_style_on = (
            "QPushButton{background:#e67e22;color:white;border-radius:5px;"
            "padding:4px 11px;font-size:11px;font-weight:bold;"
            "border:1px solid #ca6f1e;}"
        )

        self._filter_buttons: dict[str, QPushButton] = {}
        self._btn_group = QButtonGroup(self)
        self._btn_group.setExclusive(False)

        for label in _ESTADIOS_FILTER:
            btn = QPushButton(label)
            btn.setFixedHeight(28)
            btn.setCheckable(True)
            btn.setStyleSheet(_btn_style_off)
            btn.setProperty("_style_off", _btn_style_off)
            btn.setProperty("_style_on",  _btn_style_on)
            key = None if label == "Todos" else label
            btn.clicked.connect(lambda checked, k=key: self._on_filtro(k))
            ctrl_row.addWidget(btn)
            self._filter_buttons[label] = btn

        ctrl_row.addStretch()
        lay.addWidget(ctrl_frame)

        # Tabla de registros en frame con borde
        tabla_frame = QFrame()
        tabla_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        tf_lay = QVBoxLayout(tabla_frame)
        tf_lay.setContentsMargins(6, 6, 6, 6)
        tf_lay.setSpacing(0)

        self.tabla = QTableWidget(0, len(self._cols))
        self.tabla.setHorizontalHeaderLabels([c[0] for c in self._cols])
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setAlternatingRowColors(False)
        self.tabla.setSortingEnabled(False)
        self.tabla.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setStyleSheet("""
            QTableWidget {
                border: none;
                background: white;
                gridline-color: #eef0f4;
            }
            QHeaderView::section {
                background: #1e2d3d;
                color: white;
                padding: 6px 4px;
                font-size: 11px;
                font-weight: bold;
                border: none;
            }
            QTableWidget::item { color: black; padding: 2px 6px; }
            QTableWidget::item:selected { background: #e67e22; color: white; }
        """)
        tf_lay.addWidget(self.tabla)
        lay.addWidget(tabla_frame, 1)

        return page

    # -- Sub-ventana: Datos por Rodal / Sub-Rodal -----------------------------
    def _build_tab_datos_rodal(self) -> QWidget:
        """Scroll único; tablas de rodal y sub-rodal sin límite de altura."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background:#f0f4f8;")

        content = QWidget()
        content.setStyleSheet("background:#f0f4f8;")
        c_lay = QVBoxLayout(content)
        c_lay.setContentsMargins(14, 12, 14, 14)
        c_lay.setSpacing(12)

        self._tab_datos = _DatosPrincipalesWidget()
        c_lay.addWidget(self._tab_datos)
        self._tab_datos._tbl_sup.cellChanged.connect(self._on_rodales_seleccion_changed)

        self._tab_subrodal = _SubRodalizacionWidget()
        c_lay.addWidget(self._tab_subrodal)

        c_lay.addStretch()
        scroll.setWidget(content)
        return scroll

    # -- Sub-ventana: Análisis con % aprovechable ---------------------------
    _ESPECIES_CON_PESO = {
        "Gobernadora", "Hojasen", "Maguey aspero", "Maguey liso", "Nopal rastrero"
    }

    # Factor de expansión: sitio → hectárea  (10 000 m² / AREA_SITE m²)
    _FACTOR_HA = 10_000 // 500  # = 20

    def _build_tab_analisis_aprov(self) -> QWidget:
        """Pestaña 'Análisis aprovechamiento' con tabla por rodal y posibilidad configurable."""
        from vistas.calculadora_muestreo import AREA_SITE
        self._FACTOR_HA = 10_000 // AREA_SITE

        page = QWidget()
        page.setStyleSheet("background:#f0f4f8;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)

        # ── Panel de parámetros ─────────────────────────────────────────────
        params_frame = QFrame()
        params_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        params_lay = QHBoxLayout(params_frame)
        params_lay.setContentsMargins(16, 12, 16, 12)
        params_lay.setSpacing(16)

        lbl_pct = QLabel("Posibilidad aprovechable (%):")
        lbl_pct.setStyleSheet(
            "color:#1e2d3d; font-size:12px; font-weight:bold; border:none; background:transparent;"
        )
        params_lay.addWidget(lbl_pct)

        self._spin_posibilidad = QSpinBox()
        self._spin_posibilidad.setRange(1, 100)
        self._spin_posibilidad.setValue(10)
        self._spin_posibilidad.setSuffix(" %")
        self._spin_posibilidad.setFixedWidth(90)
        self._spin_posibilidad.setStyleSheet(
            "QSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
            "background:white;color:#1e2d3d;font-size:13px;}"
        )
        self._spin_posibilidad.valueChanged.connect(self._recalcular_analisis_aprov)
        params_lay.addWidget(self._spin_posibilidad)

        # Control adicional para raquetas (solo Nopal rastrero)
        self._lbl_raquetas_pct = QLabel("  Raquetas aprovechables (%):")
        self._lbl_raquetas_pct.setStyleSheet(
            "color:#1e2d3d; font-size:12px; font-weight:bold;"
            "border:none; background:transparent;"
        )
        params_lay.addWidget(self._lbl_raquetas_pct)

        self._spin_raquetas_pct = QSpinBox()
        self._spin_raquetas_pct.setRange(1, 100)
        self._spin_raquetas_pct.setValue(15)
        self._spin_raquetas_pct.setSuffix(" %")
        self._spin_raquetas_pct.setFixedWidth(90)
        self._spin_raquetas_pct.setStyleSheet(
            "QSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
            "background:white;color:#1e2d3d;font-size:13px;}"
        )
        self._spin_raquetas_pct.valueChanged.connect(self._recalcular_analisis_aprov)
        params_lay.addWidget(self._spin_raquetas_pct)

        # Ocultar por defecto; se mostrará solo para Nopal
        self._lbl_raquetas_pct.setVisible(False)
        self._spin_raquetas_pct.setVisible(False)

        params_lay.addStretch()
        lay.addWidget(params_frame)

        # ── Tabla de análisis ───────────────────────────────────────────────
        tabla_frame = QFrame()
        tabla_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        tf_lay = QVBoxLayout(tabla_frame)
        tf_lay.setContentsMargins(6, 6, 6, 6)

        self._tbl_analisis_aprov = QTableWidget()
        self._tbl_analisis_aprov.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_analisis_aprov.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._tbl_analisis_aprov.verticalHeader().setVisible(True)
        self._tbl_analisis_aprov.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_analisis_aprov.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_analisis_aprov.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_analisis_aprov.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tbl_analisis_aprov.setStyleSheet(
            "QTableWidget{border:none;background:white;gridline-color:#eef0f4;}"
            "QHeaderView::section{background:#1e2d3d;color:white;padding:5px 4px;"
            "font-size:11px;font-weight:bold;border:none;}"
            "QTableWidget::item{color:black;padding:3px 8px;}"
        )
        tf_lay.addWidget(self._tbl_analisis_aprov)
        lay.addWidget(tabla_frame)
        lay.addStretch()
        return page

    def _recalcular_analisis_aprov(self):
        """Rellena la tabla de análisis aprovechamiento con los datos actuales."""
        tbl = self._tbl_analisis_aprov
        rodales_sel = self._rodales_seleccionados()
        if not self._todos_registros or not rodales_sel:
            tbl.setRowCount(0)
            tbl.setColumnCount(0)
            return

        pct = self._spin_posibilidad.value()
        factor = self._FACTOR_HA
        estadio_aprov = self._obtener_estadio_aprovechable()
        _aprov_label = self._obtener_label_aprovechable()

        # Agrupar por rodal para cada estadio
        agr_aprov = _agrupar_por_rodal(
            self._todos_registros,
            self._obtener_estadios_aprovechables(),
        )
        agr_juv   = _agrupar_por_rodal(self._todos_registros, ["juvenil"])
        agr_ren   = _agrupar_por_rodal(self._todos_registros, ["renuevo"])
        if self._sin_estadio:
            agr_aprov = _agrupar_por_rodal(self._todos_registros, ["-"])
            agr_juv = {}
            agr_ren = {}

        rodales = [str(r["nombre"]) for r in rodales_sel]

        # Columnas: por cada rodal: Aprovechable, Juvenil, Renuevo, Total
        n_cols = len(rodales) * 4
        tbl.setColumnCount(n_cols)

        # Build horizontal header with two levels using spans
        # Level 0: "Rodal X" spanning 4 columns; Level 1: Aprovechable, Juvenil, Renuevo, Total
        _es_lech_juv_hdr = (
            _normalizar(self.especie) == _normalizar("Lechuguilla")
            and (self._estadio_inicial or "").strip().lower() == "juvenil"
        )
        headers = []
        for rd in rodales:
            if _es_lech_juv_hdr:
                cols_estadio = ["Adulto", "Aprovechable", "Renuevo", "Total"]
            else:
                cols_estadio = ["Aprovechable", "Juvenil", "Renuevo", "Total"]
            for estadio in cols_estadio:
                headers.append(f"Rodal {rd}\n{estadio}")
        tbl.setHorizontalHeaderLabels(headers)
        tbl.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        # Rows: Prom/Sitio, Prom/ha, %, Posibilidad
        _es_nopal = _normalizar(self.especie) == _normalizar("Nopal rastrero")
        if _es_nopal:
            row_labels = [
                "Promedio Plantas / Sitio",
                "Promedio Plantas ha",
                "Promedio Raquetas por planta",
                f"Promedio Raquetas aprovechar\npor planta ({pct}%)",
                "% por estadio de la planta",
                f"Raquetas aprovechables\npor ha ({pct}%)",
            ]
        else:
            row_labels = [
                "Promedio Plantas / Sitio",
                "Promedio Plantas ha",
                "% por estadio de la planta",
                f"Posibilidad aprovechable\npor ha ({pct}%)",
            ]
        tbl.setRowCount(len(row_labels))
        tbl.setVerticalHeaderLabels(row_labels)

        # Row colors
        row_bgs = [QColor("#dce8f7"), QColor("#d5e8d4"), QColor("#fff2cc"), QColor("#f8cecc")]

        for j_rd, rd in enumerate(rodales):
            col_base = j_rd * 4
            rd_bg = _ROW_COLORS[j_rd % len(_ROW_COLORS)]

            aprov = _get_agrupado_rodal(agr_aprov, rd)
            juv   = _get_agrupado_rodal(agr_juv, rd)
            ren   = _get_agrupado_rodal(agr_ren, rd)

            p_a = aprov[3] if aprov else 0  # floor prom
            p_j = juv[3]   if juv   else 0
            p_r = ren[3]   if ren   else 0
            p_t = p_a + p_j + p_r

            ha_a = p_a * factor
            ha_j = p_j * factor
            ha_r = p_r * factor
            ha_t = p_t * factor

            pct_a = round(p_a / p_t * 100, 2) if p_t else 0.0
            pct_j = round(p_j / p_t * 100, 2) if p_t else 0.0
            pct_r = round(p_r / p_t * 100, 2) if p_t else 0.0
            pct_tot = round(pct_a + pct_j + pct_r, 2)

            # Calcular raquetas promedio por rodal y estadio
            # (solo para Nopal rastrero)
            def _raq_prom(recs, rd, est_vals):
                total_raq = 0.0
                n = 0
                for r in recs:
                    if _normalizar_rodal(r.get("rodal", "")) != _normalizar_rodal(rd):
                        continue
                    if (r.get("estadio") or "").strip().lower() not in est_vals:
                        continue
                    try:
                        raq = float(
                            r.get("cladodios") or r.get("no_raquetas") or 0
                        )
                    except (ValueError, TypeError):
                        raq = 0.0
                    total_raq += raq
                    n += 1
                return total_raq / n if n else 0.0

            if _es_nopal:
                raq_a = math.floor(_raq_prom(
                    self._todos_registros, rd,
                    ["adulto", "aprovechable"]))
                raq_j = math.floor(_raq_prom(
                    self._todos_registros, rd, ["juvenil"]))
                raq_r = math.floor(_raq_prom(
                    self._todos_registros, rd, ["renuevo"]))
                raq_t = raq_a + raq_j + raq_r

                _pct_raq = getattr(self, '_spin_raquetas_pct', None)
                pct_raq = _pct_raq.value() if _pct_raq else 15
                raq_aprov_a = math.floor(raq_a * pct_raq / 100)
                raq_aprov_j = math.floor(raq_j * pct_raq / 100)
                raq_aprov_r = math.floor(raq_r * pct_raq / 100)
                raq_aprov_t = raq_aprov_a + raq_aprov_j + raq_aprov_r

                posib = math.floor(ha_a * pct / 100)
                vals_filas = [
                    [p_a, p_j, p_r, p_t],
                    [f"{ha_a:,}", f"{ha_j:,}", f"{ha_r:,}", f"{ha_t:,}"],
                    [str(raq_a), str(raq_j), str(raq_r), str(raq_t)],
                    [str(raq_aprov_a), str(raq_aprov_j),
                     str(raq_aprov_r), str(raq_aprov_t)],
                    [f"{pct_a:.2f}", f"{pct_j:.2f}",
                     f"{pct_r:.2f}", f"{pct_tot:.2f}"],
                    [str(posib), "", "", ""],
                ]
            else:
                if estadio_aprov == "juvenil":
                    posib = math.floor(ha_j * pct / 100)
                    vals_r3 = ["", str(posib), "", ""]
                else:
                    posib = math.floor(ha_a * pct / 100)
                    vals_r3 = [str(posib), "", "", ""]
                vals_filas = [
                    [p_a, p_j, p_r, p_t],
                    [f"{ha_a:,}", f"{ha_j:,}", f"{ha_r:,}", f"{ha_t:,}"],
                    [f"{pct_a:.2f}", f"{pct_j:.2f}",
                     f"{pct_r:.2f}", f"{pct_tot:.2f}"],
                    vals_r3,
                ]

            for sub_col, vals in enumerate(vals_filas):
                for k, v in enumerate(vals):
                    item = QTableWidgetItem(str(v))
                    item.setBackground(rd_bg)
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    tbl.setItem(sub_col, col_base + k, item)

        # Actualizar etiquetas de fila según especie
        # (no sobreescribir si ya se establecieron correctamente arriba)
        if not _es_nopal:
            tbl.setVerticalHeaderLabels([
                "Promedio Plantas / Sitio",
                "Promedio Plantas ha",
                "% por estadio de la planta",
                f"Posibilidad aprovechable\npor ha ({pct}%)",
            ])
        tbl.resizeColumnsToContents()
        tbl.resizeRowsToContents()
        _h = tbl.verticalHeader().length() + tbl.horizontalHeader().height()
        tbl.setFixedHeight(max(_h + 4, 40))

    def _build_tab_planta_aprovechable(self) -> QWidget:
        """Pestaña 'Planta aprovechable': tabla resumen por rodal (del análisis de aprovechamiento)."""
        page = QWidget()
        page.setStyleSheet("background:#f0f4f8;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)

        # ── Panel de parámetros ─────────────────────────────────────────────
        params_frame = QFrame()
        params_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        params_lay = QHBoxLayout(params_frame)
        params_lay.setContentsMargins(16, 12, 16, 12)
        params_lay.setSpacing(16)

        lbl_pct = QLabel("Posibilidad aprovechable (%):")
        lbl_pct.setStyleSheet(
            "color:#1e2d3d; font-size:12px; font-weight:bold; border:none; background:transparent;"
        )
        params_lay.addWidget(lbl_pct)

        self._spin_posib_planta = QSpinBox()
        self._spin_posib_planta.setRange(1, 100)
        self._spin_posib_planta.setValue(1)
        self._spin_posib_planta.setSuffix(" %")
        self._spin_posib_planta.setFixedWidth(90)
        self._spin_posib_planta.setStyleSheet(
            "QSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
            "background:white;color:#1e2d3d;font-size:13px;}"
        )
        self._spin_posib_planta.valueChanged.connect(self._recalcular_planta_aprovechable)
        params_lay.addWidget(self._spin_posib_planta)
        params_lay.addStretch()
        lay.addWidget(params_frame)

        # ── Tabla resumen ───────────────────────────────────────────────────
        tabla_frame = QFrame()
        tabla_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        tf_lay = QVBoxLayout(tabla_frame)
        tf_lay.setContentsMargins(6, 6, 6, 6)

        self._tbl_planta_aprov = QTableWidget()
        self._tbl_planta_aprov.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_planta_aprov.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._tbl_planta_aprov.verticalHeader().setVisible(False)
        self._tbl_planta_aprov.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_planta_aprov.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_planta_aprov.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tbl_planta_aprov.setStyleSheet(
            "QTableWidget{border:none;background:white;gridline-color:#eef0f4;}"
            "QHeaderView::section{background:#1e2d3d;color:white;padding:5px 8px;"
            "font-size:11px;font-weight:bold;border:none;}"
            "QTableWidget::item{color:black;padding:3px 10px;}"
        )
        tf_lay.addWidget(self._tbl_planta_aprov)
        lay.addWidget(tabla_frame)
        lay.addStretch()
        return page

    def _recalcular_planta_aprovechable(self):
        """Rellena la tabla 'Planta aprovechable' con resumen por rodal."""
        tbl = self._tbl_planta_aprov
        rodales_sel = self._rodales_seleccionados()
        if not self._todos_registros or not rodales_sel:
            tbl.setRowCount(0)
            tbl.setColumnCount(0)
            return

        pct = self._spin_posib_planta.value()
        factor = self._FACTOR_HA
        estadio_aprov = self._obtener_estadio_aprovechable()

        agr_aprov = _agrupar_por_rodal(
            self._todos_registros,
            self._obtener_estadios_aprovechables(),
        )

        if estadio_aprov == "juvenil":
            hdr_aprov = "Plantas juveniles\naprovechables / ha"
        elif estadio_aprov == "sin_estadio":
            hdr_aprov = "Plantas\naprovechables / ha"
        else:
            hdr_aprov = "Plantas adultas\naprovechables / ha"

        headers = [
            "Rodal",
            hdr_aprov,
            "Superficie (ha)",
            "Total de plantas\naprovechables",
            f"Posibilidad\naprovechable al {pct}%",
        ]
        tbl.setColumnCount(len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setRowCount(0)

        total_sup = 0.0
        total_plantas = 0
        total_posib = 0

        for i, rd_obj in enumerate(rodales_sel):
            rd = str(rd_obj["nombre"])
            sup = float(rd_obj.get("superficie") or 0)
            aprov = _get_agrupado_rodal(agr_aprov, rd)
            p_a = aprov[3] if aprov else 0          # floor prom/sitio
            ha_a = p_a * factor                      # plantas aprovechables/ha
            total_aprov = math.floor(ha_a * sup)     # total plantas (floor)
            posib = math.floor(total_aprov * pct / 100)  # posibilidad (floor)

            bg = _ROW_COLORS[i % len(_ROW_COLORS)]
            tbl.insertRow(i)
            vals = [
                rd,
                f"{ha_a:,}",
                f"{sup:.2f}",
                f"{total_aprov:,} Plantas",
                f"{posib:,} Plantas",
            ]
            for j, v in enumerate(vals):
                item = QTableWidgetItem(v)
                item.setBackground(bg)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if j > 0:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                tbl.setItem(i, j, item)

            total_sup += sup
            total_plantas += total_aprov
            total_posib += posib

        # ── Fila de totales ─────────────────────────────────────────────────
        i_tot = len(rodales_sel)
        tbl.insertRow(i_tot)
        bg_tot = QColor("#f7dc6f")
        fg_tot = QColor("#1e2d3d")
        tot_vals = [
            "Totales",
            "",
            f"{total_sup:.2f}",
            f"{total_plantas:,} Plantas",
            f"{total_posib:,} Plantas",
        ]
        for j, v in enumerate(tot_vals):
            item = QTableWidgetItem(v)
            item.setBackground(bg_tot)
            item.setForeground(fg_tot)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if j > 0:
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
            tbl.setItem(i_tot, j, item)

        tbl.resizeColumnsToContents()
        tbl.resizeRowsToContents()
        _h = tbl.verticalHeader().length() + tbl.horizontalHeader().height()
        tbl.setFixedHeight(max(_h + 4, 40))

    def _build_tab_analisis(self, titulo: str, pct_attr: str, peso_attr: str) -> QWidget:
        """Pestaña de análisis con % aprovechable y (para ciertas especies) peso promedio."""
        page = QWidget()
        page.setStyleSheet("background:#f0f4f8;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)

        # Panel de parámetros
        params_frame = QFrame()
        params_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        params_lay = QHBoxLayout(params_frame)
        params_lay.setContentsMargins(16, 12, 16, 12)
        params_lay.setSpacing(16)

        lbl_pct = QLabel("% Aprovechable:")
        lbl_pct.setStyleSheet(
            "color:#1e2d3d; font-size:12px; font-weight:bold; border:none; background:transparent;"
        )
        params_lay.addWidget(lbl_pct)

        pct_spin = QSpinBox()
        pct_spin.setRange(0, 100)
        pct_spin.setValue(100)
        pct_spin.setSuffix(" %")
        pct_spin.setFixedWidth(90)
        pct_spin.setStyleSheet(
            "QSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
            "background:white;color:#1e2d3d;font-size:13px;}"
        )
        setattr(self, pct_attr, pct_spin)
        params_lay.addWidget(pct_spin)

        if self.especie in self._ESPECIES_CON_PESO:
            _sep2 = QFrame()
            _sep2.setFrameShape(QFrame.Shape.VLine)
            _sep2.setStyleSheet("background:#d0d7e2; min-width:1px; max-width:1px;")
            params_lay.addWidget(_sep2)

            lbl_peso = QLabel("Peso promedio por planta (kg):")
            lbl_peso.setStyleSheet(
                "color:#1e2d3d; font-size:12px; font-weight:bold; border:none; background:transparent;"
            )
            params_lay.addWidget(lbl_peso)

            peso_spin = QDoubleSpinBox()
            peso_spin.setRange(0.0, 99999.0)
            peso_spin.setValue(0.0)
            peso_spin.setDecimals(2)
            peso_spin.setSuffix(" kg")
            peso_spin.setFixedWidth(130)
            peso_spin.setStyleSheet(
                "QDoubleSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
                "background:white;color:#1e2d3d;font-size:13px;}"
            )
            setattr(self, peso_attr, peso_spin)
            params_lay.addWidget(peso_spin)

        params_lay.addStretch()
        lay.addWidget(params_frame)

        lbl = QLabel(f"{titulo}\n\nEn construcción…")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color:#7f8c8d; font-size:15px; padding:40px;")
        lay.addWidget(lbl, 1)

        return page

    def _get_calc_func(self):
        """Retorna la función de cálculo para la especie actual, o None."""
        for key, func in _CALC_MAP.items():
            if _normalizar(key) == _normalizar(self.especie):
                return func
        return None

    def _build_tab_biomasa(self) -> QWidget:
        """Pestaña Biomasa aprovechable con parámetros configurables."""
        page = QWidget()
        page.setStyleSheet("background:#f0f4f8;")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)

        params_frame = QFrame()
        params_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        params_lay = QHBoxLayout(params_frame)
        params_lay.setContentsMargins(16, 12, 16, 12)
        params_lay.setSpacing(16)

        lbl_pct = QLabel("Posibilidad aprovechable (%):")
        lbl_pct.setStyleSheet(
            "color:#1e2d3d;font-size:12px;font-weight:bold;"
            "border:none;background:transparent;"
        )
        params_lay.addWidget(lbl_pct)

        self._spin_posib_biomasa = QSpinBox()
        self._spin_posib_biomasa.setRange(1, 100)
        self._spin_posib_biomasa.setValue(80)
        self._spin_posib_biomasa.setSuffix(" %")
        self._spin_posib_biomasa.setFixedWidth(90)
        self._spin_posib_biomasa.setStyleSheet(
            "QSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
            "background:white;color:#1e2d3d;font-size:13px;}"
        )
        params_lay.addWidget(self._spin_posib_biomasa)

        self._lbl_peso_biomasa = None
        self._spin_peso_biomasa = None
        if self.especie in self._ESPECIES_CON_PESO:
            self._sep_peso_biomasa = QFrame()
            self._sep_peso_biomasa.setFrameShape(QFrame.Shape.VLine)
            self._sep_peso_biomasa.setStyleSheet(
                "background:#d0d7e2; min-width:1px; max-width:1px;"
            )
            params_lay.addWidget(self._sep_peso_biomasa)

            self._lbl_peso_biomasa = QLabel("Peso promedio por planta (kg):")
            self._lbl_peso_biomasa.setStyleSheet(
                "color:#1e2d3d;font-size:12px;font-weight:bold;"
                "border:none;background:transparent;"
            )
            params_lay.addWidget(self._lbl_peso_biomasa)

            self._spin_peso_biomasa = QDoubleSpinBox()
            self._spin_peso_biomasa.setRange(0.0, 99999.0)
            self._spin_peso_biomasa.setValue(0.0)
            self._spin_peso_biomasa.setDecimals(3)
            self._spin_peso_biomasa.setSuffix(" kg")
            self._spin_peso_biomasa.setFixedWidth(130)
            self._spin_peso_biomasa.setStyleSheet(
                "QDoubleSpinBox{border:1px solid #ccc;border-radius:6px;padding:5px;"
                "background:white;color:#1e2d3d;font-size:13px;}"
            )
            params_lay.addWidget(self._spin_peso_biomasa)
        params_lay.addStretch()

        btn_calc = QPushButton("  Calcular")
        btn_calc.setFixedHeight(32)
        btn_calc.setStyleSheet(
            "QPushButton{background:#27ae60;color:white;border-radius:6px;"
            "padding:4px 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#1e8449;}"
        )
        btn_calc.clicked.connect(self._recalcular_biomasa)
        params_lay.addWidget(btn_calc)
        lay.addWidget(params_frame)

        tabla_frame = QFrame()
        tabla_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        tf_lay = QVBoxLayout(tabla_frame)
        tf_lay.setContentsMargins(6, 6, 6, 6)

        self._tbl_biomasa = QTableWidget()
        self._tbl_biomasa.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tbl_biomasa.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self._tbl_biomasa.verticalHeader().setVisible(False)
        self._tbl_biomasa.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self._tbl_biomasa.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tbl_biomasa.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tbl_biomasa.setStyleSheet(
            "QTableWidget{border:none;background:white;gridline-color:#eef0f4;}"
            "QHeaderView::section{background:#1e2d3d;color:white;padding:5px 8px;"
            "font-size:11px;font-weight:bold;border:none;}"
            "QTableWidget::item{color:black;padding:3px 10px;}"
        )
        tf_lay.addWidget(self._tbl_biomasa)
        lay.addWidget(tabla_frame)

        self._lbl_biomasa_total = QLabel("")
        self._lbl_biomasa_total.setStyleSheet(
            "color:#1e2d3d;font-size:13px;font-weight:bold;padding:8px;"
        )
        lay.addWidget(self._lbl_biomasa_total)
        lay.addStretch()
        return page

    def _recalcular_biomasa(self):
        """Llama a la función de cálculo y muestra el resultado en _tbl_biomasa."""
        func = self._get_calc_func()
        tbl = self._tbl_biomasa
        rodales_sel = self._rodales_seleccionados()
        if func is None or not self._todos_registros or not rodales_sel:
            tbl.setRowCount(0)
            tbl.setColumnCount(0)
            self._lbl_biomasa_total.setText("")
            return

        pct = self._spin_posib_biomasa.value()
        peso = self._spin_peso_biomasa.value() if self._spin_peso_biomasa else 0.0
        factor = self._FACTOR_HA
        estadio_aprov = self._obtener_estadio_aprovechable()

        if estadio_aprov == "juvenil":
            posibilidad_adulto = max(1, pct - 20)
            posibilidad_juvenil = pct
        else:
            posibilidad_adulto = pct
            posibilidad_juvenil = max(1, pct - 20)

        params = {
            "posibilidad_pct": pct,
            "peso_promedio_kg": peso,
            "peso_raqueta_kg": peso,
            "posibilidad_raquetas_pct": getattr(
                self, '_spin_raquetas_pct', None
            ).value() if getattr(
                self, '_spin_raquetas_pct', None
            ) else 15,
            "posibilidad_adulto_pct": posibilidad_adulto,
            "posibilidad_juvenil_pct": posibilidad_juvenil,
        }

        try:
            resultado = func(
                self._todos_registros,
                rodales_sel,
                factor,
                params,
            )
        except Exception as e:
            tbl.setRowCount(1)
            tbl.setColumnCount(1)
            tbl.setHorizontalHeaderLabels(["Error"])
            tbl.setItem(0, 0, QTableWidgetItem(str(e)))
            return

        if not resultado:
            tbl.setRowCount(0)
            tbl.setColumnCount(0)
            return

        # Para lechuguilla el resultado tiene sección "adulto" y "juvenil"
        if "adulto" in resultado and "juvenil" in resultado:
            seccion = resultado["adulto"]
        else:
            seccion = resultado

        biomasa_dict = seccion.get("biomasa") or seccion.get("raquetas_aprovechables") or {}
        planta_dict  = seccion.get("planta_aprovechable", {})
        totales      = seccion.get("totales", {})

        if not biomasa_dict and seccion.get("planta_aprovechable"):
            biomasa_dict = seccion["planta_aprovechable"]

        rodales_nombres = [str(r["nombre"]) for r in rodales_sel]

        # Detectar columnas disponibles del primer rodal
        primera = next(iter(biomasa_dict.values()), {}) if biomasa_dict else {}
        # Claves a excluir siempre de la tabla de biomasa
        _EXCLUIR_BIOMASA = {
            "desglose_ton",
            "raiz_verde_redondeado",
            "peso_total_redondeado",
            "biomasa_hoja_redondeado",
            "pina_verde_redondeado",
            "cogollo_verde_redondeado",
            "peso_total_redondeado",
            "biomasa_prom_redondeado",
            "peso_prom_redondeado",
        }
        col_keys = [k for k in primera.keys()
                    if k not in _EXCLUIR_BIOMASA]
        col_labels = [k.replace("_", " ").title() for k in col_keys]

        headers = ["Rodal"] + col_labels
        tbl.setColumnCount(len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.setRowCount(0)

        for i, rd in enumerate(rodales_nombres):
            datos = _get_agrupado_rodal(biomasa_dict, rd) or {}
            if not datos:
                continue
            bg = _ROW_COLORS[i % len(_ROW_COLORS)]
            row = tbl.rowCount()
            tbl.insertRow(row)
            tbl.setItem(row, 0, QTableWidgetItem(str(rd)))
            for j, key in enumerate(col_keys):
                val = datos.get(key, "")
                _es_maguey_bio = _normalizar(self.especie) in {
                    _normalizar("Maguey áspero"),
                    _normalizar("Maguey liso"),
                }
                if isinstance(val, float):
                    if _es_maguey_bio and "ton" in key.lower():
                        val = f"{math.floor(val):,}"
                    elif abs(val) < 1:
                        val = f"{val:,.3f}"
                    else:
                        val = f"{val:,.2f}"
                else:
                    val = f"{val:,}" if isinstance(val, int) else str(val)
                item = QTableWidgetItem(val)
                item.setBackground(bg)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tbl.setItem(row, j + 1, item)

        # Fila de totales
        if totales:
            row = tbl.rowCount()
            tbl.insertRow(row)
            bg_tot = QColor("#f7dc6f")
            item_lbl = QTableWidgetItem("TOTAL")
            font = item_lbl.font()
            font.setBold(True)
            item_lbl.setFont(font)
            item_lbl.setBackground(bg_tot)
            tbl.setItem(row, 0, item_lbl)
            for j, key in enumerate(col_keys):
                val = totales.get(key, "")
                _es_maguey_bio = _normalizar(self.especie) in {
                    _normalizar("Maguey áspero"),
                    _normalizar("Maguey liso"),
                }
                if isinstance(val, float):
                    if _es_maguey_bio and "ton" in key.lower():
                        val = f"{math.floor(val):,}"
                    elif abs(val) < 1:
                        val = f"{val:,.3f}"
                    else:
                        val = f"{val:,.2f}"
                else:
                    val = f"{val:,}" if isinstance(val, int) else str(val)
                item = QTableWidgetItem(val)
                item.setBackground(bg_tot)
                font2 = item.font()
                font2.setBold(True)
                item.setFont(font2)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tbl.setItem(row, j + 1, item)

        resumen = []
        for k in ["biomasa_kg", "biomasa_ton", "biomasa_aprov_kg",
                  "biomasa_aprov_ton", "biomasa_verde_kg", "biomasa_verde_ton",
                  "existencia_real_kg", "posibilidad_80_kg", "posibilidad_50_kg"]:
            if k in totales:
                resumen.append(f"{k.replace('_', ' ').title()}: {totales[k]:,.2f}")
        self._lbl_biomasa_total.setText("  |  ".join(resumen))

        tbl.resizeColumnsToContents()
        tbl.resizeRowsToContents()
        _h = tbl.verticalHeader().length() + tbl.horizontalHeader().height()
        tbl.setFixedHeight(max(_h + 4, 40))

    # -- Helpers de filtro ----------------------------------------------------
    def _set_boton_activo(self, filtro):
        """Resalta el boton de filtro correspondiente."""
        for label, btn in self._filter_buttons.items():
            key = None if label == "Todos" else label
            activo = (key == filtro)
            btn.setChecked(activo)
            btn.setStyleSheet(
                btn.property("_style_on") if activo else btn.property("_style_off")
            )

    def _on_filtro(self, estadio):
        """Slot del boton de filtro."""
        if self._sin_estadio and estadio is not None:
            return
        self._filtro_actual = estadio
        self._set_boton_activo(estadio)
        self._aplicar_filtro()

    def _aplicar_filtro(self):
        if self._sin_estadio or self._filtro_actual is None:
            filtrado = self._todos_registros
        else:
            filtrado = [r for r in self._todos_registros
                        if _match_estadio(r, self._filtro_actual)]
        self._poblar_tabla(filtrado)

    def _actualizar_conteos(self):
        total    = len(self._todos_registros)
        if self._sin_estadio:
            self.lbl_total.setText(f"Total de registros: {total}")
            self.lbl_adultos.setText("Adultos: -")
            self.lbl_juvenil.setText("Juvenil: -")
            self.lbl_renuevo.setText("Renuevo: -")
            return
        adultos  = sum(1 for r in self._todos_registros
                       if (r.get("estadio") or "").strip().lower() in ("adulto", "aprovechable"))
        juvenil  = sum(1 for r in self._todos_registros
                       if (r.get("estadio") or "").strip().lower() == "juvenil")
        renuevo  = sum(1 for r in self._todos_registros
                       if (r.get("estadio") or "").strip().lower() == "renuevo")
        self.lbl_total.setText(f"Total de registros: {total}")
        self.lbl_adultos.setText(f"Adultos: {adultos}")
        self.lbl_juvenil.setText(f"Juvenil: {juvenil}")
        self.lbl_renuevo.setText(f"Renuevo: {renuevo}")

    # -- Carga de datos -------------------------------------------------------
    def set_estudio(self, estudio_id: int, rodales: list = None,
                    superficie_total=None):
        self._estudio_id = estudio_id
        self._rodales    = rodales or []
        self._sup_total  = superficie_total
        self._cargar_datos()

    def _cargar_datos(self):
        if not self._estudio_id:
            return

        registros = obtener_registros_existencias_estudio(self._estudio_id, self.especie)
        if not registros:
            tuplas = obtener_premuestreo_completo(self._estudio_id, self.especie)
            registros = [_tuple_a_dict(self.especie, self.cientifico, t) for t in tuplas]

        if self._sin_estadio:
            for r in registros:
                r["estadio"] = "-"

        self._todos_registros = registros
        self._actualizar_conteos()
        self._aplicar_filtro()

        # Actualizar paneles de resumen
        self._tab_datos.set_modo_sin_estadio(self._sin_estadio)
        self._tab_subrodal.set_modo_sin_estadio(self._sin_estadio)
        self._tab_datos.set_datos(registros, self._rodales, self._sup_total)
        if self._rodales:
            self._tab_subrodal.set_datos(registros, self._rodales)
        # Mostrar/ocultar control de raquetas según especie
        _es_nopal_carga = _normalizar(self.especie) == _normalizar("Nopal rastrero")
        self._lbl_raquetas_pct.setVisible(_es_nopal_carga)
        self._spin_raquetas_pct.setVisible(_es_nopal_carga)
        self._recalcular_analisis_aprov()
        self._recalcular_planta_aprovechable()

    def _poblar_tabla(self, registros: list):
        self.tabla.setRowCount(0)
        if not registros:
            return

        n = len(registros)
        self.tabla.setRowCount(n)

        for i, rec in enumerate(registros):
            bg = _BG_A if (i // 3) % 2 == 0 else _BG_B
            for j, (_, key) in enumerate(self._cols):
                valor = str(rec.get(key, "") or "")
                item = QTableWidgetItem(valor)
                item.setBackground(bg)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla.setItem(i, j, item)

        self.tabla.resizeColumnsToContents()


# ---------------------------------------------------------------------------
class PantallaExistencias(QWidget):
    """Vista principal de Estimacion de Existencias: tabs por especie del estudio."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._estudio_id = None
        self._tabs_activos: dict = {}
        self._build_ui()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setFixedHeight(54)
        hdr.setStyleSheet("background:#1e2d3d; border-bottom:2px solid #e67e22;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 0, 20, 0)
        self.lbl_titulo = QLabel("  Estimacion de Existencias")
        self.lbl_titulo.setStyleSheet("font-size:17px; font-weight:bold; color:white;")
        hl.addWidget(self.lbl_titulo)
        hl.addStretch()
        lbl_sub = QLabel("Consulta de registros de campo por especie de interes")
        lbl_sub.setStyleSheet("color:#a0c4b8; font-size:11px;")
        hl.addWidget(lbl_sub)
        outer.addWidget(hdr)

        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border:none; background:#f0f4f8; }
            QTabBar::tab {
                background:#263d54; color:#cde8e0;
                padding:7px 13px;
                border-top-left-radius:6px; border-top-right-radius:6px;
                margin-right:2px; font-size:12px;
            }
            QTabBar::tab:selected { background:#e67e22; color:white; font-weight:bold; }
            QTabBar::tab:hover    { background:#2e4f6a; color:white; }
        """)

        self._placeholder = QWidget()
        ph_lay = QVBoxLayout(self._placeholder)
        ph_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_ph = QLabel(
            "Abre un estudio para consultar los registros de campo\n"
            "por especie de interes."
        )
        lbl_ph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_ph.setStyleSheet("color:#7f8c8d; font-size:14px; padding:40px;")
        ph_lay.addWidget(lbl_ph)
        self.tabs.addTab(self._placeholder, "- Sin estudio -")

        outer.addWidget(self.tabs, 1)

    # -- Publico --------------------------------------------------------------
    def set_estudio(self, estudio: dict):
        if not estudio:
            return

        estudio_id   = estudio.get("id_estudio")
        nombre = estudio.get("nombre", "")
        if nombre:
            self.lbl_titulo.setText(f"  Estimacion de Existencias - Estudio Tecnico {nombre}")
        sup_total    = estudio.get("superficie")
        especies_est_list = estudio.get("especies", [])
        especies_est = [e.get("nombre", "") for e in especies_est_list]
        rodales      = obtener_rodales_estudio(estudio_id)

        if estudio_id == self._estudio_id and self._tabs_activos:
            for widget in self._tabs_activos.values():
                widget.set_estudio(estudio_id, rodales, sup_total)
            return

        self._estudio_id = estudio_id

        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        self._tabs_activos.clear()

        if not especies_est:
            self.tabs.addTab(self._placeholder, "- Sin especies -")
            self.tabs.blockSignals(False)
            return

        norm_est = {_normalizar(e): e for e in especies_est}
        # Mapa secundario por nombre cientifico
        norm_cient_est = {
            _normalizar(e.get("cientifico", "")): e.get("nombre", "")
            for e in especies_est_list if e.get("cientifico")
        }

        for cfg in ESPECIES_CONFIG:
            nombre_key, cientifico, _, _ = cfg
            norm_key = _normalizar(nombre_key)
            if norm_key in norm_est:
                nombre_real = norm_est[norm_key]
            elif _normalizar(cientifico) in norm_cient_est:
                nombre_real = norm_cient_est[_normalizar(cientifico)]
            else:
                continue

            _es_lech = (nombre_key == "Lechuguilla")
            if _es_lech:
                sub_host = QWidget()
                sub_host.setStyleSheet("background:#f0f4f8;")
                sh_lay = QVBoxLayout(sub_host)
                sh_lay.setContentsMargins(0, 0, 0, 0)
                sub_tabs = QTabWidget()
                sub_tabs.setStyleSheet("""
                    QTabWidget::pane { border:none; background:#f0f4f8; }
                    QTabBar::tab {
                        background:#16a085; color:white;
                        padding:5px 14px;
                        border-top-left-radius:5px; border-top-right-radius:5px;
                        margin-right:2px; font-size:11px;
                    }
                    QTabBar::tab:selected { background:#1abc9c; font-weight:bold; }
                    QTabBar::tab:hover    { background:#148f77; }
                """)
                for est in ["Adulto", "Juvenil"]:
                    w = ExistenciasWidget(nombre_real, cientifico, estadio_inicial=est)
                    w.set_estudio(estudio_id, rodales, sup_total)
                    sub_tabs.addTab(w, f"  {est}  ")
                    self._tabs_activos[f"{nombre_real}::{est}"] = w
                sh_lay.addWidget(sub_tabs)
                self.tabs.addTab(sub_host, nombre_real)
            else:
                widget = ExistenciasWidget(nombre_real, cientifico)
                widget.set_estudio(estudio_id, rodales, sup_total)
                self.tabs.addTab(widget, nombre_real)
                self._tabs_activos[nombre_real] = widget

        if self.tabs.count() == 0:
            self.tabs.addTab(self._placeholder, "- Sin especies coincidentes -")

        self.tabs.blockSignals(False)
