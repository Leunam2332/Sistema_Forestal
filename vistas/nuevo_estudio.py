from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QLineEdit,
    QPushButton, QSpinBox, QFileDialog,
    QHBoxLayout, QListWidget, QComboBox,
    QScrollArea, QFrame, QMessageBox, QApplication
)
from PyQt6.QtCore import Qt, QUrl, QEvent
from PyQt6.QtWebEngineWidgets import QWebEngineView
try:
    import folium
except ImportError:
    folium = None
import tempfile
import os
import logging

from functools import partial
try:
    import geopandas as gpd
except ImportError:
    gpd = None
from database import guardar_estudio
from utils_archivos import nombre_seguro

logger = logging.getLogger(__name__)


class PantallaNuevoEstudio(QWidget):
    def __init__(self, cambiar_vista):
        super().__init__()

        self.cambiar_vista = cambiar_vista
        self.id_estudio = None
        self.ruta_proyecto_base = None

        self.lista_especies = {
            "Candelilla": "Euphorbia antisyphilitica",
            "Cortadillo": "Nolina cespitifera",
            "Gobernadora": "Larrea tridentata",
            "Hojasén": "Flourensia cernua",
            "Lechuguilla": "Agave lechuguilla",
            "Maguey áspero": "Agave asperrima",
            "Maguey liso": "Agave salmiana",
            "Mariola": "Parthenium incanum",
            "Nopal rastrero": "Opuntia rastrera",
            "Oregano": "Lippia graveolens",
            "Pino piñonero": "Pinus cembroides",
            "S. de grado": "Jatropha dioica",
            "Sotol": "Dasylirion cedrosanum",
        }
        self.todas_especies = sorted(self.lista_especies.keys())
        self.especies_seleccionadas = []
        self.rodales_data = []
        self.subrodales_data = {}
        self.labels_error_rodal = {}

        # ─────────────────────────────────────────────────────────────
        # OUTER layout: header  ·  body (scroll)  ·  bottom bar
        # ─────────────────────────────────────────────────────────────
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Header ──────────────────────────────────────────────────
        header = QFrame()
        header.setFixedHeight(56)
        header.setStyleSheet("background:#1e2d3d; border-bottom:2px solid #1abc9c;")
        hdr = QHBoxLayout(header)
        hdr.setContentsMargins(20, 0, 20, 0)
        lbl_titulo = QLabel("🌲  Nuevo Estudio Forestal")
        lbl_titulo.setStyleSheet("font-size:17px; font-weight:bold; color:white;")
        hdr.addWidget(lbl_titulo)
        hdr.addStretch()

        # Progress chips
        self._chip_nombre = self._progreso_chip("Nombre")
        self._chip_sup    = self._progreso_chip("Superficie")
        self._chip_ubic   = self._progreso_chip("Ubicación")
        self._chip_esp    = self._progreso_chip("Especies")
        for c in (self._chip_nombre, self._chip_sup, self._chip_ubic, self._chip_esp):
            hdr.addWidget(c)
        outer.addWidget(header)

        # ── Body (2 columns inside scroll) ──────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{border:none; background:#f0f4f8;}")
        body_widget = QWidget()
        body_widget.setStyleSheet("background:#f0f4f8;")
        body_layout = QHBoxLayout(body_widget)
        body_layout.setContentsMargins(16, 16, 16, 16)
        body_layout.setSpacing(16)
        body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(body_widget)
        outer.addWidget(scroll, 1)

        left_col = QVBoxLayout()
        left_col.setSpacing(14)
        left_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        right_col = QVBoxLayout()
        right_col.setSpacing(14)
        right_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        body_layout.addLayout(left_col, 54)
        body_layout.addLayout(right_col, 46)

        # ══ LEFT COLUMN ══════════════════════════════════════════════

        # ── Card: Datos Generales ────────────────────────────────────
        card_datos, datos_c = self._nueva_card("📋  Datos Generales", "#2980b9")

        datos_c.addWidget(self._field_label("Nombre del estudio *"))
        self.nombre = QLineEdit()
        self.nombre.setPlaceholderText("Ej. Ejido San Juan 2026")
        self.estilo_input(self.nombre)
        self.nombre.textChanged.connect(self.validar_formulario)
        self.nombre.textChanged.connect(self._actualizar_chips)
        datos_c.addWidget(self.nombre)

        datos_c.addSpacing(8)
        datos_c.addWidget(self._field_label("Superficie total (ha) *"))
        self.superficie = QLineEdit()
        self.estilo_input(self.superficie)
        self.superficie.textChanged.connect(self.formatear_decimal)
        self.superficie.textChanged.connect(self.validar_totales)
        self.superficie.textChanged.connect(self.validar_formulario)
        self.superficie.textChanged.connect(self._actualizar_chips)
        datos_c.addWidget(self.superficie)
        self.label_validacion = QLabel("")
        self.label_validacion.setStyleSheet("color:#e74c3c; font-size:11px;")
        datos_c.addWidget(self.label_validacion)

        datos_c.addSpacing(8)
        datos_c.addWidget(self._field_label("Carpeta del proyecto *"))
        ubicacion_row = QHBoxLayout()
        self.label_ubicacion = QLabel("📁 No seleccionado")
        self.label_ubicacion.setWordWrap(True)
        self.label_ubicacion.setStyleSheet("color:#7f8c8d; font-size:12px; padding:4px 0;")
        ubicacion_row.addWidget(self.label_ubicacion, 1)
        btn_ubicacion = QPushButton("📂 Seleccionar")
        btn_ubicacion.setFixedHeight(34)
        btn_ubicacion.setStyleSheet(
            "QPushButton{background:#3498db;color:white;border-radius:7px;"
            "padding:6px 12px;font-weight:bold;border:1.5px solid transparent;}"
            "QPushButton:hover{background:#2980b9;border:1.5px solid #e0e0e0;}"
        )
        btn_ubicacion.clicked.connect(self.seleccionar_ubicacion_proyecto)
        ubicacion_row.addWidget(btn_ubicacion)
        datos_c.addLayout(ubicacion_row)

        left_col.addWidget(card_datos)

        # ── Card: Especies de Interés ────────────────────────────────
        card_esp, esp_c = self._nueva_card("🌿  Especies de Interés", "#27ae60")

        fila_busqueda = QHBoxLayout()
        self.input_especies = QLineEdit()
        self.input_especies.setPlaceholderText("Buscar o agregar especie...")
        self.estilo_input(self.input_especies)
        self.input_especies.textChanged.connect(self.filtrar_especies)
        self.btn_toggle = QPushButton("▼")
        self.btn_toggle.setFixedSize(34, 34)
        self.btn_toggle.setStyleSheet(
            "QPushButton{background:#27ae60;color:white;border-radius:7px;border:none;font-weight:bold;}"
            "QPushButton:hover{background:#219a52;}"
        )
        self.btn_toggle.clicked.connect(self.toggle_lista)
        fila_busqueda.addWidget(self.input_especies)
        fila_busqueda.addWidget(self.btn_toggle)
        esp_c.addLayout(fila_busqueda)

        self.lista_widget = QListWidget()
        self.lista_widget.setVisible(False)
        self.lista_widget.setMaximumHeight(160)
        self.lista_widget.setStyleSheet(
            "QListWidget{border:1px solid #b2dfdb;border-radius:6px;color:black;}"
            "QListWidget::item{padding:5px;color:black;}"
            "QListWidget::item:hover{background:#e8f5e9;color:black;}"
            "QListWidget::item:selected{background:#27ae60;color:white;}"
        )
        self.lista_widget.itemClicked.connect(self.seleccionar_especie)
        esp_c.addWidget(self.lista_widget)

        self.contenedor_especies = QVBoxLayout()
        esp_c.addLayout(self.contenedor_especies)
        self.actualizar_lista(self.todas_especies)

        left_col.addWidget(card_esp)

        # ── Card: Rodales ────────────────────────────────────────────
        card_rod, rod_c = self._nueva_card("🏗️  Rodales", "#8e44ad")

        rod_spin_row = QHBoxLayout()
        rod_spin_row.addWidget(self._field_label("Número de rodales:"))
        self.num_rodales = QSpinBox()
        self.num_rodales.setMinimum(1)
        self.num_rodales.setMaximum(10)
        self.num_rodales.setFixedWidth(80)
        self.num_rodales.setStyleSheet("""
            QSpinBox {
                border: 1px solid #ccc;
                border-radius: 6px;
                padding: 4px 6px;
                background: white;
                color: black;
            }
            QSpinBox::up-button {
                subcontrol-origin: border;
                subcontrol-position: top right;
                width: 20px;
                border-left: 1px solid #ccc;
                border-bottom: 1px solid #ccc;
                border-top-right-radius: 6px;
                background: #f0f0f0;
            }
            QSpinBox::down-button {
                subcontrol-origin: border;
                subcontrol-position: bottom right;
                width: 20px;
                border-left: 1px solid #ccc;
                border-top: 1px solid #ccc;
                border-bottom-right-radius: 6px;
                background: #f0f0f0;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                background: #d5d5d5;
            }
            QSpinBox::up-arrow { width: 8px; height: 8px; }
            QSpinBox::down-arrow { width: 8px; height: 8px; }
        """)
        self.num_rodales.valueChanged.connect(self.generar_rodales)
        rod_spin_row.addWidget(self.num_rodales)
        rod_spin_row.addStretch()
        rod_c.addLayout(rod_spin_row)

        self.contenedor_rodales = QVBoxLayout()
        rod_c.addLayout(self.contenedor_rodales)
        self.generar_rodales()  # dibujar rodal inicial

        left_col.addWidget(card_rod)
        left_col.addStretch()

        # ══ RIGHT COLUMN ═════════════════════════════════════════════

        # ── Card: Coordenadas del Predio ─────────────────────────────
        card_coord, coord_c = self._nueva_card("📍  Coordenadas del Predio", "#e67e22")

        coords_row = QHBoxLayout()
        coords_row.setSpacing(8)
        self.coord_norte = self.crear_card("📍 Norte")
        self.coord_sur   = self.crear_card("📍 Sur")
        self.coord_este  = self.crear_card("📍 Este")
        self.coord_oeste = self.crear_card("📍 Oeste")
        for c in (self.coord_norte, self.coord_sur, self.coord_este, self.coord_oeste):
            coords_row.addWidget(c)
        coord_c.addLayout(coords_row)

        lbl_hint = QLabel("💡 Se llenan automáticamente al cargar un archivo GIS")
        lbl_hint.setWordWrap(True)
        lbl_hint.setStyleSheet("color:#7f8c8d; font-size:11px; padding-top:6px;")
        coord_c.addWidget(lbl_hint)

        right_col.addWidget(card_coord)

        # ── Card: Mapa del Predio ────────────────────────────────────
        card_mapa, mapa_c = self._nueva_card("🗺️  Mapa del Predio", "#16a085")

        gis_row = QHBoxLayout()
        btn_archivo = QPushButton("📂 Cargar archivo GIS")
        btn_archivo.setFixedHeight(36)
        btn_archivo.setStyleSheet(
            "QPushButton{background:#1abc9c;color:white;border-radius:7px;"
            "padding:6px 14px;font-weight:bold;border:1.5px solid transparent;}"
            "QPushButton:hover{background:#16a085;border:1.5px solid #e0e0e0;}"
        )
        btn_archivo.clicked.connect(self.cargar_archivo)
        gis_row.addWidget(btn_archivo)
        self.label_archivo = QLabel("Ningún archivo cargado")
        self.label_archivo.setStyleSheet("color:#7f8c8d; font-size:11px; padding-left:8px;")
        gis_row.addWidget(self.label_archivo, 1)
        mapa_c.addLayout(gis_row)

        self.webview = QWebEngineView()
        self.webview.setMinimumHeight(310)
        mapa_c.addWidget(self.webview)

        btn_exp_row = QHBoxLayout()
        btn_exp_row.addStretch()
        self.btn_expandir = QPushButton("⛶  Pantalla completa")
        self.btn_expandir.setFixedHeight(28)
        self.btn_expandir.setStyleSheet(
            "QPushButton{background:#ecf0f1;color:#2c3e50;border-radius:5px;"
            "padding:4px 10px;font-size:11px;border:1px solid #bdc3c7;}"
            "QPushButton:hover{background:#d5dbdb;}"
        )
        self.btn_expandir.clicked.connect(self.expandir_mapa)
        btn_exp_row.addWidget(self.btn_expandir)
        mapa_c.addLayout(btn_exp_row)

        right_col.addWidget(card_mapa)
        right_col.addStretch()

        # ── Instalar filtro de eventos para cerrar dropdown al clic externo ──
        QApplication.instance().installEventFilter(self)

        # ── Overlay (mapa pantalla completa) ────────────────────────
        self.overlay = QFrame(self)
        self.overlay.setStyleSheet("background-color: rgba(0,0,0,0.85);")
        self.overlay.hide()
        overlay_layout = QVBoxLayout(self.overlay)
        overlay_layout.setContentsMargins(40, 40, 40, 40)
        overlay_layout.setSpacing(0)

        # Barra superior del mapa fullscreen
        map_topbar = QFrame()
        map_topbar.setFixedHeight(44)
        map_topbar.setStyleSheet(
            "background:#1e2d3d; border-top-left-radius:10px; border-top-right-radius:10px;"
        )
        topbar_lay = QHBoxLayout(map_topbar)
        topbar_lay.setContentsMargins(14, 0, 10, 0)
        lbl_map_titulo = QLabel("🗺️  Mapa del Predio — Pantalla completa")
        lbl_map_titulo.setStyleSheet("color:white; font-weight:bold; font-size:13px;")
        topbar_lay.addWidget(lbl_map_titulo)
        topbar_lay.addStretch()
        self.btn_cerrar = QPushButton("✖  Cerrar mapa")
        self.btn_cerrar.setFixedHeight(32)
        self.btn_cerrar.setStyleSheet(
            "QPushButton{background:#e74c3c;color:white;border-radius:6px;"
            "padding:4px 14px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#c0392b;}"
        )
        self.btn_cerrar.clicked.connect(self.cerrar_mapa)
        topbar_lay.addWidget(self.btn_cerrar)
        overlay_layout.addWidget(map_topbar)

        self.webview_full = QWebEngineView()
        self.webview_full.setStyleSheet(
            "border-bottom-left-radius:10px; border-bottom-right-radius:10px;"
        )
        overlay_layout.addWidget(self.webview_full, 1)

        # Clic en área oscura fuera del mapa → cerrar
        self.overlay.mousePressEvent = lambda e: (
            self.cerrar_mapa()
            if not map_topbar.geometry().contains(e.pos())
            and not self.webview_full.geometry().contains(e.pos())
            else None
        )

        # ── Bottom bar ───────────────────────────────────────────────
        bottom = QFrame()
        bottom.setFixedHeight(64)
        bottom.setStyleSheet("background:white; border-top:1.5px solid #d8dee9;")
        bot = QHBoxLayout(bottom)
        bot.setContentsMargins(20, 10, 20, 10)
        self._lbl_completitud = QLabel("Complete los campos obligatorios (*) para continuar")
        self._lbl_completitud.setStyleSheet("color:#7f8c8d; font-size:12px;")
        bot.addWidget(self._lbl_completitud)
        bot.addStretch()
        self.btn_crear = QPushButton("✅  Crear Estudio")
        self.btn_crear.setFixedHeight(44)
        self.btn_crear.setMinimumWidth(180)
        self.btn_crear.setEnabled(False)
        self.btn_crear.setStyleSheet(
            "QPushButton{background:#27ae60;color:white;border-radius:9px;"
            "padding:10px 24px;font-weight:bold;font-size:14px;"
            "border:1.5px solid #219a52;}"
            "QPushButton:hover{background:#219a52;border:1.5px solid #e0e0e0;}"
            "QPushButton:disabled{background:#bdc3c7;color:#7f8c8d;border:1.5px solid transparent;}"
        )
        self.btn_crear.clicked.connect(self.crear_estudio)
        bot.addWidget(self.btn_crear)
        outer.addWidget(bottom)

    # =========================
    def crear_card(self, titulo):
        card = QWidget()
        layout = QVBoxLayout()

        lbl_titulo = QLabel(titulo)
        lbl_titulo.setStyleSheet("font-weight: bold; color: #ecf0f1;")

        lbl_valor = QLabel("—")
        lbl_valor.setStyleSheet("font-size: 13px; color: #ffffff;")

        layout.addWidget(lbl_titulo)
        layout.addWidget(lbl_valor)

        card.setLayout(layout)

        card.setStyleSheet("""
            QWidget {
                background-color: #2c3e50;
                border-radius: 8px;
                padding: 10px;
            }
        """)

        card.valor = lbl_valor

        return card

    def _nueva_card(self, titulo, color_acento):
        """Crea una tarjeta dashboard con banda de color superior y contenido blanco.
        Retorna (card_widget, content_QVBoxLayout)."""
        card = QFrame()
        card.setStyleSheet(
            "QFrame{"
            "background:white;"
            "border:1px solid #d8dee9;"
            "border-radius:12px;"
            f"border-top:3px solid {color_acento};"
            "}"
        )
        v = QVBoxLayout(card)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        hdr = QFrame()
        hdr.setStyleSheet(
            f"background:{color_acento}18;"
            f"border-bottom:1px solid {color_acento}44;"
            "border-top-left-radius:10px;"
            "border-top-right-radius:10px;"
            "border-bottom-left-radius:0;"
            "border-bottom-right-radius:0;"
            "border-top:none;"
        )
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(14, 10, 14, 10)
        lbl = QLabel(titulo)
        lbl.setStyleSheet(
            f"font-weight:bold; font-size:13px; color:{color_acento};"
            "background:transparent; border:none;"
        )
        hdr_lay.addWidget(lbl)
        v.addWidget(hdr)

        content = QFrame()
        content.setStyleSheet("background:white; border:none;")
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(16, 14, 16, 16)
        content_lay.setSpacing(6)
        v.addWidget(content)

        return card, content_lay

    def _field_label(self, texto):
        lbl = QLabel(texto)
        lbl.setStyleSheet(
            "font-size:12px; color:#555; font-weight:600; margin-bottom:1px;"
            "background:transparent; border:none;"
        )
        return lbl

    def _progreso_chip(self, texto):
        lbl = QLabel(f"○  {texto}")
        lbl.setStyleSheet(
            "color:#bdc3c7; font-size:11px; padding:3px 9px;"
            "background:rgba(255,255,255,0.08); border-radius:10px; margin-left:4px;"
        )
        return lbl

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and self.lista_widget.isVisible():
            pos = event.globalPosition().toPoint()
            for w in (self.lista_widget, self.input_especies, self.btn_toggle):
                if w.rect().contains(w.mapFromGlobal(pos)):
                    return super().eventFilter(obj, event)
            self.lista_widget.setVisible(False)
        return super().eventFilter(obj, event)

    def _actualizar_chips(self):
        def on(chip, texto):
            chip.setText(f"●  {texto}")
            chip.setStyleSheet(
                "color:#2ecc71; font-size:11px; padding:3px 9px;"
                "background:rgba(46,204,113,0.18); border-radius:10px; margin-left:4px;"
            )
        def off(chip, texto):
            chip.setText(f"○  {texto}")
            chip.setStyleSheet(
                "color:#bdc3c7; font-size:11px; padding:3px 9px;"
                "background:rgba(255,255,255,0.08); border-radius:10px; margin-left:4px;"
            )
        (on if self.nombre.text().strip() else off)(self._chip_nombre, "Nombre")
        (on if self.superficie.text().strip() else off)(self._chip_sup, "Superficie")
        (on if self.ruta_proyecto_base else off)(self._chip_ubic, "Ubicación")
        (on if self.especies_seleccionadas else off)(self._chip_esp, "Especies")


    def limpiar_layout(self, layout):
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.limpiar_layout(item.layout())

    
    def separador(self, texto):
        label = QLabel(texto)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("""
            font-weight: bold;
            font-size: 15px;
            margin-top: 15px;
            margin-bottom: 10px;
            padding: 5px;
            border-bottom: 2px solid #bdc3c7;
        """)
        return label


    def estilo_input(self, widget):
        # Sin selector de tipo: aplica directamente al widget, sin herencia
        widget.setStyleSheet(
            "border: 1px solid #ccc;"
            "border-radius: 6px;"
            "padding: 8px;"
            "background-color: white;"
            "color: black;"
        )

    def formatear_decimal(self):
        campo = self.sender()
        texto = campo.text().replace(",", "")
        try:
            if "." in texto:
                entero, decimal = texto.split(".")
                decimal = decimal[:3]
                numero = f"{int(entero):,}.{decimal}"
            else:
                numero = f"{int(texto):,}"
            campo.blockSignals(True)
            campo.setText(numero)
            campo.blockSignals(False)
        except (TypeError, ValueError):
            pass

    # =========================
    # ESPECIES
    # =========================
    def toggle_lista(self):
        self.lista_widget.setVisible(not self.lista_widget.isVisible())

    def actualizar_lista(self, lista):
        self.lista_widget.clear()
        for especie in lista:
            self.lista_widget.addItem(especie)

    def filtrar_especies(self, texto):
        filtradas = [e for e in self.todas_especies if texto.lower() in e.lower()]
        self.actualizar_lista(filtradas)
        self.lista_widget.setVisible(True)

    def seleccionar_especie(self, item):
        nombre = item.text()
        if nombre not in self.especies_seleccionadas:
            self.especies_seleccionadas.append(nombre)
            self.todas_especies.remove(nombre)
            self.redibujar_especies()
            self.filtrar_especies(self.input_especies.text())
            self._actualizar_chips()

    def redibujar_especies(self):
        self.limpiar_layout(self.contenedor_especies)

        fila = QHBoxLayout()
        contador = 0

        for nombre in self.especies_seleccionadas:
            cientifico = self.lista_especies[nombre]

            chip = QWidget()
            chip_layout = QHBoxLayout()

            texto = QLabel(f"{nombre}<br><i>{cientifico}</i>")
            texto.setTextFormat(Qt.TextFormat.RichText)

            btn_x = QPushButton("✖")
            btn_x.clicked.connect(lambda _, n=nombre: self.eliminar_especie(n))

            chip_layout.addWidget(texto)
            chip_layout.addWidget(btn_x)

            chip.setLayout(chip_layout)
            texto.setStyleSheet("color:black; background:transparent;")
            chip.setStyleSheet("background:#ecf0f1;border-radius:8px;")

            fila.addWidget(chip)
            contador += 1

            if contador == 5:
                self.contenedor_especies.addLayout(fila)
                fila = QHBoxLayout()
                contador = 0

        if contador > 0:
            self.contenedor_especies.addLayout(fila)

    def eliminar_especie(self, nombre):
        self.especies_seleccionadas.remove(nombre)
        self.todas_especies.append(nombre)
        self.todas_especies.sort()
        self.redibujar_especies()
        self.filtrar_especies(self.input_especies.text())
        self._actualizar_chips()

    # =========================
    # RODALES + SUBRODALES
    # =========================
    def generar_rodales(self):
        self.limpiar_layout(self.contenedor_rodales)

        self.rodales_data = []
        self.subrodales_data = {}
        self.labels_error_rodal = {}

        total = self.num_rodales.value()

        for i in range(0, total, 5):
            fila = QHBoxLayout()

            for j in range(i + 1, min(i + 6, total + 1)):

                col = QVBoxLayout()

                lbl = QLabel(f"Rodal {j}")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl.setStyleSheet("color:black; font-weight:bold;")

                superficie = QLineEdit()
                self.estilo_input(superficie)
                superficie.textChanged.connect(self.formatear_decimal)
                superficie.textChanged.connect(self.validar_totales)

                combo = QComboBox()
                combo.addItems(["No", "Sí"])
                combo.setStyleSheet(
                    "QComboBox{border:1px solid #ccc;border-radius:6px;padding:4px 8px;"
                    "background:white;color:black;}"
                    "QComboBox::drop-down{border:none;}"
                    "QComboBox QAbstractItemView{color:black;background:white;"
                    "selection-background-color:#8e44ad;selection-color:white;}"
                )

                sub_lbl = QLabel("Sub - Rodal")
                sub_lbl.setStyleSheet("color:black;")
                sub_container = QVBoxLayout()

                combo.currentTextChanged.connect(
                    partial(self.activar_subrodales, j, sub_container, superficie)
                )

                label_error = QLabel("")
                label_error.setStyleSheet("color:red; font-size:11px;")

                self.labels_error_rodal[j] = label_error

                col.addWidget(lbl)
                col.addWidget(superficie)
                col.addWidget(sub_lbl)
                col.addWidget(combo)
                col.addLayout(sub_container)
                col.addWidget(label_error)

                fila.addLayout(col)
                self.rodales_data.append(superficie)

            self.contenedor_rodales.addLayout(fila)

    def activar_subrodales(self, index, layout_sub, rodal_superficie, valor):
        self.limpiar_layout(layout_sub)

        if valor == "Sí":
            spin = QSpinBox()
            spin.setMinimum(1)
            spin.setMaximum(10)
            spin.setStyleSheet("""
                QSpinBox {
                    border: 1px solid #ccc;
                    border-radius: 6px;
                    padding: 4px 6px;
                    background: white;
                    color: black;
                }
                QSpinBox::up-button {
                    subcontrol-origin: border;
                    subcontrol-position: top right;
                    width: 20px;
                    border-left: 1px solid #ccc;
                    border-bottom: 1px solid #ccc;
                    border-top-right-radius: 6px;
                    background: #f0f0f0;
                }
                QSpinBox::down-button {
                    subcontrol-origin: border;
                    subcontrol-position: bottom right;
                    width: 20px;
                    border-left: 1px solid #ccc;
                    border-top: 1px solid #ccc;
                    border-bottom-right-radius: 6px;
                    background: #f0f0f0;
                }
                QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                    background: #d5d5d5;
                }
                QSpinBox::up-arrow { width: 8px; height: 8px; }
                QSpinBox::down-arrow { width: 8px; height: 8px; }
            """)

            lbl_cantidad = QLabel("Cantidad")
            lbl_cantidad.setStyleSheet("color:black;")
            layout_sub.addWidget(lbl_cantidad)
            layout_sub.addWidget(spin)

            contenedor = QVBoxLayout()
            layout_sub.addLayout(contenedor)

            spin.valueChanged.connect(
                lambda: self.generar_subrodales(index, spin.value(), contenedor)
            )

    def generar_subrodales(self, index, cantidad, contenedor):
        self.limpiar_layout(contenedor)

        self.subrodales_data[index] = []

        for i in range(1, cantidad + 1):

            fila = QHBoxLayout()

            lbl = QLabel(f"R{index} - Sub {i}")
            lbl.setStyleSheet("color:black;")

            campo = QLineEdit()
            self.estilo_input(campo)
            campo.textChanged.connect(self.formatear_decimal)
            campo.textChanged.connect(self.validar_totales)

            fila.addWidget(lbl)
            fila.addWidget(campo)

            contenedor.addLayout(fila)

            self.subrodales_data[index].append(campo)

    # =========================
    # VALIDACIÓN
    # =========================
    def validar_totales(self):
        try:
            total = float(self.superficie.text().replace(",", ""))
        except (TypeError, ValueError):
            return

        suma_total = 0

        for i, r in enumerate(self.rodales_data, start=1):

            valor_rodal = float(r.text().replace(",", "")) if r.text() else 0

            if i in self.subrodales_data:

                suma_sub = sum([
                    float(c.text().replace(",", "")) if c.text() else 0
                    for c in self.subrodales_data[i]
                ])

                diferencia = round(valor_rodal - suma_sub, 3)

                if diferencia != 0:
                    r.setStyleSheet("border: 2px solid red;")

                    if diferencia > 0:
                        self.labels_error_rodal[i].setText(f"Faltan {diferencia} ha")
                    else:
                        self.labels_error_rodal[i].setText(f"Sobran {abs(diferencia)} ha")
                else:
                    self.estilo_input(r)
                    self.labels_error_rodal[i].setText("")

                suma_total += suma_sub

            else:
                suma_total += valor_rodal
                self.estilo_input(r)
                if i in self.labels_error_rodal:
                    self.labels_error_rodal[i].setText("")

        diferencia_total = round(total - suma_total, 3)

        if diferencia_total != 0:
            self.superficie.setStyleSheet("border: 2px solid red;")
            if diferencia_total > 0:
                self.label_validacion.setText(f"Faltan {diferencia_total} ha")
            else:
                self.label_validacion.setText(f"Sobran {abs(diferencia_total)} ha")
        else:
            self.estilo_input(self.superficie)
            self.label_validacion.setText("")

    # =========================
    # VALIDACIÓN FORMULARIO
    # =========================
    def validar_formulario(self):
        nombre_ok = bool(self.nombre.text().strip())
        superficie_ok = bool(self.superficie.text().strip())
        ubicacion_ok = self.ruta_proyecto_base is not None

        if nombre_ok and superficie_ok and ubicacion_ok:
            self.btn_crear.setEnabled(True)
            self._lbl_completitud.setText("✅  Todo listo para crear el estudio")
            self._lbl_completitud.setStyleSheet("color:#27ae60; font-size:12px; font-weight:bold;")
        else:
            self.btn_crear.setEnabled(False)
            faltantes = []
            if not nombre_ok:    faltantes.append("nombre")
            if not superficie_ok: faltantes.append("superficie")
            if not ubicacion_ok:  faltantes.append("carpeta del proyecto")
            self._lbl_completitud.setText(f"Faltan: {', '.join(faltantes)}")
            self._lbl_completitud.setStyleSheet("color:#e74c3c; font-size:12px;")

    def seleccionar_ubicacion_proyecto(self):
        carpeta = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta base para el proyecto",
            "",
            QFileDialog.Option.ShowDirsOnly
        )
        if carpeta:
            self.ruta_proyecto_base = carpeta
            self.label_ubicacion.setText(f"📁 {carpeta}")
            self.label_ubicacion.setStyleSheet("color: #2c3e50; padding: 5px; font-weight: bold;")
            self.validar_formulario()
            self._actualizar_chips()

    # =========================
    def cargar_archivo(self):
        archivo, _ = QFileDialog.getOpenFileName(self)
        if archivo:
            self.label_archivo.setText(archivo)
            self.procesar_gis(archivo)

    def crear_estudio(self):
        nombre = self.nombre.text().strip()
        superficie_text = self.superficie.text().replace(",", "").strip()

        if not nombre:
            QMessageBox.warning(self, "Nuevo estudio", "Falta el nombre del estudio.")
            return

        if not superficie_text:
            QMessageBox.warning(self, "Nuevo estudio", "Falta la superficie del estudio.")
            return

        try:
            superficie = float(superficie_text)
        except ValueError:
            QMessageBox.warning(self, "Nuevo estudio", "La superficie no es valida.")
            return

        especies = []
        for nombre_especie in self.especies_seleccionadas:
            especies.append({
                "nombre": nombre_especie,
                "cientifico": self.lista_especies.get(nombre_especie, "")
            })

        rodales = []
        for index, campo in enumerate(self.rodales_data, start=1):
            rodal_superficie_text = campo.text().replace(",", "").strip()
            try:
                rodal_superficie = float(rodal_superficie_text) if rodal_superficie_text else 0.0
            except ValueError:
                rodal_superficie = 0.0

            subrodales = []
            if index in self.subrodales_data:
                for idx_sub, subcampo in enumerate(self.subrodales_data[index], start=1):
                    subrodal_text = subcampo.text().replace(",", "").strip()
                    try:
                        subrodal_superficie = float(subrodal_text) if subrodal_text else 0.0
                    except ValueError:
                        subrodal_superficie = 0.0
                    subrodales.append({
                        "nombre": f"R{index} - Sub {idx_sub}",
                        "superficie": subrodal_superficie
                    })

            rodales.append({
                "nombre": f"Rodal {index}",
                "superficie": rodal_superficie,
                "subrodales": subrodales
            })

        coords = {
            "N": self.coord_norte.valor.text(),
            "S": self.coord_sur.valor.text(),
            "E": self.coord_este.valor.text(),
            "O": self.coord_oeste.valor.text()
        }

        # Construir ruta del proyecto
        nombre_carpeta = nombre_seguro(nombre)
        ruta_proyecto = os.path.join(self.ruta_proyecto_base, nombre_carpeta) if self.ruta_proyecto_base else None

        try:
            id_estudio = guardar_estudio(
                nombre,
                superficie,
                especies=especies,
                rodales=rodales,
                coordenadas=coords,
                ruta_proyecto=ruta_proyecto,
            )
        except Exception as e:
            logger.exception("Error guardando estudio")
            QMessageBox.warning(self, "Nuevo estudio", f"No se pudo guardar el estudio:\n{e}")
            return

        # Crear estructura de carpetas del proyecto
        try:
            self.crear_estructura_carpetas(ruta_proyecto, rodales, especies)
        except Exception as e:
            QMessageBox.warning(self, "Aviso", f"El estudio se guardó pero hubo un error creando las carpetas:\n{e}")

        logger.info("Estudio guardado con ID %s", id_estudio)
        self.id_estudio = id_estudio

        datos = {
            "id_estudio": id_estudio,
            "nombre": nombre,
            "superficie": superficie,
            "especies": especies,
            "rodales": rodales,
            "coordenadas": coords,
            "ruta_proyecto": ruta_proyecto,
        }

        try:
            if hasattr(self.parent(), "cambiar_vista"):
                self.parent().cambiar_vista("info", datos)
            else:
                self.cambiar_vista("info", datos)
        except Exception as e:
            logger.exception("Error al cambiar a la vista de informacion")
            QMessageBox.warning(self, "Nuevo estudio", f"El estudio se guardo, pero no se pudo abrir la vista de informacion:\n{e}")

    # =========================
    # ESTRUCTURA DE CARPETAS
    # =========================
    def crear_estructura_carpetas(self, ruta_proyecto, rodales, especies):
        if not ruta_proyecto:
            return

        os.makedirs(ruta_proyecto, exist_ok=True)

        # SHP/
        os.makedirs(os.path.join(ruta_proyecto, "SHP", "Predio"), exist_ok=True)
        proyecto_shp = os.path.join(ruta_proyecto, "SHP", "Proyecto")
        os.makedirs(proyecto_shp, exist_ok=True)
        for rodal in rodales:
            nombre_rodal = nombre_seguro(rodal["nombre"])
            os.makedirs(os.path.join(proyecto_shp, nombre_rodal), exist_ok=True)

        # BD
        os.makedirs(os.path.join(ruta_proyecto, "BD_Especies_Interes"), exist_ok=True)
        os.makedirs(os.path.join(ruta_proyecto, "BD_Flora_Asociada"), exist_ok=True)

        # Anexo_Fotografico/
        anexo = os.path.join(ruta_proyecto, "Anexo_Fotografico")
        os.makedirs(os.path.join(anexo, "Paisajes"), exist_ok=True)
        os.makedirs(os.path.join(anexo, "Trabajando"), exist_ok=True)
        os.makedirs(os.path.join(anexo, "Infraestructura"), exist_ok=True)

        for rodal in rodales:
            nombre_rodal = nombre_seguro(rodal["nombre"])
            rodal_path = os.path.join(anexo, nombre_rodal)
            # Solo crear la carpeta del rodal; las subcarpetas de sitios se crean al subir fotos
            os.makedirs(rodal_path, exist_ok=True)

        # Anexo_Fotografico_Flora_Asociada/
        anexo_flora = os.path.join(ruta_proyecto, "Anexo_Fotografico_Flora_Asociada")
        for rodal in rodales:
            nombre_rodal = nombre_seguro(rodal["nombre"])
            rodal_flora_path = os.path.join(anexo_flora, nombre_rodal)
            if especies:
                for especie in especies:
                    nombre_especie = nombre_seguro(especie["nombre"])
                    os.makedirs(os.path.join(rodal_flora_path, nombre_especie), exist_ok=True)
            else:
                os.makedirs(rodal_flora_path, exist_ok=True)

        # Reportes/
        os.makedirs(os.path.join(ruta_proyecto, "Reportes"), exist_ok=True)

    # =========================
    # GIS
    # =========================
    def procesar_gis(self, archivo):
        if gpd is None:
            QMessageBox.warning(
                self,
                "Dependencia faltante",
                "No se puede procesar GIS porque falta geopandas. Instala las dependencias con requirements.txt."
            )
            return
        try:
            gdf = gpd.read_file(archivo)

            if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
                gdf = gdf.to_crs(epsg=4326)

            minx, miny, maxx, maxy = gdf.total_bounds

            self.coord_norte.valor.setText(str(round(maxy, 6)))
            self.coord_sur.valor.setText(str(round(miny, 6)))
            self.coord_este.valor.setText(str(round(maxx, 6)))
            self.coord_oeste.valor.setText(str(round(minx, 6)))

            self.mostrar_mapa(gdf)
        

        except Exception as e:
            logger.exception("Error procesando GIS")
            QMessageBox.warning(self, "GIS", f"No se pudo procesar el archivo GIS:\n{e}")
    def mostrar_mapa(self, gdf):
        if folium is None:
            QMessageBox.warning(
                self,
                "Dependencia faltante",
                "No se puede mostrar el mapa porque falta folium. Instala las dependencias con requirements.txt."
            )
            return
        try:
            centroid = gdf.geometry.unary_union.centroid
            center = [centroid.y, centroid.x]

            from folium import Figure
            fig = Figure()

            m = folium.Map(
                location=center,
                zoom_start=14,
                tiles=None,
                control_scale=True
            )

            fig.add_child(m)

            
            folium.TileLayer(
                tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                attr="Esri",
                name="Esri Satélite"
            ).add_to(m)

            
            folium.GeoJson(gdf.to_json()).add_to(m)

            
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".html")
            fig.save(tmp.name)
            tmp.close()

            with open(tmp.name, "r", encoding="utf-8") as f:
                html = f.read()

            self.webview.setHtml(html)
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

        except Exception as e:
            logger.exception("Error mostrando mapa")


    def expandir_mapa(self):
        # Ajustar overlay al tamaño del widget actual
        self.overlay.setGeometry(self.rect())
        self.overlay.show()

        def copiar(html):
            self.webview_full.setHtml(html)

        self.webview.page().toHtml(copiar)

    def cerrar_mapa(self):
        self.overlay.hide()
