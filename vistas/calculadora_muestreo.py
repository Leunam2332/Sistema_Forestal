import json
import math
import random

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QTabWidget, QFrame, QScrollArea, QComboBox,
)
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except Exception:
    HAS_WEBENGINE = False

from database import obtener_premuestreo_completo, obtener_rodales_estudio

try:
    import matplotlib
    matplotlib.use("QtAgg")
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
    HAS_MPL = True
except Exception:
    HAS_MPL = False


# -- Configuracion de especies -------------------------------------------
# (nombre_comun, nombre_cientifico, estadios, estadios_bd)
# estadios      : [None] = una sola calculadora; ["Adulto","Juvenil"] = sub-tabs
# estadios_bd   : filtro para cf.estado al cargar datos de BD
ESPECIES_CONFIG = [
    ("Candelilla",     "Euphorbia antisyphilitica", [None],               [None]),
    ("Cortadillo",     "Nolina cespitifera",        [None],               [None]),
    ("Gobernadora",    "Larrea tridentata",         [None],               ["Adulto"]),
    ("Hojasen",        "Flourensia cernua",         [None],               ["Adulto"]),
    ("Lechuguilla",    "Agave lechuguilla",         ["Adulto","Juvenil"], ["Adulto","Juvenil"]),
    ("Maguey aspero",  "Agave asperrima",           [None],               ["Juvenil"]),
    ("Maguey liso",    "Agave salmiana",            [None],               ["Juvenil"]),
    ("Mariola",        "Parthenium incanum",        [None],               [None]),
    ("Nopal rastrero", "Opuntia rastrera",          [None],               ["Adulto"]),
    ("Oregano",        "Lippia graveolens",         [None],               ["Adulto"]),
    ("Pino pionero",   "Pinus cembroides",          [None],               [None]),
    ("S. de drago",    "Jatropha dioica",           [None],               [None]),
    ("Sotol",          "Dasylirion cedrosanum",     [None],               [None]),
]

NOMBRES_DISPLAY = [
    "Candelilla", "Cortadillo", "Gobernadora", "Hojasen",
    "Lechuguilla", "Maguey aspero", "Maguey liso", "Mariola",
    "Nopal rastrero", "Oregano", "Pino pionero", "S. de drago", "Sotol",
]

ESPECIE_MAP = {cfg[0]: cfg for cfg in ESPECIES_CONFIG}

NFILAS    = 30
T_95      = 1.96
E_MAX     = 10.0
AREA_SITE = 500


def _fmt_rodal(d: dict) -> str:
    """Construye 'Rodal [> Sub-Rodal]', omitiendo sub-rodal si es vacío o '-'."""
    lbl = str(d.get("rodal") or "")
    sub = str(d.get("sub_rodal") or "").strip()
    if sub and sub != "-":
        lbl += f" > {sub}"
    return lbl


def _normalizar(texto):
    """Quita acentos y pasa a minusculas para comparar nombres."""
    import unicodedata
    return unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode().lower()


# ---------------------------------------------------------------------------
class CalculadoraWidget(QWidget):
    """Calculadora de tamano de muestra para una especie/estadio."""

    def __init__(self, especie: str, cientifico: str, estadio=None, parent=None):
        super().__init__(parent)
        self.especie      = especie
        self.cientifico   = cientifico
        self.estadio      = estadio
        self._param_labels: dict = {}
        self._estudio_id  = None
        self._rodales_data = []
        self._sup_total    = None
        # cache: {sitio_plano: {"rodal","sub_rodal","cladodios","estado","coord_x","coord_y","altitud"}}
        self._datos_bd: dict = {}
        self._n_disponibles: int = 0  # sitios disponibles en el scope actual
        self._build_ui()

    # -- Construccion de UI ---------------------------------------------------
    def _build_ui(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)

        # Header
        hdr = QFrame()
        hdr.setFixedHeight(52)
        hdr.setStyleSheet("background:#1e2d3d;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(16, 0, 16, 0)

        titulo = self.especie + (f"  -  {self.estadio}" if self.estadio else "")
        lbl_t = QLabel(f"  {titulo}")
        lbl_t.setStyleSheet("color:white; font-size:14px; font-weight:bold;")
        hl.addWidget(lbl_t)
        lbl_c = QLabel(f"<i>{self.cientifico}</i>")
        lbl_c.setStyleSheet("color:#a0c4b8; font-size:12px; padding-left:10px;")
        hl.addWidget(lbl_c)
        hl.addStretch()

        # Badges de conteo (actualizados al cargar BD)
        _badge_sty = (
            "font-size:11px; font-weight:bold; padding:3px 10px;"
            "border-radius:5px; margin-left:5px;"
        )
        self.lbl_cnt_total   = QLabel("")
        self.lbl_cnt_adulto  = QLabel("")
        self.lbl_cnt_juvenil = QLabel("")
        self.lbl_cnt_renuevo = QLabel("")
        self.lbl_cnt_total.setStyleSheet(_badge_sty + "background:#34495e; color:white;")
        self.lbl_cnt_adulto.setStyleSheet(_badge_sty + "background:#27ae60; color:white;")
        self.lbl_cnt_juvenil.setStyleSheet(_badge_sty + "background:#2980b9; color:white;")
        self.lbl_cnt_renuevo.setStyleSheet(_badge_sty + "background:#8e44ad; color:white;")
        for lb in (self.lbl_cnt_total, self.lbl_cnt_adulto,
                   self.lbl_cnt_juvenil, self.lbl_cnt_renuevo):
            lb.setVisible(False)
            hl.addWidget(lb)

        badge = QLabel("  t = 1.96  |  E <= 10 %  |  Confianza = 95 %  ")
        badge.setStyleSheet(
            "color:#2ecc71; background:rgba(46,204,113,0.15);"
            "border:1px solid #2ecc71; border-radius:8px;"
            "font-size:11px; padding:2px 8px;"
        )
        hl.addWidget(badge)
        main.addWidget(hdr)

        # Body
        body_scroll = QScrollArea()
        body_scroll.setWidgetResizable(True)
        body_scroll.setStyleSheet("QScrollArea{border:none; background:#f0f4f8;}")
        body_widget = QWidget()
        body_widget.setStyleSheet("background:#f0f4f8;")
        body = QHBoxLayout(body_widget)
        body.setContentsMargins(14, 14, 14, 14)
        body.setSpacing(14)
        body.setAlignment(Qt.AlignmentFlag.AlignTop)
        body_scroll.setWidget(body_widget)
        main.addWidget(body_scroll, 1)

        # -- Columna izquierda --
        left = QVBoxLayout()
        left.setSpacing(10)
        left.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Selector de superficie
        sup_card = QFrame()
        sup_card.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        scl = QVBoxLayout(sup_card)
        scl.setContentsMargins(12, 10, 12, 10)
        scl.setSpacing(6)

        lbl_sc = QLabel("  Superficie del calculo")
        lbl_sc.setStyleSheet("color:#1e2d3d; font-weight:bold; font-size:12px;")
        scl.addWidget(lbl_sc)

        sel_row = QHBoxLayout()
        sel_row.setSpacing(8)
        lbl_tipo = QLabel("Usar:")
        lbl_tipo.setStyleSheet("color:#555; font-size:11px;")
        sel_row.addWidget(lbl_tipo)

        _cb_style = (
            "QComboBox{border:1px solid #ccc;border-radius:6px;padding:4px 8px;"
            "background:white;color:black;}"
            "QComboBox::drop-down{border:none;}"
            "QComboBox QAbstractItemView{color:black;background:white;"
            "selection-background-color:#2980b9;selection-color:white;}"
        )

        self.combo_sup_tipo = QComboBox()
        self.combo_sup_tipo.addItems(["Total del proyecto", "Por rodal", "Por sub-rodal"])
        self.combo_sup_tipo.setStyleSheet(_cb_style + "QComboBox{min-width:150px;}")
        self.combo_sup_tipo.currentIndexChanged.connect(self._actualizar_selector_sup)
        sel_row.addWidget(self.combo_sup_tipo)

        self.combo_sup_valor = QComboBox()
        self.combo_sup_valor.setStyleSheet(_cb_style + "QComboBox{min-width:200px;}")
        self.combo_sup_valor.setVisible(False)
        self.combo_sup_valor.currentIndexChanged.connect(self._sup_desde_combo)
        sel_row.addWidget(self.combo_sup_valor)
        sel_row.addStretch()
        scl.addLayout(sel_row)

        vals_row = QHBoxLayout()
        vals_row.setSpacing(8)

        inp_c, inp_lay = self._mini_card("Superficie (ha)")
        self.inp_sup = QLineEdit()
        self.inp_sup.setPlaceholderText("Ej. 784.75")
        self._estilo_input(self.inp_sup)
        self.inp_sup.textChanged.connect(self._recalcular)
        inp_lay.addWidget(self.inp_sup)
        vals_row.addWidget(inp_c)

        area_c, area_lay = self._mini_card("Area de cada sitio (m2)")
        self.inp_area = QLineEdit(str(AREA_SITE))
        self._estilo_input(self.inp_area)
        self.inp_area.textChanged.connect(self._recalcular)
        area_lay.addWidget(self.inp_area)
        vals_row.addWidget(area_c)

        mues_c, mues_lay = self._mini_card("Area muestreada (ha)")
        self.lbl_muestreada = QLabel("-")
        self.lbl_muestreada.setStyleSheet(
            "color:black; font-size:13px; font-weight:bold; padding:6px 0;"
        )
        mues_lay.addWidget(self.lbl_muestreada)
        vals_row.addWidget(mues_c)
        scl.addLayout(vals_row)
        left.addWidget(sup_card)

        # BD controls row
        bd_row = QHBoxLayout()
        self.btn_cargar_bd = QPushButton("  Cargar datos desde BD Especies")
        self.btn_cargar_bd.setFixedHeight(32)
        self.btn_cargar_bd.setStyleSheet(
            "QPushButton{background:#2980b9;color:white;border-radius:6px;"
            "padding:4px 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#2471a3;}"
        )
        self.btn_cargar_bd.clicked.connect(self._cargar_desde_bd)
        bd_row.addWidget(self.btn_cargar_bd)
        self.btn_auto = QPushButton("⚡ Auto-seleccionar")
        self.btn_auto.setFixedHeight(32)
        self.btn_auto.setStyleSheet(
            "QPushButton{background:#8e44ad;color:white;border-radius:6px;"
            "padding:4px 14px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#7d3c98;}"
        )
        self.btn_auto.setToolTip("Selecciona aleatoriamente sitios para que n final < total sitios disponibles")
        self.btn_auto.clicked.connect(self._auto_seleccionar_sitios)
        bd_row.addWidget(self.btn_auto)
        self.lbl_bd_status = QLabel("")
        self.lbl_bd_status.setStyleSheet("font-size:11px; color:#27ae60; padding-left:8px;")
        bd_row.addWidget(self.lbl_bd_status)
        bd_row.addStretch()
        left.addLayout(bd_row)

        # Tabla — sección colapsable con borde (igual que Existencias)
        self._btn_toggle_tabla = QPushButton("\u25bc   Datos de premuestreo  \u2014  Al filtrar por rodal/sub-rodal los sitios se cargan automaticamente")
        self._btn_toggle_tabla.setCheckable(True)
        self._btn_toggle_tabla.setChecked(True)
        self._btn_toggle_tabla.setFixedHeight(32)
        self._btn_toggle_tabla.setStyleSheet(
            "QPushButton{background:#263d54;color:white;border-radius:6px;"
            "text-align:left;padding:0 14px;font-size:11px;font-weight:bold;"
            "border:none;}"
            "QPushButton:hover{background:#2e4f6a;}"
        )
        self._btn_toggle_tabla.clicked.connect(self._toggle_tabla)
        left.addWidget(self._btn_toggle_tabla)

        self._tabla_frame = QFrame()
        self._tabla_frame.setStyleSheet(
            "QFrame{background:white;border:1px solid #d0d7e2;border-radius:8px;}"
        )
        tf_lay = QVBoxLayout(self._tabla_frame)
        tf_lay.setContentsMargins(6, 6, 6, 6)
        tf_lay.setSpacing(0)

        self.tabla = QTableWidget(NFILAS, 4)
        self.tabla.setHorizontalHeaderLabels([
            "No. Sitio",
            "Rodal / Sub-rodal",
            "Indv / Raquetas /\nBiomasa (500 m2)",
            "Estadio",
        ])
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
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
            QTableWidget::item { color: black; padding: 2px 4px; }
            QTableWidget::item:selected { background: #1abc9c; color: white; }
        """)
        self.tabla.setMinimumHeight(340)

        self.tabla.blockSignals(True)
        for i in range(NFILAS):
            item = QTableWidgetItem("")
            item.setBackground(QColor("#f4f6f9"))
            item.setForeground(QColor("#2c3e50"))
            item.setToolTip("Escriba el numero de sitio para autocompletar desde BD")
            self.tabla.setItem(i, 0, item)
        self.tabla.blockSignals(False)
        self.tabla.itemChanged.connect(self._on_item_changed)
        tf_lay.addWidget(self.tabla)
        left.addWidget(self._tabla_frame)

        # Panel de coordenadas (colapsable)
        self.btn_toggle_coords = QPushButton("\u25bc  Tabla de coordenadas de sitios")
        self.btn_toggle_coords.setCheckable(True)
        self.btn_toggle_coords.setChecked(False)
        self.btn_toggle_coords.setFixedHeight(28)
        self.btn_toggle_coords.setStyleSheet(
            "QPushButton{background:#4a5568;color:white;border-radius:6px;"
            "padding:4px 12px;font-size:11px;border:none;text-align:left;}"
            "QPushButton:hover{background:#5a6578;}"
            "QPushButton:checked{background:#2d6a4f;}"
        )
        self.btn_toggle_coords.clicked.connect(self._toggle_coords_panel)
        left.addWidget(self.btn_toggle_coords)

        self.coords_panel = QFrame()
        self.coords_panel.setStyleSheet(
            "QFrame{background:white; border:1px solid #d0d7e2; border-radius:8px;}"
        )
        cp_lay = QVBoxLayout(self.coords_panel)
        cp_lay.setContentsMargins(8, 8, 8, 8)
        cp_lay.setSpacing(4)
        self.tbl_coords = QTableWidget(0, 5)
        self.tbl_coords.setHorizontalHeaderLabels(
            ["No. Sitio", "Rodal / Sub-rodal", "Coord X", "Coord Y", "Altitud"]
        )
        self.tbl_coords.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_coords.setFixedHeight(170)
        self.tbl_coords.setStyleSheet("""
            QTableWidget { border:none; background:white; gridline-color:#eef0f4; }
            QHeaderView::section { background:#264653; color:white; padding:4px;
                font-size:10px; font-weight:bold; border:none; }
            QTableWidget::item { color:black; font-size:11px; padding:2px; }
        """)
        self.tbl_coords.verticalHeader().setVisible(False)
        cp_lay.addWidget(self.tbl_coords)
        self.coords_panel.setVisible(False)
        left.addWidget(self.coords_panel)

        btn_limpiar = QPushButton("  Limpiar tabla")
        btn_limpiar.setFixedHeight(32)
        btn_limpiar.setStyleSheet(
            "QPushButton{background:#ecf0f1;color:#555;border-radius:6px;"
            "padding:4px 12px;border:1px solid #bdc3c7;font-size:12px;}"
            "QPushButton:hover{background:#d5dbdb;}"
        )
        btn_limpiar.clicked.connect(self._limpiar)
        left.addWidget(btn_limpiar)

        # -- Mapa colapsable de sitios de muestreo --
        if HAS_WEBENGINE:
            self.btn_toggle_mapa = QPushButton("▼  Mapa de sitios de muestreo")
            self.btn_toggle_mapa.setCheckable(True)
            self.btn_toggle_mapa.setChecked(False)
            self.btn_toggle_mapa.setFixedHeight(32)
            self.btn_toggle_mapa.setStyleSheet(
                "QPushButton{background:#2c3e50;color:white;border-radius:6px;"
                "padding:4px 14px;font-size:11px;border:none;text-align:left;}"
                "QPushButton:hover{background:#3d5166;}"
                "QPushButton:checked{background:#1a6b3c;}"
            )
            self.btn_toggle_mapa.clicked.connect(self._toggle_mapa_panel)
            left.addWidget(self.btn_toggle_mapa)

            self._mapa_frame = QFrame()
            self._mapa_frame.setStyleSheet(
                "QFrame{background:#1e2d3d;border:1px solid #d0d7e2;border-radius:8px;}"
            )
            mapa_lay = QVBoxLayout(self._mapa_frame)
            mapa_lay.setContentsMargins(0, 0, 0, 0)
            mapa_lay.setSpacing(0)
            self._web_mapa = QWebEngineView()
            self._web_mapa.setFixedHeight(300)
            mapa_lay.addWidget(self._web_mapa)
            self._mapa_frame.setVisible(False)
            left.addWidget(self._mapa_frame)

        body.addLayout(left, 50)

        # -- Columna derecha: parametros + histograma --
        right = QVBoxLayout()
        right.setSpacing(12)
        right.setAlignment(Qt.AlignmentFlag.AlignTop)

        param_card = QFrame()
        param_card.setStyleSheet(
            "QFrame{background:white; border:1px solid #d0d7e2; border-radius:12px;}"
        )
        pcl = QVBoxLayout(param_card)
        pcl.setContentsMargins(0, 0, 0, 0)
        pcl.setSpacing(0)

        pc_hdr = QFrame()
        pc_hdr.setStyleSheet(
            "background:#27ae6020; border-bottom:1px solid #27ae6055;"
            "border-top-left-radius:10px; border-top-right-radius:10px; border-top:none;"
        )
        pc_hl = QHBoxLayout(pc_hdr)
        pc_hl.setContentsMargins(14, 10, 14, 10)
        lbl_pc = QLabel("  Parametros estadisticos")
        lbl_pc.setStyleSheet("font-weight:bold; font-size:13px; color:#27ae60;")
        pc_hl.addWidget(lbl_pc)
        pcl.addWidget(pc_hdr)

        pb = QFrame()
        pb.setStyleSheet("background:white; border:none;")
        pb_lay = QVBoxLayout(pb)
        pb_lay.setContentsMargins(10, 8, 10, 10)
        pb_lay.setSpacing(2)

        PARAMS = [
            ("m",          "Numero de sitios con datos (m)"),
            ("sumatoria",  "Sumatoria de individuos (Sigma yi)"),
            ("media",      "Media (y-barra)"),
            ("desv",       "Desviacion estandar (s)"),
            ("cv",         "Coeficiente de variacion (CV %)"),
            ("t",          "Valor t (nivel de confianza 95 %)"),
            ("E",          "Error permisible (E %)"),
            ("n_calc",     "n calculado (sin correccion finita)"),
            ("n_rec",      "n recomendado (redondeado arriba)"),
            ("N",          "Tamano poblacion de sitios (N)"),
            ("n_corr",     "n con correccion por pob. finita"),
            ("n_final",    "n final recomendado"),
            ("intensidad", "Intensidad de muestreo realizada (%)"),
        ]

        for idx, (key, label) in enumerate(PARAMS):
            row_f = QFrame()
            bg = "#f0faf5" if idx % 2 == 0 else "white"
            row_f.setStyleSheet(f"background:{bg}; border:none; border-radius:4px;")
            rl = QHBoxLayout(row_f)
            rl.setContentsMargins(6, 3, 6, 3)

            lbl_name = QLabel(label)
            lbl_name.setWordWrap(True)
            lbl_name.setStyleSheet("color:#444; font-size:11px;")

            lbl_val = QLabel("-")
            lbl_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            if key == "n_final":
                lbl_val.setStyleSheet(
                    "color:white; font-weight:bold; font-size:13px;"
                    "background:#27ae60; border-radius:6px;"
                    "padding:2px 10px; min-width:60px;"
                )
            elif key == "sumatoria":
                lbl_val.setStyleSheet(
                    "color:#8e44ad; font-weight:bold; font-size:12px; min-width:60px;"
                )
            elif key in ("t", "E"):
                lbl_val.setStyleSheet(
                    "color:#2980b9; font-weight:bold; font-size:12px; min-width:60px;"
                )
            else:
                lbl_val.setStyleSheet(
                    "color:#1e2d3d; font-weight:bold; font-size:12px; min-width:60px;"
                )

            rl.addWidget(lbl_name, 1)
            rl.addWidget(lbl_val)
            self._param_labels[key] = lbl_val
            pb_lay.addWidget(row_f)

        pcl.addWidget(pb)
        right.addWidget(param_card)

        if HAS_MPL:
            hist_card = QFrame()
            hist_card.setStyleSheet(
                "QFrame{background:white; border:1px solid #d0d7e2; border-radius:12px;}"
            )
            hc_lay = QVBoxLayout(hist_card)
            hc_lay.setContentsMargins(12, 10, 12, 10)
            hc_lay.setSpacing(6)
            lbl_h = QLabel("  Histograma de frecuencias")
            lbl_h.setStyleSheet("color:#2c3e50; font-weight:bold; font-size:12px;")
            hc_lay.addWidget(lbl_h)
            self.fig = Figure(figsize=(4, 2.4), tight_layout=True)
            self.fig.patch.set_facecolor("white")
            self.canvas = FigureCanvasQTAgg(self.fig)
            self.canvas.setMinimumHeight(190)
            hc_lay.addWidget(self.canvas)
            right.addWidget(hist_card)
            self._draw_histogram([])

        body.addLayout(right, 50)

        self._set("t", f"{T_95}")
        self._set("E", f"{E_MAX} %")

    # -- Helpers UI -----------------------------------------------------------
    def _mini_card(self, titulo):
        card = QFrame()
        card.setStyleSheet(
            "QFrame{background:white; border:1px solid #d0d7e2; border-radius:8px;}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(4)
        lbl = QLabel(titulo)
        lbl.setStyleSheet("color:#555; font-size:11px; font-weight:600;")
        lay.addWidget(lbl)
        return card, lay

    def _estilo_input(self, w):
        w.setStyleSheet(
            "border:1px solid #ccc; border-radius:6px; padding:7px;"
            "background:white; color:black; font-size:13px;"
        )

    def _set(self, key, valor):
        if key in self._param_labels:
            self._param_labels[key].setText(valor)

    def _toggle_coords_panel(self, checked):
        self.btn_toggle_coords.setText(
            "\u25b2  Tabla de coordenadas de sitios" if checked
            else "\u25bc  Tabla de coordenadas de sitios"
        )
        self.coords_panel.setVisible(checked)

    def _toggle_tabla(self, checked: bool):
        self._tabla_frame.setVisible(checked)
        self._btn_toggle_tabla.setText(
            "\u25bc   Datos de premuestreo  \u2014  Al filtrar por rodal/sub-rodal los sitios se cargan automaticamente"
            if checked else
            "\u25b6   Datos de premuestreo  \u2014  Al filtrar por rodal/sub-rodal los sitios se cargan automaticamente"
        )

    def _auto_seleccionar_sitios(self):
        """Encuentra el subconjunto de sitios que minimiza n_final_recomendado.

        Usa ventana deslizante sobre valores ordenados para encontrar el subconjunto
        con menor CV (mayor homogeneidad). Si n_final < total_sitios_BD se logra la
        condicion ideal; si no, se carga el mejor subconjunto encontrado de todas formas.
        """
        if not self._datos_bd:
            return

        tipo = self.combo_sup_tipo.currentIndex()
        filtro_rodal = None
        filtro_sub = None
        if tipo in (1, 2) and self.combo_sup_valor.isVisible():
            idx = self.combo_sup_valor.currentIndex()
            if idx >= 0:
                data_combo = self.combo_sup_valor.itemData(idx)
                if isinstance(data_combo, dict):
                    filtro_rodal = data_combo.get("rodal")
                    filtro_sub = data_combo.get("sub_rodal")

        def _sort_key(k):
            try:
                return (0, int(k))
            except (ValueError, TypeError):
                return (1, str(k))

        sitios_pool = []
        for sitio_plano, d in sorted(self._datos_bd.items(), key=lambda x: _sort_key(x[0])):
            if filtro_rodal and str(d.get("rodal") or "").strip() != filtro_rodal:
                continue
            if filtro_sub and str(d.get("sub_rodal") or "").strip() != filtro_sub:
                continue
            val_str = str(d.get("cladodios") or "").strip()
            if val_str:
                try:
                    val = float(val_str)
                    sitios_pool.append((sitio_plano, d, val))
                except (ValueError, TypeError):
                    pass

        T = len(sitios_pool)
        if T < 3:
            return

        try:
            sup_ha = float(self.inp_sup.text().replace(",", ""))
            if sup_ha <= 0:
                return
        except (ValueError, TypeError):
            return
        try:
            area_m2 = float(self.inp_area.text().replace(",", ""))
            if area_m2 <= 0:
                return
        except (ValueError, TypeError):
            return

        N_pop = sup_ha * 10_000 / area_m2

        def _calcular_n_final(vals):
            m = len(vals)
            if m < 2:
                return None
            media = sum(vals) / m
            if media == 0:
                return None
            s = math.sqrt(sum((x - media) ** 2 for x in vals) / (m - 1))
            cv = s / media * 100
            n_calc = (T_95 ** 2 * cv ** 2) / (E_MAX ** 2)
            n_corr = N_pop * n_calc / (N_pop + n_calc - 1)
            return math.ceil(n_corr)

        # Estrategia: ventana deslizante sobre valores ordenados de menor a mayor.
        # Los sitios contiguos en la escala de valores tienen menor dispersion (menor CV),
        # por lo que este enfoque sistematicamente encuentra el subconjunto mas homogeneo.
        sorted_pool = sorted(sitios_pool, key=lambda x: x[2])
        min_size = max(3, T // 3)

        best_subset = sitios_pool[:]  # fallback: todos los sitios
        best_n = _calcular_n_final([v for _, _, v in sitios_pool])

        for size in range(min_size, T + 1):
            for start in range(T - size + 1):
                sub = sorted_pool[start:start + size]
                vals = [v for _, _, v in sub]
                n_fin = _calcular_n_final(vals)
                if n_fin is not None and (best_n is None or n_fin < best_n):
                    best_n = n_fin
                    best_subset = sub[:]
            # Si ya logramos n_final < T, no hace falta seguir buscando
            if best_n is not None and best_n < T:
                break

        if not best_subset:
            return

        # Actualizar total disponible y truncar al múltiplo de 5 más cercano
        self._n_disponibles = T
        n_snap = (len(best_subset) // 5) * 5
        if n_snap > 0:
            best_subset = best_subset[:n_snap]

        self.tabla.blockSignals(True)
        for i in range(NFILAS):
            for c in range(4):
                self.tabla.setItem(i, c, QTableWidgetItem(""))
            item0 = QTableWidgetItem("")
            item0.setBackground(QColor("#f4f6f9"))
            item0.setForeground(QColor("#2c3e50"))
            item0.setToolTip("Escriba el numero de sitio para autocompletar desde BD")
            self.tabla.setItem(i, 0, item0)

        for i, (sitio_plano, d, _) in enumerate(best_subset):
            if i >= NFILAS:
                break
            item0 = QTableWidgetItem(str(sitio_plano))
            item0.setBackground(QColor("#f4f6f9"))
            item0.setForeground(QColor("#2c3e50"))
            self.tabla.setItem(i, 0, item0)

            item1 = QTableWidgetItem(_fmt_rodal(d))
            item1.setForeground(QColor("#2c3e50"))
            item1.setFlags(item1.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(i, 1, item1)

            self.tabla.setItem(i, 2, QTableWidgetItem(str(d.get("cladodios") or "")))

            item3 = QTableWidgetItem(str(d.get("estado") or ""))
            item3.setForeground(QColor("#8e44ad"))
            item3.setFlags(item3.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(i, 3, item3)

        self.tabla.blockSignals(False)
        self._actualizar_panel_coords()
        self._recalcular()

    # -- Auto-lookup desde BD -----------------------------------------------
    def _on_item_changed(self, item):
        """Cuando el usuario edita col 0, busca el sitio en la cache y rellena."""
        if item.column() == 0:
            self._lookup_y_rellenar(item.row(), item.text().strip())
            self._actualizar_panel_coords()
        self._recalcular()

    def _lookup_y_rellenar(self, row, sitio_txt):
        """Rellena rodal (col 1), datos (col 2) y estadio (col 3) desde cache."""
        self.tabla.blockSignals(True)
        if sitio_txt and sitio_txt in self._datos_bd:
            d = self._datos_bd[sitio_txt]
            item1 = QTableWidgetItem(_fmt_rodal(d))
            item1.setForeground(QColor("#2c3e50"))
            item1.setFlags(item1.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(row, 1, item1)
            self.tabla.setItem(row, 2, QTableWidgetItem(str(d.get("cladodios") or "")))
            item3 = QTableWidgetItem(str(d.get("estado") or ""))
            item3.setForeground(QColor("#8e44ad"))
            item3.setFlags(item3.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(row, 3, item3)
        elif not sitio_txt:
            for c in (1, 2, 3):
                self.tabla.setItem(row, c, QTableWidgetItem(""))
        self.tabla.blockSignals(False)

    def _cargar_cache_bd(self):
        """Carga todos los sitios de la especie/estadio en _datos_bd para busqueda instantanea."""
        self._datos_bd.clear()
        if not self._estudio_id:
            self.lbl_bd_status.setText("")
            return
        cfg = ESPECIE_MAP.get(self.especie)
        if cfg is None:
            # Busqueda accent-insensitive: el nombre real puede tener acentos
            _norm_self = _normalizar(self.especie)
            for _k, _v in ESPECIE_MAP.items():
                if _normalizar(_k) == _norm_self:
                    cfg = _v
                    break
        estadio_filtro = None
        if cfg:
            estadios_bd = cfg[3]
            if self.estadio and len(estadios_bd) > 1:
                estadio_filtro = self.estadio
            elif estadios_bd and estadios_bd[0] is not None:
                estadio_filtro = estadios_bd[0]
        filas = obtener_premuestreo_completo(
            self._estudio_id, self.especie, estadio=estadio_filtro
        )
        if not filas and estadio_filtro:
            filas = obtener_premuestreo_completo(self._estudio_id, self.especie)
        for (sitio_plano, rodal, sub_rodal, num_ind, cladodios, estado,
             coord_x, coord_y, altitud) in filas:
            key = str(sitio_plano or "").strip()
            if not key:
                continue
            # Usar cladodios_raquetas si es un numero POSITIVO, si no usar conteo de individuos.
            # cladodios=0 significa "sin dato de cladodios" para especies que no los tienen.
            valor = ""
            if cladodios is not None:
                s = str(cladodios).strip()
                if s and s not in ("-", "0", ""):
                    try:
                        v = float(s)
                        if v > 0:
                            valor = s
                    except (ValueError, TypeError):
                        pass
            if not valor and num_ind:
                valor = str(num_ind)
            self._datos_bd[key] = {
                "rodal": rodal, "sub_rodal": sub_rodal,
                "cladodios": valor, "estado": estado,
                "coord_x": coord_x, "coord_y": coord_y, "altitud": altitud,
            }
        n = len(self._datos_bd)
        self.lbl_bd_status.setText(
            f"\u2713 {n} sitio{'s' if n != 1 else ''} en BD" if n else ""
        )
        self._actualizar_conteos_header()
        self._actualizar_mapa()

    def _actualizar_conteos_header(self):
        """Actualiza los badges de conteo en el header a partir de _datos_bd."""
        total = len(self._datos_bd)
        adulto = sum(
            1 for d in self._datos_bd.values()
            if (d.get("estado") or "").strip().lower() in ("adulto", "aprovechable")
        )
        juvenil = sum(
            1 for d in self._datos_bd.values()
            if (d.get("estado") or "").strip().lower() == "juvenil"
        )
        renuevo = sum(
            1 for d in self._datos_bd.values()
            if (d.get("estado") or "").strip().lower() == "renuevo"
        )
        if total:
            self.lbl_cnt_total.setText(f"Total: {total}")
            self.lbl_cnt_total.setVisible(True)
        else:
            self.lbl_cnt_total.setVisible(False)
        self.lbl_cnt_adulto.setText(f"Adultos: {adulto}")
        self.lbl_cnt_adulto.setVisible(adulto > 0)
        self.lbl_cnt_juvenil.setText(f"Juvenil: {juvenil}")
        self.lbl_cnt_juvenil.setVisible(juvenil > 0)
        self.lbl_cnt_renuevo.setText(f"Renuevo: {renuevo}")
        self.lbl_cnt_renuevo.setVisible(renuevo > 0)

    def _toggle_mapa_panel(self, checked: bool):
        """Muestra/oculta el panel del mapa y lo actualiza al abrir."""
        if not HAS_WEBENGINE or not hasattr(self, "_mapa_frame"):
            return
        self._mapa_frame.setVisible(checked)
        self.btn_toggle_mapa.setText(
            "▲  Mapa de sitios de muestreo" if checked
            else "▼  Mapa de sitios de muestreo"
        )
        if checked and self._datos_bd:
            self._actualizar_mapa()

    def _actualizar_mapa(self):
        """Regenera el HTML del mapa con los sitios en _datos_bd."""
        if not HAS_WEBENGINE or not hasattr(self, "_web_mapa"):
            return
        if not (hasattr(self, "_mapa_frame") and self._mapa_frame.isVisible()):
            return
        self._web_mapa.setHtml(
            self._generar_html_mapa(),
            QUrl("https://js.arcgis.com/4.26/")
        )

    def _generar_html_mapa(self) -> str:
        """Construye HTML con mapa satelital ArcGIS y marcadores de sitios."""
        puntos = []
        for sitio, d in self._datos_bd.items():
            try:
                cx = float(d.get("coord_x") or 0)
                cy = float(d.get("coord_y") or 0)
            except (ValueError, TypeError):
                continue
            if cx == 0.0 and cy == 0.0:
                continue
            puntos.append({
                "sitio":  sitio,
                "rodal":  d.get("rodal") or "-",
                "indv":   d.get("cladodios") if d.get("cladodios") is not None else "-",
                "estado": d.get("estado") or "-",
                "coord_x": cx,
                "coord_y": cy,
            })
        if not puntos:
            return (
                "<html><body style='background:#1e2d3d;color:#aaa;font-family:Arial;"
                "display:flex;align-items:center;justify-content:center;height:100%;'>"
                "<p>Sin coordenadas disponibles para esta especie.</p></body></html>"
            )
        json_data = json.dumps(puntos)
        especie_esc = self.especie.replace("\\", "\\\\").replace("`", "\\`")
        return f"""<!DOCTYPE html>
<html><head>
  <meta charset="utf-8"/>
  <style>
    html,body,#viewDiv {{height:100%;width:100%;margin:0;padding:0;}}
  </style>
  <link rel="stylesheet" href="https://js.arcgis.com/4.26/esri/themes/dark/main.css"/>
  <script src="https://js.arcgis.com/4.26/"></script>
</head>
<body><div id="viewDiv"></div><script>
  const puntos = {json_data};
  require([
    "esri/Map","esri/views/MapView",
    "esri/Graphic","esri/layers/GraphicsLayer",
    "esri/geometry/Extent"
  ], function(Map, MapView, Graphic, GraphicsLayer, Extent) {{
    const map = new Map({{basemap:"satellite"}});
    const xs = puntos.map(p=>p.coord_x), ys = puntos.map(p=>p.coord_y);
    const pad = 0.005;
    const view = new MapView({{
      container:"viewDiv", map:map,
      extent: new Extent({{
        xmin:Math.min(...xs)-pad, ymin:Math.min(...ys)-pad,
        xmax:Math.max(...xs)+pad, ymax:Math.max(...ys)+pad,
        spatialReference:{{wkid:4326}}
      }})
    }});
    const layer = new GraphicsLayer();
    puntos.forEach(p => {{
      layer.add(new Graphic({{
        geometry: {{
          type:"point", longitude:p.coord_x, latitude:p.coord_y,
          spatialReference:{{wkid:4326}}
        }},
        symbol: {{
          type:"simple-marker",
          color:[255,215,0,0.9],
          outline:{{color:[0,0,0,0.8],width:1.5}},
          size:10
        }},
        popupTemplate: {{
          title:"Sitio " + p.sitio,
          content:"<b>Rodal:</b> " + p.rodal +
                  "<br><b>Indv:</b> " + p.indv +
                  "<br><b>Estadio:</b> " + p.estado
        }}
      }}));
    }});
    map.add(layer);
  }});
</script></body></html>"""

    def _filtrar_y_cargar_tabla(self):
        """Filtra _datos_bd por el scope actual (total/rodal/subrodal) y rellena la tabla."""
        if not self._datos_bd:
            return
        tipo = self.combo_sup_tipo.currentIndex()
        filtro_rodal = None
        filtro_sub   = None
        if tipo in (1, 2) and self.combo_sup_valor.isVisible():
            idx = self.combo_sup_valor.currentIndex()
            if idx >= 0:
                data = self.combo_sup_valor.itemData(idx)
                if isinstance(data, dict):
                    filtro_rodal = data.get("rodal")
                    filtro_sub   = data.get("sub_rodal")

        def _sort_key(k):
            try:
                return (0, int(k))
            except (ValueError, TypeError):
                return (1, str(k))

        sitios = []
        for sitio_plano, d in sorted(self._datos_bd.items(), key=lambda x: _sort_key(x[0])):
            if filtro_rodal and str(d.get("rodal") or "").strip() != filtro_rodal:
                continue
            if filtro_sub and str(d.get("sub_rodal") or "").strip() != filtro_sub:
                continue
            sitios.append((sitio_plano, d))

        # Total disponible para capear N final en _recalcular
        self._n_disponibles = len(sitios)
        # Truncar al múltiplo de 5 más cercano hacia abajo (≤ NFILAS)
        n_cargar = min(len(sitios), NFILAS)
        n_cargar = (n_cargar // 5) * 5
        if n_cargar == 0:
            n_cargar = min(len(sitios), NFILAS)
        sitios = sitios[:n_cargar]

        self.tabla.blockSignals(True)
        for i in range(NFILAS):
            for c in range(4):
                self.tabla.setItem(i, c, QTableWidgetItem(""))
            item0 = self.tabla.item(i, 0)
            if item0:
                item0.setBackground(QColor("#f4f6f9"))
                item0.setForeground(QColor("#2c3e50"))
                item0.setToolTip("Escriba el numero de sitio para autocompletar desde BD")

        for i, (sitio_plano, d) in enumerate(sitios):
            if i >= NFILAS:
                break
            item0 = QTableWidgetItem(str(sitio_plano))
            item0.setBackground(QColor("#f4f6f9"))
            item0.setForeground(QColor("#2c3e50"))
            self.tabla.setItem(i, 0, item0)

            item1 = QTableWidgetItem(_fmt_rodal(d))
            item1.setForeground(QColor("#2c3e50"))
            item1.setFlags(item1.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(i, 1, item1)

            self.tabla.setItem(i, 2, QTableWidgetItem(str(d.get("cladodios") or "")))

            item3 = QTableWidgetItem(str(d.get("estado") or ""))
            item3.setForeground(QColor("#8e44ad"))
            item3.setFlags(item3.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tabla.setItem(i, 3, item3)

        self.tabla.blockSignals(False)
        self._actualizar_panel_coords()
        self._recalcular()

    def _actualizar_panel_coords(self):
        """Sincroniza la tabla de coordenadas con los sitios visibles."""
        self.tbl_coords.setRowCount(0)
        for i in range(NFILAS):
            item0 = self.tabla.item(i, 0)
            if not item0 or not item0.text().strip():
                continue
            sitio = item0.text().strip()
            d = self._datos_bd.get(sitio)
            if d is None:
                continue
            row = self.tbl_coords.rowCount()
            self.tbl_coords.insertRow(row)
            for col, val in enumerate([
                sitio, _fmt_rodal(d),
                str(d.get("coord_x") or "-"),
                str(d.get("coord_y") or "-"),
                str(d.get("altitud") or "-"),
            ]):
                itm = QTableWidgetItem(val)
                itm.setFlags(itm.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tbl_coords.setItem(row, col, itm)

    # -- Publico: recibir datos del estudio -----------------------------------
    def set_estudio(self, estudio_id: int, rodales: list, superficie_total):
        self._estudio_id   = estudio_id
        self._rodales_data = rodales
        self._sup_total    = superficie_total
        self._poblar_combo_sup()
        self._cargar_cache_bd()

    def _poblar_combo_sup(self):
        tipo = self.combo_sup_tipo.currentIndex()
        self.combo_sup_valor.blockSignals(True)
        self.combo_sup_valor.clear()

        if tipo == 0:
            self.combo_sup_valor.setVisible(False)
            sup = self._sup_total
            if sup:
                self.inp_sup.blockSignals(True)
                self.inp_sup.setText(str(sup))
                self.inp_sup.blockSignals(False)
                self._recalcular()

        elif tipo == 1:
            for r in self._rodales_data:
                nombre = r.get("nombre", "?")
                sup    = r.get("superficie") or 0
                self.combo_sup_valor.addItem(
                    f"{nombre}  ({sup} ha)",
                    userData={"sup": sup, "rodal": nombre},
                )
            self.combo_sup_valor.setVisible(bool(self._rodales_data))

        else:
            for r in self._rodales_data:
                for s in r.get("subrodales", []):
                    sn  = s.get("nombre", "?")
                    sup = s.get("superficie") or 0
                    rn  = r.get("nombre", "?")
                    self.combo_sup_valor.addItem(
                        f"{rn} > {sn}  ({sup} ha)",
                        userData={"sup": sup, "rodal": rn, "sub_rodal": sn},
                    )
            self.combo_sup_valor.setVisible(bool(self.combo_sup_valor.count()))

        self.combo_sup_valor.blockSignals(False)
        if tipo != 0:
            self._sup_desde_combo()

    def _actualizar_selector_sup(self):
        self._poblar_combo_sup()
        self._filtrar_y_cargar_tabla()

    def _sup_desde_combo(self):
        idx = self.combo_sup_valor.currentIndex()
        if idx >= 0 and self.combo_sup_valor.isVisible():
            data = self.combo_sup_valor.itemData(idx)
            sup = data.get("sup") if isinstance(data, dict) else data
            if sup is not None:
                self.inp_sup.blockSignals(True)
                self.inp_sup.setText(str(sup))
                self.inp_sup.blockSignals(False)
                self._recalcular()
        self._filtrar_y_cargar_tabla()

    # -- Cargar datos desde BD Especies --------------------------------------
    def _cargar_desde_bd(self):
        """Carga (o recarga) la cache y rellena la tabla segun scope actual."""
        if not self._estudio_id:
            return
        self._cargar_cache_bd()
        self._filtrar_y_cargar_tabla()
        self._auto_seleccionar_sitios()

    # -- Limpiar tabla --------------------------------------------------------
    def _limpiar(self):
        self.tabla.blockSignals(True)
        for i in range(NFILAS):
            for c in (1, 2, 3):
                self.tabla.setItem(i, c, QTableWidgetItem(""))
            item0 = QTableWidgetItem("")
            item0.setBackground(QColor("#f4f6f9"))
            item0.setForeground(QColor("#2c3e50"))
            self.tabla.setItem(i, 0, item0)
        self.tabla.blockSignals(False)
        self.tbl_coords.setRowCount(0)
        self._recalcular()

    # -- Calculo estadistico --------------------------------------------------
    def _recalcular(self):
        datos = []
        for i in range(NFILAS):
            item = self.tabla.item(i, 2)
            if item and item.text().strip():
                try:
                    datos.append(float(item.text().replace(",", "")))
                except ValueError:
                    pass

        m = len(datos)

        try:
            sup_ha = float(self.inp_sup.text().replace(",", ""))
        except Exception:
            sup_ha = None

        try:
            area_m2 = float(self.inp_area.text().replace(",", ""))
            if area_m2 <= 0:
                area_m2 = None
        except Exception:
            area_m2 = None

        self._set("m", str(m) if m > 0 else "-")
        self._set("sumatoria", f"{sum(datos):.0f}" if datos else "-")

        if m < 2:
            for k in ["media","desv","cv","n_calc","n_rec","N","n_corr","n_final","intensidad"]:
                self._set(k, "-")
            self.lbl_muestreada.setText("-")
            if HAS_MPL:
                self._draw_histogram([])
            return

        media  = sum(datos) / m
        s      = math.sqrt(sum((x - media) ** 2 for x in datos) / (m - 1))
        cv     = (s / media * 100) if media != 0 else 0

        n_calc = (T_95 ** 2 * cv ** 2) / (E_MAX ** 2)
        n_rec  = math.ceil(n_calc)

        N       = (sup_ha * 10_000 / area_m2) if (sup_ha and area_m2) else None
        n_corr  = ((N * n_calc) / (N + n_calc - 1)) if N else None
        n_final = math.ceil(n_corr) if n_corr is not None else None
        # n_final no puede superar el total de sitios disponibles para la especie
        if n_final is not None and self._n_disponibles > 0:
            n_final = min(n_final, self._n_disponibles)
        intens  = (n_final / N * 100) if (n_final and N) else None

        if n_final and area_m2:
            area_mues = n_final * area_m2 / 10_000
            self.lbl_muestreada.setText(f"{area_mues:.4f} ha")
        else:
            self.lbl_muestreada.setText("-")

        self._set("media",      f"{media:.2f}")
        self._set("desv",       f"{s:.2f}")
        self._set("cv",         f"{cv:.2f} %")
        self._set("n_calc",     f"{n_calc:.2f}")
        self._set("n_rec",      str(n_rec))
        self._set("N",          f"{N:.0f}" if N else "-")
        self._set("n_corr",     f"{n_corr:.6f}" if n_corr is not None else "-")
        self._set("n_final",    str(n_final) if n_final else "-")
        self._set("intensidad", f"{intens:.6f} %" if intens else "-")

        if HAS_MPL:
            self._draw_histogram(datos)

    # -- Histograma -----------------------------------------------------------
    def _draw_histogram(self, datos):
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.set_facecolor("#fafffe")
        if datos:
            n, bins, patches = ax.hist(
                datos, bins="auto",
                color="#1abc9c", edgecolor="white", linewidth=0.7,
            )
            for b_left, b_right, patch in zip(bins[:-1], bins[1:], patches):
                lbl = f"[{b_left:.0f}, {b_right:.0f}]"
                ax.text(
                    (b_left + b_right) / 2,
                    patch.get_height() + 0.05,
                    lbl, ha="center", va="bottom",
                    fontsize=7, color="#2c3e50",
                )
            ax.set_title("Histograma", fontsize=10, color="#2c3e50", pad=4)
            ax.set_xlabel("Individuos por sitio", fontsize=8)
            ax.set_ylabel("Frecuencia", fontsize=8)
            ax.tick_params(labelsize=8)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        else:
            ax.text(0.5, 0.5, "Sin datos aun", ha="center", va="center",
                    transform=ax.transAxes, color="#aaa", fontsize=10)
            ax.set_axis_off()
        self.canvas.draw()


# ---------------------------------------------------------------------------
class PantallaCalculadoraMuestreo(QWidget):
    """Vista principal: tabs solo para las especies del estudio abierto."""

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
        hdr.setStyleSheet("background:#1e2d3d; border-bottom:2px solid #27ae60;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(20, 0, 20, 0)
        self.lbl_titulo = QLabel("  Calculadora de Tamano de Muestra")
        self.lbl_titulo.setStyleSheet("font-size:17px; font-weight:bold; color:white;")
        hl.addWidget(self.lbl_titulo)
        hl.addStretch()
        lbl_sub = QLabel("Inventario forestal - Vegetacion de planta completa (sitios de 500 m2)")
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
            QTabBar::tab:selected { background:#27ae60; color:white; font-weight:bold; }
            QTabBar::tab:hover    { background:#2e4f6a; color:white; }
        """)

        self._placeholder = QWidget()
        ph_lay = QVBoxLayout(self._placeholder)
        ph_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_ph = QLabel("Abre un estudio para ver las calculadoras de premuestreo\nde las especies seleccionadas.")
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
            self.lbl_titulo.setText(f"  Calculadora de Tamano de Muestra - Estudio Tecnico {nombre}")
        sup_total    = estudio.get("superficie")
        especies_est_list = estudio.get("especies", [])
        especies_est = [e.get("nombre", "") for e in especies_est_list]
        rodales      = obtener_rodales_estudio(estudio_id)

        if estudio_id == self._estudio_id and self._tabs_activos:
            for calc in self._tabs_activos.values():
                calc.set_estudio(estudio_id, rodales, sup_total)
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
        # Mapa secundario por nombre cientifico: cubre casos donde el nombre comun difiere
        norm_cient_est = {
            _normalizar(e.get("cientifico", "")): e.get("nombre", "")
            for e in especies_est_list if e.get("cientifico")
        }

        for cfg in ESPECIES_CONFIG:
            nombre_key, cientifico, estadios, _ = cfg
            norm_key = _normalizar(nombre_key)
            if norm_key in norm_est:
                # Coincidencia por nombre comun (con acento-insensitive)
                nombre_real = norm_est[norm_key]
            elif _normalizar(cientifico) in norm_cient_est:
                # Coincidencia secundaria por nombre cientifico (ej. S. de drago vs S. de grado)
                nombre_real = norm_cient_est[_normalizar(cientifico)]
            else:
                continue

            if estadios == [None]:
                calc = CalculadoraWidget(nombre_real, cientifico)
                calc.set_estudio(estudio_id, rodales, sup_total)
                self.tabs.addTab(calc, nombre_real)
                self._tabs_activos[nombre_real] = calc
            else:
                sub_host = QWidget()
                sub_host.setStyleSheet("background:#f0f4f8;")
                sh_lay = QVBoxLayout(sub_host)
                sh_lay.setContentsMargins(0, 0, 0, 0)

                sub_tabs = QTabWidget()
                sub_tabs.setStyleSheet("""
                    QTabWidget::pane { border:none; background:#f0f4f8; }
                    QTabBar::tab {
                        background:#16a085; color:white;
                        padding:5px 12px;
                        border-top-left-radius:5px; border-top-right-radius:5px;
                        margin-right:2px; font-size:11px;
                    }
                    QTabBar::tab:selected { background:#1abc9c; font-weight:bold; }
                    QTabBar::tab:hover    { background:#148f77; }
                """)
                for estadio in estadios:
                    calc = CalculadoraWidget(nombre_real, cientifico, estadio=estadio)
                    calc.set_estudio(estudio_id, rodales, sup_total)
                    sub_tabs.addTab(calc, f"  {estadio}  ")
                    self._tabs_activos[f"{nombre_real}::{estadio}"] = calc

                sh_lay.addWidget(sub_tabs)
                self.tabs.addTab(sub_host, nombre_real)

        if self.tabs.count() == 0:
            self.tabs.addTab(self._placeholder, "- Sin especies coincidentes -")

        self.tabs.blockSignals(False)
