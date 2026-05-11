import json
import os
import tempfile
import zipfile

try:
    import geopandas as gpd
except ImportError:
    gpd = None
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from database import (
    actualizar_estilo_capa_gis,
    eliminar_capa_gis,
    guardar_capa_gis_estudio,
    obtener_capas_gis_estudio,
    obtener_datos_mapa_estudio,
    obtener_estadisticas_sitios,
)


PALETA_COLORES = [
    ("Azul Oceano", "#1F77B4"),
    ("Naranja Calido", "#FF7F0E"),
    ("Verde Bosque", "#2CA02C"),
    ("Rojo Tierra", "#D62728"),
    ("Turquesa", "#17BECF"),
    ("Magenta", "#E377C2"),
    ("Oliva", "#BCBD22"),
    ("Cafe", "#8C564B"),
    ("Azul Profundo", "#264653"),
    ("Arena", "#E9C46A"),
    ("Coral", "#F4A261"),
    ("Rojo Arcilla", "#E76F51"),
    ("Menta", "#43AA8B"),
    ("Violeta", "#6A4C93"),
    ("Gris Acero", "#577590"),
]

MAPA_COLORES = {nombre: valor for nombre, valor in PALETA_COLORES}
MAPA_COLORES_INV = {valor: nombre for nombre, valor in PALETA_COLORES}


def _extraer_zip_seguro(zip_ref, destino):
    destino_abs = os.path.abspath(destino)
    for info in zip_ref.infolist():
        ruta_destino = os.path.abspath(os.path.join(destino_abs, info.filename))
        if os.path.commonpath([destino_abs, ruta_destino]) != destino_abs:
            raise ValueError("El ZIP contiene rutas no seguras.")
    zip_ref.extractall(destino_abs)

PATRONES_RELLENO = [
    ("Sólido", "solid"),
    ("Diagonal ↘", "forward-diagonal"),
    ("Diagonal ↙", "backward-diagonal"),
    ("Horizontal", "horizontal"),
    ("Vertical", "vertical"),
    ("Cuadrícula", "cross"),
    ("Cuadrícula diagonal", "diagonal-cross"),
    ("Sin relleno", "none"),
]

ESTILOS_CONTORNO = [
    ("Sólido", "solid"),
    ("Guiones", "dash"),
    ("Puntos", "dot"),
    ("Guion-Punto", "dash-dot"),
]


class PantallaEstadisticasSitios(QWidget):
    def __init__(self, estudio_id=None):
        super().__init__()
        self.estudio_id = estudio_id
        self.transparencia_limites = 45
        self.capas_gis = []
        # Colores automáticos para rodales nuevos
        self._colores_auto = [
            "#FFD700", "#FF6B6B", "#4ECDC4", "#A8E6CF", "#FF8C00",
            "#C39BD3", "#76D7C4", "#F8C471", "#85C1E9", "#82E0AA",
        ]
        self.puntos_modo = "rodal"
        self.puntos_config = {
            "rodal": {},
            "fecha": {},
        }
        self._mapa_timer = QTimer(self)
        self._mapa_timer.setSingleShot(True)
        self._mapa_timer.setInterval(400)
        self._mapa_timer.timeout.connect(self.cargar_mapa)
        self._todos_los_sitios = []
        self.setStyleSheet("QWidget { background-color: #f7f9fb; color: #2c3e50; } QLabel { color: #2c3e50; }")

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        main_layout.addWidget(scroll)

        contenido = QWidget()
        contenido_layout = QVBoxLayout(contenido)
        contenido_layout.setContentsMargins(10, 8, 10, 8)
        contenido_layout.setSpacing(6)
        scroll.setWidget(contenido)

        # ── Barra de cabecera compacta ───────────────────────────────────────────
        header_bar = QFrame()
        header_bar.setFixedHeight(46)
        header_bar.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #0d2137, stop:0.5 #1a3c5e, stop:1 #0d2137);"
            " border-radius: 10px; }"
        )
        header_lay = QHBoxLayout(header_bar)
        header_lay.setContentsMargins(14, 0, 10, 0)
        header_lay.setSpacing(8)

        lbl_titulo = QLabel("🗺️  Resumen diario de Sitios")
        lbl_titulo.setStyleSheet(
            "QLabel { color: white; font-size: 14px; font-weight: bold;"
            " background: transparent; border: none; }"
        )
        header_lay.addWidget(lbl_titulo)
        header_lay.addStretch()

        _btn_style = (
            "QPushButton { background: rgba(255,255,255,0.12); color: white;"
            " border: 1px solid rgba(255,255,255,0.25); border-radius: 7px;"
            " padding: 5px 11px; font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(255,255,255,0.22); }"
            "QPushButton:checked { background: rgba(52,152,219,0.55); border-color: #3498db; }"
        )

        self.btn_toggle_config = QPushButton("🗺️ GIS")
        self.btn_toggle_config.setCheckable(True)
        self.btn_toggle_config.setChecked(False)
        self.btn_toggle_config.setStyleSheet(_btn_style)
        self.btn_toggle_config.clicked.connect(self.toggle_panel_config)
        header_lay.addWidget(self.btn_toggle_config)

        self.btn_toggle_resumen = QPushButton("📊 Resumen")
        self.btn_toggle_resumen.setCheckable(True)
        self.btn_toggle_resumen.setChecked(False)
        self.btn_toggle_resumen.setStyleSheet(_btn_style)
        self.btn_toggle_resumen.clicked.connect(self.toggle_panel_resumen)
        header_lay.addWidget(self.btn_toggle_resumen)

        self.btn_toggle_inconsistencias_hdr = QPushButton("⚠️ Incid.")
        self.btn_toggle_inconsistencias_hdr.setCheckable(True)
        self.btn_toggle_inconsistencias_hdr.setChecked(False)
        self.btn_toggle_inconsistencias_hdr.setStyleSheet(_btn_style)
        self.btn_toggle_inconsistencias_hdr.setVisible(False)
        self.btn_toggle_inconsistencias_hdr.clicked.connect(
            lambda checked: (
                self.inconsistencias_panel.setVisible(checked),
                self.btn_toggle_inconsistencias_hdr.setText(
                    "⚠️ Incid. ▼" if checked else "⚠️ Incid."
                )
            )
        )
        header_lay.addWidget(self.btn_toggle_inconsistencias_hdr)

        btn_hdr_actualizar = QPushButton("🔄 Actualizar")
        btn_hdr_actualizar.setStyleSheet(_btn_style)
        btn_hdr_actualizar.clicked.connect(self.cargar_datos)
        header_lay.addWidget(btn_hdr_actualizar)

        contenido_layout.addWidget(header_bar)

        self.config_panel = QFrame()
        self.config_panel.setStyleSheet(
            "QFrame { background: #f8fafc; border: 1.5px solid #cbd5e1;"
            " border-radius: 10px; }"
        )
        config_panel_layout = QVBoxLayout(self.config_panel)
        config_panel_layout.setContentsMargins(12, 10, 12, 10)
        config_panel_layout.setSpacing(10)

        acciones = QHBoxLayout()
        self.btn_predio = QPushButton("➕ Añadir Predio Total")
        self.btn_predio.setStyleSheet("QPushButton{background-color:#264653; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;} QPushButton:hover{background-color:#2d5260; border:1.5px solid #1abc9c;}")
        self.btn_predio.clicked.connect(lambda: self.agregar_capa_desde_archivo("predio_total"))
        acciones.addWidget(self.btn_predio)

        self.btn_rodales = QPushButton("➕ Añadir Rodales")
        self.btn_rodales.setStyleSheet("QPushButton{background-color:#2a9d8f; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;} QPushButton:hover{background-color:#32b5a5; border:1.5px solid #e0e0e0;}")
        self.btn_rodales.clicked.connect(lambda: self.agregar_capa_desde_archivo("rodales"))
        acciones.addWidget(self.btn_rodales)

        self.btn_subrodales = QPushButton("➕ Añadir Sub Rodales")
        self.btn_subrodales.setStyleSheet("QPushButton{background-color:#457b9d; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;} QPushButton:hover{background-color:#5290b3; border:1.5px solid #e0e0e0;}")
        self.btn_subrodales.clicked.connect(lambda: self.agregar_capa_desde_archivo("subrodales"))
        acciones.addWidget(self.btn_subrodales)

        acciones.addStretch()
        acciones.addWidget(QLabel("🫥 Transparencia límites"))
        self.slider_transparencia = QSlider(Qt.Orientation.Horizontal)
        self.slider_transparencia.setRange(0, 100)
        self.slider_transparencia.setValue(self.transparencia_limites)
        self.slider_transparencia.setFixedWidth(180)
        self.slider_transparencia.valueChanged.connect(self.actualizar_transparencia_limites)
        acciones.addWidget(self.slider_transparencia)

        self.lbl_transparencia = QLabel(f"{self.transparencia_limites}%")
        acciones.addWidget(self.lbl_transparencia)

        btn_actualizar = QPushButton("🔄 Actualizar")
        btn_actualizar.setStyleSheet("QPushButton{background-color:#2ecc71; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;} QPushButton:hover{background-color:#27ae60; border:1.5px solid #e0e0e0;}")
        btn_actualizar.clicked.connect(self.cargar_datos)
        acciones.addWidget(btn_actualizar)

        config_panel_layout.addLayout(acciones)

        self.capas_container = QWidget()
        self.capas_layout = QGridLayout(self.capas_container)
        self.capas_layout.setContentsMargins(0, 0, 0, 0)
        self.capas_layout.setHorizontalSpacing(10)
        self.capas_layout.setVerticalSpacing(10)
        self.capas_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.capas_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        config_panel_layout.addWidget(self.capas_container)

        # ── Panel de personalización de puntos ───────────────────────────
        self.btn_toggle_puntos = QPushButton("📍  Puntos de muestreo  ▲")
        self.btn_toggle_puntos.setCheckable(True)
        self.btn_toggle_puntos.setChecked(True)
        self.btn_toggle_puntos.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #4a2880, stop:1 #6d28d9); color: white; border-radius: 8px;"
            " padding: 9px 14px; font-size: 12px; font-weight: bold;"
            " border: none; text-align: left; }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #5c3096, stop:1 #7c3aed); }"
        )
        self.btn_toggle_puntos.clicked.connect(self._toggle_panel_puntos)
        config_panel_layout.addWidget(self.btn_toggle_puntos)

        puntos_modo_row = QHBoxLayout()
        puntos_modo_row.setContentsMargins(0, 0, 0, 0)
        puntos_modo_row.setSpacing(8)
        puntos_modo_row.addWidget(QLabel("Visualizar puntos por:"))
        self.combo_puntos_modo = QComboBox()
        self.combo_puntos_modo.addItem("Rodal", "rodal")
        self.combo_puntos_modo.addItem("Dia", "fecha")
        self.combo_puntos_modo.currentIndexChanged.connect(self._cambiar_modo_puntos)
        puntos_modo_row.addWidget(self.combo_puntos_modo)
        puntos_modo_row.addStretch()
        config_panel_layout.addLayout(puntos_modo_row)

        self.puntos_panel = QWidget()
        self.puntos_panel_layout = QGridLayout(self.puntos_panel)
        self.puntos_panel_layout.setContentsMargins(0, 0, 0, 0)
        self.puntos_panel_layout.setHorizontalSpacing(10)
        self.puntos_panel_layout.setVerticalSpacing(10)
        self.puntos_panel_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.puntos_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        config_panel_layout.addWidget(self.puntos_panel)

        contenido_layout.addWidget(self.config_panel)
        self.config_panel.setVisible(False)  # Colapsado por defecto

        self.resumen_panel = QWidget()
        resumen_panel_layout = QVBoxLayout(self.resumen_panel)
        resumen_panel_layout.setContentsMargins(0, 0, 0, 0)
        resumen_panel_layout.setSpacing(6)
        self.resumen_panel.setStyleSheet("background:#ffffff; border:1px solid #d8dee9; border-radius:12px;")

        # Fila superior con botón actualizar
        resumen_top = QHBoxLayout()
        resumen_top.setContentsMargins(12, 10, 12, 0)
        resumen_top.setSpacing(8)
        lbl_resumen_titulo = QLabel("Resumen")
        lbl_resumen_titulo.setStyleSheet("font-weight:bold; font-size:13px;")
        resumen_top.addWidget(lbl_resumen_titulo)
        resumen_top.addStretch()
        btn_actualizar_resumen = QPushButton("🔄 Actualizar")
        btn_actualizar_resumen.setToolTip("Recalcular el resumen desde la base de datos")
        btn_actualizar_resumen.setStyleSheet(
            "QPushButton{background-color:#2ecc71; color:white; border-radius:6px;"
            " padding:5px 12px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#27ae60; border:1.5px solid #e0e0e0;}"
        )
        btn_actualizar_resumen.clicked.connect(self.cargar_datos)
        resumen_top.addWidget(btn_actualizar_resumen)
        resumen_panel_layout.addLayout(resumen_top)

        self.resumen_row = QHBoxLayout()
        self.resumen_row.setContentsMargins(12, 6, 12, 12)
        self.resumen_row.setSpacing(10)
        resumen_panel_layout.addLayout(self.resumen_row)

        contenido_layout.addWidget(self.resumen_panel)
        self.resumen_panel.setVisible(False)  # Colapsado por defecto

        self.inconsistencias_panel = QWidget()
        inconsistencias_panel_layout = QHBoxLayout(self.inconsistencias_panel)
        inconsistencias_panel_layout.setContentsMargins(12, 12, 12, 12)
        inconsistencias_panel_layout.setSpacing(10)
        self.inconsistencias_panel.setStyleSheet("background:#fff7ed; border:1px solid #f5c2b5; border-radius:12px;")
        self.inconsistencias_panel.setVisible(False)

        self.inconsistencias_row = QHBoxLayout()
        self.inconsistencias_row.setContentsMargins(0, 0, 0, 0)
        self.inconsistencias_row.setSpacing(10)
        inconsistencias_panel_layout.addLayout(self.inconsistencias_row)

        contenido_layout.addWidget(self.inconsistencias_panel)
        self.inconsistencias_panel.setVisible(False)  # Colapsado por defecto ───────────────────────
        splitter = QSplitter()
        splitter.setOrientation(Qt.Orientation.Horizontal)
        splitter.setMinimumHeight(500)

        # ── Panel lateral de sitios capturados ───────────────────────────────
        sitios_outer = QWidget()
        sitios_outer.setMinimumWidth(190)
        sitios_outer.setMaximumWidth(290)
        sitios_outer_layout = QVBoxLayout(sitios_outer)
        sitios_outer_layout.setContentsMargins(0, 0, 6, 0)
        sitios_outer_layout.setSpacing(4)

        self.btn_toggle_sitios = QPushButton("📋  Sitios capturados  ▼")
        self.btn_toggle_sitios.setCheckable(True)
        self.btn_toggle_sitios.setChecked(True)
        self.btn_toggle_sitios.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #1e3a5f, stop:1 #2e5987); color: white; border-radius: 8px;"
            " padding: 9px 12px; font-size: 12px; font-weight: bold;"
            " border: none; text-align: left; }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #26496f, stop:1 #376999); }"
        )
        self.btn_toggle_sitios.clicked.connect(self._toggle_panel_sitios)
        sitios_outer_layout.addWidget(self.btn_toggle_sitios)

        self.sitios_panel_lateral = QFrame()
        self.sitios_panel_lateral.setStyleSheet(
            "QFrame { background: #ffffff; border: 1px solid #d0d9e3; border-radius: 8px; }"
        )
        sitios_frame_layout = QVBoxLayout(self.sitios_panel_lateral)
        sitios_frame_layout.setContentsMargins(6, 6, 6, 6)
        sitios_frame_layout.setSpacing(5)

        self.sitios_lbl_total = QLabel("0 sitios")
        self.sitios_lbl_total.setStyleSheet(
            "font-size:11px; color:#5f6c7b; padding:0 2px;"
        )
        sitios_frame_layout.addWidget(self.sitios_lbl_total)

        self.sitios_filtro = QLineEdit()
        self.sitios_filtro.setPlaceholderText("🔍 Buscar sitio...")
        self.sitios_filtro.setStyleSheet(
            "QLineEdit { border: 1px solid #c8d3dd; border-radius: 6px;"
            " padding: 5px 8px; background: #f8fbff; color: #2c3e50; font-size: 12px; }"
            "QLineEdit:focus { border: 1px solid #3498db; }"
        )
        self.sitios_filtro.textChanged.connect(self._filtrar_sitios)
        sitios_frame_layout.addWidget(self.sitios_filtro)

        self.sitios_lista = QListWidget()
        self.sitios_lista.setStyleSheet(
            "QListWidget { border: none; background: transparent; }"
            "QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #eef2f7;"
            "  color: #2c3e50; font-size: 11px; }"
            "QListWidget::item:hover { background: #eaf4fb; border-radius: 4px; }"
            "QListWidget::item:selected { background: #3498db; color: white; border-radius: 4px; }"
        )
        self.sitios_lista.itemClicked.connect(self._on_sitio_seleccionado)
        sitios_frame_layout.addWidget(self.sitios_lista)

        sitios_outer_layout.addWidget(self.sitios_panel_lateral)
        splitter.addWidget(sitios_outer)

        # ── Mapa ─────────────────────────────────────────────────────────────
        mapa_widget = QWidget()
        mapa_layout = QVBoxLayout(mapa_widget)
        mapa_layout.setContentsMargins(0, 0, 0, 0)
        mapa_layout.setSpacing(4)

        mapa_titulo = QLabel("📍 Mapa del estudio")
        mapa_titulo.setStyleSheet("font-size:16px; font-weight:bold;")
        mapa_layout.addWidget(mapa_titulo)

        self.web_view = QWebEngineView()
        self.web_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        mapa_layout.addWidget(self.web_view)
        splitter.addWidget(mapa_widget)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        contenido_layout.addWidget(splitter)

        self.cargar_datos()

    def set_estudio(self, estudio_id):
        self.estudio_id = estudio_id
        self.cargar_datos()

    def toggle_panel_config(self):
        visible = self.btn_toggle_config.isChecked()
        self.btn_toggle_config.setText("🗺️ GIS ▼" if visible else "🗺️ GIS")
        self.config_panel.setVisible(visible)

    def _toggle_panel_sitios(self):
        visible = self.btn_toggle_sitios.isChecked()
        arrow = "▼" if visible else "▲"
        self.btn_toggle_sitios.setText(f"📋  Sitios capturados  {arrow}")
        self.sitios_panel_lateral.setVisible(visible)

    def _poblar_lista_sitios(self, puntos):
        self._todos_los_sitios = list(puntos) if puntos else []
        self.sitios_lbl_total.setText(f"{len(self._todos_los_sitios)} sitio(s)")
        self._filtrar_sitios(self.sitios_filtro.text())

    def _filtrar_sitios(self, texto=""):
        self.sitios_lista.clear()
        texto = (texto or "").strip().lower()
        for pt in self._todos_los_sitios:
            sitio = str(pt.get("sitio") or "-")
            rodal = str(pt.get("rodal") or "-")
            fecha = str(pt.get("fecha") or "-")
            responsable = str(pt.get("responsable") or "-")
            linea1 = f"Rdl {rodal}  ·  Sitio {sitio}"
            linea2 = f"{fecha}  |  {responsable}"
            if texto and texto not in linea1.lower() and texto not in linea2.lower():
                continue
            item = QListWidgetItem(f"{linea1}\n{linea2}")
            item.setData(Qt.ItemDataRole.UserRole, pt)
            self.sitios_lista.addItem(item)

    def _on_sitio_seleccionado(self, item):
        pt = item.data(Qt.ItemDataRole.UserRole)
        if not pt:
            return
        lon = pt.get("coord_x")
        lat = pt.get("coord_y")
        if lon is None or lat is None:
            return
        titulo = json.dumps(f"Sitio {pt.get('sitio', '-')}")
        info = json.dumps(
            f"<b>Fecha:</b> {pt.get('fecha', '-')}<br>"
            f"<b>Rodal:</b> {pt.get('rodal', '-')}<br>"
            f"<b>Responsable:</b> {pt.get('responsable', '-')}<br>"
            f"<b>Coord:</b> {lat:.6f}, {lon:.6f}"
        )
        self.web_view.page().runJavaScript(
            f"if (typeof navegarASitio !== 'undefined') navegarASitio({lon}, {lat}, {titulo}, {info});"
        )

    def _toggle_panel_puntos(self):
        visible = self.btn_toggle_puntos.isChecked()
        arrow = "▼" if visible else "▲"
        self.btn_toggle_puntos.setText(f"📍  Puntos de muestreo  {arrow}")
        self.puntos_panel.setVisible(visible)

    def _config_puntos_actual(self):
        return self.puntos_config.setdefault(self.puntos_modo, {})

    def _cambiar_modo_puntos(self):
        self.puntos_modo = self.combo_puntos_modo.currentData() or "rodal"
        self.cargar_datos()

    def _construir_panel_puntos(self, claves):
        """Construye una tarjeta de estilo por cada rodal único."""
        while self.puntos_panel_layout.count():
            item = self.puntos_panel_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        config_actual = self._config_puntos_actual()
        etiqueta_modo = "Dia" if self.puntos_modo == "fecha" else "Rodal"

        if not claves:
            lbl = QLabel("No hay puntos de muestreo registrados.")
            lbl.setStyleSheet("padding:8px; color:#5f6c7b;")
            self.puntos_panel_layout.addWidget(lbl, 0, 0)
            return

        for i, rodal in enumerate(claves):
            if rodal not in config_actual:
                color_auto = self._colores_auto[i % len(self._colores_auto)]
                config_actual[rodal] = {"color": color_auto, "size": 5, "visible": True}
            config = config_actual[rodal]

            card = QFrame()
            card.setStyleSheet("background:#ffffff; border:1px solid #d8dee9; border-radius:12px;")
            card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(6)

            card_layout.addWidget(QLabel(f"📍 {etiqueta_modo} {rodal}"))

            # Visibilidad
            chk = QCheckBox("Visible")
            chk.setChecked(config["visible"])
            chk.toggled.connect(lambda checked, r=rodal: self._toggle_visibilidad_punto(r, checked))
            card_layout.addWidget(chk)

            # Color
            card_layout.addWidget(QLabel("🎨 Color"))
            color_row = QHBoxLayout()
            color_combo = QComboBox()
            for nombre_c, color_c in PALETA_COLORES:
                color_combo.addItem(nombre_c, color_c)
            color_combo.setCurrentText(MAPA_COLORES_INV.get(config["color"], PALETA_COLORES[0][0]))
            color_combo.currentIndexChanged.connect(
                lambda _, r=rodal, combo=color_combo: self._cambiar_color_punto(r, combo.currentData())
            )
            color_row.addWidget(color_combo)

            btn_custom_c = QPushButton("🎯")
            btn_custom_c.setFixedWidth(32)
            btn_custom_c.setToolTip("Color personalizado")
            btn_custom_c.clicked.connect(lambda _, r=rodal: self._elegir_color_punto(r))
            color_row.addWidget(btn_custom_c)

            preview_c = QLabel()
            preview_c.setFixedSize(24, 24)
            preview_c.setStyleSheet(
                f"background-color:{config['color']}; border:1px solid #888; border-radius:12px;"
            )
            color_row.addWidget(preview_c)
            card_layout.addLayout(color_row)

            # Tamaño
            card_layout.addWidget(QLabel("📏 Tamaño (px)"))
            size_spin = QSpinBox()
            size_spin.setRange(4, 28)
            size_spin.setValue(config["size"])
            size_spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            size_spin.valueChanged.connect(lambda val, r=rodal: self._cambiar_tamano_punto(r, val))
            card_layout.addWidget(size_spin)

            fila_grid = i // 4
            col_grid  = i % 4
            self.puntos_panel_layout.addWidget(card, fila_grid, col_grid)

    def _cambiar_color_punto(self, rodal, color_hex):
        config_actual = self._config_puntos_actual()
        config_actual.setdefault(rodal, {})["color"] = color_hex
        self._construir_panel_puntos(list(config_actual.keys()))
        self.cargar_mapa()

    def _elegir_color_punto(self, rodal):
        etiqueta_modo = "Dia" if self.puntos_modo == "fecha" else "Rodal"
        color = QColorDialog.getColor(parent=self, title=f"Color para {etiqueta_modo} {rodal}")
        if color.isValid():
            self._cambiar_color_punto(rodal, color.name())

    def _cambiar_tamano_punto(self, rodal, size):
        self._config_puntos_actual().setdefault(rodal, {})["size"] = size
        self._mapa_timer.start(400)

    def _toggle_visibilidad_punto(self, rodal, visible):
        self._config_puntos_actual().setdefault(rodal, {})["visible"] = visible
        self.cargar_mapa()

    def actualizar_transparencia_limites(self, valor):
        self.transparencia_limites = valor
        self.lbl_transparencia.setText(f"{valor}%")
        self.cargar_mapa()

    def revisar_superficie_predio(self):
        if gpd is None:
            return []
        predio_capa = None
        rodales = []
        for capa in self.capas_gis:
            if capa["categoria"] == "predio_total":
                predio_capa = capa
            elif capa["categoria"] in {"rodales", "subrodales"}:
                rodales.append(capa)

        if not predio_capa or not rodales:
            return []

        try:
            predio_gdf = gpd.GeoDataFrame.from_features(predio_capa["geojson"]["features"])
            predio_gdf = predio_gdf.set_crs(epsg=4326, allow_override=True).to_crs(epsg=3857)
            predio_union = predio_gdf.unary_union
        except Exception:
            return []

        alertas = []
        for capa in rodales:
            try:
                rodal_gdf = gpd.GeoDataFrame.from_features(capa["geojson"]["features"])
                rodal_gdf = rodal_gdf.set_crs(epsg=4326, allow_override=True).to_crs(epsg=3857)
                for _, fila in rodal_gdf.iterrows():
                    geom = fila.geometry
                    if geom is None:
                        continue
                    if not geom.within(predio_union):
                        fuera = geom.difference(predio_union)
                        if not fuera.is_empty:
                            area_m2 = float(fuera.area)
                            alertas.append({
                                "nombre": capa["nombre"],
                                "categoria": capa["categoria"],
                                "area_m2": area_m2,
                                "area_ha": area_m2 / 10000.0,
                            })
            except Exception:
                continue

        return alertas

    def agregar_capa_desde_archivo(self, categoria):
        if not self.estudio_id:
            QMessageBox.warning(self, "Estudio requerido", "Abre un estudio antes de añadir capas.")
            return
        if gpd is None:
            QMessageBox.warning(
                self,
                "Dependencia faltante",
                "No se puede cargar GIS porque falta geopandas. Instala las dependencias con requirements.txt."
            )
            return

        archivo, _ = QFileDialog.getOpenFileName(
            self,
            "Selecciona archivo GIS",
            "",
            "Archivos GIS (*.shp *.zip *.kml *.kmz *.gpkg *.gpk *.gpx)"
        )
        if not archivo:
            return

        try:
            gdf = self.leer_archivo_gis(archivo)
            if gdf.empty:
                QMessageBox.warning(self, "Archivo vacío", "El archivo seleccionado no contiene geometrías.")
                return

            if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
                gdf = gdf.to_crs(epsg=4326)

            geometry_type = self.detectar_tipo_geometria(gdf)
            geojson = json.loads(gdf.to_json())
            fill_color, outline_color = self.estilo_inicial_categoria(categoria)
            nombre = os.path.splitext(os.path.basename(archivo))[0]

            guardar_capa_gis_estudio(
                self.estudio_id,
                categoria,
                nombre,
                archivo,
                geojson,
                geometry_type,
                fill_color,
                outline_color,
                opacity=55 if categoria == "predio_total" else 45,
                line_width=2.0,
            )
            self.cargar_datos()
        except Exception as e:
            QMessageBox.warning(self, "Error GIS", f"No se pudo cargar la capa:\n{e}")

    def leer_archivo_gis(self, archivo):
        extension = os.path.splitext(archivo)[1].lower()

        if extension == ".zip":
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(archivo, "r") as zip_ref:
                    _extraer_zip_seguro(zip_ref, tmpdir)
                shp = None
                for root, _, files in os.walk(tmpdir):
                    for file in files:
                        if file.lower().endswith(".shp"):
                            shp = os.path.join(root, file)
                            break
                    if shp:
                        break
                if not shp:
                    raise ValueError("No se encontró un archivo .shp dentro del ZIP.")
                return gpd.read_file(shp)

        if extension == ".kmz":
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(archivo, "r") as zip_ref:
                    _extraer_zip_seguro(zip_ref, tmpdir)
                kml = None
                for root, _, files in os.walk(tmpdir):
                    for file in files:
                        if file.lower().endswith(".kml"):
                            kml = os.path.join(root, file)
                            break
                    if kml:
                        break
                if not kml:
                    raise ValueError("No se encontró un archivo .kml dentro del KMZ.")
                return gpd.read_file(kml)

        if extension == ".gpx":
            for layer in ["tracks", "routes", "track_points", "waypoints"]:
                try:
                    gdf = gpd.read_file(archivo, layer=layer)
                    if not gdf.empty:
                        return gdf
                except Exception:
                    continue
            raise ValueError("No se pudo leer ninguna capa válida del GPX.")

        return gpd.read_file(archivo)

    def detectar_tipo_geometria(self, gdf):
        tipos = [geom.geom_type for geom in gdf.geometry if geom is not None]
        if not tipos:
            return "polygon"
        tipo = tipos[0].lower()
        if "polygon" in tipo:
            return "polygon"
        if "line" in tipo:
            return "polyline"
        return "point"

    def estilo_inicial_categoria(self, categoria):
        if categoria == "predio_total":
            return "#E9C46A", "#264653"
        if categoria == "rodales":
            return "#43AA8B", "#1D3557"
        return "#A8DADC", "#457B9D"

    def cargar_datos(self):
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id) if self.estudio_id else []
        self.renderizar_controles_capas()

        datos_mapa = obtener_datos_mapa_estudio(self.estudio_id) if self.estudio_id else {"puntos": []}
        campo_puntos = "fecha" if self.puntos_modo == "fecha" else "rodal"
        grupos_puntos = list(dict.fromkeys(
            p.get(campo_puntos) for p in datos_mapa.get("puntos", []) if p.get(campo_puntos)
        ))
        self._construir_panel_puntos(grupos_puntos)
        self._poblar_lista_sitios(datos_mapa.get("puntos", []))

        try:
            datos = obtener_estadisticas_sitios(self.estudio_id) if self.estudio_id else []
            if not datos:
                self.renderizar_resumen(0, 0)
                self.renderizar_inconsistencias([])
                self.cargar_mapa()
                return

            sitios_por_dia = {}
            for registro in datos:
                fecha = registro[0] or "-"
                sitios_por_dia[fecha] = sitios_por_dia.get(fecha, 0) + (registro[3] or 0)

            total_sitios = 0
            total_dias = len({d[0] for d in datos})
            for registro in datos:
                total_sitios += registro[3] or 0

            alertas = self.revisar_superficie_predio()
            if alertas:
                self.renderizar_inconsistencias(alertas)
            else:
                self.renderizar_inconsistencias([])

            self.renderizar_resumen(total_sitios, total_dias)
            self.cargar_mapa()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo cargar las estadísticas:\n{e}")
            self.renderizar_inconsistencias([])
            self.renderizar_resumen(0, 0)

    def renderizar_controles_capas(self):
        while self.capas_layout.count():
            item = self.capas_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not self.capas_gis:
            aviso = QLabel("No hay capas GIS adicionales guardadas para este estudio.")
            aviso.setStyleSheet("padding:10px; color:#5f6c7b;")
            self.capas_layout.addWidget(aviso, 0, 0)
            return

        for index, capa in enumerate(self.capas_gis):
            card = QFrame()
            card.setStyleSheet("background:#ffffff; border:1px solid #d8dee9; border-radius:12px;")
            card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(6)

            categoria_label = QLabel(f"📁 {capa['categoria'].replace('_', ' ').title()}")
            categoria_label.setStyleSheet("font-weight:bold;")
            card_layout.addWidget(categoria_label)

            nombre_label = QLabel(capa["nombre"])
            nombre_label.setWordWrap(True)
            card_layout.addWidget(nombre_label)

            # --- Color de relleno ---
            card_layout.addWidget(QLabel("🎨 Color de relleno"))
            fill_row = QHBoxLayout()
            fill_combo = QComboBox()
            for nombre, color in PALETA_COLORES:
                fill_combo.addItem(nombre, color)
            fill_combo.setCurrentText(MAPA_COLORES_INV.get(capa["fill_color"], PALETA_COLORES[0][0]))
            fill_combo.currentIndexChanged.connect(lambda _, capa_id=capa["id"], combo=fill_combo: self.cambiar_color_relleno(capa_id, combo))
            fill_row.addWidget(fill_combo)

            btn_fill_custom = QPushButton("🎯")
            btn_fill_custom.setFixedWidth(32)
            btn_fill_custom.setToolTip("Color personalizado de relleno")
            btn_fill_custom.clicked.connect(lambda _, capa_id=capa["id"]: self.elegir_color_personalizado(capa_id, "fill"))
            fill_row.addWidget(btn_fill_custom)

            fill_preview = QLabel()
            fill_preview.setFixedSize(24, 24)
            fill_preview.setStyleSheet(f"background-color:{capa['fill_color']}; border:1px solid #888; border-radius:4px;")
            fill_row.addWidget(fill_preview)
            card_layout.addLayout(fill_row)

            # --- Patrón de relleno ---
            card_layout.addWidget(QLabel("🔳 Patrón de relleno"))
            pattern_combo = QComboBox()
            for nombre_pat, valor_pat in PATRONES_RELLENO:
                pattern_combo.addItem(nombre_pat, valor_pat)
            current_pattern = capa.get("fill_pattern", "solid")
            for i, (_, v) in enumerate(PATRONES_RELLENO):
                if v == current_pattern:
                    pattern_combo.setCurrentIndex(i)
                    break
            pattern_combo.currentIndexChanged.connect(lambda _, capa_id=capa["id"], combo=pattern_combo: self.cambiar_patron_relleno(capa_id, combo))
            card_layout.addWidget(pattern_combo)

            # --- Color de contorno ---
            card_layout.addWidget(QLabel("🖊️ Color de contorno"))
            outline_row = QHBoxLayout()
            outline_combo = QComboBox()
            for nombre, color in PALETA_COLORES:
                outline_combo.addItem(nombre, color)
            outline_combo.setCurrentText(MAPA_COLORES_INV.get(capa["outline_color"], PALETA_COLORES[1][0]))
            outline_combo.currentIndexChanged.connect(lambda _, capa_id=capa["id"], combo=outline_combo: self.cambiar_color_contorno(capa_id, combo))
            outline_row.addWidget(outline_combo)

            btn_outline_custom = QPushButton("🎯")
            btn_outline_custom.setFixedWidth(32)
            btn_outline_custom.setToolTip("Color personalizado de contorno")
            btn_outline_custom.clicked.connect(lambda _, capa_id=capa["id"]: self.elegir_color_personalizado(capa_id, "outline"))
            outline_row.addWidget(btn_outline_custom)

            outline_preview = QLabel()
            outline_preview.setFixedSize(24, 24)
            outline_preview.setStyleSheet(f"background-color:{capa['outline_color']}; border:1px solid #888; border-radius:4px;")
            outline_row.addWidget(outline_preview)
            card_layout.addLayout(outline_row)

            # --- Estilo de contorno ---
            card_layout.addWidget(QLabel("〰️ Estilo de contorno"))
            outline_style_combo = QComboBox()
            for nombre_est, valor_est in ESTILOS_CONTORNO:
                outline_style_combo.addItem(nombre_est, valor_est)
            current_outline_style = capa.get("outline_style", "solid")
            for i, (_, v) in enumerate(ESTILOS_CONTORNO):
                if v == current_outline_style:
                    outline_style_combo.setCurrentIndex(i)
                    break
            outline_style_combo.currentIndexChanged.connect(lambda _, capa_id=capa["id"], combo=outline_style_combo: self.cambiar_estilo_contorno(capa_id, combo))
            card_layout.addWidget(outline_style_combo)

            # --- Grosor de contorno ---
            card_layout.addWidget(QLabel("📏 Grosor de contorno"))
            width_spin = QDoubleSpinBox()
            width_spin.setRange(0.5, 10.0)
            width_spin.setSingleStep(0.5)
            width_spin.setValue(float(capa.get("line_width") or 2.0))
            width_spin.valueChanged.connect(lambda valor, capa_id=capa["id"]: self.cambiar_grosor_contorno(capa_id, valor))
            card_layout.addWidget(width_spin)

            # --- Transparencia ---
            opacity_slider = QSlider(Qt.Orientation.Horizontal)
            opacity_slider.setRange(0, 100)
            opacity_slider.setValue(int(capa.get("opacity", 45)))
            opacity_slider.valueChanged.connect(lambda valor, capa_id=capa["id"]: self.cambiar_opacidad_capa(capa_id, valor))
            card_layout.addWidget(QLabel("🫥 Transparencia"))
            card_layout.addWidget(opacity_slider)

            btn_eliminar = QPushButton("🗑️ Quitar capa")
            btn_eliminar.setStyleSheet("QPushButton{background-color:#c0392b; color:white; border-radius:8px; padding:8px; border:1.5px solid transparent;} QPushButton:hover{background-color:#a93226; border:1.5px solid #e0e0e0;}")
            btn_eliminar.clicked.connect(lambda _, capa_id=capa["id"]: self.eliminar_capa(capa_id))
            card_layout.addWidget(btn_eliminar)

            fila = index // 4
            columna = index % 4
            self.capas_layout.addWidget(card, fila, columna)

    def renderizar_resumen(self, total_sitios, total_dias):
        while self.resumen_row.count():
            item = self.resumen_row.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        info = [
            ("Total sitios", str(total_sitios)),
            ("Días de trabajo", str(total_dias)),
        ]

        for titulo, valor in info:
            card = QFrame()
            card.setStyleSheet("background:#eef2ff; border:1px solid #c7d2fe; border-radius:12px;")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(4)
            card_layout.addWidget(QLabel(titulo))
            valor_label = QLabel(valor)
            valor_label.setStyleSheet("font-size:16px; font-weight:bold;")
            card_layout.addWidget(valor_label)
            self.resumen_row.addWidget(card)

        self.resumen_row.addStretch()

    def renderizar_inconsistencias(self, alertas):
        while self.inconsistencias_row.count():
            item = self.inconsistencias_row.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not alertas:
            self.btn_toggle_inconsistencias_hdr.setVisible(False)
            self.inconsistencias_panel.setVisible(False)
            return

        self.btn_toggle_inconsistencias_hdr.setVisible(True)
        self.inconsistencias_panel.setVisible(self.btn_toggle_inconsistencias_hdr.isChecked())

        for alerta in alertas:
            card = QFrame()
            card.setStyleSheet("background:#fff1f0; border:1px solid #f8d7da; border-radius:12px;")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 12, 12, 12)
            card_layout.setSpacing(4)
            card_layout.addWidget(QLabel(f"{alerta['categoria'].title()}: {alerta['nombre']}"))
            detail = QLabel(
                f"Área fuera del predio: {alerta['area_m2']:.2f} m² / {alerta['area_ha']:.4f} ha"
            )
            detail.setWordWrap(True)
            card_layout.addWidget(detail)
            self.inconsistencias_row.addWidget(card)

        self.inconsistencias_row.addStretch()

    def toggle_panel_resumen(self):
        visible = self.btn_toggle_resumen.isChecked()
        self.btn_toggle_resumen.setText("📊 Resumen ▼" if visible else "📊 Resumen")
        self.resumen_panel.setVisible(visible)

    def toggle_panel_inconsistencias(self):
        pass  # Gestionado desde btn_toggle_inconsistencias_hdr

    def cambiar_color_relleno(self, capa_id, combo):
        actualizar_estilo_capa_gis(capa_id, fill_color=combo.currentData())
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self.cargar_mapa()

    def cambiar_color_contorno(self, capa_id, combo):
        actualizar_estilo_capa_gis(capa_id, outline_color=combo.currentData())
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self.cargar_mapa()

    def cambiar_patron_relleno(self, capa_id, combo):
        actualizar_estilo_capa_gis(capa_id, fill_pattern=combo.currentData())
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self.cargar_mapa()

    def cambiar_estilo_contorno(self, capa_id, combo):
        actualizar_estilo_capa_gis(capa_id, outline_style=combo.currentData())
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self.cargar_mapa()

    def cambiar_grosor_contorno(self, capa_id, valor):
        actualizar_estilo_capa_gis(capa_id, line_width=valor)
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self._mapa_timer.start(400)

    def elegir_color_personalizado(self, capa_id, tipo):
        color = QColorDialog.getColor(parent=self, title="Seleccionar color personalizado")
        if color.isValid():
            hex_color = color.name()
            if tipo == "fill":
                actualizar_estilo_capa_gis(capa_id, fill_color=hex_color)
            else:
                actualizar_estilo_capa_gis(capa_id, outline_color=hex_color)
            self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
            self.renderizar_controles_capas()
            self.cargar_mapa()

    def cambiar_opacidad_capa(self, capa_id, valor):
        actualizar_estilo_capa_gis(capa_id, opacity=valor)
        self.capas_gis = obtener_capas_gis_estudio(self.estudio_id)
        self.cargar_mapa()

    def eliminar_capa(self, capa_id):
        confirm = QMessageBox.question(
            self,
            "Eliminar capa",
            "¿Deseas eliminar esta capa del estudio?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        eliminar_capa_gis(capa_id)
        self.cargar_datos()

    def cargar_mapa(self):
        if not self.estudio_id:
            self.web_view.setHtml("<html><body><h2>No hay estudio seleccionado.</h2></body></html>")
            return

        datos = obtener_datos_mapa_estudio(self.estudio_id)
        html = self.construir_html_mapa(datos, self.capas_gis)
        self.web_view.setHtml(html, QUrl("https://js.arcgis.com/4.26/"))

    def construir_html_mapa(self, datos, capas):
        payload = {
            "puntos": datos.get("puntos", []),
            "limites": datos.get("limites", {}),
            "transparencia_limites": self.transparencia_limites / 100.0,
            "capas": capas,
            "puntos_modo": self.puntos_modo,
            "puntos_config": self._config_puntos_actual(),
        }
        json_data = json.dumps(payload, ensure_ascii=False)
        html_template = """<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Mapa del estudio</title>
  <style>
    html, body, #viewDiv {
      height: 100%;
      width: 100%;
      margin: 0;
      padding: 0;
      font-family: Arial, sans-serif;
    }
  </style>
  <link rel="stylesheet" href="https://js.arcgis.com/4.26/esri/themes/light/main.css" />
  <script src="https://js.arcgis.com/4.26/"></script>
</head>
<body>
  <div id="viewDiv"></div>
  <script>
    const datos = JSON.parse(`{{JSON_DATA}}`);
    const puntos = datos.puntos || [];
    const limites = datos.limites || {};
    const capas = datos.capas || [];
    const transparenciaLimites = datos.transparencia_limites ?? 0.45;
    const puntosModo = datos.puntos_modo || "rodal";
    const puntosConfig = datos.puntos_config || {};
    const puntosDefecto = { color: "#FFD700", size: 12, visible: true };

    require([
      "esri/Map",
      "esri/views/MapView",
      "esri/Graphic",
      "esri/layers/GraphicsLayer",
      "esri/layers/GeoJSONLayer",
      "esri/geometry/Extent",
      "esri/geometry/Polygon",
      "esri/renderers/SimpleRenderer",
      "esri/symbols/SimpleFillSymbol",
      "esri/symbols/SimpleLineSymbol",
      "esri/symbols/SimpleMarkerSymbol",
      "esri/Color",
      "esri/widgets/Compass"
    ], function(Map, MapView, Graphic, GraphicsLayer, GeoJSONLayer, Extent, Polygon, SimpleRenderer, SimpleFillSymbol, SimpleLineSymbol, SimpleMarkerSymbol, Color, Compass) {
      const map = new Map({ basemap: "satellite" });
      const view = new MapView({
        container: "viewDiv",
        map: map,
        center: puntos.length ? [puntos[0].coord_x, puntos[0].coord_y] : [-101, 24],
        zoom: 12,
        constraints: { snapToZoom: false }
      });
      window._esriView = view;

      const selectionLayer = new GraphicsLayer();
      const puntosLayer = new GraphicsLayer();
      const limitesLayer = new GraphicsLayer();

      puntos.forEach(item => {
        const grupoPunto = puntosModo === "fecha" ? item.fecha : item.rodal;
        const cfg = Object.assign({}, puntosDefecto, puntosConfig[grupoPunto] || {});
        if (!cfg.visible) return;
        const graphic = new Graphic({
          geometry: {
            type: "point",
            longitude: item.coord_x,
            latitude: item.coord_y,
            spatialReference: { wkid: 4326 }
          },
          symbol: new SimpleMarkerSymbol({
            color: new Color(cfg.color),
            outline: { color: new Color([0, 0, 0, 0.8]), width: 1.5 },
            size: cfg.size
          }),
          popupTemplate: {
            title: "Sitio {sitio}",
            content: [{ type: "text", text: "<b>Fecha:</b> {fecha}<br><b>Rodal:</b> {rodal}<br><b>Responsable:</b> {responsable}" }]
          },
          attributes: {
            sitio: item.sitio || "Sin nombre",
            fecha: item.fecha || "-",
            rodal: item.rodal || "-",
            responsable: item.responsable || "-"
          }
        });
        puntosLayer.add(graphic);
      });

      if (limites.norte !== null && limites.sur !== null && limites.este !== null && limites.oeste !== null) {
        const polygon = new Polygon({
          rings: [[
            [limites.oeste, limites.sur],
            [limites.este, limites.sur],
            [limites.este, limites.norte],
            [limites.oeste, limites.norte],
            [limites.oeste, limites.sur]
          ]],
          spatialReference: { wkid: 4326 }
        });

        limitesLayer.add(new Graphic({
          geometry: polygon,
          symbol: new SimpleFillSymbol({
            color: new Color([52, 152, 219, transparenciaLimites]),
            outline: new SimpleLineSymbol({
              color: new Color([41, 128, 185, 0.95]),
              width: 2
            })
          }),
          popupTemplate: {
            title: "Límites de coordenadas",
            content: "Norte: " + limites.norte + "<br>Sur: " + limites.sur + "<br>Este: " + limites.este + "<br>Oeste: " + limites.oeste
          }
        }));
      }

      map.add(limitesLayer);

      capas.forEach(capa => {
        const blob = new Blob([JSON.stringify(capa.geojson || {})], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        let renderer = null;
        const opacity = (capa.opacity ?? 45) / 100.0;
        const fillColor = capa.fill_color || "#4E79A7";
        const outlineColor = capa.outline_color || "#2F3E46";
        const fillPattern = capa.fill_pattern || "solid";
        const outlineStyle = capa.outline_style || "solid";
        const lineWidth = capa.line_width || 2;

        if (capa.geometry_type === "polygon") {
          renderer = new SimpleRenderer({
            symbol: new SimpleFillSymbol({
              color: fillColor,
              style: fillPattern,
              outline: new SimpleLineSymbol({
                color: outlineColor,
                width: lineWidth,
                style: outlineStyle
              })
            })
          });
        } else if (capa.geometry_type === "polyline") {
          renderer = new SimpleRenderer({
            symbol: new SimpleLineSymbol({
              color: outlineColor,
              width: lineWidth,
              style: outlineStyle
            })
          });
        } else {
          renderer = new SimpleRenderer({
            symbol: new SimpleMarkerSymbol({
              color: fillColor,
              outline: { color: outlineColor, width: 1.5, style: outlineStyle },
              size: 10
            })
          });
        }

        const layer = new GeoJSONLayer({
          url: url,
          title: capa.nombre,
          opacity: opacity,
          renderer: renderer
        });
        map.add(layer);
      });

      map.add(puntosLayer);
      map.add(selectionLayer);

      // Brújula: al hacer clic restablece la orientación al norte
      const compass = new Compass({ view: view });
      view.ui.add(compass, "top-left");

      // Función global para navegar a un sitio seleccionado desde Python
      window.navegarASitio = function(lon, lat, titulo, info) {
        selectionLayer.removeAll();
        selectionLayer.add(new Graphic({
          geometry: { type: "point", longitude: lon, latitude: lat, spatialReference: { wkid: 4326 } },
          symbol: new SimpleMarkerSymbol({
            color: new Color([255, 235, 59, 0.30]),
            outline: { color: new Color([255, 140, 0, 1.0]), width: 3 },
            size: 22
          })
        }));
        view.goTo({ center: [lon, lat], zoom: 17 });
        view.popup.open({
          title: titulo,
          content: info,
          location: { type: "point", longitude: lon, latitude: lat }
        });
      };

      if (limites.norte !== null && limites.sur !== null && limites.este !== null && limites.oeste !== null) {
        view.extent = new Extent({
          xmin: limites.oeste,
          ymin: limites.sur,
          xmax: limites.este,
          ymax: limites.norte,
          spatialReference: { wkid: 4326 }
        }).expand(1.15);
      } else if (puntos.length) {
        const xs = puntos.map(p => p.coord_x);
        const ys = puntos.map(p => p.coord_y);
        view.extent = new Extent({
          xmin: Math.min(...xs) - 0.01,
          ymin: Math.min(...ys) - 0.01,
          xmax: Math.max(...xs) + 0.01,
          ymax: Math.max(...ys) + 0.01,
          spatialReference: { wkid: 4326 }
        });
      }
    });
  </script>
</body>
</html>"""
        return html_template.replace("{{JSON_DATA}}", json_data)
