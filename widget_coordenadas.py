# -*- coding: utf-8 -*-
"""
widget_coordenadas.py
=====================
Widget reutilizable de ingreso de coordenadas para el Sistema Forestal ETFNM.

Permite al usuario elegir el sistema de entrada:
  1. Grados Decimales     (DD)
  2. Grados Min. Seg.     (GMS)
  3. UTM

En cualquier caso, el valor final expuesto al exterior siempre es
Grados Decimales con máximo 6 decimales, listo para guardar en BD.

Uso típico en captura_datos.py:
    from widget_coordenadas import WidgetCoordenadas

    self.coord_widget = WidgetCoordenadas(parent=self)
    layout.addWidget(self.coord_widget)

    # Leer valores ya convertidos a DD:
    lat, lon = self.coord_widget.obtener_dd()   # puede retornar (None, None)

    # Conectar señal de cambio:
    self.coord_widget.coordenadas_cambiadas.connect(mi_slot)
"""

from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QLineEdit, QComboBox, QPushButton, QFrame,
    QCheckBox, QMessageBox, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QDoubleValidator, QRegularExpressionValidator
from PyQt6.QtCore import QRegularExpression

from utils_coordenadas import (
    validar_dd, validar_gms_campos, validar_utm_campos,
    ZONAS_UTM_MEXICO,
)


# ── Estilos internos ────────────────────────────────────────────────────────
_STYLE_INPUT = (
    "QLineEdit {"
    "  border: 1px solid #bdc3c7;"
    "  border-radius: 5px;"
    "  padding: 5px 7px;"
    "  background: white;"
    "  color: #2c3e50;"
    "  font-size: 12px;"
    "}"
    "QLineEdit:focus {"
    "  border: 1.5px solid #3498db;"
    "}"
)
_STYLE_OK    = "QLineEdit { background: #ccffcc; border: 1.5px solid #2ecc71; border-radius: 5px; padding: 5px 7px; color: #2c3e50; font-size:12px; }"
_STYLE_ERR   = "QLineEdit { background: #ffcccc; border: 1.5px solid #e74c3c; border-radius: 5px; padding: 5px 7px; color: #2c3e50; font-size:12px; }"
_STYLE_COMBO = (
    "QComboBox {"
    "  border: 1px solid #bdc3c7; border-radius: 5px;"
    "  padding: 4px 7px; background: white; color: #2c3e50; font-size: 12px;"
    "}"
    "QComboBox::drop-down { border: none; }"
    "QComboBox QAbstractItemView { color: #2c3e50; background: white;"
    "  selection-background-color: #3498db; selection-color: white; }"
)
_STYLE_BTN = (
    "QPushButton {"
    "  background-color: #2980b9; color: white; border-radius: 6px;"
    "  padding: 6px 14px; font-size: 12px; font-weight: bold;"
    "  border: 1.5px solid transparent;"
    "}"
    "QPushButton:hover { background-color: #3498db; border: 1.5px solid #e0e0e0; }"
    "QPushButton:pressed { background-color: #1f6591; }"
)
_STYLE_LABEL_RESULTADO = (
    "QLabel {"
    "  background: #eaf4ff; border: 1px solid #aed6f1;"
    "  border-radius: 6px; padding: 5px 10px;"
    "  color: #1a5276; font-size: 12px; font-weight: bold;"
    "}"
)


class WidgetCoordenadas(QWidget):
    """
    Widget compacto de ingreso de coordenadas con selector de sistema.

    Señales
    -------
    coordenadas_cambiadas(float lat, float lon):
        Emitida cada vez que se convierten coordenadas válidas.
    """

    coordenadas_cambiadas = pyqtSignal(float, float)

    # ── Sistema activo ───────────────────────────────────────────────────────
    SISTEMA_DD  = "Grados Decimales"
    SISTEMA_GMS = "Grados, Min., Seg."
    SISTEMA_UTM = "UTM"

    def __init__(self, estudio_data: dict = None, parent=None):
        super().__init__(parent)
        self._estudio_data   = estudio_data or {}
        self._lat_dd: float  = None   # valor resultante listo para guardar
        self._lon_dd: float  = None
        self._sistema_actual = self.SISTEMA_DD
        self._build_ui()

    # ── Construcción de la UI ────────────────────────────────────────────────
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # ── Fila 1: selector de sistema ──────────────────────────────────────
        fila_selector = QHBoxLayout()
        fila_selector.setSpacing(8)

        lbl_sistema = QLabel("Sistema de coordenadas:")
        lbl_sistema.setStyleSheet("font-weight: bold; font-size: 12px; color: #2c3e50;")
        fila_selector.addWidget(lbl_sistema)

        self.combo_sistema = QComboBox()
        self.combo_sistema.addItems([
            self.SISTEMA_DD,
            self.SISTEMA_GMS,
            self.SISTEMA_UTM,
        ])
        self.combo_sistema.setStyleSheet(_STYLE_COMBO)
        self.combo_sistema.setFixedWidth(200)
        self.combo_sistema.currentTextChanged.connect(self._on_sistema_changed)
        fila_selector.addWidget(self.combo_sistema)
        fila_selector.addStretch()
        root.addLayout(fila_selector)

        # ── Separador visual ─────────────────────────────────────────────────
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #dce8f0;")
        root.addWidget(sep)

        # ── Paneles de entrada (uno por sistema) ─────────────────────────────
        self.panel_dd  = self._build_panel_dd()
        self.panel_gms = self._build_panel_gms()
        self.panel_utm = self._build_panel_utm()

        root.addWidget(self.panel_dd)
        root.addWidget(self.panel_gms)
        root.addWidget(self.panel_utm)

        # Mostrar solo el panel activo
        self.panel_gms.setVisible(False)
        self.panel_utm.setVisible(False)

        # ── Resultado convertido ─────────────────────────────────────────────
        self.lbl_resultado = QLabel("Ingrese las coordenadas arriba.")
        self.lbl_resultado.setStyleSheet(_STYLE_LABEL_RESULTADO)
        self.lbl_resultado.setWordWrap(True)
        root.addWidget(self.lbl_resultado)

    # ── Panel: Grados Decimales ───────────────────────────────────────────────
    def _build_panel_dd(self) -> QWidget:
        panel = QWidget()
        lay   = QHBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Latitud (Y)
        self.dd_lat = QLineEdit()
        self.dd_lat.setPlaceholderText("Latitud  Ej. 22.782345")
        self.dd_lat.setStyleSheet(_STYLE_INPUT)
        self.dd_lat.setValidator(QDoubleValidator(-90.0, 90.0, 6))
        self.dd_lat.textChanged.connect(self._dd_on_change)
        lay.addWidget(self._wrap("Latitud (Y)", self.dd_lat), 1)

        # Longitud (X)
        self.dd_lon = QLineEdit()
        self.dd_lon.setPlaceholderText("Longitud  Ej. -102.543210")
        self.dd_lon.setStyleSheet(_STYLE_INPUT)
        self.dd_lon.setValidator(QDoubleValidator(-180.0, 180.0, 6))
        self.dd_lon.textChanged.connect(self._dd_on_change)
        lay.addWidget(self._wrap("Longitud (X)", self.dd_lon), 1)

        lay.addStretch()
        return panel

    # ── Panel: Grados Minutos Segundos ────────────────────────────────────────
    def _build_panel_gms(self) -> QWidget:
        panel = QWidget()
        lay   = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # --- Latitud ---
        lbl_lat = QLabel("Latitud (Y):")
        lbl_lat.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 12px;")
        lay.addWidget(lbl_lat)

        fila_lat = QHBoxLayout()
        fila_lat.setSpacing(8)

        self.gms_lat_g = self._input_gms("°", 3)
        self.gms_lat_m = self._input_gms("'", 2)
        self.gms_lat_s = self._input_gms('"', 6)

        self.gms_lat_hem = QComboBox()
        self.gms_lat_hem.addItems(["N", "S"])
        self.gms_lat_hem.setStyleSheet(_STYLE_COMBO)
        self.gms_lat_hem.setFixedWidth(60)
        self.gms_lat_hem.currentTextChanged.connect(self._gms_on_change)

        for w, lbl in [
            (self.gms_lat_g, "Grados"),
            (self.gms_lat_m, "Min."),
            (self.gms_lat_s, "Seg."),
            (self.gms_lat_hem, "Hem."),
        ]:
            fila_lat.addWidget(self._wrap(lbl, w))
        fila_lat.addStretch()
        lay.addLayout(fila_lat)

        # --- Longitud ---
        lbl_lon = QLabel("Longitud (X):")
        lbl_lon.setStyleSheet("font-weight: bold; color: #2c3e50; font-size: 12px;")
        lay.addWidget(lbl_lon)

        fila_lon = QHBoxLayout()
        fila_lon.setSpacing(8)

        self.gms_lon_g = self._input_gms("°", 3)
        self.gms_lon_m = self._input_gms("'", 2)
        self.gms_lon_s = self._input_gms('"', 6)

        self.gms_lon_hem = QComboBox()
        self.gms_lon_hem.addItems(["E", "O"])
        self.gms_lon_hem.setCurrentText("O")   # México está al oeste
        self.gms_lon_hem.setStyleSheet(_STYLE_COMBO)
        self.gms_lon_hem.setFixedWidth(60)
        self.gms_lon_hem.currentTextChanged.connect(self._gms_on_change)

        for w, lbl in [
            (self.gms_lon_g, "Grados"),
            (self.gms_lon_m, "Min."),
            (self.gms_lon_s, "Seg."),
            (self.gms_lon_hem, "Hem."),
        ]:
            fila_lon.addWidget(self._wrap(lbl, w))

        btn_conv_gms = QPushButton("⇄  Convertir a DD")
        btn_conv_gms.setStyleSheet(_STYLE_BTN)
        btn_conv_gms.clicked.connect(self._convertir_gms)
        fila_lon.addWidget(btn_conv_gms)
        fila_lon.addStretch()
        lay.addLayout(fila_lon)

        return panel

    # ── Panel: UTM ────────────────────────────────────────────────────────────
    def _build_panel_utm(self) -> QWidget:
        panel = QWidget()
        lay   = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        fila1 = QHBoxLayout()
        fila1.setSpacing(12)

        # Easting
        self.utm_easting = QLineEdit()
        self.utm_easting.setPlaceholderText("Ej. 683452")
        self.utm_easting.setStyleSheet(_STYLE_INPUT)
        self.utm_easting.setValidator(QDoubleValidator(100_000, 900_000, 2))
        fila1.addWidget(self._wrap("Easting (X, m)", self.utm_easting), 1)

        # Northing
        self.utm_northing = QLineEdit()
        self.utm_northing.setPlaceholderText("Ej. 2518340")
        self.utm_northing.setStyleSheet(_STYLE_INPUT)
        self.utm_northing.setValidator(QDoubleValidator(0, 10_000_000, 2))
        fila1.addWidget(self._wrap("Northing (Y, m)", self.utm_northing), 1)

        lay.addLayout(fila1)

        fila2 = QHBoxLayout()
        fila2.setSpacing(12)

        # Zona UTM con opciones de México precargadas
        self.combo_zona = QComboBox()
        self.combo_zona.setStyleSheet(_STYLE_COMBO)
        self.combo_zona.setEditable(True)
        for label, num in ZONAS_UTM_MEXICO:
            self.combo_zona.addItem(label, userData=num)
        # Default a zona 13 (Zacatecas)
        for i in range(self.combo_zona.count()):
            if self.combo_zona.itemData(i) == 13:
                self.combo_zona.setCurrentIndex(i)
                break
        fila2.addWidget(self._wrap("Zona UTM", self.combo_zona), 2)

        # Hemisferio Norte / Sur
        self.chk_norte = QCheckBox("Hemisferio Norte")
        self.chk_norte.setChecked(True)
        self.chk_norte.setStyleSheet("font-size: 12px; color: #2c3e50;")
        fila2.addWidget(self.chk_norte, 1)

        btn_conv_utm = QPushButton("⇄  Convertir a DD")
        btn_conv_utm.setStyleSheet(_STYLE_BTN)
        btn_conv_utm.clicked.connect(self._convertir_utm)
        fila2.addWidget(btn_conv_utm)

        fila2.addStretch()
        lay.addLayout(fila2)

        return panel

    # ── Helpers de construcción ───────────────────────────────────────────────
    def _wrap(self, titulo: str, widget: QWidget) -> QWidget:
        """Envuelve un widget con su etiqueta encima."""
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        lbl = QLabel(titulo)
        lbl.setStyleSheet("font-size: 11px; color: #555; font-weight: 600;")
        lay.addWidget(lbl)
        lay.addWidget(widget)
        return container

    def _input_gms(self, sufijo: str, max_chars: int) -> QLineEdit:
        """Crea un QLineEdit pequeño para un campo GMS."""
        le = QLineEdit()
        le.setPlaceholderText(sufijo)
        le.setMaxLength(max_chars)
        le.setFixedWidth(65)
        le.setStyleSheet(_STYLE_INPUT)
        le.setValidator(QDoubleValidator(0, 999, 4))
        le.textChanged.connect(self._gms_on_change)
        return le

    # ── Slots de cambio de sistema ────────────────────────────────────────────
    def _on_sistema_changed(self, texto: str):
        self._sistema_actual = texto
        self.panel_dd .setVisible(texto == self.SISTEMA_DD)
        self.panel_gms.setVisible(texto == self.SISTEMA_GMS)
        self.panel_utm.setVisible(texto == self.SISTEMA_UTM)
        # Limpiar resultado anterior
        self._lat_dd = None
        self._lon_dd = None
        self.lbl_resultado.setText("Ingrese las coordenadas en el sistema seleccionado.")
        self.lbl_resultado.setStyleSheet(_STYLE_LABEL_RESULTADO)

    # ── Conversión y validación: DD ───────────────────────────────────────────
    def _dd_on_change(self):
        """Valida en tiempo real los campos DD y actualiza el resultado."""
        lat_txt = self.dd_lat.text().strip()
        lon_txt = self.dd_lon.text().strip()

        lat_ok = lon_ok = False

        # Validar latitud
        if lat_txt and lat_txt != "-":
            val, err = validar_dd(lat_txt, "lat")
            if err:
                self.dd_lat.setStyleSheet(_STYLE_ERR)
            else:
                self.dd_lat.setStyleSheet(_STYLE_OK)
                lat_ok = True
        else:
            self.dd_lat.setStyleSheet(_STYLE_INPUT)

        # Validar longitud
        if lon_txt and lon_txt != "-":
            val2, err2 = validar_dd(lon_txt, "lon")
            if err2:
                self.dd_lon.setStyleSheet(_STYLE_ERR)
            else:
                self.dd_lon.setStyleSheet(_STYLE_OK)
                lon_ok = True
        else:
            self.dd_lon.setStyleSheet(_STYLE_INPUT)

        if lat_ok and lon_ok:
            lat_f, _ = validar_dd(lat_txt, "lat")
            lon_f, _ = validar_dd(lon_txt, "lon")
            self._aplicar_resultado(lat_f, lon_f)
        else:
            self._limpiar_resultado()

    # ── Conversión y validación: GMS ─────────────────────────────────────────
    def _gms_on_change(self):
        """Re-convierte GMS cada vez que cambia algún campo."""
        # Validar latitud
        lat_dd, err_lat = validar_gms_campos(
            self.gms_lat_g.text(), self.gms_lat_m.text(),
            self.gms_lat_s.text(), self.gms_lat_hem.currentText()
        )
        # Validar longitud
        lon_dd, err_lon = validar_gms_campos(
            self.gms_lon_g.text(), self.gms_lon_m.text(),
            self.gms_lon_s.text(), self.gms_lon_hem.currentText()
        )

        if lat_dd is not None and lon_dd is not None:
            self._aplicar_resultado(lat_dd, lon_dd)
        else:
            self._limpiar_resultado()

    def _convertir_gms(self):
        """Botón explícito de conversión GMS → DD con mensaje de error si falla."""
        lat_dd, err_lat = validar_gms_campos(
            self.gms_lat_g.text(), self.gms_lat_m.text(),
            self.gms_lat_s.text(), self.gms_lat_hem.currentText()
        )
        lon_dd, err_lon = validar_gms_campos(
            self.gms_lon_g.text(), self.gms_lon_m.text(),
            self.gms_lon_s.text(), self.gms_lon_hem.currentText()
        )

        errores = []
        if err_lat:
            errores.append(f"Latitud: {err_lat}")
        if err_lon:
            errores.append(f"Longitud: {err_lon}")

        if errores:
            QMessageBox.warning(self, "Error en GMS", "\n".join(errores))
            return

        self._aplicar_resultado(lat_dd, lon_dd)

    # ── Conversión y validación: UTM ──────────────────────────────────────────
    def _convertir_utm(self):
        """Botón explícito de conversión UTM → DD."""
        # Obtener número de zona desde el combo
        idx = self.combo_zona.currentIndex()
        zona_num = self.combo_zona.itemData(idx)
        if zona_num is None:
            # Si el usuario escribió manualmente un número
            try:
                zona_num = int(self.combo_zona.currentText().strip().split()[1])
            except Exception:
                QMessageBox.warning(self, "Zona UTM",
                                    "No se pudo determinar la zona UTM.\n"
                                    "Seleccione una zona de la lista o escriba el número (p. ej. 13).")
                return

        resultado, err = validar_utm_campos(
            self.utm_easting.text(),
            self.utm_northing.text(),
            zona_num,
            self.chk_norte.isChecked()
        )

        if err:
            self.utm_easting.setStyleSheet(_STYLE_ERR)
            self.utm_northing.setStyleSheet(_STYLE_ERR)
            QMessageBox.warning(self, "Error en UTM", err)
            return

        self.utm_easting.setStyleSheet(_STYLE_OK)
        self.utm_northing.setStyleSheet(_STYLE_OK)
        lat_dd, lon_dd = resultado
        self._aplicar_resultado(lat_dd, lon_dd)

    # ── Resultado final ───────────────────────────────────────────────────────
    def _aplicar_resultado(self, lat: float, lon: float):
        """Guarda los valores DD y actualiza la etiqueta de resultado."""
        self._lat_dd = round(lat, 6)
        self._lon_dd = round(lon, 6)

        self.lbl_resultado.setText(
            f"✅  Coordenadas en Grados Decimales  —  "
            f"Latitud (Y): {self._lat_dd:.6f}    |    "
            f"Longitud (X): {self._lon_dd:.6f}"
        )
        self.lbl_resultado.setStyleSheet(
            "QLabel {"
            "  background: #d4efdf; border: 1.5px solid #27ae60;"
            "  border-radius: 6px; padding: 5px 10px;"
            "  color: #1a5276; font-size: 12px; font-weight: bold;"
            "}"
        )
        self.coordenadas_cambiadas.emit(self._lat_dd, self._lon_dd)

    def _limpiar_resultado(self):
        self._lat_dd = None
        self._lon_dd = None
        self.lbl_resultado.setText("Ingrese las coordenadas en el sistema seleccionado.")
        self.lbl_resultado.setStyleSheet(_STYLE_LABEL_RESULTADO)

    # ── API pública ───────────────────────────────────────────────────────────
    def obtener_dd(self) -> tuple:
        """
        Retorna (lat_dd, lon_dd) como floats con 6 decimales,
        o (None, None) si no hay coordenadas válidas.
        lat = Latitud  = Y = Coordenada Y en la BD
        lon = Longitud = X = Coordenada X en la BD
        """
        return self._lat_dd, self._lon_dd

    def obtener_coord_x(self) -> str:
        """Retorna la Longitud (X) como string con 6 decimales, o '-'."""
        return f"{self._lon_dd:.6f}" if self._lon_dd is not None else "-"

    def obtener_coord_y(self) -> str:
        """Retorna la Latitud (Y) como string con 6 decimales, o '-'."""
        return f"{self._lat_dd:.6f}" if self._lat_dd is not None else "-"

    def tiene_coordenadas(self) -> bool:
        """True si hay coordenadas válidas capturadas."""
        return self._lat_dd is not None and self._lon_dd is not None

    def limpiar(self):
        """Reinicia todos los campos del widget al estado inicial."""
        # DD
        self.dd_lat.blockSignals(True)
        self.dd_lon.blockSignals(True)
        self.dd_lat.clear()
        self.dd_lon.clear()
        self.dd_lat.setStyleSheet(_STYLE_INPUT)
        self.dd_lon.setStyleSheet(_STYLE_INPUT)
        self.dd_lat.blockSignals(False)
        self.dd_lon.blockSignals(False)

        # GMS
        for w in (self.gms_lat_g, self.gms_lat_m, self.gms_lat_s,
                  self.gms_lon_g, self.gms_lon_m, self.gms_lon_s):
            w.blockSignals(True)
            w.clear()
            w.setStyleSheet(_STYLE_INPUT)
            w.blockSignals(False)
        self.gms_lat_hem.setCurrentText("N")
        self.gms_lon_hem.setCurrentText("O")

        # UTM
        self.utm_easting.clear()
        self.utm_northing.clear()
        self.utm_easting.setStyleSheet(_STYLE_INPUT)
        self.utm_northing.setStyleSheet(_STYLE_INPUT)

        self._limpiar_resultado()

    def set_estudio_data(self, estudio_data: dict):
        """Actualiza los datos del estudio para la validación de rangos."""
        self._estudio_data = estudio_data or {}

    def validar_contra_limites_estudio(self) -> tuple:
        """
        Verifica que las coordenadas estén dentro de los límites
        registrados en el estudio.

        Retorna (True, None) si está dentro del rango,
                (False, mensaje) si está fuera o no hay coordenadas.
        """
        if not self.tiene_coordenadas():
            return False, "No hay coordenadas válidas ingresadas."

        coords = self._estudio_data.get("coordenadas", {})
        lat = self._lat_dd
        lon = self._lon_dd

        # Validar latitud contra N/S del estudio
        norte = coords.get("N")
        sur   = coords.get("S")
        if norte not in (None, "") and sur not in (None, ""):
            try:
                n_f = float(norte)
                s_f = float(sur)
                min_lat = min(n_f, s_f)
                max_lat = max(n_f, s_f)
                if not (min_lat <= lat <= max_lat):
                    return False, (
                        f"Latitud {lat:.6f} fuera del rango del estudio "
                        f"({min_lat:.6f} – {max_lat:.6f})."
                    )
            except (TypeError, ValueError):
                pass

        # Validar longitud contra E/O del estudio
        este  = coords.get("E")
        oeste = coords.get("O")
        if este not in (None, "") and oeste not in (None, ""):
            try:
                e_f = float(este)
                o_f = float(oeste)
                min_lon = min(e_f, o_f)
                max_lon = max(e_f, o_f)
                if not (min_lon <= lon <= max_lon):
                    return False, (
                        f"Longitud {lon:.6f} fuera del rango del estudio "
                        f"({min_lon:.6f} – {max_lon:.6f})."
                    )
            except (TypeError, ValueError):
                pass

        return True, None
