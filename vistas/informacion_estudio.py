from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QPushButton, QFrame, QScrollArea, QLineEdit, QMessageBox,
    QComboBox, QFileDialog
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
import copy
import os
import re
import tempfile
try:
    import folium
except ImportError:
    folium = None

from database import actualizar_estudio, obtener_estudio_por_id, resetear_secuencias_ids, obtener_capas_gis_estudio, obtener_shp_vegetacion, guardar_shp_vegetacion


class PantallaInformacionBasica(QWidget):
    def __init__(self, datos=None):
        super().__init__()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("border: none; background: transparent;")

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(20)
        content_layout.setContentsMargins(20, 20, 20, 20)

        scroll.setWidget(content)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

        self.setStyleSheet("QWidget { background-color: #f7f9fb; color: #2c3e50; } QLabel { color: #2c3e50; } QLineEdit { background-color: #ffffff; color: #2c3e50; border: none; padding: 8px; border-radius: 6px; } QPushButton { border: none; color: white; font-weight: bold; padding: 10px 14px; border-radius: 8px; }")

        header_card = QFrame()
        header_card.setFrameShape(QFrame.Shape.StyledPanel)
        header_card.setStyleSheet(
            "background:#eef6ff; border:1px solid #d6eaf8; border-radius:16px;"
        )

        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(20, 20, 20, 20)
        header_layout.setSpacing(12)

        title_block = QFrame()
        title_block.setFrameShape(QFrame.Shape.StyledPanel)
        title_block.setStyleSheet(
            "background:#ffffff; border:1px solid #ffffff; border-radius:14px;"
        )
        title_layout = QVBoxLayout(title_block)
        title_layout.setContentsMargins(20, 14, 20, 14)
        titulo = QLabel("📄 Información del estudio")
        titulo.setStyleSheet("font-size:20px; font-weight:bold; color:#2c3e50;")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(titulo)
        header_layout.addWidget(title_block)

        name_block = QFrame()
        name_block.setFrameShape(QFrame.Shape.StyledPanel)
        name_block.setStyleSheet(
            "background:#eef6ff; border:1px solid #eef6ff; border-radius:14px;"
        )
        name_layout = QVBoxLayout(name_block)
        name_layout.setContentsMargins(20, 12, 20, 12)
        self.nombre = QLabel("")
        self.nombre.setStyleSheet("font-size:18px; font-weight:600; color:#2c3e50;")
        self.nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_layout.addWidget(self.nombre)
        header_layout.addWidget(name_block)

        content_layout.addWidget(header_card)

        self.edit_mode = False
        self.current_data = {}
        self.original_data = {}
        self.estudio_id = None
        self.especies_fields = []
        self.rodales_fields = []
        self.especies_placeholder = "Seleccione especie"

        self.superficie = QLineEdit("")
        self.superficie.setReadOnly(True)
        self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background: transparent; border: none; text-align: center;")
        self.superficie.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.superficie.textChanged.connect(self.on_field_changed)

        self.label_validacion = QLabel("")
        self.label_validacion.setStyleSheet("color: #c0392b; font-size:12px;")
        self.label_validacion.setWordWrap(True)

        self.superficie_widget = QWidget()
        superficie_layout = QVBoxLayout(self.superficie_widget)
        superficie_layout.setContentsMargins(0, 0, 0, 0)
        superficie_layout.setSpacing(6)
        superficie_layout.addWidget(self.superficie)
        superficie_layout.addWidget(self.label_validacion)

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
            "Sotol": "Dasylirion cedrosanum"
        }

        self.especies_widget = QWidget()
        self.especies_layout = QVBoxLayout(self.especies_widget)
        self.especies_layout.setContentsMargins(0, 0, 0, 0)
        self.especies_layout.setSpacing(10)

        self.rodales_widget = QWidget()
        self.rodales_layout = QVBoxLayout(self.rodales_widget)
        self.rodales_layout.setContentsMargins(0, 0, 0, 0)
        self.rodales_layout.setSpacing(10)

        cards_top = QHBoxLayout()
        cards_top.setSpacing(16)
        cards_top.addWidget(self.crear_colored_card("📏 Superficie total (ha)", self.superficie_widget, "#daf3ff", "#ffffff"), 1)
        cards_top.addWidget(self.crear_colored_card("🌿 Especies de interés", self.especies_widget, "#d8f6d9", "#ffffff"), 2)
        content_layout.addLayout(cards_top)

        content_layout.addWidget(self.crear_colored_card("🌲 Rodales", self.rodales_widget, "#ffe7d6", "#ffffff"))

        self.coords_widget = QWidget()
        self.coords_layout = QVBoxLayout(self.coords_widget)
        self.coords_layout.setContentsMargins(0, 0, 0, 0)
        self.coords_layout.setSpacing(12)

        self.coords_row = QWidget()
        self.coords_row_layout = QHBoxLayout(self.coords_row)
        self.coords_row_layout.setContentsMargins(0, 0, 0, 0)
        self.coords_row_layout.setSpacing(12)
        self.coords_layout.addWidget(self.coords_row)

        self.webview = QWebEngineView()
        self.webview.setMinimumHeight(320)
        self.coords_layout.addWidget(self.webview)

        controls_row = QWidget()
        controls_layout = QHBoxLayout(controls_row)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.addStretch()
        self.btn_expandir = QPushButton("⛶")
        self.btn_expandir.setFixedSize(30, 30)
        self.btn_expandir.setStyleSheet("background-color:#3498db; color:white; border-radius:8px;")
        self.btn_expandir.clicked.connect(self.expandir_mapa)
        controls_layout.addWidget(self.btn_expandir)
        self.coords_layout.addWidget(controls_row)

        self.overlay = QFrame(self)
        self.overlay.setStyleSheet("background-color: rgba(0,0,0,0.85);")
        self.overlay.hide()
        overlay_layout = QVBoxLayout(self.overlay)
        overlay_layout.setContentsMargins(12, 12, 12, 12)
        overlay_layout.setSpacing(8)

        close_row = QWidget()
        close_layout = QHBoxLayout(close_row)
        close_layout.setContentsMargins(0, 0, 0, 0)
        close_layout.addStretch()
        self.btn_cerrar_mapa = QPushButton("✖")
        self.btn_cerrar_mapa.setFixedSize(30, 30)
        self.btn_cerrar_mapa.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px;")
        self.btn_cerrar_mapa.clicked.connect(self.cerrar_mapa)
        close_layout.addWidget(self.btn_cerrar_mapa)
        overlay_layout.addWidget(close_row)

        self.webview_full = QWebEngineView()
        overlay_layout.addWidget(self.webview_full)

        content_layout.addWidget(self.crear_colored_card("📍 Límites del predio", self.coords_widget, "#fff4d3", "#ffffff"))

        # ── Tarjeta SHP Vegetación (hasta 5 archivos) ─────────────────────────
        shp_card = QFrame()
        shp_card.setFrameShape(QFrame.Shape.StyledPanel)
        shp_card.setStyleSheet(
            "background:#f0faf4; border:1.5px solid #a9dfbf; border-radius:12px;"
        )
        shp_lay = QVBoxLayout(shp_card)
        shp_lay.setContentsMargins(16, 12, 16, 12)
        shp_lay.setSpacing(8)

        shp_titulo = QLabel("🗺️  Capas de Vegetación (SHP — INEGI)  ·  máx. 5 archivos")
        shp_titulo.setStyleSheet("font-size:13px; font-weight:bold; color:#1a5c3a;")
        shp_lay.addWidget(shp_titulo)

        shp_desc = QLabel(
            "Asocia hasta <b>5</b> archivos SHP de Uso de Suelo y Vegetación del Inventario "
            "Estatal Forestal. El campo <b>Vegetación</b> se rellenará automáticamente al "
            "capturar datos usando la columna <b>TIP_VEG</b>."
        )
        shp_desc.setWordWrap(True)
        shp_desc.setStyleSheet("font-size:11px; color:#555;")
        shp_lay.addWidget(shp_desc)

        # Contenedor de filas de SHP
        self._shp_rutas = []
        self.shp_lista_widget = QWidget()
        self.shp_lista_lay = QVBoxLayout(self.shp_lista_widget)
        self.shp_lista_lay.setContentsMargins(0, 0, 0, 0)
        self.shp_lista_lay.setSpacing(4)
        shp_lay.addWidget(self.shp_lista_widget)

        # Botón agregar
        self.btn_agregar_shp = QPushButton("📂  Agregar SHP")
        self.btn_agregar_shp.setStyleSheet(
            "QPushButton{background:#27ae60;color:white;border-radius:7px;"
            " padding:7px 14px;font-size:11px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#1e8449;}"
            "QPushButton:disabled{background:#bdc3c7;color:#fff;}"
        )
        shp_lay.addWidget(self.btn_agregar_shp)
        content_layout.addWidget(shp_card)

        def _limpiar_cache_shp():
            import sys
            if 'vistas.captura_datos' in sys.modules:
                mod = sys.modules['vistas.captura_datos']
                if hasattr(mod, '_SHP_VEG_CACHE'):
                    mod._SHP_VEG_CACHE.clear()

        def _rebuild_shp_ui():
            """Reconstruye las filas de la lista de SHP."""
            while self.shp_lista_lay.count():
                item = self.shp_lista_lay.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            if not self._shp_rutas:
                lbl_vacio = QLabel("Sin archivos SHP configurados")
                lbl_vacio.setStyleSheet(
                    "font-size:11px; color:#7f8c8d; font-style:italic;"
                    " padding:4px 8px; background:#fff; border:1px solid #d5dbdb;"
                    " border-radius:6px;"
                )
                self.shp_lista_lay.addWidget(lbl_vacio)
            else:
                for idx, ruta in enumerate(self._shp_rutas):
                    fila = QFrame()
                    fila.setStyleSheet(
                        "QFrame{background:#eafaf1; border:1px solid #a9dfbf;"
                        " border-radius:6px; padding:2px;}"
                    )
                    fila_lay = QHBoxLayout(fila)
                    fila_lay.setContentsMargins(8, 4, 8, 4)
                    fila_lay.setSpacing(6)

                    num_lbl = QLabel(f"<b>{idx + 1}.</b>")
                    num_lbl.setStyleSheet("font-size:11px; color:#1a5c3a; min-width:16px;")
                    nombre = os.path.basename(ruta)
                    lbl = QLabel(nombre)
                    lbl.setStyleSheet("font-size:11px; color:#1a5c3a;")
                    lbl.setToolTip(ruta)

                    btn_q = QPushButton("✖")
                    btn_q.setFixedSize(24, 24)
                    btn_q.setStyleSheet(
                        "QPushButton{background:#e74c3c;color:white;border-radius:5px;"
                        " font-size:10px;font-weight:bold;border:none;padding:0;}"
                        "QPushButton:hover{background:#c0392b;}"
                    )
                    btn_q.setToolTip(f"Quitar: {ruta}")
                    btn_q.clicked.connect(lambda _, i=idx: _quitar_shp(i))

                    fila_lay.addWidget(num_lbl)
                    fila_lay.addWidget(lbl, 1)
                    fila_lay.addWidget(btn_q)
                    self.shp_lista_lay.addWidget(fila)

            self.btn_agregar_shp.setEnabled(len(self._shp_rutas) < 5)

        def _agregar_shp():
            if not self.estudio_id:
                QMessageBox.warning(self, "SHP Vegetación", "Abre un estudio primero.")
                return
            if len(self._shp_rutas) >= 5:
                QMessageBox.information(self, "SHP Vegetación", "Ya hay 5 archivos SHP configurados.")
                return
            ruta, _ = QFileDialog.getOpenFileName(
                self, "Seleccionar SHP de Vegetación", "",
                "Shapefiles (*.shp)"
            )
            if not ruta:
                return
            if ruta in self._shp_rutas:
                QMessageBox.information(self, "SHP Vegetación", "Este archivo ya está en la lista.")
                return
            self._shp_rutas.append(ruta)
            guardar_shp_vegetacion(self.estudio_id, self._shp_rutas)
            _limpiar_cache_shp()
            _rebuild_shp_ui()

        def _quitar_shp(idx):
            if idx < 0 or idx >= len(self._shp_rutas):
                return
            self._shp_rutas.pop(idx)
            guardar_shp_vegetacion(self.estudio_id, self._shp_rutas)
            _limpiar_cache_shp()
            _rebuild_shp_ui()

        self.btn_agregar_shp.clicked.connect(_agregar_shp)
        self._rebuild_shp_ui = _rebuild_shp_ui
        _rebuild_shp_ui()

        botones = QHBoxLayout()
        botones.setSpacing(12)
        self.btn_modificar = QPushButton("Modificar")
        self.btn_modificar.setStyleSheet("background-color: #3498db;")
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setStyleSheet("background-color: #2ecc71;")
        self.btn_guardar.setEnabled(False)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setStyleSheet("background-color: #e74c3c;")
        self.btn_cancelar.setVisible(False)
        self.btn_resetear_ids = QPushButton("🔢 Resetear IDs")
        self.btn_resetear_ids.setStyleSheet("background-color: #7f8c8d;")
        self.btn_resetear_ids.setToolTip(
            "Resetea los contadores de ID de las tablas de captura al valor máximo actual.\n"
            "Si las tablas están vacías, el próximo registro comenzará desde 1."
        )
        self.btn_resetear_ids.clicked.connect(self._resetear_ids)
        botones.addStretch()
        botones.addWidget(self.btn_resetear_ids)
        botones.addWidget(self.btn_modificar)
        botones.addWidget(self.btn_guardar)
        botones.addWidget(self.btn_cancelar)
        content_layout.addLayout(botones)

        self.btn_modificar.clicked.connect(self.toggle_edit_mode)
        self.btn_guardar.clicked.connect(self.guardar)
        self.btn_cancelar.clicked.connect(self.cancelar)

        if datos:
            self.cargar_datos(datos)

    def limpiar_layout(self, layout):
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self.limpiar_layout(item.layout())

    def crear_display_card(self, titulo, widget):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#ffffff; border:1px solid #dcdcdc; border-radius:12px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(8)

        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet("font-weight:bold; font-size:14px; color: #2c3e50;")
        label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(label_titulo)
        card_layout.addWidget(widget)

        return card

    def crear_banner_card(self, widget):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#fff8c6; border:1px solid #f7e47d; border-radius:16px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(0)
        card_layout.addWidget(widget)

        return card

    def crear_colored_card(self, titulo, widget, bg_color, title_bg="#ffffff"):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            f"background:{bg_color}; border:1px solid transparent; border-radius:16px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 18, 18, 18)
        card_layout.setSpacing(12)

        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet(
            f"font-weight:bold; font-size:14px; color:#2c3e50; background:{title_bg}; padding:8px 12px; border-radius:12px;"
        )
        label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(label_titulo)
        card_layout.addWidget(widget)

        return card

    def crear_section_card(self, titulo, widget):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#ffffff; border:1px solid #dcdcdc; border-radius:12px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)

        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet("font-weight:bold; font-size:14px; color: #2c3e50;")
        label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(label_titulo)
        card_layout.addWidget(widget)

        return card

    def crear_card(self, titulo, contenido, detalle=None):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#ffffff; border:1px solid #ffffff; border-radius:10px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(4)

        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet("font-weight:bold; font-size:12px; color:#2c3e50;")
        card_layout.addWidget(label_titulo)

        label_contenido = QLabel(contenido)
        label_contenido.setStyleSheet("font-size:13px; color:#2c3e50;")
        label_contenido.setWordWrap(True)
        card_layout.addWidget(label_contenido)

        if detalle is not None and detalle != "":
            label_detalle = QLabel(detalle)
            label_detalle.setStyleSheet("color:#5f6b78; font-size:12px;")
            label_detalle.setWordWrap(True)
            card_layout.addWidget(label_detalle)

        return card

    def crear_small_card(self, titulo, contenido, detalle=None, editable=False):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#ffffff; border:1px solid #ffffff; border-radius:10px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(6)

        if editable:
            title_field = QLineEdit(titulo)
            title_field.setStyleSheet("font-weight:bold; font-size:13px; color:#2c3e50; background:#f7f9fb; border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            title_field.textChanged.connect(self.on_field_changed)
            card_layout.addWidget(title_field)

            content_field = QLineEdit(contenido)
            content_field.setStyleSheet("font-size:12px; color:#2c3e50; background:#f7f9fb; border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            content_field.textChanged.connect(self.on_field_changed)
            card_layout.addWidget(content_field)

            if detalle is not None and detalle != "":
                label_detalle = QLabel(detalle)
                label_detalle.setStyleSheet("color:#5f6b78; font-size:11px;")
                label_detalle.setWordWrap(True)
                card_layout.addWidget(label_detalle)

            return card, {"nombre": title_field, "cientifico": content_field}

        label_titulo = QLabel(titulo)
        label_titulo.setStyleSheet("font-weight:bold; font-size:13px; color:#2c3e50;")
        card_layout.addWidget(label_titulo)

        label_contenido = QLabel(contenido)
        label_contenido.setStyleSheet("font-size:12px; color:#2c3e50;")
        label_contenido.setWordWrap(True)
        card_layout.addWidget(label_contenido)

        if detalle is not None and detalle != "":
            label_detalle = QLabel(detalle)
            label_detalle.setStyleSheet("color:#5f6b78; font-size:11px;")
            label_detalle.setWordWrap(True)
            card_layout.addWidget(label_detalle)

        return card, None

    def actualizar_cientifico_label(self, combo, label):
        nombre = combo.currentText().strip()
        if nombre == self.especies_placeholder:
            label.setText("")
        else:
            label.setText(self.lista_especies.get(nombre, ""))
        self.on_field_changed()

    def get_especies_seleccionadas(self, exclude_index=None):
        seleccionadas = []
        for idx, item in enumerate(self.current_data.get("especies", [])):
            if idx == exclude_index:
                continue
            nombre = item.get("nombre", "") if isinstance(item, dict) else str(item)
            if nombre:
                seleccionadas.append(nombre)
        return seleccionadas

    def get_especies_disponibles(self, exclude_index=None):
        seleccionadas = self.get_especies_seleccionadas(exclude_index=exclude_index)
        return [nombre for nombre in sorted(self.lista_especies.keys()) if nombre not in seleccionadas]

    def refresh_especies_comboboxes(self):
        seleccionadas = self.get_especies_seleccionadas()
        for index, fields in enumerate(self.especies_fields):
            combo = fields.get("nombre")
            if combo is None:
                continue

            actual = combo.currentText()
            if actual == self.especies_placeholder:
                actual = ""

            disponibles = [nombre for nombre in sorted(self.lista_especies.keys()) if nombre not in seleccionadas]
            if actual and actual not in disponibles:
                disponibles.append(actual)
            disponibles = sorted(disponibles)

            combo.blockSignals(True)
            combo.clear()
            combo.addItem(self.especies_placeholder)
            combo.addItems(disponibles)
            if actual and actual in self.lista_especies:
                combo.setCurrentText(actual)
            else:
                combo.setCurrentIndex(0)
            combo.blockSignals(False)

    def actualizar_especie_row(self, index, combo, label):
        nombre = combo.currentText().strip()
        if nombre == self.especies_placeholder:
            nombre = ""

        if index is not None and 0 <= index < len(self.current_data.get("especies", [])):
            self.current_data["especies"][index]["nombre"] = nombre
            self.current_data["especies"][index]["cientifico"] = self.lista_especies.get(nombre, "")
            label.setText(self.current_data["especies"][index]["cientifico"])

        self.refresh_especies_comboboxes()
        self.on_field_changed()

    def crear_especie_chip(self, nombre, cientifico):
        chip = QFrame()
        chip.setFrameShape(QFrame.Shape.StyledPanel)
        chip.setStyleSheet("background:#ffffff; border:none; border-radius:12px;")
        chip_layout = QVBoxLayout(chip)
        chip_layout.setContentsMargins(12, 10, 12, 10)
        chip_layout.setSpacing(4)

        label_nombre = QLabel(nombre)
        label_nombre.setStyleSheet("font-weight:bold; font-size:13px; color:#2c3e50;")
        label_nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        chip_layout.addWidget(label_nombre)

        label_cientifico = QLabel(cientifico)
        label_cientifico.setStyleSheet("font-size:11px; color:#5f6b78;")
        label_cientifico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label_cientifico.setWordWrap(True)
        font = label_cientifico.font()
        font.setItalic(True)
        label_cientifico.setFont(font)
        chip_layout.addWidget(label_cientifico)

        return chip, None

    def crear_especie_row(self, nombre="", editable=False, index=None):
        if editable:
            row = QFrame()
            row.setFrameShape(QFrame.Shape.StyledPanel)
            row.setStyleSheet("background:#ffffff; border:1px solid #dcdcdc; border-radius:12px;")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 8, 12, 8)
            row_layout.setSpacing(10)

            combo = QComboBox()
            combo.addItem(self.especies_placeholder)
            disponibles = self.get_especies_disponibles(exclude_index=index)
            if nombre and nombre not in disponibles and nombre != self.especies_placeholder:
                disponibles.append(nombre)
            combo.addItems(sorted(disponibles))
            if nombre and nombre in self.lista_especies:
                combo.setCurrentText(nombre)
            else:
                combo.setCurrentIndex(0)

            label_cientifico = QLabel(self.lista_especies.get(combo.currentText(), ""))
            if combo.currentText() == self.especies_placeholder:
                label_cientifico.setText("")
            label_cientifico.setStyleSheet("color:#5f6b78; font-size:12px;")
            label_cientifico.setFixedWidth(220)
            font = label_cientifico.font()
            font.setItalic(True)
            label_cientifico.setFont(font)

            combo.currentTextChanged.connect(lambda _, idx=index, combo=combo, label=label_cientifico: self.actualizar_especie_row(idx, combo, label))
            combo.setFixedWidth(240)
            row_layout.addWidget(combo)
            row_layout.addWidget(label_cientifico, 1)

            btn_eliminar = QPushButton("Eliminar")
            btn_eliminar.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px; padding:6px;")
            btn_eliminar.clicked.connect(lambda _, index=index: self.eliminar_especie(index))
            row_layout.addWidget(btn_eliminar)

            return row, {"nombre": combo, "cientifico": label_cientifico, "widget": row}

        return self.crear_especie_chip(nombre, self.lista_especies.get(nombre, ""))

    def crear_subrodal_row(self, nombre="", superficie="", editable=False, rodal_index=None, subrodal_index=None):
        row = QFrame()
        row.setFrameShape(QFrame.Shape.StyledPanel)
        row.setStyleSheet("background:#f7f9fb; border:1px solid #dcdcdc; border-radius:10px;")
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(10, 8, 10, 8)
        row_layout.setSpacing(4)

        if editable:
            fields_row = QHBoxLayout()
            fields_row.setSpacing(8)

            nombre_field = QLineEdit(nombre)
            nombre_field.setStyleSheet("border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            nombre_field.textChanged.connect(self.on_field_changed)
            nombre_field.setPlaceholderText("Nombre subrodal")
            fields_row.addWidget(nombre_field, 2)

            superficie_text = "" if superficie is None else str(superficie)
            superficie_field = QLineEdit(superficie_text)
            superficie_field.setStyleSheet("border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            superficie_field.textChanged.connect(self.on_field_changed)
            superficie_field.setPlaceholderText("Superficie ha")
            fields_row.addWidget(superficie_field, 1)

            btn_eliminar = QPushButton("X")
            btn_eliminar.setFixedWidth(30)
            btn_eliminar.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px;")
            btn_eliminar.clicked.connect(lambda _, r_index=rodal_index, s_index=subrodal_index: self.eliminar_subrodal(r_index, s_index))
            fields_row.addWidget(btn_eliminar)

            row_layout.addLayout(fields_row)

            label_error = QLabel("")
            label_error.setStyleSheet("color:#c0392b; font-size:11px;")
            row_layout.addWidget(label_error)

            return row, {"nombre": nombre_field, "superficie": superficie_field, "error_label": label_error, "widget": row}

        label = QLabel(f"{nombre}: {superficie} ha")
        label.setStyleSheet("font-size:12px; color:#5f6b78;")
        return label, None

    def crear_rodal_card(self, nombre, superficie, subrodales=None, editable=False, rodal_index=None):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(
            "background:#ffffff; border:1px solid #ffffff; border-radius:10px;"
        )

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(10)

        if editable:
            top_row = QHBoxLayout()
            top_row.setSpacing(10)

            title_field = QLineEdit(nombre)
            title_field.setStyleSheet("font-weight:bold; font-size:13px; color:#2c3e50; background:#f7f9fb; border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            title_field.textChanged.connect(lambda _: self.actualizar_rodal_nombre(rodal_index, title_field))
            top_row.addWidget(title_field, 2)

            superficie_text = "" if superficie is None else str(superficie)
            superficie_field = QLineEdit(superficie_text)
            superficie_field.setStyleSheet("font-size:12px; color:#2c3e50; background:#f7f9fb; border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
            superficie_field.textChanged.connect(self.on_field_changed)
            top_row.addWidget(superficie_field, 1)

            btn_eliminar = QPushButton("Eliminar rodal")
            btn_eliminar.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px; padding:8px;")
            btn_eliminar.clicked.connect(lambda _, index=rodal_index: self.eliminar_rodal(index))
            top_row.addWidget(btn_eliminar)

            card_layout.addLayout(top_row)

            subrodales_layout = QVBoxLayout()
            subrodales_layout.setSpacing(8)
            sub_fields = []

            if subrodales:
                for sub_index, subrodal in enumerate(subrodales):
                    sub_widget, sub_field = self.crear_subrodal_row(
                        subrodal.get("nombre", ""),
                        subrodal.get("superficie", ""),
                        editable=True,
                        rodal_index=rodal_index,
                        subrodal_index=sub_index
                    )
                    subrodales_layout.addWidget(sub_widget)
                    if sub_field:
                        sub_fields.append(sub_field)

            card_layout.addLayout(subrodales_layout)

            btn_add_subrodal = QPushButton("+ Agregar subrodal")
            btn_add_subrodal.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:8px;")
            btn_add_subrodal.clicked.connect(lambda _, index=rodal_index: self.agregar_subrodal(index))
            card_layout.addWidget(btn_add_subrodal)

            label_error = QLabel("")
            label_error.setStyleSheet("color:#c0392b; font-size:12px;")
            card_layout.addWidget(label_error)

            fields = {
                "nombre": title_field,
                "superficie": superficie_field,
                "subrodales": sub_fields,
                "error_label": label_error,
                "widget": card
            }
            return card, fields

        label_titulo = QLabel(nombre)
        label_titulo.setStyleSheet("font-weight:bold; font-size:13px; color:#2c3e50;")
        card_layout.addWidget(label_titulo)

        label_superficie = QLabel(f"{superficie} ha")
        label_superficie.setStyleSheet("font-size:12px; color:#2c3e50;")
        card_layout.addWidget(label_superficie)

        if subrodales:
            sub_text = "Subrodalizado: Sí"
            detalle = "\n".join([f"{r['nombre']}: {r['superficie']} ha" for r in subrodales])
            label_detalle = QLabel(f"{sub_text}\n{detalle}")
            label_detalle.setStyleSheet("color:#5f6b78; font-size:11px;")
            label_detalle.setWordWrap(True)
            card_layout.addWidget(label_detalle)

        return card, None

    def agregar_especie(self):
        self.current_data.setdefault("especies", [])
        self.current_data["especies"].append({"nombre": "", "cientifico": ""})
        self.build_especies()
        self.on_field_changed()

    def eliminar_especie(self, index):
        if index is None or index < 0 or index >= len(self.current_data.get("especies", [])):
            return
        self.current_data["especies"].pop(index)
        self.build_especies()
        self.on_field_changed()

    def obtener_siguiente_numero_rodal(self):
        max_num = 0
        for rodal in self.current_data.get("rodales", []):
            nombre = rodal.get("nombre", "")
            if nombre.startswith("Rodal "):
                try:
                    num = int(nombre.replace("Rodal ", ""))
                    max_num = max(max_num, num)
                except ValueError:
                    continue
        return max_num + 1

    def obtener_siguiente_numero_subrodal(self, rodal_index):
        subrodales = self.current_data.get("rodales", [])[rodal_index].get("subrodales", [])
        max_num = 0
        for subrodal in subrodales:
            nombre = subrodal.get("nombre", "")
            if nombre.startswith(f"R{rodal_index + 1} - Sub "):
                try:
                    num = int(nombre.replace(f"R{rodal_index + 1} - Sub ", ""))
                    max_num = max(max_num, num)
                except ValueError:
                    continue
        return max_num + 1

    def agregar_rodal(self):
        self.current_data.setdefault("rodales", [])
        siguiente_num = self.obtener_siguiente_numero_rodal()
        self.current_data["rodales"].append({
            "nombre": f"Rodal {siguiente_num}",
            "superficie": 0,
            "subrodales": []
        })
        self.build_rodales()
        self.on_field_changed()

    def generar_prefijo_subrodal(self, rodal_nombre, rodal_index):
        if not rodal_nombre:
            return f"R{rodal_index + 1}"

        match = re.search(r"R(?:odal )?(\d+)", rodal_nombre, re.IGNORECASE)
        if match:
            return f"R{match.group(1)}"

        return f"R{rodal_index + 1}"

    def actualizar_nombres_subrodales(self, rodal_index):
        rodales = self.current_data.get("rodales", [])
        if rodal_index is None or rodal_index < 0 or rodal_index >= len(rodales):
            return

        rodal = rodales[rodal_index]
        prefijo = self.generar_prefijo_subrodal(rodal.get("nombre", ""), rodal_index)
        subrodales = rodal.setdefault("subrodales", [])
        for sub_index, subrodal in enumerate(subrodales, start=1):
            nombre_actual = subrodal.get("nombre", "")
            if not nombre_actual or re.match(rf"R(?:odal )?\d+ - Sub \d+", nombre_actual, re.IGNORECASE):
                subrodal["nombre"] = f"{prefijo} - Sub {sub_index}"

    def actualizar_rodal_nombre(self, rodal_index, title_field):
        nuevo_nombre = title_field.text().strip()
        if rodal_index is not None and 0 <= rodal_index < len(self.current_data.get("rodales", [])):
            self.current_data["rodales"][rodal_index]["nombre"] = nuevo_nombre
            self.actualizar_nombres_subrodales(rodal_index)
        self.on_field_changed()

    def eliminar_rodal(self, index):
        if index is None or index < 0 or index >= len(self.current_data.get("rodales", [])):
            return
        self.current_data["rodales"].pop(index)
        self.build_rodales()
        self.on_field_changed()

    def agregar_subrodal(self, rodal_index):
        if rodal_index is None or rodal_index < 0 or rodal_index >= len(self.current_data.get("rodales", [])):
            return
        self.current_data["rodales"][rodal_index].setdefault("subrodales", [])
        siguiente_num = self.obtener_siguiente_numero_subrodal(rodal_index)
        self.current_data["rodales"][rodal_index]["subrodales"].append({
            "nombre": f"R{rodal_index + 1} - Sub {siguiente_num}",
            "superficie": 0
        })
        self.build_rodales()
        self.on_field_changed()

    def eliminar_subrodal(self, rodal_index, subrodal_index):
        if rodal_index is None or rodal_index < 0 or rodal_index >= len(self.current_data.get("rodales", [])):
            return
        subrodales = self.current_data["rodales"][rodal_index].get("subrodales", [])
        if subrodal_index is None or subrodal_index < 0 or subrodal_index >= len(subrodales):
            return
        subrodales.pop(subrodal_index)
        self.build_rodales()
        self.on_field_changed()

    def on_field_changed(self):
        if self.edit_mode:
            valid = self.validar_totales()
            self.btn_guardar.setEnabled(valid)

    def validar_totales(self):
        if not self.edit_mode:
            self.label_validacion.setText("")
            return True

        superficie_text = self.superficie.text().replace(",", "").strip()
        try:
            total_superficie = float(superficie_text) if superficie_text else 0.0
            self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background:#ffffff; border:1px solid #2ecc71; border-radius:16px; text-align: center;")
        except ValueError:
            self.label_validacion.setText("Superficie total inválida.")
            self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background:#ffffff; border:2px solid #c0392b; border-radius:16px; text-align: center;")
            return False

        suma_total = 0.0
        valid = True

        if not self.rodales_fields:
            self.label_validacion.setText("")
            return valid

        for fields in self.rodales_fields:
            nombre_rodal = fields["nombre"].text().strip()
            superficie_rodal_text = fields["superficie"].text().replace(",", "").strip()
            try:
                superficie_rodal = float(superficie_rodal_text) if superficie_rodal_text else 0.0
                fields["superficie"].setStyleSheet("font-size:12px; color:#2c3e50; background:#f7f9fb; border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
                fields["error_label"].setText("")
            except ValueError:
                fields["error_label"].setText("Superficie de rodal inválida.")
                fields["superficie"].setStyleSheet("border:2px solid #c0392b;")
                valid = False
                continue

            if fields.get("subrodales"):
                for sub_fields in fields["subrodales"]:
                    sub_superficie_text = sub_fields["superficie"].text().replace(",", "").strip()
                    try:
                        float(sub_superficie_text) if sub_superficie_text else 0.0
                        sub_fields["superficie"].setStyleSheet("border:1px solid #dcdcdc; border-radius:8px; padding:6px;")
                        sub_fields["error_label"].setText("")
                    except ValueError:
                        sub_fields["superficie"].setStyleSheet("border:2px solid #c0392b;")
                        sub_fields["error_label"].setText("Superficie inválida")
                        valid = False

            suma_total += superficie_rodal

        diferencia_total = round(total_superficie - suma_total, 3)
        if diferencia_total != 0:
            self.label_validacion.setText(f"Suma de rodales/subrodales difiere {diferencia_total} ha")
            self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background:#ffffff; border:2px solid #c0392b; border-radius:16px; text-align: center;")
            valid = False
        else:
            if valid:
                self.label_validacion.setText("")
                self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background:#ffffff; border:1px solid #2ecc71; border-radius:16px; text-align: center;")

        return valid

    def cargar_datos(self, datos, modo_edicion=False):
        self.current_data = datos or {}
        self.original_data = copy.deepcopy(self.current_data) if datos else {}
        self.edit_mode = modo_edicion
        self.estudio_id = self.current_data.get("id_estudio")

        superficie_value = self.current_data.get("superficie", "")
        if superficie_value is None:
            superficie_value = ""

        self.nombre.setText(str(self.current_data.get("nombre", "")))
        self.superficie.setText(str(superficie_value))
        self.superficie.setReadOnly(not self.edit_mode)
        if self.edit_mode:
            self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background:#ffffff; border:1px solid #d6eaf8; border-radius:16px; text-align: center;")
        else:
            self.superficie.setStyleSheet("font-size:32px; color:#2c3e50; font-weight:bold; background: transparent; border: none; text-align: center;")

        self.build_especies()
        self.build_rodales()
        self.build_coords()

        if self.edit_mode:
            valid = self.validar_totales()
            self.btn_guardar.setEnabled(valid)
        else:
            self.btn_guardar.setEnabled(False)
        self.btn_modificar.setVisible(not self.edit_mode)
        self.btn_cancelar.setVisible(self.edit_mode)

        # Actualizar lista SHP
        if self.estudio_id:
            self._shp_rutas = obtener_shp_vegetacion(self.estudio_id)
            self._rebuild_shp_ui()

    def build_especies(self):
        self.limpiar_layout(self.especies_layout)
        self.especies_fields = []
        especies = self.current_data.get("especies", [])

        if not especies and not self.edit_mode:
            self.especies_layout.addWidget(QLabel("No hay especies seleccionadas"))
        else:
            if self.edit_mode:
                for index, item in enumerate(especies):
                    nombre = item.get("nombre", "") if isinstance(item, dict) else str(item)
                    card, fields = self.crear_especie_row(nombre, editable=self.edit_mode, index=index)
                    if fields:
                        self.especies_fields.append(fields)
                    self.especies_layout.addWidget(card)
            else:
                row_layout = QHBoxLayout()
                row_layout.setSpacing(12)
                row_layout.setContentsMargins(0, 0, 0, 0)
                for index, item in enumerate(especies):
                    nombre = item.get("nombre", "") if isinstance(item, dict) else str(item)
                    cientifico = item.get("cientifico", "") if isinstance(item, dict) else self.lista_especies.get(nombre, "")
                    card, _ = self.crear_especie_chip(nombre, cientifico)
                    row_layout.addWidget(card)
                    if (index + 1) % 3 == 0:
                        self.especies_layout.addLayout(row_layout)
                        row_layout = QHBoxLayout()
                        row_layout.setSpacing(12)
                        row_layout.setContentsMargins(0, 0, 0, 0)
                if row_layout.count() > 0:
                    self.especies_layout.addLayout(row_layout)

        if self.edit_mode:
            btn_add = QPushButton("+ Agregar especie")
            btn_add.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:10px;")
            btn_add.clicked.connect(self.agregar_especie)
            self.especies_layout.addWidget(btn_add)

    def build_rodales(self):
        self.limpiar_layout(self.rodales_layout)
        self.rodales_fields = []
        rodales = self.current_data.get("rodales", [])

        if not rodales and not self.edit_mode:
            self.rodales_layout.addWidget(QLabel("No hay rodales definidos"))
        else:
            row = None
            for index, rodal in enumerate(rodales):
                if index % 5 == 0:
                    if row is not None:
                        self.rodales_layout.addLayout(row)
                    row = QHBoxLayout()
                    row.setSpacing(16)
                nombre = rodal.get("nombre", "")
                superficie = rodal.get("superficie", "")
                subrodales = rodal.get("subrodales", [])
                card, fields = self.crear_rodal_card(nombre, superficie, subrodales=subrodales, editable=self.edit_mode, rodal_index=index)
                if fields:
                    self.rodales_fields.append(fields)
                row.addWidget(card)
            if row is not None:
                self.rodales_layout.addLayout(row)

        if self.edit_mode:
            btn_add = QPushButton("+ Agregar rodal")
            btn_add.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:10px;")
            btn_add.clicked.connect(self.agregar_rodal)
            self.rodales_layout.addWidget(btn_add)

    def build_coords(self):
        self.limpiar_layout(self.coords_row_layout)
        coords = self.current_data.get("coordenadas", {})
        nombres = {
            "N": "📍 Norte",
            "S": "📍 Sur",
            "E": "📍 Este",
             "O": "📍 OESTE"
        }
        for key in ["N", "S", "E", "O"]:
            valor = coords.get(key, "")
            contenido = str(valor) if valor else "No definido"
            self.coords_row_layout.addWidget(self.crear_card(nombres[key], contenido))

        self.mostrar_mapa(coords)

    def mostrar_mapa(self, coords):
        if folium is None:
            self.webview.setHtml("<html><body><h3 style='font-family:sans-serif; color:#2c3e50;'>Instala folium para mostrar el mapa.</h3></body></html>")
            return
        try:
            north = float(coords.get("N", 0) or 0)
            south = float(coords.get("S", 0) or 0)
            east = float(coords.get("E", 0) or 0)
            west = float(coords.get("O", 0) or 0)
            if north == 0 and south == 0 and east == 0 and west == 0:
                raise ValueError("Coordenadas no definidas")

            center = [(north + south) / 2, (east + west) / 2]
            bounds = [[south, west], [north, east]]

            fig = folium.Figure()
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

            # Renderizar capas GIS almacenadas si existen
            layers_rendered = False
            if self.estudio_id:
                try:
                    capas = obtener_capas_gis_estudio(self.estudio_id)
                    _ESTILOS = {
                        "predio_total": {"color": "#264653", "fillColor": "#E9C46A", "weight": 2.5, "fillOpacity": 0.25},
                        "rodales":      {"color": "#1D3557", "fillColor": "#43AA8B", "weight": 2.0, "fillOpacity": 0.30},
                        "subrodales":   {"color": "#457B9D", "fillColor": "#A8DADC", "weight": 1.5, "fillOpacity": 0.30},
                    }
                    for capa in capas:
                        if capa.get("geojson"):
                            cat = capa.get("categoria", "")
                            est = _ESTILOS.get(cat, {"color": capa.get("outline_color", "#333333"),
                                                     "fillColor": capa.get("fill_color", "#3388ff"),
                                                     "weight": 2, "fillOpacity": 0.3})
                            folium.GeoJson(
                                capa["geojson"],
                                name=capa.get("nombre", cat.replace("_", " ").title()),
                                style_function=lambda f, e=est: {
                                    "color": e["color"],
                                    "fillColor": e["fillColor"],
                                    "weight": e["weight"],
                                    "fillOpacity": e["fillOpacity"],
                                },
                                tooltip=capa.get("nombre", "")
                            ).add_to(m)
                            layers_rendered = True
                except Exception:
                    pass

            # Rectángulo de límite aproximado si no hay capas GIS
            if not layers_rendered:
                folium.Rectangle(
                    bounds=bounds,
                    color="#1abc9c",
                    weight=2.5,
                    fill=True,
                    fill_color="#1abc9c",
                    fill_opacity=0.15,
                    dash_array="6",
                    tooltip="Límite aproximado del predio"
                ).add_to(m)

            m.fit_bounds(bounds, padding=(20, 20))
            folium.LayerControl(collapsed=False).add_to(m)

            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".html")
            fig.save(tmp.name)
            tmp.close()

            with open(tmp.name, "r", encoding="utf-8") as f:
                html = f.read()

            # Inyectar indicador estático de norte (esquina superior izquierda)
            north_arrow = (
                "<div id='north-arrow' style='"
                "position:fixed;top:72px;left:10px;z-index:9999;"
                "background:white;border-radius:50%;width:38px;height:38px;"
                "display:flex;align-items:center;justify-content:center;"
                "box-shadow:0 2px 6px rgba(0,0,0,0.35);font-size:22px;"
                "cursor:default;border:1.5px solid #bdc3c7;'"
                " title='Norte'>&#x1F9ED;</div>"
            )
            html = html.replace("</body>", north_arrow + "\n</body>")

            self.webview.setHtml(html)
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
        except Exception:
            self.webview.setHtml("<html><body><h3 style='font-family:sans-serif; color:#2c3e50;'>No hay límites válidos para mostrar en el mapa.</h3></body></html>")

    def expandir_mapa(self):
        self.overlay.setGeometry(self.rect())
        self.overlay.show()

        def copiar(html):
            self.webview_full.setHtml(html)

        self.webview.page().toHtml(copiar)

    def cerrar_mapa(self):
        self.overlay.hide()

    def toggle_edit_mode(self):
        if not self.current_data:
            return
        if not self.edit_mode:
            self.cargar_datos(self.current_data, modo_edicion=True)

    def cancelar(self):
        if not self.edit_mode:
            return
        if self.estudio_id:
            datos = obtener_estudio_por_id(self.estudio_id) or self.original_data
        else:
            datos = self.original_data
        self.cargar_datos(datos, modo_edicion=False)

    def _resetear_ids(self):
        respuesta = QMessageBox.question(
            self,
            "Resetear IDs",
            "¿Estás seguro de que deseas resetear los contadores de ID?\n\n"
            "Los IDs de los registros existentes NO cambian.\n"
            "El próximo registro nuevo empezará desde el número inmediatamente "
            "después del último existente (o desde 1 si las tablas están vacías).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if respuesta == QMessageBox.StandardButton.Yes:
            try:
                resetear_secuencias_ids()
                QMessageBox.information(self, "Listo", "Contadores de ID reseteados correctamente.")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"No se pudo resetear los contadores:\n{e}")

    def guardar(self):
        if not self.edit_mode:
            return

        if not self.validar_totales():
            QMessageBox.warning(self, "Guardar", "La superficie total o las superficies de rodal/subrodal no coinciden.")
            return

        superficie_text = self.superficie.text().replace(",", "").strip()
        try:
            superficie = float(superficie_text)
        except ValueError:
            QMessageBox.warning(self, "Guardar", "La superficie debe ser un número válido.")
            return

        especies = []
        for fields in self.especies_fields:
            nombre = fields["nombre"].currentText().strip() if hasattr(fields["nombre"], "currentText") else fields["nombre"].text().strip()
            if nombre == self.especies_placeholder:
                nombre = ""
            cientifico = fields["cientifico"].text().strip()
            if nombre:
                especies.append({"nombre": nombre, "cientifico": cientifico})

        rodales = []
        for fields in self.rodales_fields:
            nombre = fields["nombre"].text().strip()
            superficie_text = fields["superficie"].text().replace(",", "").strip()
            try:
                superficie_rodal = float(superficie_text) if superficie_text else 0.0
            except ValueError:
                QMessageBox.warning(self, "Guardar", "La superficie de un rodal debe ser un número válido.")
                return

            subrodales = []
            for sub_fields in fields.get("subrodales", []):
                sub_nombre = sub_fields["nombre"].text().strip()
                sub_superficie_text = sub_fields["superficie"].text().replace(",", "").strip()
                try:
                    sub_superficie = float(sub_superficie_text) if sub_superficie_text else 0.0
                except ValueError:
                    QMessageBox.warning(self, "Guardar", "La superficie de un subrodal debe ser un número válido.")
                    return
                if sub_nombre:
                    subrodales.append({"nombre": sub_nombre, "superficie": sub_superficie})

            if nombre:
                rodales.append({"nombre": nombre, "superficie": superficie_rodal, "subrodales": subrodales})

        try:
            actualizar_estudio(
                self.estudio_id,
                superficie,
                especies=especies,
                rodales=rodales
            )
        except Exception as e:
            QMessageBox.warning(self, "Guardar", f"No se pudo guardar el estudio: {e}")
            return

        datos = obtener_estudio_por_id(self.estudio_id)
        if datos:
            self.cargar_datos(datos, modo_edicion=False)
            QMessageBox.information(self, "Guardar", "Cambios guardados correctamente.")
