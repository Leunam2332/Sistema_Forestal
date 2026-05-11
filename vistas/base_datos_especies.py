from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QComboBox, QLineEdit, QFrame, QFileDialog,
    QProgressBar,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QColor

# Colores de grupo desactivados — el resaltado de selección teal es suficiente
_COLOR_GRUPO_A = None
_COLOR_GRUPO_B = None
from database import (
    obtener_capturas_con_filas,
    actualizar_captura_fila,
    actualizar_datos_generales_sitio,
    actualizar_responsable,
    eliminar_fila_especie,
    eliminar_captura_completa,
    agregar_fila_especie,
    renombrar_especie_en_estudio,
)
from historial import gestor as _gestor_historial
from vistas.dialogo_importar_datos import DialogoImportarDatos

# Orden de visualización de estadios
_ESTADIO_ORDEN = {"adulto": 0, "juvenil": 1, "renuevo": 2}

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


def _calc_cob_promedio(stored, cob_ns, cob_eo):
    """Devuelve cobertura promedio: usa el valor almacenado si es válido,
    si no lo calcula automáticamente de cob_ns y cob_eo."""
    v = str(stored or "").strip()
    if v and v not in ("-", "0", "0.0"):
        return v
    try:
        return str(round((float(str(cob_ns)) + float(str(cob_eo))) / 2, 1))
    except (ValueError, TypeError):
        return v or "-"


def detectar_categoria_especie(nombre_comun, nombre_cientifico):
    texto = ((nombre_comun or "") + " " + (nombre_cientifico or "")).lower()
    if "pinus" in texto or "pino" in texto:
        return "pino"
    return "otro"


def _limpiar_fecha(valor):
    """Elimina la parte de hora de cadenas de fecha (ej. '2026-04-27 00:00:00' → '2026-04-27')."""
    import re as _re
    s = str(valor).strip()
    m = _re.match(r'^(\d{4}-\d{2}-\d{2})\s+\d{2}:\d{2}', s)
    if m:
        return m.group(1)
    m = _re.match(r'^(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})\s+\d{2}:\d{2}', s)
    if m:
        return m.group(1)
    m = _re.match(r'^(\d{1,2}\s+\w+\.?\s+\d{4})\s+\d{2}:\d{2}', s)
    if m:
        return m.group(1)
    return s


# ── Workaround: replace class with a proper QDialog subclass ─────────────

class DialogoAgregarEspecie(object):
    """Pseudo-diálogo: delega en un QDialog creado on-the-fly."""

    def __init__(self, sitios: list, parent=None):
        self._sitios  = sitios
        self._parent  = parent

    def exec(self):
        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QFrame,
            QLabel, QLineEdit, QComboBox, QDialogButtonBox,
        )

        dlg = QDialog(self._parent)
        dlg.setWindowTitle("➕ Agregar especie a sitio existente")
        dlg.setMinimumWidth(640)
        v = QVBoxLayout(dlg)
        v.setSpacing(10)
        v.setContentsMargins(18, 14, 18, 14)

        _LS = "border-radius:6px; padding:5px; background:white; border:1px solid #aed6f1;"

        lbl_info = QLabel("Selecciona el sitio al que quieres agregar la especie que faltó:")
        lbl_info.setStyleSheet("font-size:12px; color:#1a5276; font-weight:bold;")
        v.addWidget(lbl_info)

        # Selector de sitio
        row_sitio = QHBoxLayout()
        row_sitio.addWidget(QLabel("Sitio:"))
        cb_sitio = QComboBox()
        cb_sitio.setEditable(True)
        cb_sitio.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        cb_sitio.setMinimumWidth(440)
        cb_sitio.setStyleSheet(_LS)
        for cid, label in self._sitios:
            cb_sitio.addItem(label, userData=cid)
        row_sitio.addWidget(cb_sitio, 1)
        v.addLayout(row_sitio)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color:#aed6f1;")
        v.addWidget(sep)

        # Campos de la nueva fila
        form = QFormLayout()
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(12)

        def _le(width=None, placeholder=""):
            w = QLineEdit()
            w.setStyleSheet(_LS)
            if width:
                w.setMaximumWidth(width)
            if placeholder:
                w.setPlaceholderText(placeholder)
            return w

        f_nombre_comun  = _le(placeholder="Ej. Gobernadora")
        f_nombre_cient  = _le(placeholder="Ej. Larrea tridentata")
        f_estadio       = QComboBox()
        f_estadio.setEditable(True)
        f_estadio.addItems(["", "adulto", "juvenil", "renuevo", "aprovechable"])
        f_estadio.setStyleSheet(_LS)
        f_estadio.setMaximumWidth(200)
        f_numero        = _le(110, "cant. ind.")
        f_alt_prom      = _le(110, "m")
        f_cob_ns        = _le(110, "m")
        f_cob_eo        = _le(110, "m")
        f_cladodios     = _le(110, "conteo")
        f_diam_normal   = _le(110, "cm")
        f_diam_basal    = _le(110, "cm")
        f_conos         = _le(110, "no.")
        f_plaga         = _le(110, "%")

        form.addRow("Nombre Común *:",    f_nombre_comun)
        form.addRow("Nombre Científico:", f_nombre_cient)
        form.addRow("Estadio *:",         f_estadio)
        form.addRow("No. Individuos *:",  f_numero)
        form.addRow("Alt. Promedio (m):", f_alt_prom)

        row_cob = QHBoxLayout()
        row_cob.setSpacing(6)
        row_cob.addWidget(f_cob_ns)
        row_cob.addWidget(QLabel("E-O:"))
        row_cob.addWidget(f_cob_eo)
        row_cob.addStretch()
        form.addRow("Cob. N-S / E-O:", row_cob)

        form.addRow("Cladodios/Raquetas:", f_cladodios)
        form.addRow("Diám. Normal (cm):",  f_diam_normal)
        form.addRow("Diám. Basal (cm):",   f_diam_basal)
        form.addRow("Conos/Piñas:",        f_conos)
        form.addRow("% Plaga:",            f_plaga)

        v.addLayout(form)

        lbl_req = QLabel("* Campos obligatorios")
        lbl_req.setStyleSheet("font-size:10px; color:#7f8c8d; font-style:italic;")
        v.addWidget(lbl_req)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Save).setText("💾 Guardar especie")
        btns.button(QDialogButtonBox.StandardButton.Save).setStyleSheet(
            "QPushButton{background:#27ae60; color:white; border-radius:7px; padding:8px 16px; font-weight:bold;}"
        )

        def _guardar():
            nombre_comun = f_nombre_comun.text().strip()
            estadio      = f_estadio.currentText().strip()
            numero       = f_numero.text().strip()
            if not nombre_comun:
                QMessageBox.warning(dlg, "Aviso", "El campo 'Nombre Común' es obligatorio.")
                return
            if not numero:
                QMessageBox.warning(dlg, "Aviso", "El campo 'No. Individuos' es obligatorio.")
                return
            captura_id = cb_sitio.currentData()
            if not captura_id:
                QMessageBox.warning(dlg, "Aviso", "Selecciona un sitio válido.")
                return
            try:
                datos_fila = {
                    "nombre_comun":       nombre_comun,
                    "nombre_cientifico":  f_nombre_cient.text().strip() or None,
                    "estado":             estadio or None,
                    "numero":             numero,
                    "altura_promedio":    f_alt_prom.text().strip() or None,
                    "cob_ns":             f_cob_ns.text().strip() or None,
                    "cob_eo":             f_cob_eo.text().strip() or None,
                    "cladodios_raquetas": f_cladodios.text().strip() or None,
                    "diametro_normal":    f_diam_normal.text().strip() or None,
                    "diametro_basal":     f_diam_basal.text().strip() or None,
                    "no_conos":           f_conos.text().strip() or None,
                    "porcentaje_plaga":   f_plaga.text().strip() or None,
                }
                agregar_fila_especie(captura_id, datos_fila)
                QMessageBox.information(
                    dlg, "Éxito",
                    f"Especie '{nombre_comun}' agregada correctamente al sitio seleccionado."
                )
                dlg.accept()
            except Exception as exc:
                QMessageBox.warning(dlg, "Error", f"No se pudo guardar:\n{exc}")

        btns.accepted.connect(_guardar)
        btns.rejected.connect(dlg.reject)
        v.addWidget(btns)

        return dlg.exec()


class PantallaBaseDatosEspecies(QWidget):
    def __init__(self):
        super().__init__()
        self.estudio_id = None
        self._estudio_nombre = None
        self._datos_completos = []
        self._sort_col = -1          # columna activa de ordenamiento
        self._sort_asc = True        # True = ascendente
        self.setStyleSheet("QWidget { background-color: #f7f9fb; color: #2c3e50; } QLabel { color: #2c3e50; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        self.titulo = QLabel("📊 Base de Datos - Especies de Interés")
        self.titulo.setStyleSheet("font-size:20px; font-weight:bold;")
        self.titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.titulo)

        # ── Barra de filtros (8 combos editables estilo Excel)
        from PyQt6.QtWidgets import QGridLayout as _QGL, QSizePolicy as _SP
        from PyQt6.QtCore import QSortFilterProxyModel  # unused but safe import

        _COMBO_W = 140

        def _make_combo(placeholder):
            cb = QComboBox()
            cb.setEditable(True)
            cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            cb.addItem("")
            cb.setPlaceholderText(placeholder)
            cb.setMinimumWidth(_COMBO_W)
            cb.lineEdit().setPlaceholderText(placeholder)
            cb.currentTextChanged.connect(self.aplicar_filtros)
            return cb

        filtros_grid = _QGL()
        filtros_grid.setHorizontalSpacing(6)
        filtros_grid.setVerticalSpacing(4)
        # Fila 0
        filtros_grid.addWidget(QLabel("Rodal:"),         0, 0)
        self.f_rodal        = _make_combo("Todos")
        filtros_grid.addWidget(self.f_rodal,             0, 1)
        filtros_grid.addWidget(QLabel("Sub-Rodal:"),     0, 2)
        self.f_subrodal     = _make_combo("Todos")
        filtros_grid.addWidget(self.f_subrodal,          0, 3)
        filtros_grid.addWidget(QLabel("Sitio Plano:"),   0, 4)
        self.f_sitio_plano  = _make_combo("Todos")
        filtros_grid.addWidget(self.f_sitio_plano,       0, 5)
        filtros_grid.addWidget(QLabel("Sitio GPS:"),     0, 6)
        self.f_sitio_gps    = _make_combo("Todos")
        filtros_grid.addWidget(self.f_sitio_gps,         0, 7)
        # Fila 1
        filtros_grid.addWidget(QLabel("Responsable:"),   1, 0)
        self.f_responsable  = _make_combo("Todos")
        filtros_grid.addWidget(self.f_responsable,       1, 1)
        filtros_grid.addWidget(QLabel("Nombre Común:"), 1, 2)
        self.f_nombre       = _make_combo("Todos")
        filtros_grid.addWidget(self.f_nombre,            1, 3)
        filtros_grid.addWidget(QLabel("Nombre Cient.:"), 1, 4)
        self.f_cientifico   = _make_combo("Todos")
        filtros_grid.addWidget(self.f_cientifico,        1, 5)
        filtros_grid.addWidget(QLabel("Estadio:"),       1, 6)
        self.f_estadio      = _make_combo("Todos")
        filtros_grid.addWidget(self.f_estadio,           1, 7)
        # Botón limpiar
        btn_limpiar = QPushButton("✖")
        btn_limpiar.setToolTip("Limpiar todos los filtros")
        btn_limpiar.setFixedWidth(32)
        btn_limpiar.setStyleSheet(
            "QPushButton{background-color:#7f8c8d; color:white; border-radius:6px; padding:4px;}"
            "QPushButton:hover{background-color:#636e72;}"
        )
        btn_limpiar.clicked.connect(self._limpiar_filtros)
        filtros_grid.addWidget(btn_limpiar, 0, 8, 2, 1)
        layout.addLayout(filtros_grid)

        # ── Barra de progreso (oculta por defecto)
        self.barra_progreso = QProgressBar()
        self.barra_progreso.setRange(0, 0)   # modo indeterminado
        self.barra_progreso.setFixedHeight(6)
        self.barra_progreso.setTextVisible(False)
        self.barra_progreso.setStyleSheet(
            "QProgressBar { background: #dfe6e9; border-radius: 3px; }"
            "QProgressBar::chunk { background: #1abc9c; border-radius: 3px; }"
        )
        self.barra_progreso.setVisible(False)
        layout.addWidget(self.barra_progreso)

        # ── Panel de advertencias de duplicados (oculto por defecto) ──────
        self._panel_advert = QFrame()
        self._panel_advert.setStyleSheet(
            "QFrame { background:#fff8e1; border:1.5px solid #f39c12; border-radius:8px; }"
        )
        pa_lay = QHBoxLayout(self._panel_advert)
        pa_lay.setContentsMargins(12, 6, 12, 6)
        pa_lay.setSpacing(10)
        self._lbl_advert = QLabel()
        self._lbl_advert.setStyleSheet("color:#7d4e00; font-size:12px; font-weight:bold; border:none; background:transparent;")
        self._lbl_advert.setWordWrap(False)
        pa_lay.addWidget(self._lbl_advert, 1)
        self._btn_advert_detalle = QPushButton("🔍 Ver detalles")
        self._btn_advert_detalle.setStyleSheet(
            "QPushButton{background:#f39c12; color:white; border-radius:6px; padding:4px 12px; font-size:11px; border:none;}"
            "QPushButton:hover{background:#e67e22;}"
        )
        self._btn_advert_detalle.clicked.connect(self._mostrar_detalle_duplicados)
        pa_lay.addWidget(self._btn_advert_detalle)
        self._panel_advert.setVisible(False)
        layout.addWidget(self._panel_advert)

        # ── Barra superior de la tabla: ícono de modo selección
        barra_tabla = QHBoxLayout()
        lbl_tabla_tip = QLabel("Selección:")
        lbl_tabla_tip.setStyleSheet("font-size:11px; color:#7f8c8d;")
        barra_tabla.addWidget(lbl_tabla_tip)

        self._btn_modo_sel = QPushButton("☑  Una fila")
        self._btn_modo_sel.setCheckable(True)
        self._btn_modo_sel.setChecked(True)
        self._btn_modo_sel.setFixedHeight(24)
        self._btn_modo_sel.setToolTip("Alterna entre seleccionar una sola fila o múltiples filas (Ctrl+clic)")
        self._btn_modo_sel.setStyleSheet(
            "QPushButton { background:#1abc9c; color:white; border-radius:5px;"
            "  padding:2px 10px; font-size:11px; border:none; }"
            "QPushButton:!checked { background:#dfe6e9; color:#555; }"
            "QPushButton:hover { opacity:0.85; }"
        )
        self._btn_modo_sel.clicked.connect(self._toggle_modo_seleccion)
        barra_tabla.addWidget(self._btn_modo_sel)
        barra_tabla.addStretch()
        layout.addLayout(barra_tabla)

        # ── Tabla
        self.tabla_especies = QTableWidget()
        self.tabla_especies.verticalHeader().setVisible(False)
        self.tabla_especies.setAlternatingRowColors(False)
        self.tabla_especies.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_especies.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla_especies.setStyleSheet(
            "QTableWidget::item:selected { background-color: #1abc9c; color: white; font-weight: bold; }"
        )
        self.tabla_especies.itemSelectionChanged.connect(self._al_seleccionar_fila)
        self.tabla_especies.horizontalHeader().sectionClicked.connect(self._ordenar_por_columna)
        self.tabla_especies.horizontalHeader().setSectionsClickable(True)
        layout.addWidget(self.tabla_especies)

        # ── Botones de acción
        botones = QHBoxLayout()
        botones.addStretch()

        btn_agregar_esp = QPushButton("➕ Agregar especie a sitio")
        btn_agregar_esp.setToolTip("Agrega una fila de especie a un sitio existente en el estudio")
        btn_agregar_esp.setStyleSheet(
            "QPushButton{background-color:#16a085; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#1abc9c; border:1.5px solid #e0e0e0;}"
        )
        btn_agregar_esp.clicked.connect(self._abrir_agregar_especie)
        botones.addWidget(btn_agregar_esp)

        btn_importar = QPushButton("📤 Importar CSV / Excel")
        btn_importar.setStyleSheet(
            "QPushButton{background-color:#8e44ad; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#9b59b6; border:1.5px solid #e0e0e0;}"
        )
        btn_importar.clicked.connect(self.importar_datos)
        botones.addWidget(btn_importar)

        btn_exportar = QPushButton("📥 Exportar datos")
        btn_exportar.setStyleSheet(
            "QPushButton{background-color:#3498db; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#2980b9; border:1.5px solid #e0e0e0;}"
        )
        btn_exportar.clicked.connect(self.exportar_datos)
        botones.addWidget(btn_exportar)

        btn_actualizar = QPushButton("🔄 Actualizar")
        btn_actualizar.setStyleSheet("background-color:#2ecc71; color:white; border-radius:8px; padding:10px;")
        btn_actualizar.clicked.connect(self.actualizar_datos)
        botones.addWidget(btn_actualizar)

        layout.addLayout(botones)

        # ── Panel de edición inline ─────────────────────────────────────
        self._fila_id_activa = None
        self._captura_id_activa = None
        self._numero_activo = None
        self._es_pino_activo = False
        self._nombre_comun_original: str = ""
        self._advertencias_coords: list = []
        self._advertencias_dupl:   list = []

        self.panel_edicion = QFrame()
        self.panel_edicion.setStyleSheet(
            "QFrame { background:#eef6ff; border:1.5px solid #aed6f1; border-radius:12px; }"
        )
        pe_layout = QVBoxLayout(self.panel_edicion)
        pe_layout.setContentsMargins(14, 10, 14, 12)
        pe_layout.setSpacing(7)

        # Cabecera del panel con botón de colapsar
        hdr_pe = QHBoxLayout()
        lbl_panel = QLabel("✏️  Editar especie seleccionada")
        lbl_panel.setStyleSheet("font-weight:bold; font-size:13px; color:#1a5276; border:none; background:transparent;")
        hdr_pe.addWidget(lbl_panel, 1)
        self.btn_cerrar_panel = QPushButton("✖ Cerrar")
        self.btn_cerrar_panel.setStyleSheet(
            "QPushButton{background:#aed6f1; color:#1a5276; border-radius:6px; padding:4px 10px; border:none; font-size:11px;}"
            "QPushButton:hover{background:#7fb3d3;}"
        )
        self.btn_cerrar_panel.clicked.connect(lambda: self.panel_edicion.setVisible(False))
        hdr_pe.addWidget(self.btn_cerrar_panel)
        pe_layout.addLayout(hdr_pe)

        _LS = "border-radius:6px; padding:5px;"   # lineEdit normal
        _LR = "background:#f0f0f0; color:#555; border-radius:6px; padding:5px;"  # read-only

        # ── Fila 1: Fecha, Nombre Común, Nombre Científico, Rodal, Sub-Rodal, Responsable
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Fecha:")); self.ei_fecha = QLineEdit(); self.ei_fecha.setStyleSheet(_LS); self.ei_fecha.setMaximumWidth(110); r1.addWidget(self.ei_fecha)
        r1.addWidget(QLabel("Nombre Común:")); self.ei_nombre_comun = QLineEdit(); self.ei_nombre_comun.setStyleSheet(_LS); self.ei_nombre_comun.setPlaceholderText("Nombre de la especie"); r1.addWidget(self.ei_nombre_comun)
        r1.addWidget(QLabel("Nombre Científico:")); self.ei_nombre_cientifico = QLineEdit(); self.ei_nombre_cientifico.setStyleSheet(_LR); self.ei_nombre_cientifico.setReadOnly(True); r1.addWidget(self.ei_nombre_cientifico)
        r1.addWidget(QLabel("Rodal:")); self.ei_rodal = QLineEdit(); self.ei_rodal.setStyleSheet(_LS); self.ei_rodal.setMaximumWidth(80); r1.addWidget(self.ei_rodal)
        r1.addWidget(QLabel("Sub-Rodal:")); self.ei_subrodal = QLineEdit(); self.ei_subrodal.setStyleSheet(_LS); self.ei_subrodal.setMaximumWidth(80); r1.addWidget(self.ei_subrodal)
        r1.addWidget(QLabel("Responsable:")); self.ei_responsable = QLineEdit(); self.ei_responsable.setStyleSheet(_LS); r1.addWidget(self.ei_responsable)
        pe_layout.addLayout(r1)

        # ── Fila 2: Sitio Plano, Sitio GPS, Coord X, Coord Y, Altura
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Sitio Plano:")); self.ei_sitio_plano = QLineEdit(); self.ei_sitio_plano.setStyleSheet(_LS); self.ei_sitio_plano.setMaximumWidth(90); r2.addWidget(self.ei_sitio_plano)
        r2.addWidget(QLabel("Sitio GPS:")); self.ei_sitio_gps = QLineEdit(); self.ei_sitio_gps.setStyleSheet(_LS); self.ei_sitio_gps.setMaximumWidth(90); r2.addWidget(self.ei_sitio_gps)
        r2.addWidget(QLabel("Coord X:")); self.ei_coord_x = QLineEdit(); self.ei_coord_x.setStyleSheet(_LS); self.ei_coord_x.setMaximumWidth(110); r2.addWidget(self.ei_coord_x)
        r2.addWidget(QLabel("Coord Y:")); self.ei_coord_y = QLineEdit(); self.ei_coord_y.setStyleSheet(_LS); self.ei_coord_y.setMaximumWidth(110); r2.addWidget(self.ei_coord_y)
        r2.addWidget(QLabel("Altura (m):")); self.ei_altura_sitio = QLineEdit(); self.ei_altura_sitio.setStyleSheet(_LS); self.ei_altura_sitio.setMaximumWidth(90); r2.addWidget(self.ei_altura_sitio)
        r2.addStretch()
        pe_layout.addLayout(r2)

        # ── Fila 2b: Paraje, Erosión, Exposición, Vegetación, GPS Utilizado (datos generales del sitio)
        lbl_site_fields = QLabel("Datos del sitio — se aplican a todos los registros de este sitio:")
        lbl_site_fields.setStyleSheet("color:#1a5276; font-style:italic; font-size:11px; border:none; background:transparent;")
        pe_layout.addWidget(lbl_site_fields)
        r2b = QHBoxLayout()
        r2b.addWidget(QLabel("Paraje:")); self.ei_paraje = QLineEdit(); self.ei_paraje.setStyleSheet(_LS); r2b.addWidget(self.ei_paraje)
        r2b.addWidget(QLabel("Erosión:")); self.ei_erosion = QLineEdit(); self.ei_erosion.setStyleSheet(_LS); self.ei_erosion.setMaximumWidth(100); r2b.addWidget(self.ei_erosion)
        r2b.addWidget(QLabel("Pendiente °:")); self.ei_pendiente = QComboBox(); self.ei_pendiente.setEditable(True); self.ei_pendiente.addItems(["-"] + [str(i) for i in range(91)]); self.ei_pendiente.setStyleSheet(_LS); self.ei_pendiente.setMaximumWidth(80); r2b.addWidget(self.ei_pendiente)
        r2b.addWidget(QLabel("Exposición:")); self.ei_exposicion = QComboBox(); self.ei_exposicion.setEditable(True); self.ei_exposicion.addItems(_EXPOSICION_OPTS); self.ei_exposicion.setStyleSheet(_LS); self.ei_exposicion.setMaximumWidth(160); r2b.addWidget(self.ei_exposicion)
        r2b.addWidget(QLabel("Vegetación:")); self.ei_vegetacion = QLineEdit(); self.ei_vegetacion.setStyleSheet(_LS); r2b.addWidget(self.ei_vegetacion)
        r2b.addWidget(QLabel("GPS Utilizado:")); self.ei_gps_utilizado = QLineEdit(); self.ei_gps_utilizado.setStyleSheet(_LS); r2b.addWidget(self.ei_gps_utilizado)
        r2b.addStretch()
        pe_layout.addLayout(r2b)

        # ── Fila 3: No. Indv, Alt. Promedio, Cob. N-S, Cob. E-O, Cladodios/Raquetas (si aplica)
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("No. Indv.:")); self.ei_numero = QLineEdit(); self.ei_numero.setStyleSheet(_LS); self.ei_numero.setMaximumWidth(70); r3.addWidget(self.ei_numero)
        r3.addWidget(QLabel("Alt. Prom.:")); self.ei_altura = QLineEdit(); self.ei_altura.setStyleSheet(_LS); self.ei_altura.setMaximumWidth(80); r3.addWidget(self.ei_altura)
        r3.addWidget(QLabel("Cob. N-S:")); self.ei_cob_ns = QLineEdit(); self.ei_cob_ns.setStyleSheet(_LS); self.ei_cob_ns.setMaximumWidth(80); r3.addWidget(self.ei_cob_ns)
        r3.addWidget(QLabel("Cob. E-O:")); self.ei_cob_eo = QLineEdit(); self.ei_cob_eo.setStyleSheet(_LS); self.ei_cob_eo.setMaximumWidth(80); r3.addWidget(self.ei_cob_eo)
        self.lbl_cladodios = QLabel("Cladodios/Raquetas:")
        r3.addWidget(self.lbl_cladodios)
        self.ei_cladodios = QLineEdit(); self.ei_cladodios.setStyleSheet(_LS); self.ei_cladodios.setMaximumWidth(100); r3.addWidget(self.ei_cladodios)
        r3.addStretch()
        pe_layout.addLayout(r3)

        # ── Fila 4: Estadio, Diám Normal, Diám Basal, Conos/Piñas, % Plaga (last 4 conditional)
        r4 = QHBoxLayout()
        r4.addWidget(QLabel("Estadio:")); self.ei_estado = QLineEdit(); self.ei_estado.setStyleSheet(_LS); self.ei_estado.setMaximumWidth(90); r4.addWidget(self.ei_estado)
        self.lbl_diam_normal = QLabel("Diám. Normal:")
        r4.addWidget(self.lbl_diam_normal)
        self.ei_diametro_normal = QLineEdit(); self.ei_diametro_normal.setStyleSheet(_LS); self.ei_diametro_normal.setMaximumWidth(90); r4.addWidget(self.ei_diametro_normal)
        self.lbl_diam_basal = QLabel("Diám. Basal:")
        r4.addWidget(self.lbl_diam_basal)
        self.ei_diametro_basal = QLineEdit(); self.ei_diametro_basal.setStyleSheet(_LS); self.ei_diametro_basal.setMaximumWidth(90); r4.addWidget(self.ei_diametro_basal)
        self.lbl_conos = QLabel("Conos/Piñas:")
        r4.addWidget(self.lbl_conos)
        self.ei_conos = QLineEdit(); self.ei_conos.setStyleSheet(_LS); self.ei_conos.setMaximumWidth(80); r4.addWidget(self.ei_conos)
        self.lbl_plaga = QLabel("% Plaga:")
        r4.addWidget(self.lbl_plaga)
        self.ei_plaga = QLineEdit(); self.ei_plaga.setStyleSheet(_LS); self.ei_plaga.setMaximumWidth(80); r4.addWidget(self.ei_plaga)
        r4.addStretch()
        pe_layout.addLayout(r4)

        # ── Botones guardar/eliminar
        botones_pe = QHBoxLayout()
        botones_pe.addStretch()
        btn_guardar_inline = QPushButton("💾 Guardar cambios")
        btn_guardar_inline.setStyleSheet("background-color:#27ae60; color:white; border-radius:8px; padding:9px 16px; font-weight:bold;")
        btn_guardar_inline.clicked.connect(self._guardar_cambios_inline)
        botones_pe.addWidget(btn_guardar_inline)
        btn_eliminar_esp = QPushButton("🗑️ Eliminar especie")
        btn_eliminar_esp.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px; padding:9px 16px;")
        btn_eliminar_esp.clicked.connect(self._eliminar_especie_inline)
        botones_pe.addWidget(btn_eliminar_esp)
        btn_eliminar_sitio = QPushButton("🗑️ Eliminar sitio completo")
        btn_eliminar_sitio.setStyleSheet("background-color:#c0392b; color:white; border-radius:8px; padding:9px 16px;")
        btn_eliminar_sitio.clicked.connect(self._eliminar_sitio_inline)
        botones_pe.addWidget(btn_eliminar_sitio)
        pe_layout.addLayout(botones_pe)

        self.panel_edicion.setVisible(False)
        layout.addWidget(self.panel_edicion)

    # ── Ordenamiento por columna ───────────────────────────────────────────
    _COLS_ORDENABLES = {
        "Fecha":       1,   # r[2] en datos_completos
        "Rodal":       2,   # r[3]
        "Sitio Plano": 4,   # r[5]
    }
    # Mapeo columna-header → índice en el tuple de datos
    _COL_DATA_IDX = {
        1: 2,   # Fecha → r[2]
        2: 3,   # Rodal → r[3]
        4: 5,   # Sitio Plano → r[5]
    }

    def _ordenar_por_columna(self, col_logico: int):
        """Ordena _datos_completos por la columna pulsada y recarga la tabla."""
        if col_logico not in self._COL_DATA_IDX:
            return  # columna no ordenable

        import re as _re
        from datetime import datetime as _dt

        # Alternar dirección si se pulsa la misma columna
        if self._sort_col == col_logico:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_col = col_logico
            self._sort_asc = True

        data_idx = self._COL_DATA_IDX[col_logico]

        def _key_fecha(val):
            s = str(val or "").strip()
            # Intentar varios formatos
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    return _dt.strptime(s[:len(fmt)], fmt)
                except ValueError:
                    pass
            return _dt.min  # desconocidos al inicio

        def _key_texto(val):
            return str(val or "").strip().lower()

        def _key_num(val):
            try:
                return (0, float(str(val or "").strip()))
            except (ValueError, TypeError):
                return (1, str(val or "").strip().lower())

        _COLS_NUMERICAS = {4}  # Sitio Plano

        if col_logico == 1:  # Fecha
            key_fn = lambda r: _key_fecha(r[data_idx])
        elif col_logico in _COLS_NUMERICAS:
            key_fn = lambda r: _key_num(r[data_idx])
        else:
            key_fn = lambda r: _key_texto(r[data_idx])

        self._datos_completos.sort(key=key_fn, reverse=not self._sort_asc)

        # Actualizar indicadores de flecha en el header
        header = self.tabla_especies.horizontalHeader()
        for c in range(self.tabla_especies.columnCount()):
            item = self.tabla_especies.horizontalHeaderItem(c)
            if item is None:
                continue
            texto = item.text()
            # Quitar flechas anteriores
            for arrow in (" ▲", " ▼"):
                texto = texto.replace(arrow, "")
            if c == col_logico:
                texto += " ▲" if self._sort_asc else " ▼"
            item.setText(texto)

        # Recargar filas sin tocar headers ni filtros
        self._recargar_filas_tabla()

    def _recargar_filas_tabla(self):
        """Re-rellena las celdas de la tabla con el orden actual de _datos_completos."""
        headers = [self.tabla_especies.horizontalHeaderItem(c).text().replace(" ▲", "").replace(" ▼", "")
                   for c in range(self.tabla_especies.columnCount())]
        hay_pino = "Diámetro Normal" in headers

        self.tabla_especies.setUpdatesEnabled(False)
        self.tabla_especies.setRowCount(len(self._datos_completos))

        for row, registro in enumerate(self._datos_completos):
            es_pino = detectar_categoria_especie(registro[18], registro[19]) == "pino"
            cladodios_val = (registro[24] or "-") if not es_pino else "-"

            valores = [
                str(row + 1),
                _limpiar_fecha(str(registro[2] or "-")),
                registro[3]  or "-",
                registro[4]  or "-",
                registro[5]  or "-",
                registro[6]  or "-",
                registro[7]  or "-",
                registro[8]  or "-",
                registro[9]  or "-",
                registro[10] or "-",
                registro[11] or "-",
                registro[12] or "-",
                registro[13] or "-",
                registro[14] or "-",
                registro[15] or "-",
                registro[16] or "-",
                registro[18] or "-",
                registro[19] or "-",
                registro[17] or "-",
                registro[20] or "-",
                registro[21] or "-",
                registro[22] or "-",
                _calc_cob_promedio(registro[23], registro[21], registro[22]),
                cladodios_val,
                (registro[25] or "-") if (registro[25] or "") not in ("0", "") else "-",
            ]
            if hay_pino:
                valores.extend([
                    (registro[26] or "-") if es_pino else "-",
                    (registro[27] or "-") if es_pino else "-",
                    (registro[28] or "-") if es_pino else "-",
                    (registro[29] or "-") if es_pino else "-",
                ])

            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if col == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabla_especies.setItem(row, col, item)

        self.tabla_especies.setUpdatesEnabled(True)
        self._aplicar_colores_grupos()
        self.aplicar_filtros()

    def actualizar_datos(self):
        if self.estudio_id is not None:
            self.cargar_datos(self.estudio_id)

    def _al_seleccionar_fila(self):
        row = self.tabla_especies.currentRow()
        if row < 0 or row >= len(self._datos_completos):
            self.panel_edicion.setVisible(False)
            return
        # Map visible row back to _datos_completos index (filtering may hide rows)
        datos_row = None
        for i in range(self.tabla_especies.rowCount()):
            if i == row:
                datos_row = i
                break
        if datos_row is None or datos_row >= len(self._datos_completos):
            self.panel_edicion.setVisible(False)
            return
        r = self._datos_completos[datos_row]
        self._fila_id_activa = r[30]
        self._captura_id_activa = r[0]
        self._numero_activo = r[17]
        self._sitio_key_activa = {
            "sitio_plano": str(r[5] or ""),
            "coord_x": str(r[7] or ""),
            "coord_y": str(r[8] or ""),
        }

        es_pino = detectar_categoria_especie(r[18], r[19]) == "pino"
        self._es_pino_activo = es_pino
        self._nombre_comun_original = str(r[18] or "").strip()

        # Fila 1
        self.ei_fecha.setText(_limpiar_fecha(str(r[2] or "")))
        self.ei_nombre_comun.setText(str(r[18] or "-"))
        self.ei_nombre_cientifico.setText(str(r[19] or "-"))
        self.ei_rodal.setText(str(r[3] or ""))
        self.ei_subrodal.setText(str(r[4] or ""))
        self.ei_responsable.setText(str(r[16] or ""))
        # Fila 2
        self.ei_sitio_plano.setText(str(r[5] or ""))
        self.ei_sitio_gps.setText(str(r[6] or ""))
        self.ei_coord_x.setText(str(r[7] or ""))
        self.ei_coord_y.setText(str(r[8] or ""))
        self.ei_altura_sitio.setText(str(r[9] or ""))
        # Fila 2b: datos generales del sitio
        self.ei_paraje.setText(str(r[10] or ""))
        self.ei_erosion.setText(str(r[11] or ""))
        self.ei_pendiente.setCurrentText(str(r[13] or "-"))
        self.ei_exposicion.setCurrentText(_normalizar_exposicion(str(r[12] or "")))
        self.ei_vegetacion.setText(str(r[14] or ""))
        self.ei_gps_utilizado.setText(str(r[15] or ""))
        # Fila 3
        self.ei_numero.setText(str(r[17] or ""))
        self.ei_altura.setText(str(r[20] or ""))
        self.ei_cob_ns.setText(str(r[21] or ""))
        self.ei_cob_eo.setText(str(r[22] or ""))
        self.ei_cladodios.setText(str(r[24] or ""))
        # Fila 4
        self.ei_estado.setText(str(r[25] or ""))
        self.ei_diametro_normal.setText(str(r[26] or ""))
        self.ei_diametro_basal.setText(str(r[27] or ""))
        self.ei_conos.setText(str(r[28] or ""))
        self.ei_plaga.setText(str(r[29] or ""))

        # Conditional visibility: cladodios only for non-pino, diameters/conos/plaga only for pino
        self.lbl_cladodios.setVisible(not es_pino)
        self.ei_cladodios.setVisible(not es_pino)
        self.lbl_diam_normal.setVisible(es_pino)
        self.ei_diametro_normal.setVisible(es_pino)
        self.lbl_diam_basal.setVisible(es_pino)
        self.ei_diametro_basal.setVisible(es_pino)
        self.lbl_conos.setVisible(es_pino)
        self.ei_conos.setVisible(es_pino)
        self.lbl_plaga.setVisible(es_pino)
        self.ei_plaga.setVisible(es_pino)

        self.panel_edicion.setVisible(True)

    def _guardar_cambios_inline(self):
        if not self._captura_id_activa:
            QMessageBox.warning(self, "Aviso", "Selecciona un registro para modificar.")
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, "Editar especie / sitio"
                )
            # ── Guardar datos generales del sitio (afecta todos los registros del mismo sitio) ──
            datos_generales = {
                "paraje": self.ei_paraje.text() or "-",
                "erosion": self.ei_erosion.text() or "-",
                "pendiente": self.ei_pendiente.currentText() or "-",
                "exposicion": self.ei_exposicion.currentText() or "-",
                "vegetacion": self.ei_vegetacion.text() or "-",
                "gps_utilizado": self.ei_gps_utilizado.text() or "-",
            }
            actualizar_datos_generales_sitio(
                self.estudio_id,
                self._sitio_key_activa.get("sitio_plano", self.ei_sitio_plano.text().strip()),
                self._sitio_key_activa.get("coord_x", self.ei_coord_x.text().strip()),
                self._sitio_key_activa.get("coord_y", self.ei_coord_y.text().strip()),
                datos_generales,
            )

            # ── Guardar datos del encabezado de esta captura ──
            from database import actualizar_captura_encabezado
            datos_enc = {
                "fecha": self.ei_fecha.text() or "-",
                "rodal": self.ei_rodal.text() or "-",
                "sub_rodal": self.ei_subrodal.text() or "-",
                "sitio_plano": self.ei_sitio_plano.text() or "-",
                "sitio_gps": self.ei_sitio_gps.text() or "-",
                "coord_x": self.ei_coord_x.text() or "-",
                "coord_y": self.ei_coord_y.text() or "-",
                "altitud": self.ei_altura_sitio.text() or "-",
                "paraje": self.ei_paraje.text() or "-",
                "erosion": self.ei_erosion.text() or "-",
                "pendiente": self.ei_pendiente.currentText() or "-",
                "exposicion": self.ei_exposicion.currentText() or "-",
                "vegetacion": self.ei_vegetacion.text() or "-",
                "gps_utilizado": self.ei_gps_utilizado.text() or "-",
            }
            actualizar_captura_encabezado(self._captura_id_activa, datos_enc)
            nuevo_resp = self.ei_responsable.text().strip()
            if nuevo_resp:
                actualizar_responsable(self._captura_id_activa, nuevo_resp)

            # ── Guardar datos de la especie (solo si hay fila seleccionada) ──
            if self._fila_id_activa:
                cob_ns = self.ei_cob_ns.text() or "-"
                cob_eo = self.ei_cob_eo.text() or "-"
                cobertura_promedio = "-"
                if cob_ns not in ("", "-") and cob_eo not in ("", "-"):
                    try:
                        cobertura_promedio = str(round((float(cob_ns) + float(cob_eo)) / 2, 1))
                    except ValueError:
                        cobertura_promedio = "-"
                datos_fila = {
                    "numero": self.ei_numero.text() or self._numero_activo,
                    "nombre_comun": self.ei_nombre_comun.text(),
                    "nombre_cientifico": self.ei_nombre_cientifico.text(),
                    "altura_promedio": self.ei_altura.text() or "-",
                    "cob_ns": cob_ns,
                    "cob_eo": cob_eo,
                    "cobertura_promedio": cobertura_promedio,
                    "cladodios_raquetas": self.ei_cladodios.text() or "-",
                    "estado": self.ei_estado.text() or "-",
                    "diametro_normal": self.ei_diametro_normal.text() or "-",
                    "diametro_basal": self.ei_diametro_basal.text() or "-",
                    "no_conos": self.ei_conos.text() or "-",
                    "porcentaje_plaga": self.ei_plaga.text() or "-",
                }
                actualizar_captura_fila(self._fila_id_activa, datos_fila)

            QMessageBox.information(self, "Éxito", "Registro actualizado correctamente.")
            self.panel_edicion.setVisible(False)
            # Verificar similares antes de recargar (usa _datos_completos vigente)
            nombre_guardado = self.ei_nombre_comun.text().strip()
            if nombre_guardado:
                self._verificar_similares_nombre(nombre_guardado)
            self.actualizar_datos()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al guardar:\n{e}")

    def _eliminar_especie_inline(self):
        if not self._fila_id_activa:
            QMessageBox.warning(self, "Aviso", "Selecciona una fila de especie para eliminar.")
            return
        confirm = QMessageBox.question(
            self, "Eliminar especie",
            "¿Seguro que deseas eliminar esta especie?\n\nSe creará un backup automático antes del cambio.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, "Eliminar especie"
                )
            eliminar_fila_especie(self._fila_id_activa)
            QMessageBox.information(self, "Éxito", "Especie eliminada correctamente.")
            self._fila_id_activa = None
            self.panel_edicion.setVisible(False)
            self.actualizar_datos()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al eliminar:\n{e}")

    def _eliminar_sitio_inline(self):
        if not self._captura_id_activa:
            QMessageBox.warning(self, "Aviso", "Selecciona una fila para eliminar el sitio.")
            return
        confirm = QMessageBox.question(
            self, "Eliminar sitio completo",
            "¿Seguro que deseas eliminar el sitio completo?\n\nEsto eliminará todos sus datos, especies y flora asociada.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, "Eliminar sitio completo"
                )
            eliminar_captura_completa(self._captura_id_activa)
            QMessageBox.information(self, "Éxito", "Sitio eliminado correctamente.")
            self._fila_id_activa = None
            self._captura_id_activa = None
            self.panel_edicion.setVisible(False)
            for cb in (self.f_rodal, self.f_subrodal, self.f_sitio_plano,
                       self.f_sitio_gps, self.f_responsable, self.f_nombre,
                       self.f_cientifico, self.f_estadio):
                cb.blockSignals(True)
                cb.setCurrentText("")
                cb.blockSignals(False)
            self.actualizar_datos()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al eliminar el sitio:\n{e}")

    def aplicar_filtros(self):
        """Oculta/muestra filas según los filtros activos."""
        headers = [self.tabla_especies.horizontalHeaderItem(c).text()
                   for c in range(self.tabla_especies.columnCount())]

        filtros = [
            (self.f_rodal.currentText().strip().lower(),       "Rodal"),
            (self.f_subrodal.currentText().strip().lower(),    "Sub-Rodal"),
            (self.f_sitio_plano.currentText().strip().lower(), "Sitio Plano"),
            (self.f_sitio_gps.currentText().strip().lower(),   "Sitio GPS"),
            (self.f_responsable.currentText().strip().lower(), "Responsable"),
            (self.f_nombre.currentText().strip().lower(),      "Nombre Común"),
            (self.f_cientifico.currentText().strip().lower(),  "Nombre Científico"),
            (self.f_estadio.currentText().strip().lower(),     "Estadio"),
        ]

        col_indices = {}
        for _, col_name in filtros:
            try:
                col_indices[col_name] = headers.index(col_name)
            except ValueError:
                col_indices[col_name] = -1

        for row in range(self.tabla_especies.rowCount()):
            ocultar = False
            for texto, col_name in filtros:
                if not texto:
                    continue
                idx = col_indices.get(col_name, -1)
                if idx < 0:
                    continue
                val = (self.tabla_especies.item(row, idx) or QTableWidgetItem("")).text().lower()
                if texto not in val:
                    ocultar = True
                    break
            self.tabla_especies.setRowHidden(row, ocultar)
        self._aplicar_colores_grupos()

    def _aplicar_colores_grupos(self):
        """Aplica colores alternos cada 3 filas visibles (paleta info-estudio)."""
        _COLOR_A = "#eaf4ff"   # azul claro (similar a #daf3ff de info-estudio)
        _COLOR_B = "#eaf7ee"   # verde menta claro (similar a #d8f6d9 de info-estudio)
        grupo = 0
        contador = 0
        for row in range(self.tabla_especies.rowCount()):
            if self.tabla_especies.isRowHidden(row):
                continue
            color = _COLOR_A if grupo % 2 == 0 else _COLOR_B
            for col in range(self.tabla_especies.columnCount()):
                item = self.tabla_especies.item(row, col)
                if item:
                    item.setBackground(QColor(color))
            contador += 1
            if contador == 3:
                contador = 0
                grupo += 1

    def _actualizar_filtros_opciones(self):
        """Rellena los desplegables con valores únicos del dataset cargado."""
        if not self._datos_completos:
            return

        campos = [
            (self.f_rodal,       3),
            (self.f_subrodal,    4),
            (self.f_sitio_plano, 5),
            (self.f_sitio_gps,   6),
            (self.f_responsable, 16),
            (self.f_nombre,      18),
            (self.f_cientifico,  19),
            (self.f_estadio,     25),
        ]

        for combo, idx in campos:
            texto_actual = combo.currentText()
            valores_unicos = sorted({
                str(r[idx]) for r in self._datos_completos if r[idx]
            })
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("")
            combo.addItems(valores_unicos)
            pos = combo.findText(texto_actual)
            combo.setCurrentIndex(max(0, pos))
            combo.setCurrentText(texto_actual if pos >= 0 else "")
            combo.blockSignals(False)

    def _limpiar_filtros(self):
        for cb in (self.f_rodal, self.f_subrodal, self.f_sitio_plano,
                   self.f_sitio_gps, self.f_responsable, self.f_nombre,
                   self.f_cientifico, self.f_estadio):
            cb.blockSignals(True)
            cb.setCurrentIndex(0)
            cb.setCurrentText("")
            cb.blockSignals(False)
        self.aplicar_filtros()

    def _toggle_modo_seleccion(self):
        if self._btn_modo_sel.isChecked():
            self.tabla_especies.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
            self._btn_modo_sel.setText("☑  Una fila")
        else:
            self.tabla_especies.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
            self._btn_modo_sel.setText("☑☑  Múltiples filas")

    # ── Detección de duplicados ───────────────────────────────────────────
    def _verificar_duplicados(self):
        """Analiza _datos_completos y actualiza el panel de advertencias."""
        if not self._datos_completos:
            self._panel_advert.setVisible(False)
            return

        from collections import defaultdict

        # 1) Sitios con mismo sitio_plano pero distintas coordenadas
        coords_por_sitio: dict = defaultdict(set)  # sitio_plano → {(coord_x, coord_y)}
        for r in self._datos_completos:
            sp = str(r[5] or "").strip()
            if not sp or sp == "-":
                continue
            cx = str(r[7] or "").strip()
            cy = str(r[8] or "").strip()
            coords_por_sitio[sp].add((cx, cy))

        adv_coords = []
        for sp, coords in sorted(coords_por_sitio.items(), key=lambda x: x[0]):
            if len(coords) > 1:
                detalles = "; ".join(f"X={c[0]} Y={c[1]}" for c in sorted(coords))
                adv_coords.append(f"Sitio {sp}: {detalles}")

        # 2) Filas duplicadas: mismo (sitio_plano, nombre_comun, nombre_cientifico, estadio, numero)
        conteo_filas: dict = defaultdict(list)  # clave → [captura_ids]
        for r in self._datos_completos:
            sp = str(r[5] or "").strip()
            nc = str(r[18] or "").strip().lower()
            nci = str(r[19] or "").strip().lower()
            est = str(r[25] or "").strip().lower()
            num = str(r[17] or "").strip()
            clave = (sp, nc, nci, est, num)
            conteo_filas[clave].append(r[0])  # r[0] = captura_id

        adv_dupl = []
        for (sp, nc, nci, est, num), caps in conteo_filas.items():
            if len(caps) > 1:
                label = nc or nci or "?"
                adv_dupl.append(
                    f"Sitio {sp} — {label} ({est}, {num} ind.): "
                    f"{len(caps)} registro(s) duplicado(s)"
                )

        self._advertencias_coords = adv_coords
        self._advertencias_dupl   = adv_dupl

        total = len(adv_coords) + len(adv_dupl)
        if total == 0:
            self._panel_advert.setVisible(False)
            return

        partes = []
        if adv_coords:
            partes.append(f"{len(adv_coords)} sitio(s) con coordenadas distintas para el mismo No.")
        if adv_dupl:
            partes.append(f"{len(adv_dupl)} fila(s) duplicada(s)")
        self._lbl_advert.setText("⚠  " + "   |   ".join(partes))
        self._panel_advert.setVisible(True)

    def _mostrar_detalle_duplicados(self):
        """Abre un diálogo con el detalle de todas las advertencias."""
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QDialogButtonBox, QScrollArea

        dlg = QDialog(self)
        dlg.setWindowTitle("Advertencias — Duplicados detectados")
        dlg.setMinimumWidth(700)
        dlg.setMinimumHeight(400)
        v = QVBoxLayout(dlg)
        v.setSpacing(10)
        v.setContentsMargins(16, 14, 16, 12)

        def _section(titulo, items, color_hdr, color_row):
            if not items:
                return
            lbl = QLabel(titulo)
            lbl.setStyleSheet(
                f"background:{color_hdr}; color:white; font-weight:bold; "
                f"font-size:12px; padding:6px 10px; border-radius:6px;"
            )
            v.addWidget(lbl)
            tbl = QTableWidget(len(items), 1)
            tbl.setHorizontalHeaderLabels(["Detalle"])
            tbl.horizontalHeader().setStretchLastSection(True)
            tbl.verticalHeader().setVisible(False)
            tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            tbl.setAlternatingRowColors(True)
            tbl.setStyleSheet(
                "QTableWidget { alternate-background-color: " + color_row + "; }"
            )
            for i, msg in enumerate(items):
                item = QTableWidgetItem(msg)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tbl.setItem(i, 0, item)
            tbl.resizeRowsToContents()
            max_h = min(200, 30 + len(items) * 26)
            tbl.setFixedHeight(max_h)
            v.addWidget(tbl)

        if self._advertencias_coords:
            _section(
                f"📍  Sitios con mismo No. de sitio pero coordenadas distintas "
                f"({len(self._advertencias_coords)})",
                self._advertencias_coords,
                "#e67e22", "#fff3e0",
            )
        if self._advertencias_dupl:
            _section(
                f"🗂  Registros de especie duplicados "
                f"({len(self._advertencias_dupl)})",
                self._advertencias_dupl,
                "#c0392b", "#fdecea",
            )

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(dlg.reject)
        v.addWidget(btns)
        dlg.exec()

    # ── Agregar especie a sitio ───────────────────────────────────────────
    def _abrir_agregar_especie(self):
        """Abre el diálogo para agregar una fila de especie a un sitio existente."""
        if self.estudio_id is None:
            QMessageBox.warning(self, "Sin estudio", "Abre un estudio antes de agregar datos.")
            return
        if not self._datos_completos:
            QMessageBox.warning(self, "Sin datos", "Carga los datos del estudio primero.")
            return

        # Construir lista de sitios únicos (captura_id, sitio_plano, rodal, fecha)
        vistos: set = set()
        sitios: list = []   # list of (captura_id, label)
        for r in self._datos_completos:
            cid = r[0]
            if cid in vistos:
                continue
            vistos.add(cid)
            sp    = str(r[5] or "-").strip()
            rodal = str(r[3] or "-").strip()
            fecha = _limpiar_fecha(str(r[2] or "-"))
            sitios.append((cid, f"Sitio {sp}  |  Rodal {rodal}  |  {fecha}"))

        dlg = DialogoAgregarEspecie(sitios, self)
        if dlg.exec():
            self.actualizar_datos()

    def importar_datos(self):
        """Abre el diálogo de importación de datos desde CSV/Excel"""
        if self.estudio_id is None:
            QMessageBox.warning(self, "Sin estudio", "Abre un estudio antes de importar datos.")
            return
        dialogo = DialogoImportarDatos(self, modo="especies", estudio_id=self.estudio_id)
        if dialogo.exec():
            self.actualizar_datos()

    def exportar_datos(self):
        """Exporta la BD de Especies a Excel, CSV o PDF."""
        if not self._datos_completos:
            QMessageBox.warning(self, "Sin datos", "No hay datos cargados para exportar.")
            return

        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QButtonGroup, QLabel
        import os, csv, sys

        # ── Paso 1: elegir formato — tarjetas visuales
        dlg = QDialog(self)
        dlg.setWindowTitle("Exportar — Elige formato")
        dlg.setFixedWidth(380)
        dlg_layout = QVBoxLayout(dlg)
        dlg_layout.setSpacing(12)
        dlg_layout.setContentsMargins(18, 18, 18, 14)

        lbl_tit = QLabel("¿En qué formato deseas exportar?")
        lbl_tit.setStyleSheet("font-size: 13px; font-weight: bold; color: #1e3a4a; margin-bottom: 2px;")
        dlg_layout.addWidget(lbl_tit)

        _CARD = """
            QPushButton {
                background-color: #f4f8fb;
                border: 2px solid #c8d8e8;
                border-radius: 10px;
                padding: 16px 8px;
                font-size: 13px;
                color: #445566;
                min-height: 80px;
            }
            QPushButton:hover {
                border: 2.5px solid #1abc9c;
                background-color: #eafaf6;
                color: #0e6b52;
            }
            QPushButton:checked {
                background-color: #d4f4ec;
                border: 3px solid #1abc9c;
                color: #0a5a44;
                font-weight: bold;
            }
        """

        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(10)
        btn_excel = QPushButton("📊\n\nExcel\n.xlsx")
        btn_csv   = QPushButton("📄\n\nCSV\n.csv")
        btn_pdf   = QPushButton("🖨️\n\nPDF\n.pdf")

        btn_group = QButtonGroup(dlg)
        btn_group.setExclusive(True)
        for i, btn in enumerate([btn_excel, btn_csv, btn_pdf]):
            btn.setCheckable(True)
            btn.setStyleSheet(_CARD)
            btn_group.addButton(btn, i)
            cards_layout.addWidget(btn)
        btn_excel.setChecked(True)
        dlg_layout.addLayout(cards_layout)

        sep = QLabel(); sep.setFixedHeight(1)
        sep.setStyleSheet("background: #d0dce8; margin: 2px 0;")
        dlg_layout.addWidget(sep)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Continuar  →")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        dlg_layout.addWidget(buttons)

        if not dlg.exec():
            return

        fmt_id = btn_group.checkedId()   # 0=xlsx, 1=csv, 2=pdf
        fmt = ["xlsx", "csv", "pdf"][fmt_id]

        filtro_str = {
            "xlsx": "Excel (*.xlsx)",
            "csv":  "CSV (*.csv)",
            "pdf":  "PDF (*.pdf)",
        }[fmt]

        # ── Paso 2: elegir ubicación
        _base_dir_root = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        base_dir = os.path.join(_base_dir_root, "datos", "BD_Especies_Interes")
        os.makedirs(base_dir, exist_ok=True)

        ruta_general, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar archivo general de Especies",
            os.path.join(base_dir, f"BD_Especies_General.{fmt}"),
            filtro_str,
        )
        if not ruta_general:
            return

        # Garantizar extensión correcta si el usuario no la escribió
        if not ruta_general.lower().endswith(f".{fmt}"):
            ruta_general += f".{fmt}"

        base_dir = os.path.dirname(ruta_general)

        headers = self.generar_headers_dinamicos(self._datos_completos)
        # Build rows matching header structure
        hay_pino = "Diámetro Normal" in headers
        rows_data = []
        for i, registro in enumerate(self._datos_completos):
            es_pino = detectar_categoria_especie(registro[18], registro[19]) == "pino"
            cladodios_val = (registro[24] or "-") if not es_pino else "-"
            row = [
                str(i + 1),
                _limpiar_fecha(str(registro[2] or "-")), registro[3] or "-", registro[4] or "-",
                registro[5] or "-", registro[6] or "-", registro[7] or "-",
                registro[8] or "-", registro[9] or "-", registro[10] or "-",
                registro[11] or "-", registro[12] or "-", registro[13] or "-",
                registro[14] or "-", registro[15] or "-", registro[16] or "-",
                registro[18] or "-", registro[19] or "-",  # Nombre Común, Nombre Científico
                registro[17] or "-",                       # No. Indv
                registro[20] or "-", registro[21] or "-", registro[22] or "-",
                _calc_cob_promedio(registro[23], registro[21], registro[22]),
                cladodios_val, registro[25] or "-",
            ]
            if hay_pino:
                row.extend([
                    (registro[26] or "-") if es_pino else "-",
                    (registro[27] or "-") if es_pino else "-",
                    (registro[28] or "-") if es_pino else "-",
                    (registro[29] or "-") if es_pino else "-",
                ])
            rows_data.append(row)

        # Group by species name (col index 17 → row position 17)
        from collections import defaultdict
        idx_nombre = 17  # position in rows_data (Nombre Común)
        grupos = defaultdict(list)
        for row in rows_data:
            grupos[row[idx_nombre]].append(row)

        archivos_generados = []

        def _safe_filename(name):
            return "".join(c if c.isalnum() or c in " _-" else "_" for c in name).strip()

        # Derive the general file path from what the user chose
        gen_path = ruta_general

        def _escribir_excel(filepath, rows):
            try:
                import openpyxl
                from openpyxl.styles import Font, PatternFill, Alignment
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.append(headers)
                for cell in ws[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="1a5276")
                    cell.alignment = Alignment(horizontal="center")
                for r in rows:
                    ws.append(r)
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width = max(12, len(str(col[0].value or "")) + 4)
                wb.save(filepath)
                return True
            except ImportError:
                return False

        def _escribir_csv(filepath, rows):
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(rows)
            return True

        def _escribir_pdf(filepath, rows):
            try:
                from reportlab.lib.pagesizes import landscape, A4
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
                from reportlab.lib.styles import getSampleStyleSheet
                from reportlab.lib import colors
                from reportlab.lib.units import mm

                page_w, page_h = landscape(A4)
                margin = 10 * mm
                usable_w = page_w - 2 * margin

                styles = getSampleStyleSheet()
                cell_style = styles["Normal"].clone("cell")
                cell_style.fontSize = 6
                cell_style.leading = 8
                cell_style.wordWrap = "CJK"

                hdr_style = styles["Normal"].clone("hdr")
                hdr_style.fontSize = 6
                hdr_style.leading = 8
                hdr_style.textColor = colors.white
                hdr_style.wordWrap = "CJK"

                # Anchos relativos por columna (suma = 100)
                _PESOS = {
                    "No.": 2, "Fecha": 5, "Rodal": 3, "Sub-Rodal": 3,
                    "Sitio Plano": 4, "Sitio GPS": 4, "Coordenada X": 6, "Coordenada Y": 6,
                    "Altura": 3, "Paraje": 5, "Erosión": 4, "Exposición": 4,
                    "Pendiente (°)": 4, "Vegetación": 4, "GPS Utilizado": 6,
                    "Responsable": 5, "No. Indv": 3, "Nombre Común": 6,
                    "Nombre Científico": 7, "Alt. Promedio": 4, "Cob. (N-S)": 3,
                    "Cob. (E-O)": 3, "Cob. Promedio": 4, "Cladodios/Raquetas": 5,
                    "Estadio": 4, "Diámetro Normal": 5, "Diámetro Basal": 5,
                    "Conos/Piñas": 4, "% Plaga": 3, "Altitud (m)": 3,
                }
                total_peso = sum(_PESOS.get(h, 4) for h in headers)
                col_widths = [usable_w * _PESOS.get(h, 4) / total_peso for h in headers]

                # Convertir a Paragraph para wrap automático
                hdr_row = [Paragraph(str(h), hdr_style) for h in headers]
                data_rows = [[Paragraph(str(v), cell_style) for v in r] for r in rows]

                doc = SimpleDocTemplate(
                    filepath,
                    pagesize=landscape(A4),
                    leftMargin=margin, rightMargin=margin,
                    topMargin=margin, bottomMargin=margin,
                )
                t = Table([hdr_row] + data_rows, colWidths=col_widths, repeatRows=1)
                t.setStyle(TableStyle([
                    ("BACKGROUND",   (0, 0), (-1, 0),  colors.HexColor("#1a5276")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                        [colors.white, colors.HexColor("#daf3ff")]),
                    ("GRID",         (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN",       (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING",  (0, 0), (-1, -1), 2),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                    ("TOPPADDING",   (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING",(0, 0), (-1, -1), 2),
                ]))
                doc.build([t])
                return True
            except ImportError:
                return False

        # Write general file
        writers = {"xlsx": _escribir_excel, "csv": _escribir_csv, "pdf": _escribir_pdf}
        ok = writers[fmt](gen_path, rows_data)
        if ok:
            archivos_generados.append(os.path.basename(gen_path))

        # Write per-species files
        for especie, filas in grupos.items():
            fname = f"{_safe_filename(especie)}.{fmt}"
            fpath = os.path.join(base_dir, fname)
            ok2 = writers[fmt](fpath, filas)
            if ok2:
                archivos_generados.append(fname)

        base_dir = os.path.dirname(gen_path)

        if archivos_generados:
            QMessageBox.information(
                self, "Exportación completa",
                f"Se generaron {len(archivos_generados)} archivo(s) en:\n{os.path.dirname(gen_path)}\n\n" +
                "\n".join(f"• {f}" for f in archivos_generados)
            )
        else:
            QMessageBox.warning(
                self, "Error de exportación",
                "No se pudo exportar. Verifica que tengas instalado:\n"
                "• openpyxl (para Excel)\n• reportlab (para PDF)"
            )

    def generar_headers_dinamicos(self, datos):
        headers = [
            "No.", "Fecha", "Rodal", "Sub-Rodal", "Sitio Plano", "Sitio GPS",
            "Coordenada X", "Coordenada Y", "Altitud (m)", "Paraje", "Erosión", "Exposición",
            "Pendiente (°)", "Vegetación", "GPS Utilizado", "Responsable",
            "Nombre Común", "Nombre Científico", "No. Indv", "Alt. Promedio",
            "Cob. (N-S)", "Cob. (E-O)", "Cob. Promedio", "Cladodios/Raquetas",
            "Estadio",
        ]
        if any(detectar_categoria_especie(r[18], r[19]) == "pino" for r in datos):
            headers.extend(["Diámetro Normal", "Diámetro Basal", "Conos/Piñas", "% Plaga"])
        return headers

    # ── Verificación de nombres similares ────────────────────────────────
    def _verificar_similares_nombre(self, nombre_confirmado: str):
        """Busca otros nombres_comun similares (≥ 95%) en el estudio y,
        con autorización del usuario, los normaliza al nombre confirmado."""
        import unicodedata
        from difflib import SequenceMatcher
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QListWidget, QListWidgetItem

        def _norm(txt):
            txt = txt.strip().lower()
            nfkd = unicodedata.normalize("NFKD", txt)
            return "".join(c for c in nfkd if not unicodedata.combining(c))

        nombre_norm = _norm(nombre_confirmado)

        # Recopilar nombres cuyos valores almacenados difieran del confirmado
        # (comparación exacta para capturar diferencias de capitalización)
        todos = {
            str(r[18] or "").strip()
            for r in self._datos_completos
            if r[18] and str(r[18]).strip() and str(r[18]).strip() != nombre_confirmado
        }

        def _es_similar(n_norm):
            ratio = SequenceMatcher(None, nombre_norm, n_norm).ratio()
            if ratio >= 0.75:
                return True
            # Detectar cuando un nombre es prefijo/raíz del otro
            # (ej. "Barreta" vs "Barreta (Lindleya)")
            corto, largo = (nombre_norm, n_norm) if len(nombre_norm) <= len(n_norm) else (n_norm, nombre_norm)
            if len(corto) >= 4 and largo.startswith(corto):
                return True
            return False

        similares = sorted(
            [(n, SequenceMatcher(None, nombre_norm, _norm(n)).ratio()) for n in todos
             if _es_similar(_norm(n))],
            key=lambda x: -x[1],
        )
        if not similares:
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Coincidencias similares — Especie")
        dlg.setFixedWidth(560)
        dlg_lay = QVBoxLayout(dlg)
        dlg_lay.setSpacing(10)
        dlg_lay.setContentsMargins(20, 20, 20, 16)

        from PyQt6.QtWidgets import QLabel as _QL
        lbl = _QL(
            f"Se encontraron registros con nombre similar a «<b>{nombre_confirmado}</b>».<br>"
            "¿Deseas normalizar esos registros para que usen el nombre confirmado?"
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size:12px; color:#2c3e50;")
        dlg_lay.addWidget(lbl)

        lista = QListWidget()
        lista.setFixedHeight(120)
        for nom_sim, ratio in similares:
            n_reg = sum(1 for r in self._datos_completos if str(r[18] or "").strip() == nom_sim)
            item = QListWidgetItem(f"• {nom_sim}   ({ratio * 100:.0f}% similitud, {n_reg} reg.)")
            item.setData(Qt.ItemDataRole.UserRole, nom_sim)
            item.setCheckState(Qt.CheckState.Checked)
            lista.addItem(item)
        dlg_lay.addWidget(lista)

        elegido = [None]
        for texto, letra, style in [
            ("✔  Normalizar todos los similares",
             "T", "background:#d5f5e3; border:1.5px solid #a9dfbf; color:#1a5c3a;"),
            ("☑  Normalizar solo los marcados",
             "S", "background:#d6eaf8; border:1.5px solid #aed6f1; color:#154360;"),
            ("✖  No aplicar",
             "N", "background:#fdedec; border:1.5px solid #f1948a; color:#7b241c;"),
        ]:
            btn = QPushButton(texto)
            btn.setStyleSheet(
                f"QPushButton{{{style} border-radius:8px; padding:9px; text-align:left;}}"
                "QPushButton:hover{filter:brightness(0.95);}"
            )
            btn.clicked.connect(lambda checked, l=letra: (elegido.__setitem__(0, l), dlg.accept()))
            dlg_lay.addWidget(btn)
        dlg.exec()

        if elegido[0] not in ("T", "S"):
            return

        if elegido[0] == "T":
            nombres_aplicar = [n for n, _ in similares]
        else:
            nombres_aplicar = []
            for i in range(lista.count()):
                item = lista.item(i)
                if item.checkState() == Qt.CheckState.Checked:
                    val = item.data(Qt.ItemDataRole.UserRole)
                    if val:
                        nombres_aplicar.append(val)

        total_actualizados = 0
        for nom_viejo in nombres_aplicar:
            total_actualizados += renombrar_especie_en_estudio(
                self.estudio_id, nom_viejo, nombre_confirmado
            )

        if total_actualizados:
            QMessageBox.information(
                self, "Normalización completada",
                f"Se actualizaron {total_actualizados} registro(s) al nombre «{nombre_confirmado}»."
            )

    def cargar_datos(self, estudio_id=None, estudio_nombre=None):
        if estudio_id is not None:
            self.estudio_id = estudio_id
        if estudio_nombre is not None:
            self._estudio_nombre = estudio_nombre
        if self.estudio_id is None:
            return
        if self._estudio_nombre:
            self.titulo.setText(f"📊 Base de Datos - Especies de Interés - Estudio Tecnico {self._estudio_nombre}")

        from PyQt6.QtWidgets import QApplication
        self.barra_progreso.setVisible(True)
        QApplication.processEvents()

        try:
            datos = list(obtener_capturas_con_filas(self.estudio_id))

            if not datos:
                self.tabla_especies.setColumnCount(0)
                self.tabla_especies.setRowCount(0)
                return

            # ── Ordenar: rodal → sitio_plano → fecha → nombre_común → Adulto→Juvenil→Renuevo
            datos.sort(key=lambda r: (
                r[3] or "",
                r[5] or "",
                r[2] or "",
                (r[18] or "").lower().strip(),
                _ESTADIO_ORDEN.get((r[25] or "").lower().strip(), 3),
            ))
            self._datos_completos = datos

            headers  = self.generar_headers_dinamicos(datos)
            hay_pino = "Diámetro Normal" in headers

            self.tabla_especies.setColumnCount(len(headers))
            self.tabla_especies.setHorizontalHeaderLabels(headers)
            self.tabla_especies.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            self.tabla_especies.setRowCount(len(datos))
            self.tabla_especies.setUpdatesEnabled(False)

            for row, registro in enumerate(datos):
                es_pino = detectar_categoria_especie(registro[18], registro[19]) == "pino"
                cladodios_val = (registro[24] or "-") if not es_pino else "-"

                valores = [
                    str(row + 1),          # No. consecutivo global
                    _limpiar_fecha(str(registro[2] or "-")),  # Fecha
                    registro[3]  or "-",
                    registro[4]  or "-",
                    registro[5]  or "-",
                    registro[6]  or "-",
                    registro[7]  or "-",
                    registro[8]  or "-",
                    registro[9]  or "-",
                    registro[10] or "-",
                    registro[11] or "-",
                    registro[12] or "-",
                    registro[13] or "-",
                    registro[14] or "-",
                    registro[15] or "-",
                    registro[16] or "-",
                    registro[18] or "-",  # Nombre Común
                    registro[19] or "-",  # Nombre Científico
                    registro[17] or "-",  # No. Indv
                    registro[20] or "-",
                    registro[21] or "-",
                    registro[22] or "-",
                    _calc_cob_promedio(registro[23], registro[21], registro[22]),
                    cladodios_val,
                    (registro[25] or "-") if (registro[25] or "") not in ("0", "") else "-",  # Estadio
                ]

                if hay_pino:
                    valores.extend([
                        (registro[26] or "-") if es_pino else "-",
                        (registro[27] or "-") if es_pino else "-",
                        (registro[28] or "-") if es_pino else "-",
                        (registro[29] or "-") if es_pino else "-",
                    ])

                for col, valor in enumerate(valores):
                    item = QTableWidgetItem(str(valor))
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    if headers[col] == "No.":
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.tabla_especies.setItem(row, col, item)

            self.tabla_especies.setUpdatesEnabled(True)
            self.tabla_especies.resizeColumnsToContents()
            self._actualizar_filtros_opciones()
            self.aplicar_filtros()
            self._verificar_duplicados()

        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo cargar los datos:\n{e}")
        finally:
            self.barra_progreso.setVisible(False)
