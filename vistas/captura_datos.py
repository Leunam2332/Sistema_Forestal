from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLineEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QComboBox, QDateEdit, QCompleter,
    QStyledItemDelegate, QScrollArea, QFileDialog, QCheckBox, QFrame,
)
from PyQt6.QtCore import Qt, QDate, QLocale, QRegularExpression, QEvent, QSortFilterProxyModel, pyqtSignal
from PyQt6.QtGui import QIntValidator, QDoubleValidator, QRegularExpressionValidator, QFont, QColor
from PyQt6.QtCore import QStringListModel
import unicodedata
import json
import os
import sys
import shutil
from html import escape
from datetime import datetime
from database import (
    eliminar_captura_completa,
    existe_sitio_por_coordenadas,
    guardar_captura,
    obtener_parajes_bd,
    obtener_shp_vegetacion,
    obtener_sitio_por_coordenadas,
)

# Caché de capas SHP de vegetación { estudio_id: GeoDataFrame }
_SHP_VEG_CACHE = {}


# ---------------------------------------------------------------------------
class _DialogDuplicadoSitio(QMessageBox):
    """Cuadro de diálogo que compara el sitio en BD con el sitio actual."""

    def __init__(self, bd: dict, actual: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sitio duplicado")
        self.setIcon(QMessageBox.Icon.Warning)

        _CAMPOS = [
            ("Fecha",              "fecha"),
            ("Sitio Plano",        "sitio_plano"),
            ("Rodal",              "rodal"),
            ("Coord. Y",           "coord_y"),
            ("Coord. X",           "coord_x"),
            ("Responsable",        "responsable"),
        ]

        # Build comparison table as HTML
        rows_html = ""
        for label, key in _CAMPOS:
            val_bd  = str(bd.get(key)  or "-")
            val_act = str(actual.get(key) or "-")
            diff    = val_bd.strip() != val_act.strip()
            bg      = "#fff3cd" if diff else "white"
            rows_html += (
                f"<tr style='background:{bg};'>"
                f"<td style='padding:5px 10px;font-weight:bold;color:#1e2d3d;"  
                f"border-bottom:1px solid #e0e0e0;'>{escape(label)}</td>"
                f"<td style='padding:5px 14px;color:#c0392b;font-weight:{'bold' if diff else 'normal'};"
                f"border-bottom:1px solid #e0e0e0;'>{escape(val_bd)}</td>"
                f"<td style='padding:5px 14px;color:#27ae60;font-weight:{'bold' if diff else 'normal'};"
                f"border-bottom:1px solid #e0e0e0;'>{escape(val_act)}</td>"
                f"</tr>"
            )

        html = (
            "<p style='margin-bottom:8px;font-size:13px;'>"
            "Ya existe un sitio con estas coordenadas en este estudio.<br>"
            "Revisa las diferencias y decide si deseas guardar de todos modos."
            "</p>"
            "<table style='border-collapse:collapse;width:100%;font-size:12px;'>"
            "<thead>"
            "<tr style='background:#1e2d3d;color:white;'>"
            "<th style='padding:6px 10px;text-align:left;'>Campo</th>"
            "<th style='padding:6px 14px;text-align:left;'>BD (existente)</th>"
            "<th style='padding:6px 14px;text-align:left;'>Actual (nuevo)</th>"
            "</tr>"
            "</thead>"
            f"<tbody>{rows_html}</tbody>"
            "</table>"
            "<p style='margin-top:8px;font-size:11px;color:#888;'>"
            "Las filas en amarillo indican campos con valores distintos."
            "</p>"
        )

        self.setTextFormat(Qt.TextFormat.RichText)
        self.setText(html)
        self.addButton("Guardar de todos modos", QMessageBox.ButtonRole.YesRole)
        self._btn_cancel = self.addButton("Cancelar", QMessageBox.ButtonRole.NoRole)
        self.setDefaultButton(self._btn_cancel)

    def fue_confirmado(self) -> bool:
        """True si el usuario eligió guardar."""
        return self.clickedButton() is not self._btn_cancel

_EXPOSICION_OPTS = ["-", "Norte (N)", "Noreste (NE)", "Este (E)", "Sureste (SE)",
                    "Sur (S)", "Suroeste (SO)", "Oeste (W)", "Noroeste (NO)", "Cenital"]
_EXPOSICION_NORM = {
    "N": "Norte (N)", "NE": "Noreste (NE)", "E": "Este (E)", "SE": "Sureste (SE)",
    "S": "Sur (S)", "SO": "Suroeste (SO)", "O": "Oeste (W)", "W": "Oeste (W)",
    "NO": "Noroeste (NO)",
}

def _normalizar_exposicion(val):
    v = str(val or "").strip()
    return _EXPOSICION_NORM.get(v, v)
from utils_archivos import nombre_seguro

# Directorio base: junto al exe cuando empaquetado, junto a la raíz del proyecto en desarrollo
_BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Persistencia de responsables ────────────────────────────────────────────
RESPONSABLES_PATH = os.path.join(_BASE, "datos", "responsables.json")
_RESPONSABLES_PATH = RESPONSABLES_PATH
_PARAJES_PATH = os.path.join(_BASE, "datos", "parajes.json")

def _cargar_responsables():
    """Devuelve la lista de responsables guardados previamente."""
    try:
        if os.path.exists(_RESPONSABLES_PATH):
            with open(_RESPONSABLES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
    except Exception:
        pass
    return []

def _guardar_responsables(lista):
    """Persiste la lista de responsables en disco."""
    try:
        os.makedirs(os.path.dirname(_RESPONSABLES_PATH), exist_ok=True)
        with open(_RESPONSABLES_PATH, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def _cargar_parajes():
    """Devuelve la lista de parajes guardados previamente."""
    try:
        if os.path.exists(_PARAJES_PATH):
            with open(_PARAJES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
    except Exception:
        pass
    return []

def _guardar_parajes(lista):
    """Persiste la lista de parajes en disco."""
    try:
        os.makedirs(os.path.dirname(_PARAJES_PATH), exist_ok=True)
        with open(_PARAJES_PATH, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils_coordenadas import (
    validar_dd, validar_gms_campos, validar_utm_campos,
    ZONAS_UTM_MEXICO,
)


def _norm_sin_acento(txt):
    """Elimina acentos y convierte a minúsculas para comparación insensible."""
    return ''.join(
        c for c in unicodedata.normalize('NFD', str(txt))
        if unicodedata.category(c) != 'Mn'
    ).lower()


class _VegFilterProxy(QSortFilterProxyModel):
    """Proxy para QCompleter que filtra ignorando acentos y mayúsculas."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pat = ""

    def setFilterFixedString(self, pattern):
        self._pat = _norm_sin_acento(pattern)
        self.invalidateFilter()

    def setFilterRegularExpression(self, pattern):
        # QCompleter envía '.*texto.*' para MatchContains; extraer solo el texto
        p = pattern.pattern() if hasattr(pattern, 'pattern') else str(pattern)
        p = p.lstrip('.').lstrip('*').rstrip('.').rstrip('*').strip()
        self._pat = _norm_sin_acento(p)
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent):
        if not self._pat:
            return True
        model = self.sourceModel()
        item = model.data(model.index(source_row, 0)) or ""
        return self._pat in _norm_sin_acento(item)


class NumericDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        regex = QRegularExpression(r'^(?:-|\d{0,6}(?:\.\d{0,2})?)?$')
        validator = QRegularExpressionValidator(regex, parent)
        editor.setValidator(validator)
        editor.setAlignment(Qt.AlignmentFlag.AlignRight)
        return editor

    def setModelData(self, editor, model, index):
        text = editor.text().strip()
        if not text or text == "-":
            text = "-"
        model.setData(index, text)

class PercentageDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        # Regex para porcentaje: permite 0-100 con hasta 2 decimales
        regex = QRegularExpression(r'^(?:-|\d{0,2}(?:\.\d{0,2})?|100(?:\.0{0,2})?)?$')
        validator = QRegularExpressionValidator(regex, parent)
        editor.setValidator(validator)
        editor.setAlignment(Qt.AlignmentFlag.AlignRight)
        return editor

    def setModelData(self, editor, model, index):
        text = editor.text().strip()
        if not text or text == "-":
            text = "-"
        model.setData(index, text)

class PantallaCapturaDatos(QWidget):
    sitio_guardado = pyqtSignal()  # Emitido tras cada captura guardada exitosamente

    def __init__(self, estudio_id=None):
        super().__init__()

        self.estudio_id = estudio_id
        self.estudio_data = {}
        self.row_colors = ["#d8f6d9", "#ffe7d6"]
        self.current_row_color = None
        self.setStyleSheet(
            "QWidget { background-color: #f7f9fb; color: #2c3e50; } QLabel { color: #2c3e50; }"
            "QLineEdit { border: 1px solid #bdc3c7; border-radius: 5px; padding: 4px 7px;"
            " background: white; color: #2c3e50; }"
            "QLineEdit:focus { border: 1.5px solid #3498db; }"
            "QComboBox { border: 1px solid #bdc3c7; border-radius: 5px; padding: 4px 7px;"
            " background: white; color: #2c3e50; }"
            "QComboBox:focus { border: 1.5px solid #3498db; }"
            "QComboBox QAbstractItemView { color: #2c3e50; background: white;"
            " selection-background-color: #3498db; selection-color: white; border: 1px solid #bdc3c7; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)

        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 20, 20, 20)
        content_layout.setSpacing(16)

        self.titulo = QLabel("📝 Captura de Datos de Campo")
        self.titulo.setStyleSheet(
            "font-size:20px; font-weight:bold; color:#1a3c5e;"
            " padding:6px 0; border-bottom: 2px solid #3498db; margin-bottom:4px;"
        )
        self.titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content_layout.addWidget(self.titulo)

        # ── Tarjeta de campos de encabezado ─────────────────────────────────
        card_encabezado = QFrame()
        card_encabezado.setFrameShape(QFrame.Shape.StyledPanel)
        card_encabezado.setStyleSheet(
            "QFrame { background: white; border: 1px solid #dce8f0;"
            " border-radius: 10px; }"
        )
        card_enc_layout = QGridLayout(card_encabezado)
        card_enc_layout.setContentsMargins(14, 10, 14, 10)
        card_enc_layout.setHorizontalSpacing(12)
        card_enc_layout.setVerticalSpacing(10)
        for _c in range(6):
            card_enc_layout.setColumnStretch(_c, 1)

        # ── Widgets fila 0 (Fecha │ Altitud │ Paraje │ Exposición │ Rodal │ Responsable) ─
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd MMM yyyy")
        self.fecha.setDate(QDate.currentDate())
        self.fecha.setMaximumDate(QDate.currentDate())
        self.fecha.setLocale(QLocale(QLocale.Language.Spanish, QLocale.Country.Mexico))

        self.altitud = QLineEdit()
        self.altitud.setValidator(QIntValidator(0, 6000))
        self.altitud.setPlaceholderText("m")
        self.altitud.textChanged.connect(self._format_altitud_with_separator)
        self.altitud.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.paraje = QComboBox()
        self.paraje.setEditable(True)
        self.paraje.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.paraje.addItem("")
        _paraje_historico = _cargar_parajes()
        self.paraje.addItems(_paraje_historico)
        _paraje_completer = QCompleter([""] + _paraje_historico, self.paraje)
        _paraje_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        _paraje_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        _paraje_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        _paraje_completer.popup().setStyleSheet(
            "QListView { color: #2c3e50; background: white; border: 1px solid #bdc3c7; }"
            "QListView::item { padding: 4px 8px; min-height: 22px; color: #2c3e50; }"
            "QListView::item:hover { background: #d6eaf8; color: #2c3e50; }"
            "QListView::item:selected { background: #3498db; color: white; }"
        )
        self.paraje.setCompleter(_paraje_completer)
        self._paraje_completer = _paraje_completer
        self.exposicion = QComboBox()
        self.exposicion.setEditable(True)
        self.exposicion.addItems(_EXPOSICION_OPTS)

        self.rodal = QComboBox()
        self.rodal.setEditable(True)
        self.rodal.currentTextChanged.connect(self.on_rodal_changed)

        self.row_colors = ["#d8f6d9", "#ffe7d6"]
        self.current_row_color = None

        self.responsable = QComboBox()
        self.responsable.setEditable(True)
        self.responsable.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.responsable.addItem("")
        _resp_historico = _cargar_responsables()
        self.responsable.addItems(_resp_historico)
        _resp_completer = QCompleter(["" ] + _resp_historico, self.responsable)
        _resp_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        _resp_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        _resp_completer.popup().setStyleSheet(
            "QListView { color: #2c3e50; background: white; border: 1px solid #bdc3c7; }"
            "QListView::item { padding: 4px 8px; min-height: 22px; color: #2c3e50; }"
            "QListView::item:hover { background: #d6eaf8; color: #2c3e50; }"
            "QListView::item:selected { background: #3498db; color: white; }"
        )
        self.responsable.setCompleter(_resp_completer)
        self._resp_completer = _resp_completer

        self.combo_sistema_coord = QComboBox()
        self.combo_sistema_coord.addItems(["Grados Decimales", "Grados, Min., Seg.", "UTM"])
        self.combo_sistema_coord.currentTextChanged.connect(self._on_sistema_coord_changed)

        self.sitio_plano = QComboBox()
        self.sitio_plano.setEditable(True)
        self.sitio_plano.addItems([str(i) for i in range(501)])

        card_enc_layout.addWidget(self.crear_label_input("Fecha", self.fecha), 0, 0)
        card_enc_layout.addWidget(self.crear_label_input("Altitud", self.altitud), 0, 1)
        card_enc_layout.addWidget(self.crear_label_input("Paraje", self.paraje), 0, 2)
        card_enc_layout.addWidget(self.crear_label_input("Exposición", self.exposicion), 0, 3)
        card_enc_layout.addWidget(self.crear_label_input("Rodal", self.rodal), 0, 4)
        card_enc_layout.addWidget(self.crear_label_input("Responsable de brigada", self.responsable), 0, 5)

        # ── Widgets fila 1 (Sitio plano │ Sistema coord. │ Erosión │ Pendiente │ Sub-Rodal │ [vacío]) ─
        self.erosion = QLineEdit()

        self.pendiente = QComboBox()
        self.pendiente.setEditable(True)
        self.pendiente.addItems([str(i) for i in range(91)])

        self.sub_rodal = QComboBox()
        self.sub_rodal.setEditable(True)

        self.coord_y = QLineEdit()
        self.coord_y.setPlaceholderText("Ej. 22.782345")

        _spacer2 = QWidget()
        _spacer2.setStyleSheet("background:transparent; border:none;")

        card_enc_layout.addWidget(self.crear_label_input("Sitio plano", self.sitio_plano), 1, 0)
        card_enc_layout.addWidget(self.crear_label_input("Sistema coord.", self.combo_sistema_coord), 1, 1)
        card_enc_layout.addWidget(self.crear_label_input("Erosión", self.erosion), 1, 2)
        card_enc_layout.addWidget(self.crear_label_input("Pendiente °", self.pendiente), 1, 3)
        card_enc_layout.addWidget(self.crear_label_input("Sub - Rodal", self.sub_rodal), 1, 4)
        card_enc_layout.addWidget(_spacer2, 1, 5)

        # ── Widgets fila 2 (Sitio GPS │ Coord Y │ Coord X │ Tipo suelo │ Vegetación │ GPS) ─
        self.sitio_gps_label = QLineEdit()
        self.sitio_gps_label.setValidator(QRegularExpressionValidator(QRegularExpression("^\\d+$")))
        self.sitio_gps_label.setPlaceholderText("Ej. 025")

        self.coord_x = QLineEdit()
        self.coord_x.setPlaceholderText("Ej. -102.543210")

        self.tipo_suelo = QLineEdit()

        # ── Campo Vegetación con autocompletado insensible a acentos ────────
        _VEGETACION_ITEMS = [
            "Bosque de ayarín (BS)", "Bosque de cedro (BB)", "Bosque de oyamel (BA)",
            "Bosque de pino (BP)", "Bosque de táscate (BJ)", "Matorral de coníferas (MJ)",
            "Bosque de pino encino (BPQ)", "Bosque de encino pino (BQP)",
            "Bosque de encino (BQ)", "Bosque de galería (BG)",
            "Bosque mesófilo de montaña (BM)", "Selva alta perennifolia (SAP)",
            "Selva alta subperennifolia (SAQ)", "Selva mediana perennifolia (SMP)",
            "Selva mediana subperennifolia (SMQ)", "Selva mediana subcaducifolia (SMS)",
            "Selva mediana caducifolia (SMC)", "Selva baja perennifolia (SBP)",
            "Selva baja subcaducifolia (SBS)", "Selva baja espinosa caducifolia (SBK)",
            "Selva baja caducifolia (SBC)", "Selva baja espinosa subperennifolia (SBQ)",
            "Selva baja subperennifolia (SBQP)", "Manglar (VM)", "Selva de galería (SG)",
            "Vegetación de petén (PT)", "Palmar natural (VPN)", "Palmar inducido (VPI)",
            "Bosque inducido (BI)", "Bosque cultivado (BC)", "Sabana (VS)",
            "Sabanoide (VSI)", "Matorral espinoso tamaulipeco (MET)",
            "Matorral sarcocrasicaule (MSCC)", "Matorral sarcocrasicaule de neblina (MSN)",
            "Matorral sarcocaule (MSC)", "Matorral submontano (MSM)", "Chaparral (ML)",
            "Mezquital desértico (MKX)", "Matorral subtropical (MST)",
            "Bosque de mezquite (MK)", "Mezquital tropical (MKE)",
            "Vegetación de galería (VG)", "Matorral crasicaule (MC)",
            "Matorral desértico micrófilo (MDM)", "Matorral desértico rosetófilo (MDR)",
            "Matorral rosetófilo costero (MRC)",
            "Vegetación de desiertos arenosos (VD)", "Popal (VA)", "Tular (VT)",
            "Vegetación de dunas costeras (VU)",
            "Vegetación halófila hidrófila (VHH)", "Pastizal natural (PN)",
            "Pastizal halófilo (PH)", "Pastizal gypsófilo (PY)",
            "Pradera de alta montaña (VW)", "Vegetación halófila xerófila (VH)",
            "Vegetación gypsófila (VY)", "Desprovisto de vegetación (ADV)",
            "Sin vegetación aparente (DV)", "Agricultura de humedad (H)",
            "Agricultura de temporal (T)", "Agricultura de riego (R)",
            "Pastizal cultivado (PC)", "Pastizal inducido (PI)",
            "Zona urbana (ZU)", "Asentamiento humano (AH)",
            "Cuerpo de agua (H2O)", "Acuícola (ACUI)",
        ]
        self.vegetacion = QComboBox()
        self.vegetacion.setEditable(True)
        self.vegetacion.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.vegetacion.addItem("")
        self.vegetacion.addItems(_VEGETACION_ITEMS)

        # Completer basado en textEdited – actualiza el modelo al escribir
        _veg_all_items = [""] + _VEGETACION_ITEMS
        _veg_model = QStringListModel(_veg_all_items)
        _veg_completer = QCompleter(_veg_model, self.vegetacion)
        _veg_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        _veg_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        _veg_completer.popup().setStyleSheet(
            "QListView { color: #2c3e50; background: white; border: 1px solid #bdc3c7; }"
            "QListView::item { padding: 4px 8px; min-height: 22px; color: #2c3e50; }"
            "QListView::item:hover { background: #d6eaf8; color: #2c3e50; }"
            "QListView::item:selected { background: #3498db; color: white; }"
        )
        self.vegetacion.setCompleter(_veg_completer)

        def _on_veg_text_edited(text, _m=_veg_model, _it=_veg_all_items, _cp=_veg_completer):
            pat = _norm_sin_acento(text)
            if not pat:
                _m.setStringList(_it)
            else:
                filtered = [v for v in _it if pat in _norm_sin_acento(v)]
                _m.setStringList(filtered if filtered else _it)
            if text:
                _cp.complete()

        self.vegetacion.lineEdit().textEdited.connect(_on_veg_text_edited)

        self.gps_utilizado = QComboBox()
        self.gps_utilizado.setEditable(True)
        gps_options = [
            "Garmin Etrex 10 (Amarillo)",
            "Garmin Etrex Se (Amarillo)",
            "Garmin Etrex 20 (Naranja)",
            "Garmin Etrex 22 x (Azul)",
            "Garmin GPSMAP 65s (Antenita)"
        ]
        self.gps_utilizado.addItems(gps_options)
        _gps_completer = QCompleter(gps_options, self.gps_utilizado)
        _gps_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        _gps_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        _gps_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        _gps_completer.popup().setStyleSheet(
            "QListView { color: #2c3e50; background: white; border: 1px solid #bdc3c7; }"
            "QListView::item { padding: 4px 8px; min-height: 22px; color: #2c3e50; }"
            "QListView::item:hover { background: #d6eaf8; color: #2c3e50; }"
            "QListView::item:selected { background: #3498db; color: white; }"
        )
        self.gps_utilizado.setCompleter(_gps_completer)

        card_enc_layout.addWidget(self.crear_label_input("Sitio GPS", self.sitio_gps_label), 2, 0)
        card_enc_layout.addWidget(self.crear_label_input("Coordenada Y", self.coord_y), 2, 1)
        card_enc_layout.addWidget(self.crear_label_input("Coordenada X", self.coord_x), 2, 2)
        card_enc_layout.addWidget(self.crear_label_input("Tipo de suelo", self.tipo_suelo), 2, 3)
        card_enc_layout.addWidget(self.crear_label_input("Vegetación", self.vegetacion), 2, 4)
        card_enc_layout.addWidget(self.crear_label_input("GPS utilizado", self.gps_utilizado), 2, 5)
        content_layout.addWidget(card_encabezado)

        # ── Panel de conversión de coordenadas (solo GMS / UTM) ─────────────
        self.panel_conversion = QFrame()
        self.panel_conversion.setFrameShape(QFrame.Shape.StyledPanel)
        self.panel_conversion.setStyleSheet(
            "QFrame { background: #f0f7ff; border: 1px solid #aed6f1;"
            " border-radius: 8px; }"
        )
        self.panel_conversion.setVisible(False)
        panel_conv_layout = QVBoxLayout(self.panel_conversion)
        panel_conv_layout.setContentsMargins(10, 8, 10, 8)
        panel_conv_layout.setSpacing(5)

        # ── Panel GMS (una sola fila) ────────────────────────────────────────
        self.panel_gms = QWidget()
        self.panel_gms.setStyleSheet("background:transparent; border:none;")
        gms_row = QHBoxLayout(self.panel_gms)
        gms_row.setContentsMargins(0, 0, 0, 0)
        gms_row.setSpacing(10)

        lbl_lat_gms = QLabel("Lat (Y):")
        lbl_lat_gms.setStyleSheet("font-weight:bold; font-size:11px; background:transparent; border:none;")
        gms_row.addWidget(lbl_lat_gms)
        self.gms_lat_g = QLineEdit(); self.gms_lat_g.setPlaceholderText("°"); self.gms_lat_g.setMaxLength(3); self.gms_lat_g.setFixedWidth(48)
        self.gms_lat_m = QLineEdit(); self.gms_lat_m.setPlaceholderText("'"); self.gms_lat_m.setMaxLength(2); self.gms_lat_m.setFixedWidth(38)
        self.gms_lat_s = QLineEdit(); self.gms_lat_s.setPlaceholderText('"'); self.gms_lat_s.setMaxLength(6); self.gms_lat_s.setFixedWidth(52)
        self.gms_lat_hem = QComboBox(); self.gms_lat_hem.addItems(["N", "S"]); self.gms_lat_hem.setFixedWidth(50)
        for w in (self.gms_lat_g, self.gms_lat_m, self.gms_lat_s):
            gms_row.addWidget(w)
        gms_row.addWidget(self.gms_lat_hem)

        sep_gms = QLabel("  |  ")
        sep_gms.setStyleSheet("color:#aaa; font-size:14px; background:transparent; border:none;")
        gms_row.addWidget(sep_gms)

        lbl_lon_gms = QLabel("Lon (X):")
        lbl_lon_gms.setStyleSheet("font-weight:bold; font-size:11px; background:transparent; border:none;")
        gms_row.addWidget(lbl_lon_gms)
        self.gms_lon_g = QLineEdit(); self.gms_lon_g.setPlaceholderText("°"); self.gms_lon_g.setMaxLength(3); self.gms_lon_g.setFixedWidth(48)
        self.gms_lon_m = QLineEdit(); self.gms_lon_m.setPlaceholderText("'"); self.gms_lon_m.setMaxLength(2); self.gms_lon_m.setFixedWidth(38)
        self.gms_lon_s = QLineEdit(); self.gms_lon_s.setPlaceholderText('"'); self.gms_lon_s.setMaxLength(6); self.gms_lon_s.setFixedWidth(52)
        self.gms_lon_hem = QComboBox(); self.gms_lon_hem.addItems(["E", "O"]); self.gms_lon_hem.setCurrentText("O"); self.gms_lon_hem.setFixedWidth(50)
        for w in (self.gms_lon_g, self.gms_lon_m, self.gms_lon_s):
            gms_row.addWidget(w)
        gms_row.addWidget(self.gms_lon_hem)

        btn_conv_gms = QPushButton("⇄ Convertir")
        btn_conv_gms.setStyleSheet(
            "QPushButton{background-color:#2980b9; color:white; border-radius:6px;"
            " padding:4px 10px; font-size:11px; font-weight:bold; border:none;}"
            " QPushButton:hover{background-color:#3498db;}"
        )
        btn_conv_gms.clicked.connect(self._convertir_gms)
        gms_row.addWidget(btn_conv_gms)
        gms_row.addStretch()
        panel_conv_layout.addWidget(self.panel_gms)

        # ── Panel UTM (una sola fila) ────────────────────────────────────────
        self.panel_utm = QWidget()
        self.panel_utm.setStyleSheet("background:transparent; border:none;")
        utm_row = QHBoxLayout(self.panel_utm)
        utm_row.setContentsMargins(0, 0, 0, 0)
        utm_row.setSpacing(10)
        self.utm_easting  = QLineEdit(); self.utm_easting.setPlaceholderText("Easting (X, m)"); self.utm_easting.setMinimumWidth(100)
        self.utm_northing = QLineEdit(); self.utm_northing.setPlaceholderText("Northing (Y, m)"); self.utm_northing.setMinimumWidth(100)
        self.combo_zona_utm = QComboBox()
        self.combo_zona_utm.setEditable(True)
        self.combo_zona_utm.setMinimumWidth(220)
        for label, num in ZONAS_UTM_MEXICO:
            self.combo_zona_utm.addItem(label, userData=num)
        for i in range(self.combo_zona_utm.count()):
            if self.combo_zona_utm.itemData(i) == 13:
                self.combo_zona_utm.setCurrentIndex(i)
                break
        self.chk_norte_utm = QCheckBox("Hem. Norte")
        self.chk_norte_utm.setChecked(True)
        self.chk_norte_utm.setStyleSheet("background:transparent; border:none; font-size:11px;")
        btn_conv_utm = QPushButton("⇄ Convertir")
        btn_conv_utm.setStyleSheet(
            "QPushButton{background-color:#2980b9; color:white; border-radius:6px;"
            " padding:4px 10px; font-size:11px; font-weight:bold; border:none;}"
            " QPushButton:hover{background-color:#3498db;}"
        )
        btn_conv_utm.clicked.connect(self._convertir_utm)
        utm_row.addWidget(self._wrap_small("Easting (X, m)", self.utm_easting))
        utm_row.addWidget(self._wrap_small("Northing (Y, m)", self.utm_northing))
        utm_row.addWidget(self._wrap_small("Zona UTM", self.combo_zona_utm))
        utm_row.addWidget(self.chk_norte_utm)
        utm_row.addWidget(btn_conv_utm)
        utm_row.addStretch()
        panel_conv_layout.addWidget(self.panel_utm)
        self.panel_utm.setVisible(False)

        # ── Resultado ────────────────────────────────────────────────────────
        self.lbl_coord_resultado = QLabel("Ingrese las coordenadas en el sistema seleccionado.")
        self.lbl_coord_resultado.setStyleSheet(
            "QLabel{background:transparent; border:none;"
            " color:#1a5276; font-size:11px; font-style:italic;}"
        )
        self.lbl_coord_resultado.setWordWrap(True)
        panel_conv_layout.addWidget(self.lbl_coord_resultado)

        content_layout.addWidget(self.panel_conversion)

        # ── Semáforo de coordenadas (en tiempo real) ─────────────────────────
        self.coord_y.textChanged.connect(self._actualizar_semaforo_coords)
        self.coord_x.textChanged.connect(self._actualizar_semaforo_coords)

        # ── Auto-relleno de vegetación desde SHP al salir del campo coords ────
        self.coord_x.editingFinished.connect(self._autorrellenar_vegetacion_shp)
        self.coord_y.editingFinished.connect(self._autorrellenar_vegetacion_shp)

        content_layout.addWidget(self.crear_section_label("Registro de individuos"))

        self.table = QTableWidget()
        self.table.setColumnCount(0)
        self.table.setRowCount(0)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setDefaultSectionSize(80)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.cellChanged.connect(self.on_table_cell_changed)
        self.table.installEventFilter(self)
        self.table.setMinimumHeight(300)
        content_layout.addWidget(self.table)

        content_layout.addWidget(self.crear_section_label("Flora asociada al sitio"))

        # Container para flora asociada con layout grid
        self.flora_container = QWidget()
        self.flora_grid_layout = QGridLayout(self.flora_container)
        self.flora_grid_layout.setSpacing(8)
        self.flora_grid_layout.setContentsMargins(0, 0, 0, 0)
        self.flora_inputs = []   # QLineEdit de cada especie
        self.flora_widgets = []  # QWidget contenedor (lineedit + btn foto)
        content_layout.addWidget(self.flora_container)

        botones_flora = QHBoxLayout()
        botones_flora.addStretch()
        self.btn_agregar_flora = QPushButton("+ Agregar especie")
        self.btn_agregar_flora.setStyleSheet("QPushButton{background-color:#9b59b6; color:white; border-radius:8px; padding:8px; border:1.5px solid transparent;} QPushButton:hover{background-color:#8e44ad; border:1.5px solid #e0e0e0;}")
        self.btn_agregar_flora.clicked.connect(self.agregar_fila_flora)
        botones_flora.addWidget(self.btn_agregar_flora)

        self.btn_eliminar_flora = QPushButton("- Eliminar especie")
        self.btn_eliminar_flora.setStyleSheet("QPushButton{background-color:#e74c3c; color:white; border-radius:8px; padding:8px; border:1.5px solid transparent;} QPushButton:hover{background-color:#c0392b; border:1.5px solid #e0e0e0;}")
        self.btn_eliminar_flora.clicked.connect(self.eliminar_fila_flora)
        botones_flora.addWidget(self.btn_eliminar_flora)
        content_layout.addLayout(botones_flora)

        # --- Botones de fotos generales ---
        content_layout.addWidget(self.crear_section_label("📷 Fotos generales del campo"))
        botones_fotos = QHBoxLayout()
        for categoria, color, hover in [
            ("Paisajes", "#16a085", "#1abc9c"),
            ("Infraestructura", "#2980b9", "#3498db"),
            ("Trabajando", "#d35400", "#e67e22"),
        ]:
            btn = QPushButton(f"📷  {categoria}")
            btn.setStyleSheet(
                f"QPushButton{{background-color:{color}; color:white; border-radius:8px; padding:10px; font-weight:bold; border:1.5px solid transparent;}}"
                f"QPushButton:hover{{background-color:{hover}; border:1.5px solid #e0e0e0;}}"
            )
            btn.clicked.connect(lambda _, c=categoria: self.subir_fotos_categoria(c))
            botones_fotos.addWidget(btn)
        botones_fotos.addStretch()
        content_layout.addLayout(botones_fotos)

        botones = QHBoxLayout()
        botones.addStretch()
        self.btn_agregar_fila_pino = QPushButton("Agregar fila de pino")
        self.btn_agregar_fila_pino.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:10px;")
        self.btn_agregar_fila_pino.clicked.connect(self.agregar_fila_pino)
        self.btn_agregar_fila_pino.setVisible(False)
        botones.addWidget(self.btn_agregar_fila_pino)

        self.btn_quitar_fila_pino = QPushButton("Quitar fila de pino")
        self.btn_quitar_fila_pino.setStyleSheet("background-color:#e67e22; color:white; border-radius:8px; padding:10px;")
        self.btn_quitar_fila_pino.clicked.connect(self.quitar_fila_pino)
        self.btn_quitar_fila_pino.setVisible(False)
        botones.addWidget(self.btn_quitar_fila_pino)

        self.btn_guardar = QPushButton("Guardar sitio")
        self.btn_guardar.setStyleSheet("background-color:#2ecc71; color:white; border-radius:8px; padding:10px;")
        self.btn_guardar.clicked.connect(self.guardar_captura)
        botones.addWidget(self.btn_guardar)

        self.btn_sin_especies = QPushButton("No especies de Interes")
        self.btn_sin_especies.setStyleSheet("background-color:#7f8c8d; color:white; border-radius:8px; padding:10px;")
        self.btn_sin_especies.clicked.connect(self.guardar_sin_especies_interes)
        botones.addWidget(self.btn_sin_especies)
        content_layout.addLayout(botones)

        self.configurar_tabla_especies()

        self.restablecer_campos_formulario()
        self._fix_combos_style()

    def _fix_combos_style(self):
        """Force all ComboBox drop-down lists to use white background with dark text."""
        view_style = (
            "QListView { color: #2c3e50; background-color: white; outline: none; }"
            "QListView::item { color: #2c3e50; background-color: white;"
            "  min-height: 22px; padding: 2px 6px; }"
            "QListView::item:hover { background-color: #d6eaf8; color: #2c3e50; }"
            "QListView::item:selected { background-color: #3498db; color: white; }"
        )
        for combo in self.findChildren(QComboBox):
            combo.view().setStyleSheet(view_style)

    def crear_label_input(self, label_text, input_widget):
        container = QWidget()
        container.setObjectName("fi")
        container.setStyleSheet(
            "QWidget#fi { background: #eef5fd; border: 1px solid #c8dff5; border-radius: 7px; }"
        )
        layout = QVBoxLayout(container)
        layout.setContentsMargins(7, 5, 7, 5)
        layout.setSpacing(3)
        label = QLabel(label_text)
        label.setStyleSheet(
            "font-weight:bold; font-size:11px; color:#1a5276;"
            " background:transparent; border:none;"
        )
        layout.addWidget(label)
        layout.addWidget(input_widget)
        return container

    def crear_section_label(self, text):
        label = QLabel(text)
        label.setStyleSheet(
            "font-weight:bold; font-size:13px; color:#1a3c5e;"
            " padding: 5px 10px; background: #eaf4ff;"
            " border-left: 4px solid #3498db; border-radius: 4px;"
            " margin-top: 6px;"
        )
        return label

    def ajustar_altura_tabla(self):
        self.table.resizeRowsToContents()
        encabezado = self.table.horizontalHeader().height()
        filas = sum(self.table.rowHeight(row) for row in range(self.table.rowCount()))
        altura = max(520, min(900, encabezado + filas + 24))
        self.table.setMinimumHeight(altura)

    def limpiar_flora_asociada(self):
        while self.flora_widgets:
            widget = self.flora_widgets.pop()
            widget.deleteLater()
        self.flora_inputs.clear()

    def asegurar_flora_minima(self):
        if not self.flora_inputs:
            self.agregar_fila_flora()

    def restablecer_campos_formulario(self):
        self.fecha.setDate(QDate.currentDate())
        self.altitud.setText("-")
        self.paraje.setCurrentText("-")
        self.erosion.setText("-")
        self.tipo_suelo.setText("-")
        self.vegetacion.setCurrentText("-")
        self.sitio_gps_label.setText("-")
        self.responsable.setCurrentText("-")
        self.exposicion.setCurrentText("")
        self.pendiente.setCurrentText("")
        self.gps_utilizado.setCurrentText("")
        self.sitio_plano.setCurrentText("")

        self._limpiar_coordenadas()

        self.actualizar_rodales_subrodales()
        self.rodal.setCurrentText("")
        self.sub_rodal.setCurrentText("")

        self.limpiar_flora_asociada()
        self.asegurar_flora_minima()
        self.configurar_tabla_especies()
        self.table.clearSelection()
        self.sitio_plano.setFocus()

    def _format_altitud_with_separator(self):
        """Formatea el campo de altitud con separador de miles mientras se escribe"""
        sender = self.sender()
        if sender != self.altitud:
            return
        
        texto = self.altitud.text().replace(",", "")
        try:
            if texto and texto != "-":
                valor = int(texto)
                # Usar QLocale para obtener el separador de miles correcto
                locale = QLocale(QLocale.Language.Spanish, QLocale.Country.Mexico)
                texto_formateado = locale.toString(valor)
                self.altitud.blockSignals(True)
                self.altitud.setText(texto_formateado)
                self.altitud.blockSignals(False)
        except ValueError:
            pass

    def set_estudio(self, estudio_id=None, estudio_nombre=None, estudio_data=None):
        self.estudio_id = estudio_id
        self.estudio_data = estudio_data or {}
        if estudio_nombre and str(estudio_nombre).strip():
            self.titulo.setText(f"📝 Captura de Datos de Campo - Estudio Tecnico {estudio_nombre.strip()}")
        else:
            self.titulo.setText("📝 Captura de Datos de Campo")

        # Los límites del estudio quedan disponibles a través de self.estudio_data

        self.actualizar_rodales_subrodales()
        self.configurar_tabla_especies()
        self._recargar_parajes()

    def _recargar_parajes(self):
        """Combina parajes de la BD con los del JSON y refresca el widget."""
        de_bd = set(obtener_parajes_bd())
        de_json = set(_cargar_parajes())
        fusionados = sorted(de_bd | de_json, key=lambda s: s.lower())
        # Persistir cualquier valor de BD que no esté aún en el JSON
        nuevos = [p for p in fusionados if p not in de_json]
        if nuevos:
            _guardar_parajes(sorted(de_bd | de_json, key=lambda s: s.lower()))
        lista = fusionados
        self.paraje.blockSignals(True)
        texto_actual = self.paraje.currentText()
        self.paraje.clear()
        self.paraje.addItem("")
        self.paraje.addItems(lista)
        self.paraje.setCurrentText(texto_actual)
        self.paraje.blockSignals(False)
        self._paraje_completer.setModel(QStringListModel(["" ] + lista))

    def eventFilter(self, obj, event):
        if obj is self.table and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Tab:
                if self.mover_a_celda_editable(1):
                    return True
            if event.key() == Qt.Key.Key_Backtab:
                if self.mover_a_celda_editable(-1):
                    return True
            if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                items = self.table.selectedItems() or [self.table.currentItem()]
                if not items:
                    return super().eventFilter(obj, event)
                self.table.blockSignals(True)
                cleared = False
                for item in items:
                    if item and self._item_es_editable(item):
                        item.setText("-")
                        cleared = True
                self.table.blockSignals(False)
                if cleared:
                    return True
        return super().eventFilter(obj, event)

    def _item_es_editable(self, item):
        return bool(item.flags() & Qt.ItemFlag.ItemIsEditable)

    def mover_a_celda_editable(self, direccion):
        if self.table.rowCount() == 0 or self.table.columnCount() == 0:
            return False

        row = self.table.currentRow()
        col = self.table.currentColumn()
        if row < 0 or col < 0:
            row, col = 0, 0

        total = self.table.rowCount() * self.table.columnCount()
        indice_actual = row * self.table.columnCount() + col

        for salto in range(1, total + 1):
            nuevo_indice = (indice_actual + salto * direccion) % total
            nueva_fila = nuevo_indice // self.table.columnCount()
            nueva_columna = nuevo_indice % self.table.columnCount()
            item = self.table.item(nueva_fila, nueva_columna)
            if item and self._item_es_editable(item):
                self.table.setCurrentCell(nueva_fila, nueva_columna)
                self.table.editItem(item)
                return True

        return False

    def agregar_fila_pino(self):
        pino_especie = next((es for es in self.especies_interes if es["categoria"] == "pino"), None)
        if not pino_especie:
            return

        row = self.table.rowCount()
        self.table.insertRow(row)
        color = self.row_colors[self.especies_interes.index(pino_especie) % len(self.row_colors)]
        self.cargar_fila_especie(row, pino_especie, color=color, es_extra_pino=True)
        self.ajustar_altura_tabla()

    def quitar_fila_pino(self):
        for row in range(self.table.rowCount() - 1, -1, -1):
            if self.categoria_fila(row) == "pino" and self.fila_es_extra_pino(row):
                self.table.removeRow(row)
                self.ajustar_altura_tabla()
                return

    def agregar_fila_flora(self):
        """Agrega un nuevo campo de especie en la grilla (máx 5 por fila) con botón de foto"""
        container = QWidget()
        h = QHBoxLayout(container)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)

        lineedit = QLineEdit()
        lineedit.setPlaceholderText("Ej. Pinus pseudostrobus")
        lineedit.setMinimumHeight(35)
        lineedit.setStyleSheet("padding: 5px; border: 1px solid #bdc3c7; border-radius: 4px; background-color: #fff9e6;")

        btn_foto = QPushButton("📷")
        btn_foto.setFixedSize(35, 35)
        btn_foto.setToolTip("Subir foto de esta especie")
        btn_foto.setStyleSheet(
            "QPushButton{background-color:#9b59b6; color:white; border-radius:4px; font-size:14px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#8e44ad; border:1.5px solid #e0e0e0;}"
        )
        btn_foto.clicked.connect(lambda _, le=lineedit: self.subir_foto_flora(le))

        h.addWidget(lineedit)
        h.addWidget(btn_foto)

        self.flora_inputs.append(lineedit)
        self.flora_widgets.append(container)

        posicion = len(self.flora_widgets) - 1
        fila = posicion // 5
        columna = posicion % 5
        self.flora_grid_layout.addWidget(container, fila, columna)

    def eliminar_fila_flora(self):
        """Elimina el último campo de especie"""
        if len(self.flora_inputs) > 1:
            self.flora_inputs.pop()
            widget = self.flora_widgets.pop()
            widget.deleteLater()

    def configurar_tabla_especies(self):
        especies = self.estudio_data.get("especies", []) if self.estudio_data else []
        self.especies_interes = []
        categorias = set()
        for item in especies:
            nombre = item.get("nombre", "")
            cientifico = item.get("cientifico", "")
            categoria = self.categoria_especie(nombre, cientifico)
            categorias.add(categoria)
            self.especies_interes.append({
                "nombre": nombre,
                "cientifico": cientifico,
                "categoria": categoria
            })

        self.especies_interes.sort(
            key=lambda especie: (
                1 if especie["categoria"] in ("nopal", "pino") else 0,
                especie["categoria"] == "pino",
                (especie["cientifico"] or especie["nombre"] or "").lower()
            )
        )

        headers = [
            "No.\nIndv", "Nombre\ncomún", "Nombre\ncientífico",
            "Altura", "Cob.\n(N-S)", "Cob.\n(E-O)",
            "Cobertura\nProm.", "Cladodios/\nRaquetas", "Estadio"
        ]

        if "pino" in categorias:
            headers += ["Diámetro\nnormal", "Diámetro\nbasal", "Conos/\nPiñas", "% de\nplaga"]

        self.btn_agregar_fila_pino.setVisible("pino" in categorias)
        self.btn_quitar_fila_pino.setVisible("pino" in categorias)
        self.table.blockSignals(True)
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(0)

        for header in [
            "No.\nIndv", "Altura", "Cob.\n(N-S)", "Cob.\n(E-O)",
            "Cobertura\nProm.", "Cladodios/\nRaquetas", "Diámetro\nnormal",
            "Diámetro\nbasal", "Conos/\nPiñas"
        ]:
            idx = self._index_for_header(headers, header)
            if idx != -1:
                self.table.setItemDelegateForColumn(idx, NumericDelegate(self))

        # Asignar delegate específico para porcentaje de plaga
        idx_plaga = self._index_for_header(headers, "% de\nplaga")
        if idx_plaga != -1:
            self.table.setItemDelegateForColumn(idx_plaga, PercentageDelegate(self))

        for index, especie in enumerate(self.especies_interes):
            color = self.row_colors[index % len(self.row_colors)]
            tiene_estadios = self.especie_lleva_estadios(especie["nombre"], especie["cientifico"])
            estadios = ["Adulto", "Juvenil", "Renuevo"] if tiene_estadios else [""]
            for estadio in estadios:
                row = self.table.rowCount()
                self.table.insertRow(row)
                self.cargar_fila_especie(row, especie, estadio, color)

        if not self.especies_interes:
            for _ in range(3):
                self.table.insertRow(self.table.rowCount())
        self.table.blockSignals(False)
        self.ajustar_altura_tabla()

    def cargar_fila_especie(self, row, especie, estadio="", color=None, es_extra_pino=False):
        self.current_row_color = color
        self.set_table_item(row, "Nombre\ncomún", especie["nombre"], read_only=True)
        self.set_table_item_italic(row, "Nombre\ncientífico", especie["cientifico"], read_only=True)
        if especie["categoria"] == "pino":
            self.set_table_item(row, "No.\nIndv", "1", read_only=True)
        else:
            self.set_table_item(row, "No.\nIndv", "-")

        self.set_table_item(row, "Altura", "-")
        self.set_table_item(row, "Cob.\n(N-S)", "-")
        self.set_table_item(row, "Cob.\n(E-O)", "-")

        if especie["categoria"] == "nopal":
            self.set_table_item(row, "Cobertura\nProm.", "-", read_only=True)
            self.set_table_item(row, "Cladodios/\nRaquetas", "-")
        elif especie["categoria"] == "pino":
            self.set_table_item(row, "Cobertura\nProm.", "-", read_only=True)
            self.set_table_item(row, "Cladodios/\nRaquetas", "-", read_only=True)
        else:
            self.set_table_item(row, "Cobertura\nProm.", "-", read_only=True)
            self.set_table_item(row, "Cladodios/\nRaquetas", "-", read_only=True)

        no_lleva_estadios = not self.especie_lleva_estadios(especie["nombre"], especie["cientifico"])
        if estadio:
            self.set_table_item(row, "Estadio", estadio, read_only=True)
        elif no_lleva_estadios:
            self.set_table_item(row, "Estadio", "-", read_only=True)
        else:
            self.set_table_item(row, "Estadio", "")

        if especie["categoria"] == "pino":
            self.set_table_item(row, "Diámetro\nnormal", "-")
            self.set_table_item(row, "Diámetro\nbasal", "-")
            self.set_table_item(row, "Conos/\nPiñas", "-")
            self.set_table_item(row, "% de\nplaga", "-")
        else:
            self.set_table_item(row, "Diámetro\nnormal", "-", read_only=True)
            self.set_table_item(row, "Diámetro\nbasal", "-", read_only=True)
            self.set_table_item(row, "Conos/\nPiñas", "-", read_only=True)
            self.set_table_item(row, "% de\nplaga", "-", read_only=True)
        self.marcar_fila_extra_pino(row, es_extra_pino)
        self.current_row_color = None

    def set_table_item(self, row, header_text, text, read_only=False):
        headers = [self.table.horizontalHeaderItem(col).text() for col in range(self.table.columnCount())]
        if header_text not in headers:
            return
        col = headers.index(header_text)
        item = QTableWidgetItem(text)
        if read_only or header_text == "Cobertura\nProm.":
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, col, item)
        self._set_background_for_item(row, col, self.current_row_color)

    def set_table_item_italic(self, row, header_text, text, read_only=False):
        headers = [self.table.horizontalHeaderItem(col).text() for col in range(self.table.columnCount())]
        if header_text not in headers:
            return
        col = headers.index(header_text)
        item = QTableWidgetItem(text)
        font = item.font()
        font.setItalic(True)
        item.setFont(font)
        if read_only:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, col, item)
        self._set_background_for_item(row, col, self.current_row_color)

    def especie_lleva_estadios(self, nombre, cientifico):
        nombre_bajo = nombre.lower()
        cientifico_bajo = cientifico.lower()
        sin_estadios = [
            "pino", "pinus",
            "sangre de grado", "s. de grado", "s de grado", "croton",
            "cortadillo", "nolina",
            "sotol", "dasylirion",
            "candelilla", "euphorbia"
        ]
        for sp in sin_estadios:
            if sp in nombre_bajo or sp in cientifico_bajo:
                return False
        return True

    def categoria_especie(self, nombre, cientifico):
        nombre_bajo = nombre.lower()
        cientifico_bajo = cientifico.lower()
        if "pino" in nombre_bajo or "pinus" in cientifico_bajo:
            return "pino"
        if "nopal" in nombre_bajo or "opuntia" in cientifico_bajo:
            return "nopal"
        return "generico"

    def on_table_cell_changed(self, row, col):
        headers = [self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        try:
            ns_index = headers.index("Cob.\n(N-S)")
            eo_index = headers.index("Cob.\n(E-O)")
            prom_index = headers.index("Cobertura\nProm.")
        except ValueError:
            return

        item = self.table.item(row, col)
        if item and self._item_es_editable(item) and item.text().strip() == "":
            self.table.blockSignals(True)
            item.setText("-")
            self.table.blockSignals(False)
            if col not in (ns_index, eo_index):
                return

        if col not in (ns_index, eo_index):
            return

        ns_item = self.table.item(row, ns_index)
        eo_item = self.table.item(row, eo_index)
        if not ns_item or not eo_item:
            return

        ns_text = ns_item.text().strip()
        eo_text = eo_item.text().strip()
        if not ns_text or ns_text == "-" or not eo_text or eo_text == "-":
            self.table.blockSignals(True)
            self.set_table_item(row, "Cobertura\nProm.", "-")
            self.table.blockSignals(False)
            return

        try:
            ns = float(ns_text)
            eo = float(eo_text)
            promedio = round((ns + eo) / 2, 1)
            self.table.blockSignals(True)
            self.set_table_item(row, "Cobertura\nProm.", str(promedio))
            self.table.blockSignals(False)
        except ValueError:
            self.table.blockSignals(True)
            self.set_table_item(row, "Cobertura\nProm.", "-")
            self.table.blockSignals(False)

    def categoria_fila(self, row):
        headers = [self.table.horizontalHeaderItem(c).text() for c in range(self.table.columnCount())]
        nombre = ""
        cientifico = ""
        if "Nombre\ncomún" in headers:
            idx = headers.index("Nombre\ncomún")
            item = self.table.item(row, idx)
            nombre = item.text() if item else ""
        if "Nombre\ncientífico" in headers:
            idx = headers.index("Nombre\ncientífico")
            item = self.table.item(row, idx)
            cientifico = item.text() if item else ""
        return self.categoria_especie(nombre, cientifico)

    def fila_tiene_datos_capturados(self, fila, categoria):
        campos_generales = [
            fila.get("Altura", "-"),
            fila.get("Cob.\n(N-S)", "-"),
            fila.get("Cob.\n(E-O)", "-"),
            fila.get("Cobertura\nProm.", "-"),
            fila.get("Cladodios/\nRaquetas", "-"),
            fila.get("Diámetro\nnormal", "-"),
            fila.get("Diámetro\nbasal", "-"),
            fila.get("Conos/\nPiñas", "-"),
            fila.get("% de\nplaga", "-"),
        ]

        if categoria != "pino" and fila.get("No.\nIndv", "-") not in ("", "-"):
            return True

        return any(valor not in ("", "-") for valor in campos_generales)

    def _index_for_header(self, headers, header_text):
        try:
            return headers.index(header_text)
        except ValueError:
            return -1

    def _set_background_for_item(self, row, col, color):
        if color is None:
            return
        item = self.table.item(row, col)
        if not item:
            item = QTableWidgetItem("")
            self.table.setItem(row, col, item)
        item.setBackground(QColor(color))

    def marcar_fila_extra_pino(self, row, es_extra_pino):
        item = self.table.item(row, 0)
        if not item:
            item = QTableWidgetItem("")
            self.table.setItem(row, 0, item)
        item.setData(Qt.ItemDataRole.UserRole, {"extra_pino": es_extra_pino})

    def fila_es_extra_pino(self, row):
        item = self.table.item(row, 0)
        metadata = item.data(Qt.ItemDataRole.UserRole) if item else None
        return bool(metadata and metadata.get("extra_pino"))

    def actualizar_subrodales(self, nombre_rodal):
        self.sub_rodal.blockSignals(True)
        self.sub_rodal.clear()
        rodales = self.estudio_data.get("rodales", [])
        sub_items = []
        for rodal in rodales:
            if rodal.get("nombre") == nombre_rodal:
                sub_items = [s.get("nombre", "") for s in rodal.get("subrodales", []) if s.get("nombre")]
                self.sub_rodal.addItems(sub_items)
                break
        
        # Desactivar el combo si no hay subrodales
        if not sub_items:
            self.sub_rodal.setEnabled(False)
        else:
            self.sub_rodal.setEnabled(True)
        
        self.sub_rodal.blockSignals(False)

    def actualizar_rodales_subrodales(self):
        self.rodal.blockSignals(True)
        self.rodal.clear()
        rodales = [r.get("nombre", "") for r in self.estudio_data.get("rodales", []) if r.get("nombre")]
        self.rodal.addItems(rodales)
        self.rodal.blockSignals(False)
        
        if rodales:
            self.actualizar_subrodales(self.rodal.currentText())

    def on_rodal_changed(self, texto):
        self.actualizar_subrodales(texto)

    def validar_coordenada_visual(self, campo, tipo):
        """Valida coordenadas en tiempo real y muestra feedback visual (color de fondo)"""
        texto = campo.text().strip()
        
        # Si está vacío o es "-", no colorear
        if not texto or texto == "-":
            campo.setStyleSheet("")
            return
        
        try:
            valor = float(texto)
        except ValueError:
            # Mostrar rojo si no es número válido
            campo.setStyleSheet("QLineEdit { background-color: #ffcccc; }")
            return
        
        coords = self.estudio_data.get("coordenadas", {})
        
        if tipo == "Y":
            norte = coords.get("N") or coords.get("n")
            sur = coords.get("S") or coords.get("s")
            if norte not in (None, "") and sur not in (None, ""):
                try:
                    norte_f = float(norte)
                    sur_f = float(sur)
                    minimo = min(norte_f, sur_f)
                    maximo = max(norte_f, sur_f)
                except ValueError:
                    return
            else:
                minimo, maximo = 14.0, 32.7
        else:
            este = coords.get("E") or coords.get("e")
            oeste = coords.get("O") or coords.get("o")
            if este not in (None, "") and oeste not in (None, ""):
                try:
                    este_f = float(este)
                    oeste_f = float(oeste)
                    minimo = min(este_f, oeste_f)
                    maximo = max(este_f, oeste_f)
                except ValueError:
                    return
            else:
                minimo, maximo = -118.5, -86.5
        
        # Cambiar color según si está en rango o no
        if valor < minimo or valor > maximo:
            campo.setStyleSheet("QLineEdit { background-color: #ffcccc; border: 2px solid #ff6b6b; }")
        else:
            campo.setStyleSheet("QLineEdit { background-color: #ccffcc; border: 2px solid #2ecc71; }")

    def validar_coordenada(self, campo, tipo):
        """Valida coordenadas cuando el usuario pierde el foco del campo y muestra advertencia"""
        texto = campo.text().strip()
        if not texto or texto == "-":
            campo.setText("-")
            campo.setStyleSheet("")
            return True
        try:
            valor = float(texto)
        except ValueError:
            QMessageBox.warning(self, "Coordenadas inválidas", f"El valor de coordenada {tipo} no es un número válido.")
            campo.setText("-")
            campo.setStyleSheet("")
            campo.setFocus()
            return False

        coords = self.estudio_data.get("coordenadas", {})
        if tipo == "Y":
            norte = coords.get("N") or coords.get("n")
            sur = coords.get("S") or coords.get("s")
            if norte not in (None, "") and sur not in (None, ""):
                try:
                    norte_f = float(norte)
                    sur_f = float(sur)
                    minimo = min(norte_f, sur_f)
                    maximo = max(norte_f, sur_f)
                except ValueError:
                    QMessageBox.warning(self, "Coordenadas inválidas", f"Los límites norte/sur del estudio no son válidos.")
                    campo.setText("-")
                    campo.setStyleSheet("")
                    campo.setFocus()
                    return False
            else:
                minimo, maximo = 14.0, 32.7
        else:
            este = coords.get("E") or coords.get("e")
            oeste = coords.get("O") or coords.get("o")
            if este not in (None, "") and oeste not in (None, ""):
                try:
                    este_f = float(este)
                    oeste_f = float(oeste)
                    minimo = min(este_f, oeste_f)
                    maximo = max(este_f, oeste_f)
                except ValueError:
                    QMessageBox.warning(self, "Coordenadas inválidas", f"Los límites este/oeste del estudio no son válidos.")
                    campo.setText("-")
                    campo.setStyleSheet("")
                    campo.setFocus()
                    return False
            else:
                minimo, maximo = -118.5, -86.5

        if valor < minimo or valor > maximo:
            etiqueta = "Y" if tipo == "Y" else "X"
            QMessageBox.warning(
                self,
                "Coordenada fuera de rango",
                f"La Coordenada {etiqueta} debe estar entre {minimo} y {maximo}.\nValor ingresado: {valor}\nRevisa los límites del estudio."
            )
            campo.setText("-")
            campo.setStyleSheet("")
            campo.setFocus()
            return False

        # Si es válido, limpiar estilos
        campo.setStyleSheet("")
        return True

    # ──────────────────────────────────────────────────────
    #  Utilidades de fotografías
    # ──────────────────────────────────────────────────────

    def _ruta_proyecto(self):
        """Retorna la ruta del proyecto del estudio activo, o None si no está configurada."""
        return (self.estudio_data or {}).get("ruta_proyecto")

    def _rodal_folder_name(self):
        """Retorna el nombre de carpeta sanitizado del rodal seleccionado."""
        rodal = self.rodal.currentText().strip()
        return nombre_seguro(rodal, fallback="Sin_Rodal")

    def _copiar_fotos(self, destino_dir, prefijo="foto"):
        """Abre un selector de archivos, copia las fotos elegidas a destino_dir y retorna el conteo."""
        archivos, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar fotografías",
            "",
            "Imágenes (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.heic *.webp)"
        )
        if not archivos:
            return 0
        os.makedirs(destino_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        copiados = 0
        for i, archivo in enumerate(archivos):
            ext = os.path.splitext(archivo)[1].lower()
            nuevo_nombre = f"{prefijo}_{timestamp}_{i + 1:02d}{ext}"
            shutil.copy2(archivo, os.path.join(destino_dir, nuevo_nombre))
            copiados += 1
        return copiados

    def subir_fotos_categoria(self, categoria):
        """Sube fotos a la carpeta de Paisajes, Infraestructura o Trabajando."""
        ruta = self._ruta_proyecto()
        if not ruta:
            QMessageBox.warning(
                self, "Sin ruta de proyecto",
                "Este estudio no tiene una carpeta de proyecto configurada.\n"
                "Crea un estudio nuevo seleccionando una carpeta base."
            )
            return
        destino = os.path.join(ruta, "Anexo_Fotografico", categoria)
        n = self._copiar_fotos(destino, prefijo=categoria)
        if n > 0:
            QMessageBox.information(self, "Fotos guardadas", f"Se guardaron {n} foto(s) en {categoria}.")

    def subir_fotos_sitio(self, sitio_plano, rodal_folder):
        """Sube fotos del sitio a su carpeta correspondiente."""
        ruta = self._ruta_proyecto()
        if not ruta:
            return
        destino = os.path.join(ruta, "Anexo_Fotografico", rodal_folder, f"Sitio_{sitio_plano}")
        n = self._copiar_fotos(destino, prefijo=f"Sitio_{sitio_plano}")
        if n > 0:
            QMessageBox.information(self, "Fotos del sitio", f"Se guardaron {n} foto(s) para Sitio {sitio_plano}.")

    def subir_foto_flora(self, lineedit):
        """Sube fotos de una especie de flora asociada."""
        ruta = self._ruta_proyecto()
        if not ruta:
            QMessageBox.warning(
                self, "Sin ruta de proyecto",
                "Este estudio no tiene una carpeta de proyecto configurada."
            )
            return
        especie = lineedit.text().strip()
        if not especie:
            QMessageBox.warning(self, "Sin especie", "Escribe el nombre de la especie antes de subir la foto.")
            return
        rodal_folder = self._rodal_folder_name()
        especie_folder = nombre_seguro(especie, max_len=60)
        destino = os.path.join(ruta, "Anexo_Fotografico_Flora_Asociada", rodal_folder, especie_folder)
        n = self._copiar_fotos(destino, prefijo=especie_folder)
        if n > 0:
            QMessageBox.information(self, "Fotos guardadas", f"Se guardaron {n} foto(s) para {especie}.")

    def _actualizar_semaforo_coords(self):
        """
        Actualiza el color de los campos coord_y y coord_x en tiempo real:
          🟢 Verde  — dentro del área del estudio (> 5% del borde)
          🟡 Amarillo — cerca del borde del área (≤ 5% del rango)
          🔴 Rojo   — fuera del área del estudio
          ⬜ Neutro  — vacío, no numérico o sin límites definidos
        """
        STYLE_NEUTRO  = "QLineEdit{border:1.5px solid #bdc3c7; border-radius:6px; padding:6px;}"
        STYLE_VERDE   = "QLineEdit{border:2px solid #27ae60; border-radius:6px; padding:6px; background:#f0faf4;}"
        STYLE_AMARILLO= "QLineEdit{border:2px solid #f39c12; border-radius:6px; padding:6px; background:#fefcf0;}"
        STYLE_ROJO    = "QLineEdit{border:2px solid #e74c3c; border-radius:6px; padding:6px; background:#fdf2f2;}"

        coords = (self.estudio_data or {}).get("coordenadas", {})

        def _estilo_campo(valor_txt, lim_min, lim_max):
            if not valor_txt.strip():
                return STYLE_NEUTRO
            try:
                val = float(valor_txt.strip())
            except ValueError:
                return STYLE_NEUTRO
            if lim_min is None or lim_max is None:
                return STYLE_NEUTRO
            rango = abs(lim_max - lim_min)
            if rango == 0:
                return STYLE_VERDE if val == lim_min else STYLE_ROJO
            margen = max(rango * 0.05, 0.003)  # 5% del rango, mínimo ~330 m
            if not (lim_min <= val <= lim_max):
                return STYLE_ROJO
            if val <= lim_min + margen or val >= lim_max - margen:
                return STYLE_AMARILLO
            return STYLE_VERDE

        # Latitud (coord_y)
        n = coords.get("N"); s = coords.get("S")
        try:
            lat_min = min(float(n), float(s)) if n not in (None, "") and s not in (None, "") else None
            lat_max = max(float(n), float(s)) if n not in (None, "") and s not in (None, "") else None
        except (TypeError, ValueError):
            lat_min = lat_max = None
        self.coord_y.setStyleSheet(_estilo_campo(self.coord_y.text(), lat_min, lat_max))

        # Longitud (coord_x)
        e = coords.get("E"); o = coords.get("O")
        try:
            lon_min = min(float(e), float(o)) if e not in (None, "") and o not in (None, "") else None
            lon_max = max(float(e), float(o)) if e not in (None, "") and o not in (None, "") else None
        except (TypeError, ValueError):
            lon_min = lon_max = None
        self.coord_x.setStyleSheet(_estilo_campo(self.coord_x.text(), lon_min, lon_max))

    def _autorrellenar_vegetacion_shp(self):
        """Auto-rellena el campo Vegetación desde el SHP cuando ambas coordenadas
        son válidas y el campo aún está vacío o en '-'."""
        veg_actual = self.vegetacion.currentText().strip()
        if veg_actual and veg_actual != "-":
            return  # El usuario ya puso un valor; no sobreescribir
        cx = self.coord_x.text().strip()
        cy = self.coord_y.text().strip()
        veg_shp = self._consultar_vegetacion_shp(cx, cy)
        if veg_shp:
            self.vegetacion.setCurrentText(veg_shp)

    def _consultar_vegetacion_shp(self, coord_x, coord_y):
        """
        Consulta los SHP de vegetación asociados al estudio activo.
        Devuelve el valor de TIP_VEG para el punto (coord_x=lon, coord_y=lat),
        o None si no se puede determinar.
        """
        try:
            import geopandas as gpd
            from shapely.geometry import Point
        except ImportError:
            return None

        if not self.estudio_id:
            return None
        try:
            cx = float(coord_x)
            cy = float(coord_y)
        except (TypeError, ValueError):
            return None

        # Cargar y cachear lista de GeoDataFrames
        global _SHP_VEG_CACHE
        if self.estudio_id not in _SHP_VEG_CACHE:
            rutas = obtener_shp_vegetacion(self.estudio_id)
            if not rutas:
                return None
            gdfs = []
            for ruta in rutas:
                if os.path.isfile(ruta):
                    try:
                        gdfs.append(gpd.read_file(ruta))
                    except Exception:
                        pass
            _SHP_VEG_CACHE[self.estudio_id] = gdfs

        gdfs = _SHP_VEG_CACHE.get(self.estudio_id, [])

        try:
            import geopandas as gpd
            from shapely.geometry import Point
            punto = Point(cx, cy)
            punto_gdf = gpd.GeoDataFrame([{"geometry": punto}], crs="EPSG:4326")
            for gdf in gdfs:
                if gdf is None or "TIP_VEG" not in gdf.columns:
                    continue
                gdf_q = gdf[["TIP_VEG", "geometry"]]
                if gdf_q.crs is not None and gdf_q.crs.to_epsg() != 4326:
                    p = punto_gdf.to_crs(gdf_q.crs)
                else:
                    p = punto_gdf
                resultado = gpd.sjoin(p, gdf_q, how="left", predicate="within")
                if not resultado.empty:
                    val = resultado.iloc[0].get("TIP_VEG")
                    if val and str(val).strip() not in ("", "nan", "None"):
                        return str(val).strip()
        except Exception:
            pass
        return None

    def _ofrecer_fotos_sitio(self, sitio_plano, rodal_folder):
        """Pregunta al usuario si desea subir fotos del sitio recién guardado."""
        if not self._ruta_proyecto():
            return
        label = f"Sitio {sitio_plano}" if sitio_plano else "el sitio"
        reply = QMessageBox.question(
            self,
            "Fotos del sitio",
            f"¿Deseas agregar fotografías a {label}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.subir_fotos_sitio(sitio_plano, rodal_folder)

    def construir_encabezado_captura(self):
        return {
            "fecha": self.fecha.date().toString("dd MMM yyyy"),
            "altitud": self.altitud.text().strip().replace(",", ""),
            "sitio_plano": self.sitio_plano.currentText().strip(),
            "coord_y": self.coord_y.text().strip() or "-",
            "sitio_gps": self.sitio_gps_label.text().strip(),
            "coord_x": self.coord_x.text().strip() or "-",
            "paraje": self.paraje.currentText().strip(),
            "responsable": self.responsable.currentText().strip(),
            "erosion": self.erosion.text().strip(),
            "exposicion": self.exposicion.currentText().strip(),
            "vegetacion": self.vegetacion.currentText().strip(),
            "tipo_suelo": self.tipo_suelo.text().strip(),
            "pendiente": self.pendiente.currentText().strip(),
            "rodal": self.rodal.currentText().strip(),
            "sub_rodal": self.sub_rodal.currentText().strip() if self.sub_rodal.isEnabled() else "",
            "gps_utilizado": self.gps_utilizado.currentText().strip()
        }

    def recolectar_flora_asociada(self):
        return [lineedit.text().strip() for lineedit in self.flora_inputs if lineedit.text().strip()]

    def guardar_en_base_datos(self, encabezado, filas, flora_list):
        if self.estudio_id and encabezado["coord_x"] != "" and encabezado["coord_y"] != "":
            if existe_sitio_por_coordenadas(
                    self.estudio_id, encabezado["coord_x"], encabezado["coord_y"],
                    rodal=encabezado.get("rodal"),
                    sitio_plano=encabezado.get("sitio_plano"),
                    fecha=encabezado.get("fecha")):
                bd_data = obtener_sitio_por_coordenadas(
                    self.estudio_id, encabezado["coord_x"], encabezado["coord_y"],
                    rodal=encabezado.get("rodal"),
                    sitio_plano=encabezado.get("sitio_plano"),
                    fecha=encabezado.get("fecha")
                ) or {}
                actual_data = {
                    "fecha":       encabezado.get("fecha", "-"),
                    "sitio_plano": encabezado.get("sitio_plano", "-"),
                    "rodal":       encabezado.get("rodal", "-"),
                    "coord_y":     encabezado.get("coord_y", "-"),
                    "coord_x":     encabezado.get("coord_x", "-"),
                    "responsable": encabezado.get("responsable", "-"),
                }
                dlg = _DialogDuplicadoSitio(bd_data, actual_data, self)
                dlg.exec()
                if not dlg.fue_confirmado():
                    return False

        from historial import gestor as _gestor_historial
        if self.estudio_id:
            _gestor_historial.registrar_cambio(
                self.estudio_id,
                f"Guardar sitio {encabezado.get('sitio_plano', '')} Rodal {encabezado.get('rodal', '')}",
            )
        captura_id = guardar_captura(self.estudio_id, encabezado, filas)
        try:
            if flora_list:
                from database import guardar_flora_asociada
                guardar_flora_asociada(captura_id, flora_list)
        except Exception:
            eliminar_captura_completa(captura_id)
            raise
        return True

    def guardar_captura(self):
        # Validar que las coordenadas y el rodal estén ingresados
        if not self._tiene_coordenadas():
            QMessageBox.warning(
                self, "Coordenadas requeridas",
                "Debes ingresar las coordenadas del sitio antes de guardar.\n"
                "Usa el selector de sistema (Decimales, GMS o UTM)."
            )
            return

        ok, msg = self._validar_coord_limites()
        if not ok:
            res = QMessageBox.question(
                self, "Coordenada fuera de rango",
                f"{msg}\n\n¿Deseas guardar de todos modos?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if res != QMessageBox.StandardButton.Yes:
                return

        rodal_val = self.rodal.currentText().strip()
        if not rodal_val:
            QMessageBox.warning(self, "Rodal requerido", "Debes seleccionar un Rodal antes de guardar el sitio.")
            self.rodal.setFocus()
            return

        encabezado = self.construir_encabezado_captura()

        # ── Autorrelleno de vegetación desde SHP si el campo está vacío ──
        veg_actual = encabezado.get("vegetacion", "").strip()
        if not veg_actual or veg_actual == "-":
            veg_shp = self._consultar_vegetacion_shp(
                encabezado.get("coord_x", ""),
                encabezado.get("coord_y", "")
            )
            if veg_shp:
                encabezado["vegetacion"] = veg_shp
                self.vegetacion.setCurrentText(veg_shp)

        headers = [self.table.horizontalHeaderItem(col).text() for col in range(self.table.columnCount())]
        claves_vistas = set()
        filas = []

        def normalizar(text):
            if text is None:
                return "-"
            texto = str(text).strip()
            return texto if texto else "-"

        def normalizar_numerico(text):
            if text is None or text == "-":
                return "0"
            texto = str(text).strip()
            return texto if texto else "0"

        def valor_campo(fila, *fragmentos):
            for header in headers:
                header_lower = header.lower()
                if all(fragmento in header_lower for fragmento in fragmentos):
                    return fila.get(header, "-")
            return "-"

        for row in range(self.table.rowCount()):
            fila = {headers[col]: normalizar(self.table.item(row, col).text() if self.table.item(row, col) else "") for col in range(self.table.columnCount())}
            numero = valor_campo(fila, "no.", "indv")
            nombre_comun = valor_campo(fila, "nombre", "com")
            nombre_cientifico = valor_campo(fila, "nombre", "cient")
            estadio_actual = valor_campo(fila, "estadio")
            categoria = self.categoria_fila(row)

            if not any([numero != "-", nombre_comun != "-", nombre_cientifico != "-"]):
                continue

            if not self.fila_tiene_datos_capturados(fila, categoria):
                continue

            # Incluir estadio en la clave para que Adulto/Juvenil/Renuevo
            # con el mismo No. Indv no se descarten como duplicados
            clave_duplicado = (nombre_comun, nombre_cientifico, numero, estadio_actual)
            if clave_duplicado in claves_vistas:
                continue
            claves_vistas.add(clave_duplicado)

            filas.append({
                "numero": numero if numero != "-" else "0",
                "nombre_comun": nombre_comun,
                "nombre_cientifico": nombre_cientifico,
                "altura_promedio": normalizar_numerico(valor_campo(fila, "altura")),
                "cob_ns": normalizar_numerico(valor_campo(fila, "cob.", "(n-s)")),
                "cob_eo": normalizar_numerico(valor_campo(fila, "cob.", "(e-o)")),
                "cobertura_promedio": normalizar_numerico(valor_campo(fila, "cobertura", "prom")),
                "cladodios_raquetas": normalizar_numerico(valor_campo(fila, "cladodios")),
                "diametro_normal": normalizar_numerico(valor_campo(fila, "metro", "normal")),
                "diametro_basal": normalizar_numerico(valor_campo(fila, "metro", "basal")),
                "no_conos": normalizar_numerico(valor_campo(fila, "conos")),
                "porcentaje_plaga": normalizar_numerico(valor_campo(fila, "% de", "plaga")),
                "estado": normalizar_numerico(valor_campo(fila, "estadio")),
            })

        flora_list = self.recolectar_flora_asociada()

        # Capturar valores ANTES de resetear el formulario
        sitio_plano = encabezado.get("sitio_plano", "")
        rodal_folder = self._rodal_folder_name()

        try:
            if not self.guardar_en_base_datos(encabezado, filas, flora_list):
                return
            # Memorizar responsable si es nuevo y no está vacío
            resp = encabezado.get("responsable", "").strip()
            if resp and resp != "-":
                lista_resp = _cargar_responsables()
                if resp not in lista_resp:
                    lista_resp.append(resp)
                    _guardar_responsables(lista_resp)
                    self.responsable.blockSignals(True)
                    self.responsable.clear()
                    self.responsable.addItem("")
                    self.responsable.addItems(lista_resp)
                    self.responsable.blockSignals(False)
                    self._resp_completer.setModel(QStringListModel([""] + lista_resp))
            # Sincronizar parajes desde BD y actualizar completer
            self._recargar_parajes()
            self.sitio_guardado.emit()
            QMessageBox.information(
                self,
                "Captura guardada",
                "Sus datos han sido guardados correctamente, reiniciando valores"
            )
            self.restablecer_campos_formulario()
            # Ofrecer subir fotos del sitio
            self._ofrecer_fotos_sitio(sitio_plano, rodal_folder)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo guardar la captura:\n{e}")

    # ── Helpers de coordenadas inline ────────────────────────────────────────

    def _wrap_small(self, titulo: str, widget) -> QWidget:
        """Envuelve un widget con etiqueta pequeña encima."""
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lbl = QLabel(titulo)
        lbl.setStyleSheet("font-size:11px; color:#555; font-weight:600;")
        lay.addWidget(lbl)
        lay.addWidget(widget)
        return container

    def _on_sistema_coord_changed(self, sistema: str):
        """Muestra u oculta el panel de conversión según el sistema elegido."""
        es_dd = (sistema == "Grados Decimales")
        self.panel_conversion.setVisible(not es_dd)
        self.panel_gms.setVisible(sistema == "Grados, Min., Seg.")
        self.panel_utm.setVisible(sistema == "UTM")
        if es_dd:
            self.coord_y.setPlaceholderText("Ej. 22.782345")
            self.coord_x.setPlaceholderText("Ej. -102.543210")
        else:
            self.coord_y.setPlaceholderText("Resultado en DD")
            self.coord_x.setPlaceholderText("Resultado en DD")
        self.lbl_coord_resultado.setText("Ingrese las coordenadas en el sistema seleccionado.")
        self.lbl_coord_resultado.setStyleSheet(
            "QLabel{background:transparent; border:none;"
            " color:#1a5276; font-size:11px; font-style:italic;}"
        )

    def _convertir_gms(self):
        """Convierte GMS a DD y rellena los campos coord_y y coord_x."""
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
        self.coord_y.setText(f"{lat_dd:.6f}")
        self.coord_x.setText(f"{lon_dd:.6f}")
        self.lbl_coord_resultado.setText(
            f"✅  Grados Decimales  —  Latitud (Y): {lat_dd:.6f}    |    Longitud (X): {lon_dd:.6f}"
        )
        self.lbl_coord_resultado.setStyleSheet(
            "QLabel{background:#d4efdf; border:1.5px solid #27ae60; border-radius:6px;"
            " padding:4px 10px; color:#1a5276; font-size:12px; font-weight:bold;}"
        )

    def _convertir_utm(self):
        """Convierte UTM a DD y rellena los campos coord_y y coord_x."""
        idx = self.combo_zona_utm.currentIndex()
        zona_num = self.combo_zona_utm.itemData(idx)
        if zona_num is None:
            try:
                zona_num = int(self.combo_zona_utm.currentText().strip().split()[1])
            except Exception:
                QMessageBox.warning(self, "Zona UTM",
                                    "No se pudo determinar la zona UTM.\n"
                                    "Seleccione una de la lista o escriba el número.")
                return
        resultado, err = validar_utm_campos(
            self.utm_easting.text(),
            self.utm_northing.text(),
            zona_num,
            self.chk_norte_utm.isChecked()
        )
        if err:
            QMessageBox.warning(self, "Error en UTM", err)
            return
        lat_dd, lon_dd = resultado
        self.coord_y.setText(f"{lat_dd:.6f}")
        self.coord_x.setText(f"{lon_dd:.6f}")
        self.lbl_coord_resultado.setText(
            f"✅  Grados Decimales  —  Latitud (Y): {lat_dd:.6f}    |    Longitud (X): {lon_dd:.6f}"
        )
        self.lbl_coord_resultado.setStyleSheet(
            "QLabel{background:#d4efdf; border:1.5px solid #27ae60; border-radius:6px;"
            " padding:4px 10px; color:#1a5276; font-size:12px; font-weight:bold;}"
        )

    def _tiene_coordenadas(self) -> bool:
        """True si coord_y y coord_x tienen valores numéricos válidos."""
        try:
            y = self.coord_y.text().strip()
            x = self.coord_x.text().strip()
            if not y or y == "-" or not x or x == "-":
                return False
            float(y)
            float(x)
            return True
        except (ValueError, AttributeError):
            return False

    def _validar_coord_limites(self) -> tuple:
        """Valida que las coordenadas estén dentro de los límites del estudio."""
        if not self._tiene_coordenadas():
            return False, "No hay coordenadas válidas ingresadas."
        try:
            lat = float(self.coord_y.text().strip())
            lon = float(self.coord_x.text().strip())
        except ValueError:
            return False, "Coordenadas no numéricas."

        coords = (self.estudio_data or {}).get("coordenadas", {})

        norte = coords.get("N")
        sur   = coords.get("S")
        if norte not in (None, "") and sur not in (None, ""):
            try:
                n_f = float(norte); s_f = float(sur)
                min_lat = min(n_f, s_f); max_lat = max(n_f, s_f)
                if not (min_lat <= lat <= max_lat):
                    return False, (
                        f"Latitud {lat:.6f} fuera del rango del estudio "
                        f"({min_lat:.6f} – {max_lat:.6f})."
                    )
            except (TypeError, ValueError):
                pass

        este  = coords.get("E")
        oeste = coords.get("O")
        if este not in (None, "") and oeste not in (None, ""):
            try:
                e_f = float(este); o_f = float(oeste)
                min_lon = min(e_f, o_f); max_lon = max(e_f, o_f)
                if not (min_lon <= lon <= max_lon):
                    return False, (
                        f"Longitud {lon:.6f} fuera del rango del estudio "
                        f"({min_lon:.6f} – {max_lon:.6f})."
                    )
            except (TypeError, ValueError):
                pass

        return True, None

    def _limpiar_coordenadas(self):
        """Limpia los campos de coordenadas y el panel de conversión."""
        self.coord_y.clear()
        self.coord_x.clear()
        self.combo_sistema_coord.setCurrentIndex(0)
        self.panel_conversion.setVisible(False)
        for w in (self.gms_lat_g, self.gms_lat_m, self.gms_lat_s,
                  self.gms_lon_g, self.gms_lon_m, self.gms_lon_s):
            w.clear()
        self.gms_lat_hem.setCurrentText("N")
        self.gms_lon_hem.setCurrentText("O")
        self.utm_easting.clear()
        self.utm_northing.clear()
        self.lbl_coord_resultado.setText("Ingrese las coordenadas en el sistema seleccionado.")
        self.lbl_coord_resultado.setStyleSheet(
            "QLabel{background:transparent; border:none;"
            " color:#1a5276; font-size:11px; font-style:italic;}"
        )

    def guardar_sin_especies_interes(self):
        # Validar que las coordenadas y el rodal estén ingresados
        if not self._tiene_coordenadas():
            QMessageBox.warning(
                self, "Coordenadas requeridas",
                "Debes ingresar las coordenadas del sitio antes de guardar.\n"
                "Usa el selector de sistema (Decimales, GMS o UTM)."
            )
            return

        ok, msg = self._validar_coord_limites()
        if not ok:
            res = QMessageBox.question(
                self, "Coordenada fuera de rango",
                f"{msg}\n\n¿Deseas guardar de todos modos?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if res != QMessageBox.StandardButton.Yes:
                return

        rodal_val = self.rodal.currentText().strip()
        if not rodal_val:
            QMessageBox.warning(self, "Rodal requerido", "Debes seleccionar un Rodal antes de guardar el sitio.")
            self.rodal.setFocus()
            return

        encabezado = self.construir_encabezado_captura()
        flora_list = self.recolectar_flora_asociada()
        filas = [{
            "numero": "-",
            "nombre_comun": "No Especies de Interes",
            "nombre_cientifico": "No Especies de Interes",
            "altura_promedio": "-",
            "cob_ns": "-",
            "cob_eo": "-",
            "cobertura_promedio": "-",
            "cladodios_raquetas": "-",
            "diametro_normal": "-",
            "diametro_basal": "-",
            "no_conos": "-",
            "porcentaje_plaga": "-",
            "estado": "-",
        }]

        # Capturar valores ANTES de resetear el formulario
        sitio_plano = encabezado.get("sitio_plano", "")
        rodal_folder = self._rodal_folder_name()

        try:
            if not self.guardar_en_base_datos(encabezado, filas, flora_list):
                return
            # Memorizar responsable si es nuevo y no está vacío
            resp = encabezado.get("responsable", "").strip()
            if resp and resp != "-":
                lista_resp = _cargar_responsables()
                if resp not in lista_resp:
                    lista_resp.append(resp)
                    _guardar_responsables(lista_resp)
                    self.responsable.blockSignals(True)
                    self.responsable.clear()
                    self.responsable.addItem("")
                    self.responsable.addItems(lista_resp)
                    self.responsable.blockSignals(False)
                    self._resp_completer.setModel(QStringListModel([""] + lista_resp))
            # Sincronizar parajes desde BD y actualizar completer
            self._recargar_parajes()
            self.sitio_guardado.emit()
            QMessageBox.information(
                self,
                "Captura guardada",
                "Sus datos han sido guardados correctamente, reiniciando valores"
            )
            self.restablecer_campos_formulario()
            # Ofrecer subir fotos del sitio
            self._ofrecer_fotos_sitio(sitio_plano, rodal_folder)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo guardar la captura:\n{e}")
