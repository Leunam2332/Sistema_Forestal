import os
import sys
import shutil
import csv
import unicodedata

from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QFrame, QLineEdit, QFileDialog,
    QProgressBar, QDialog, QComboBox, QListWidget, QListWidgetItem,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor
from database import (
    obtener_flora_con_datos, actualizar_flora_asociada,
    buscar_valores_flora_por_especie, propagar_flora_por_especie,
    propagar_gbif_por_nombre_cientifico,
    guardar_gbif_en_flora, propagar_gbif_por_especie,
    obtener_estudio_por_id, eliminar_flora_registro, eliminar_captura_completa,
    actualizar_nom_059_flora,
)
from historial import gestor as _gestor_historial
from vistas.dialogo_importar_datos import DialogoImportarDatos
from utils_archivos import nombre_seguro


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
    return s


class _GBIFWorker(QThread):
    """Consulta la API REST de GBIF en un hilo separado para no bloquear la UI."""
    resultado = pyqtSignal(dict)
    error     = pyqtSignal(str)

    def __init__(self, nombre, parent=None):
        super().__init__(parent)
        self._nombre = nombre

    def run(self):
        try:
            import requests
            url  = "https://api.gbif.org/v1/species/match"
            resp = requests.get(url, params={"name": self._nombre}, timeout=10)
            resp.raise_for_status()
            result = resp.json()
            # Obtener datos adicionales si hay usageKey
            usage_key = result.get("usageKey")
            if usage_key:
                try:
                    vn_resp = requests.get(
                        f"https://api.gbif.org/v1/species/{usage_key}/vernacularNames",
                        params={"limit": 100},
                        timeout=8,
                    )
                    if vn_resp.ok:
                        result["_vernacularNames"] = vn_resp.json().get("results", [])
                except Exception:
                    pass  # nombres vernáculos son opcionales
                try:
                    # Obtener registro completo para campos como iucnRedListCategory y taxonomicStatus
                    sp_resp = requests.get(
                        f"https://api.gbif.org/v1/species/{usage_key}",
                        timeout=8,
                    )
                    if sp_resp.ok:
                        sp_data = sp_resp.json()
                        if sp_data.get("iucnRedListCategory"):
                            result["iucnRedListCategory"] = sp_data["iucnRedListCategory"]
                        if sp_data.get("taxonomicStatus"):
                            result["taxonomicStatus"] = sp_data["taxonomicStatus"]
                        if sp_data.get("authorship"):
                            result["authorship"] = sp_data["authorship"]
                        if sp_data.get("publishedIn"):
                            result["publishedIn"] = sp_data["publishedIn"]
                except Exception:
                    pass  # campos adicionales son opcionales
                # Si aun no hay IUCN, buscar en distributions del taxon
                if not result.get("iucnRedListCategory"):
                    try:
                        _THREAT_MAP = {
                            "EXTINCT": "EX", "EXTINCT_IN_THE_WILD": "EW",
                            "CRITICALLY_ENDANGERED": "CR", "ENDANGERED": "EN",
                            "VULNERABLE": "VU", "NEAR_THREATENED": "NT",
                            "LEAST_CONCERN": "LC", "DATA_DEFICIENT": "DD",
                        }
                        dist_resp = requests.get(
                            f"https://api.gbif.org/v1/species/{usage_key}/distributions",
                            params={"limit": 50},
                            timeout=8,
                        )
                        if dist_resp.ok:
                            for dist in dist_resp.json().get("results", []):
                                ts = (dist.get("threatStatus") or "").upper()
                                if ts in _THREAT_MAP:
                                    result["iucnRedListCategory"] = _THREAT_MAP[ts]
                                    break
                    except Exception:
                        pass  # IUCN via distributions es opcional
            self.resultado.emit(result)
        except Exception as exc:
            self.error.emit(str(exc))


class _CargaWorker(QThread):
    """Obtiene los datos de flora en un hilo separado para no bloquear la UI."""
    terminado = pyqtSignal(list)
    error     = pyqtSignal(str)

    def __init__(self, estudio_id, parent=None):
        super().__init__(parent)
        self._estudio_id = estudio_id

    def run(self):
        try:
            datos = obtener_flora_con_datos(self._estudio_id)
            self.terminado.emit(datos if datos else [])
        except Exception as exc:
            self.error.emit(str(exc))


class PantallaBaseDatosFlora(QWidget):
    def __init__(self):
        super().__init__()
        self.estudio_id = None
        self._estudio_nombre = None
        self._datos_completos = []
        self._flora_id_activa = None
        self._original_ncr = ""
        self._original_nc = ""
        self._original_gbif = ""  # nombre_cientifico_gbif
        self._original_orden = ""
        self._original_familia = ""
        self._original_genero = ""
        self._ids_recien_actualizados = set()
        self._ids_conflicto = set()
        self._ids_similares_sugeridos = set()
        self._last_gbif_confidence = 0
        self._gbif_worker = None
        self._carga_worker = None
        self._datos_visibles = []
        self._catalogo_nom059 = None
        self._ruta_nom059_csv = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "data",
            "nom_059_semarnat_2010.csv",
        )
        self.setStyleSheet("QWidget { background-color: #f7f9fb; color: #2c3e50; } QLabel { color: #2c3e50; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        self.titulo = QLabel("🌿 Base de Datos - Flora Asociada")
        self.titulo.setStyleSheet("font-size:20px; font-weight:bold;")
        self.titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.titulo)

        # ── Barra de progreso (oculta por defecto)
        self.barra_progreso = QProgressBar()
        self.barra_progreso.setRange(0, 0)   # modo indeterminado
        self.barra_progreso.setFixedHeight(6)
        self.barra_progreso.setTextVisible(False)
        self.barra_progreso.setStyleSheet(
            "QProgressBar { background: #dfe6e9; border-radius: 3px; }"
            "QProgressBar::chunk { background: #27ae60; border-radius: 3px; }"
        )
        self.barra_progreso.setVisible(False)
        layout.addWidget(self.barra_progreso)

        # ── Barra de modo selección
        barra_tabla = QHBoxLayout()
        lbl_sel = QLabel("Selección:")
        lbl_sel.setStyleSheet("font-size:11px; color:#7f8c8d;")
        barra_tabla.addWidget(lbl_sel)

        self._btn_modo_sel = QPushButton("☑  Una fila")
        self._btn_modo_sel.setCheckable(True)
        self._btn_modo_sel.setChecked(True)
        self._btn_modo_sel.setFixedHeight(24)
        self._btn_modo_sel.setToolTip("Alterna entre seleccionar una sola fila o múltiples filas (Ctrl+clic)")
        self._btn_modo_sel.setStyleSheet(
            "QPushButton { background:#27ae60; color:white; border-radius:5px;"
            "  padding:2px 10px; font-size:11px; border:none; }"
            "QPushButton:!checked { background:#dfe6e9; color:#555; }"
        )
        self._btn_modo_sel.clicked.connect(self._toggle_modo_seleccion)
        barra_tabla.addWidget(self._btn_modo_sel)

        # ── Separador visual
        sep = QLabel("|")
        sep.setStyleSheet("color:#bdc3c7; font-size:14px; margin: 0 4px;")
        barra_tabla.addWidget(sep)

        # ── Filtros (en la misma fila)
        lbl_filtros = QLabel("🔎")
        lbl_filtros.setStyleSheet("font-size:11px; color:#2c3e50;")
        barra_tabla.addWidget(lbl_filtros)

        lbl_nc = QLabel("Nombre científico:")
        lbl_nc.setStyleSheet("font-size:11px; color:#555;")
        barra_tabla.addWidget(lbl_nc)
        self._cmb_filtro_nc = QComboBox()
        self._cmb_filtro_nc.setMinimumWidth(170)
        self._cmb_filtro_nc.setStyleSheet("font-size:11px;")
        self._cmb_filtro_nc.addItem("— Todos —")
        self._cmb_filtro_nc.currentIndexChanged.connect(self._aplicar_filtros)
        barra_tabla.addWidget(self._cmb_filtro_nc)

        lbl_esp = QLabel("Especie:")
        lbl_esp.setStyleSheet("font-size:11px; color:#555;")
        barra_tabla.addWidget(lbl_esp)
        self._cmb_filtro_especie = QComboBox()
        self._cmb_filtro_especie.setMinimumWidth(150)
        self._cmb_filtro_especie.setStyleSheet("font-size:11px;")
        self._cmb_filtro_especie.addItem("— Todas —")
        self._cmb_filtro_especie.currentIndexChanged.connect(self._aplicar_filtros)
        barra_tabla.addWidget(self._cmb_filtro_especie)

        lbl_resp = QLabel("Responsable:")
        lbl_resp.setStyleSheet("font-size:11px; color:#555;")
        barra_tabla.addWidget(lbl_resp)
        self._cmb_filtro_resp = QComboBox()
        self._cmb_filtro_resp.setMinimumWidth(130)
        self._cmb_filtro_resp.setStyleSheet("font-size:11px;")
        self._cmb_filtro_resp.addItem("— Todos —")
        self._cmb_filtro_resp.currentIndexChanged.connect(self._aplicar_filtros)
        barra_tabla.addWidget(self._cmb_filtro_resp)

        lbl_fecha = QLabel("Fecha:")
        lbl_fecha.setStyleSheet("font-size:11px; color:#555;")
        barra_tabla.addWidget(lbl_fecha)
        self._cmb_filtro_fecha = QComboBox()
        self._cmb_filtro_fecha.setMinimumWidth(110)
        self._cmb_filtro_fecha.setStyleSheet("font-size:11px;")
        self._cmb_filtro_fecha.addItem("— Todas —")
        self._cmb_filtro_fecha.currentIndexChanged.connect(self._aplicar_filtros)
        barra_tabla.addWidget(self._cmb_filtro_fecha)

        barra_tabla.addStretch()

        # ── Badges de estadísticas
        _badge = (
            "QLabel { border-radius:6px; padding:3px 10px; font-size:11px;"
            " font-weight:bold; margin-left:4px; border:none; }"
        )
        self.lbl_total_flora = QLabel("Total de registros: —")
        self.lbl_total_flora.setStyleSheet(_badge + "background:#34495e; color:white;")
        self.lbl_especies_unicas = QLabel("Especies únicas: —")
        self.lbl_especies_unicas.setStyleSheet(_badge + "background:#27ae60; color:white;")
        for lbl in (self.lbl_total_flora, self.lbl_especies_unicas):
            barra_tabla.addWidget(lbl)

        layout.addLayout(barra_tabla)

        # ── Barra de filtros (ELIMINADA — integrada en barra_tabla)
        self.tabla_flora = QTableWidget()
        self.tabla_flora.verticalHeader().setVisible(False)
        self.tabla_flora.setAlternatingRowColors(True)
        self.tabla_flora.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_flora.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla_flora.setStyleSheet(
            "QTableWidget::item:selected { background-color: #27ae60; color: white; font-weight: bold; }"
        )
        self.tabla_flora.itemSelectionChanged.connect(self._al_seleccionar_fila)
        layout.addWidget(self.tabla_flora)

        # Botones
        botones = QHBoxLayout()
        botones.addStretch()

        btn_modificar = QPushButton("✏️ Modificar")
        btn_modificar.setStyleSheet(
            "QPushButton{background-color:#f39c12; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#d68910; border:1.5px solid #e0e0e0;}"
        )
        btn_modificar.clicked.connect(self._abrir_editor)
        botones.addWidget(btn_modificar)

        btn_elim_esp = QPushButton("🗑️ Eliminar especie")
        btn_elim_esp.setStyleSheet(
            "QPushButton{background-color:#e74c3c; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#c0392b; border:1.5px solid #e0e0e0;}"
        )
        btn_elim_esp.clicked.connect(self._eliminar_especie)
        botones.addWidget(btn_elim_esp)

        btn_elim_sitio = QPushButton("🗑️ Eliminar sitio")
        btn_elim_sitio.setStyleSheet(
            "QPushButton{background-color:#922b21; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#7b241c; border:1.5px solid #e0e0e0;}"
        )
        btn_elim_sitio.clicked.connect(self._eliminar_sitio)
        botones.addWidget(btn_elim_sitio)

        btn_importar = QPushButton("📤 Importar CSV / Excel")
        btn_importar.setStyleSheet(
            "QPushButton{background-color:#8e44ad; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#9b59b6; border:1.5px solid #e0e0e0;}"
        )
        btn_importar.clicked.connect(self.importar_datos)
        botones.addWidget(btn_importar)

        btn_nom059 = QPushButton("📎 Cargar CSV NOM-059")
        btn_nom059.setStyleSheet(
            "QPushButton{background-color:#16a085; color:white; border-radius:8px; padding:10px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#138d75; border:1.5px solid #e0e0e0;}"
        )
        btn_nom059.clicked.connect(self._cargar_csv_nom_059_local)
        botones.addWidget(btn_nom059)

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

        # ── Panel de edición inline
        self.panel_edicion = QFrame()
        self.panel_edicion.setStyleSheet(
            "QFrame { background:#eafaf1; border:1.5px solid #a9dfbf; border-radius:12px; }"
        )
        pe_layout = QVBoxLayout(self.panel_edicion)
        pe_layout.setContentsMargins(14, 12, 14, 12)
        pe_layout.setSpacing(8)

        hdr_pe = QHBoxLayout()
        lbl_panel = QLabel("✏️  Editar flora seleccionada")
        lbl_panel.setStyleSheet("font-weight:bold; font-size:13px; color:#1a5c3a; border:none; background:transparent;")
        hdr_pe.addWidget(lbl_panel, 1)
        btn_cerrar_panel = QPushButton("✖ Cerrar")
        btn_cerrar_panel.setStyleSheet(
            "QPushButton{background:#a9dfbf; color:#1a5c3a; border-radius:6px; padding:4px 10px; border:none; font-size:11px;}"
            "QPushButton:hover{background:#76c89a;}"
        )
        btn_cerrar_panel.clicked.connect(lambda: self.panel_edicion.setVisible(False))
        hdr_pe.addWidget(btn_cerrar_panel)
        pe_layout.addLayout(hdr_pe)

        fila1 = QHBoxLayout()
        fila1.addWidget(QLabel("Especie escrita en for:"))
        self.fi_especie = QLineEdit()
        self.fi_especie.setStyleSheet("border-radius:6px; padding:5px;")
        fila1.addWidget(self.fi_especie)
        fila1.addWidget(QLabel("Nombre Común Región:"))
        self.fi_nombre_comun_region = QLineEdit()
        self.fi_nombre_comun_region.setStyleSheet("border-radius:6px; padding:5px;")
        fila1.addWidget(self.fi_nombre_comun_region)
        pe_layout.addLayout(fila1)

        fila2 = QHBoxLayout()
        fila2.addWidget(QLabel("Nombre científico botánico:"))
        self.fi_nombre_cientifico = QLineEdit()
        self.fi_nombre_cientifico.setStyleSheet("border-radius:6px; padding:5px;")
        fila2.addWidget(self.fi_nombre_cientifico)
        self._btn_gbif = QPushButton("🔍 Validar GBIF")
        self._btn_gbif.setStyleSheet(
            "QPushButton{background:#2980b9; color:white; border-radius:6px;"
            " padding:5px 12px; font-size:11px; border:none;}"
            "QPushButton:hover{background:#1a6fa0;}"
            "QPushButton:disabled{background:#aaa;}"
        )
        self._btn_gbif.clicked.connect(self._consultar_gbif)
        fila2.addWidget(self._btn_gbif)
        self._lbl_gbif_estado = QLabel("")
        self._lbl_gbif_estado.setStyleSheet(
            "font-size:11px; border:none; background:transparent; min-width:130px;"
        )
        fila2.addWidget(self._lbl_gbif_estado)
        pe_layout.addLayout(fila2)

        fila2b = QHBoxLayout()
        fila2b.addWidget(QLabel("Nombre científico GBIF:"))
        self.fi_nombre_cientifico_gbif = QLineEdit()
        self.fi_nombre_cientifico_gbif.setStyleSheet(
            "border-radius:6px; padding:5px; background:#eaf4fb;"
        )
        self.fi_nombre_cientifico_gbif.setPlaceholderText(
            "Se rellena al hacer clic en Validar GBIF (editable)"
        )
        fila2b.addWidget(self.fi_nombre_cientifico_gbif, 1)
        pe_layout.addLayout(fila2b)

        fila3 = QHBoxLayout()
        fila3.addWidget(QLabel("Orden:"))
        self.fi_orden = QLineEdit()
        self.fi_orden.setStyleSheet("border-radius:6px; padding:5px; background:#eaf4fb;")
        self.fi_orden.setPlaceholderText("GBIF")
        fila3.addWidget(self.fi_orden)
        fila3.addWidget(QLabel("Familia:"))
        self.fi_familia = QLineEdit()
        self.fi_familia.setStyleSheet("border-radius:6px; padding:5px; background:#eaf4fb;")
        self.fi_familia.setPlaceholderText("GBIF")
        fila3.addWidget(self.fi_familia)
        fila3.addWidget(QLabel("Género:"))
        self.fi_genero = QLineEdit()
        self.fi_genero.setStyleSheet("border-radius:6px; padding:5px; background:#eaf4fb;")
        self.fi_genero.setPlaceholderText("GBIF")
        fila3.addWidget(self.fi_genero)
        pe_layout.addLayout(fila3)

        fila4 = QHBoxLayout()
        fila4.addWidget(QLabel("NOM-059-SEMARNAT-2010:"))
        self.fi_nom_059 = QLineEdit()
        self.fi_nom_059.setStyleSheet("border-radius:6px; padding:5px;")
        fila4.addWidget(self.fi_nom_059)
        fila4.addWidget(QLabel("UICN:"))
        self.fi_uicn = QLineEdit()
        self.fi_uicn.setStyleSheet("border-radius:6px; padding:5px;")
        fila4.addWidget(self.fi_uicn)
        fila4.addWidget(QLabel("CITES:"))
        self.fi_cites = QLineEdit()
        self.fi_cites.setStyleSheet("border-radius:6px; padding:5px;")
        fila4.addWidget(self.fi_cites)
        pe_layout.addLayout(fila4)

        botones_pe = QHBoxLayout()
        botones_pe.addStretch()
        btn_guardar = QPushButton("💾 Guardar cambios")
        btn_guardar.setStyleSheet("background-color:#27ae60; color:white; border-radius:8px; padding:9px 16px; font-weight:bold;")
        btn_guardar.clicked.connect(self._guardar_cambios_inline)
        botones_pe.addWidget(btn_guardar)
        pe_layout.addLayout(botones_pe)

        self.panel_edicion.setVisible(False)
        layout.addWidget(self.panel_edicion)

    def actualizar_datos(self):
        """Actualiza los datos usando el estudio_id almacenado"""
        if self.estudio_id is not None:
            self.cargar_datos(self.estudio_id)

    def _toggle_modo_seleccion(self):
        if self._btn_modo_sel.isChecked():
            self.tabla_flora.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
            self._btn_modo_sel.setText("☑  Una fila")
        else:
            self.tabla_flora.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
            self._btn_modo_sel.setText("☑☑  Múltiples filas")

    def _abrir_editor(self):
        """Abre el panel de edición para la fila actualmente seleccionada."""
        row = self.tabla_flora.currentRow()
        if row < 0 or row >= len(self._datos_visibles):
            QMessageBox.warning(self, "Aviso", "Selecciona una fila de la tabla primero.")
            return
        self._al_seleccionar_fila()

    def _eliminar_especie(self):
        """Elimina los registros de flora asociada seleccionados."""
        filas_sel = sorted(
            {idx.row() for idx in self.tabla_flora.selectedIndexes()},
            reverse=True,
        )
        if not filas_sel:
            QMessageBox.warning(self, "Aviso", "Selecciona al menos una fila de la tabla primero.")
            return

        registros = [self._datos_visibles[r] for r in filas_sel if r < len(self._datos_visibles)]
        flora_ids = {r[0] for r in registros}
        n = len(registros)
        detalle = ", ".join(
            str(r[18] or r[20] or "(sin nombre)") for r in registros[:5]
        ) + (" ..." if n > 5 else "")
        resp = QMessageBox.question(
            self, "Confirmar eliminación",
            f"¿Eliminar <b>{n} registro(s)</b>?<br><i>{detalle}</i><br>"
            "Se creará un backup automático antes del cambio.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if resp != QMessageBox.StandardButton.Yes:
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, f"Eliminar {n} registro(s) flora"
                )
            for fid in flora_ids:
                eliminar_flora_registro(fid)
            self._datos_completos = [d for d in self._datos_completos if d[0] not in flora_ids]
            self._datos_visibles  = [d for d in self._datos_visibles  if d[0] not in flora_ids]
            # Reconstruir tabla sin recarga completa de BD
            self.tabla_flora.setUpdatesEnabled(False)
            for fila in filas_sel:
                if fila < self.tabla_flora.rowCount():
                    self.tabla_flora.removeRow(fila)
            self.tabla_flora.setUpdatesEnabled(True)
            self._actualizar_badges()
            self._poblar_filtros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo eliminar:\n{e}")

    def _eliminar_sitio(self):
        """Elimina los sitios completos de las filas seleccionadas (encabezado + toda su flora)."""
        filas_sel = sorted(
            {idx.row() for idx in self.tabla_flora.selectedIndexes()},
        )
        if not filas_sel:
            QMessageBox.warning(self, "Aviso", "Selecciona al menos una fila de la tabla primero.")
            return

        # Obtener captura_ids únicos de las filas seleccionadas
        captura_ids = list({
            self._datos_visibles[r][1]
            for r in filas_sel if r < len(self._datos_visibles)
        })
        n_sitios = len(captura_ids)
        detalle_sitios = []
        for cid in captura_ids[:5]:
            muestra = next((d for d in self._datos_visibles if d[1] == cid), None)
            if muestra:
                detalle_sitios.append(
                    f"Fecha: {muestra[3] or '?'} — Rodal: {muestra[4] or '?'} — Sitio: {muestra[6] or '?'}"
                )
        detalle_txt = "<br>".join(detalle_sitios) + ("<br>..." if n_sitios > 5 else "")
        resp = QMessageBox.question(
            self, "Confirmar eliminación de sitio(s)",
            f"¿Eliminar <b>{n_sitios} sitio(s) completo(s)</b> con toda su flora?<br>"
            f"{detalle_txt}<br><br>"
            "Se creará un backup automático antes del cambio.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if resp != QMessageBox.StandardButton.Yes:
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, f"Eliminar {n_sitios} sitio(s) completo(s)"
                )
            for captura_id in captura_ids:
                eliminar_captura_completa(captura_id)
            # Quitar de memoria todas las filas de los sitios eliminados
            captura_ids_set = set(captura_ids)
            self._datos_completos = [d for d in self._datos_completos if d[1] not in captura_ids_set]
            self._datos_visibles  = [d for d in self._datos_visibles  if d[1] not in captura_ids_set]
            # Reconstruir tabla
            self.tabla_flora.setUpdatesEnabled(False)
            self.tabla_flora.setRowCount(len(self._datos_visibles))
            for row, registro in enumerate(self._datos_visibles):
                valores = [
                    registro[2] or "-", registro[3] or "-", registro[4] or "-",
                    registro[5] or "-", registro[6] or "-", registro[7] or "-",
                    registro[8] or "-", registro[9] or "-", registro[10] or "-",
                    registro[11] or "-", registro[12] or "-", registro[13] or "-",
                    registro[14] or "-", registro[15] or "-", registro[16] or "-",
                    registro[17] or "-",
                    registro[18] or "-", registro[19] or "-", registro[20] or "-",
                    (registro[27] or "-") if len(registro) > 27 else "-",
                    registro[22] or "-",
                    (registro[28] or "-") if len(registro) > 28 else "-",
                    (registro[26] or "-") if len(registro) > 26 else "-",
                    registro[24] or "-", registro[25] or "-", registro[23] or "-",
                ]
                for col, valor in enumerate(valores):
                    item = QTableWidgetItem(str(valor))
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.tabla_flora.setItem(row, col, item)
            self.tabla_flora.setUpdatesEnabled(True)
            self.tabla_flora.viewport().update()
            self._actualizar_badges()
            self._poblar_filtros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"No se pudo eliminar el sitio:\n{e}")

    def _poblar_filtros(self, datos=None):
        """Repopula los combos de filtro con los valores presentes en datos (o en _datos_completos)."""
        if datos is None:
            datos = self._datos_completos
        for cmb in (self._cmb_filtro_nc, self._cmb_filtro_especie, self._cmb_filtro_resp, self._cmb_filtro_fecha):
            cmb.blockSignals(True)
            cmb.clear()
        todo_nc = sorted({str(r[20] or "").strip() for r in datos if r[20] and str(r[20]).strip() and str(r[20]).strip() != "-"})
        self._cmb_filtro_nc.addItem("— Todos —")
        self._cmb_filtro_nc.addItems(todo_nc)
        todo_esp = sorted({str(r[18] or "").strip() for r in datos if r[18] and str(r[18]).strip() and str(r[18]).strip() != "-"})
        self._cmb_filtro_especie.addItem("— Todas —")
        self._cmb_filtro_especie.addItems(todo_esp)
        todo_resp = sorted({str(r[17] or "").strip() for r in datos if r[17] and str(r[17]).strip() and str(r[17]).strip() != "-"})
        self._cmb_filtro_resp.addItem("— Todos —")
        self._cmb_filtro_resp.addItems(todo_resp)
        todo_fecha = sorted({_limpiar_fecha(str(r[3] or "")).strip() for r in datos if r[3] and str(r[3]).strip() and str(r[3]).strip() != "-"})
        self._cmb_filtro_fecha.addItem("— Todas —")
        self._cmb_filtro_fecha.addItems(todo_fecha)
        for cmb in (self._cmb_filtro_nc, self._cmb_filtro_especie, self._cmb_filtro_resp, self._cmb_filtro_fecha):
            cmb.blockSignals(False)

    def _aplicar_filtros(self):
        """Filtra _datos_completos según los filtros activos y redibuja las filas."""
        nc_sel    = self._cmb_filtro_nc.currentText()
        esp_sel   = self._cmb_filtro_especie.currentText()
        resp_sel  = self._cmb_filtro_resp.currentText()
        fecha_sel = self._cmb_filtro_fecha.currentText()
        todo_nc    = nc_sel.startswith("—")
        todo_esp   = esp_sel.startswith("—")
        todo_resp  = resp_sel.startswith("—")
        todo_fecha = fecha_sel.startswith("—")

        filtrados = []
        for r in self._datos_completos:
            if not todo_nc and (str(r[20] or "").strip()) != nc_sel:
                continue
            if not todo_esp and (str(r[18] or "").strip()) != esp_sel:
                continue
            if not todo_resp and (str(r[17] or "").strip()) != resp_sel:
                continue
            if not todo_fecha and _limpiar_fecha(str(r[3] or "")).strip() != fecha_sel:
                continue
            filtrados.append(r)

        self._datos_visibles = filtrados
        self.panel_edicion.setVisible(False)
        self._flora_id_activa = None

        self.tabla_flora.setUpdatesEnabled(False)
        self.tabla_flora.setRowCount(len(self._datos_visibles))
        for row, registro in enumerate(self._datos_visibles):
            valores = [
                _limpiar_fecha(str(registro[3] or "-")), registro[4] or "-",
                registro[5] or "-", registro[6] or "-", registro[7] or "-",
                registro[8] or "-", registro[9] or "-", registro[10] or "-",
                registro[11] or "-", registro[12] or "-", registro[13] or "-",
                registro[14] or "-", registro[15] or "-", registro[16] or "-",
                registro[17] or "-",
                registro[18] or "-", registro[19] or "-", registro[20] or "-",
                (registro[27] or "-") if len(registro) > 27 else "-",
                registro[22] or "-",
                (registro[28] or "-") if len(registro) > 28 else "-",
                (registro[26] or "-") if len(registro) > 26 else "-",
                registro[24] or "-", registro[25] or "-", registro[23] or "-",
            ]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla_flora.setItem(row, col, item)
        self.tabla_flora.setUpdatesEnabled(True)
        self.tabla_flora.viewport().update()
        self._actualizar_badges()

    def _actualizar_badges(self):
        """Actualiza los badges de Total de registros y Especies únicas."""
        total = len(self._datos_completos)
        especies = len({
            str(r[20] or "").strip()
            for r in self._datos_completos
            if r[20] and str(r[20]).strip() and str(r[20]).strip() not in ("-", "")
        })
        self.lbl_total_flora.setText(f"Total de registros: {total}")
        self.lbl_especies_unicas.setText(f"Especies únicas: {especies}")

    def _al_seleccionar_fila(self):
        row = self.tabla_flora.currentRow()
        if row < 0 or row >= len(self._datos_visibles):
            self.panel_edicion.setVisible(False)
            return
        r = self._datos_visibles[row]
        self._flora_id_activa = r[0]
        self.fi_especie.setText(str(r[18] or ""))
        self.fi_nombre_comun_region.setText(str(r[19] or ""))
        self.fi_nombre_cientifico.setText(str(r[20] or ""))
        self._original_ncr = str(r[19] or "")
        self._original_nc = str(r[20] or "")
        self._original_gbif = str(r[26] or "") if len(r) > 26 else ""
        self._original_orden = str(r[27] or "") if len(r) > 27 else ""
        self._original_familia = str(r[22] or "")
        self._original_genero = str(r[28] or "") if len(r) > 28 else ""
        self.fi_familia.setText(str(r[22] or ""))
        self.fi_nom_059.setText(str(r[23] or ""))
        self.fi_uicn.setText(str(r[24] or ""))
        self.fi_cites.setText(str(r[25] or ""))
        self.fi_nombre_cientifico_gbif.setText(str(r[26] or "") if len(r) > 26 else "")
        self.fi_orden.setText(str(r[27] or "") if len(r) > 27 else "")
        self.fi_genero.setText(str(r[28] or "") if len(r) > 28 else "")
        self._lbl_gbif_estado.setText("")
        self.panel_edicion.setVisible(True)

    # ──────────────────────────────────────────────────────
    #  Validación GBIF
    # ──────────────────────────────────────────────────────

    @staticmethod
    def _normalizar_texto_catalogo(valor):
        txt = str(valor or "").strip().lower()
        txt = "".join(c for c in unicodedata.normalize("NFKD", txt) if not unicodedata.combining(c))
        return "".join(c for c in txt if c.isalnum())

    @staticmethod
    def _binomio_normalizado(nombre):
        limpio = str(nombre or "").strip()
        if not limpio:
            return ""
        partes = [p for p in limpio.replace(".", " ").split() if p]
        if len(partes) < 2:
            return ""
        return PantallaBaseDatosFlora._normalizar_texto_catalogo(f"{partes[0]} {partes[1]}")

    def _cargar_catalogo_nom059(self, forzar=False):
        if self._catalogo_nom059 is not None and not forzar:
            return self._catalogo_nom059

        catalogo = {"exacto": {}, "binomio": {}}
        ruta = self._ruta_nom059_csv
        if not os.path.exists(ruta):
            self._catalogo_nom059 = catalogo
            return self._catalogo_nom059

        aliases_nombre = {
            "nombrecientifico",
            "nombrecientificobotanico",
            "especieconautoridad",
            "scientificname",
            "species",
            "taxon",
        }
        aliases_nom059 = {
            "nom059",
            "nom059semarnat2010",
            "categoriadesproteccion",
            "categorianom",
            "estatusnom",
            "estatusnom059",
            "categoria",
        }

        lector = None
        ultimo_error = None
        for enc in ("utf-8-sig", "latin-1"):
            try:
                with open(ruta, "r", encoding=enc, newline="") as f:
                    lector = list(csv.DictReader(f))
                break
            except Exception as exc:
                ultimo_error = exc

        if lector is None:
            QMessageBox.warning(self, "NOM-059", f"No se pudo leer el CSV local de NOM-059.\n\n{ultimo_error}")
            self._catalogo_nom059 = catalogo
            return self._catalogo_nom059

        if not lector:
            self._catalogo_nom059 = catalogo
            return self._catalogo_nom059

        headers = list(lector[0].keys()) if isinstance(lector[0], dict) else []
        col_nombre = None
        col_nom059 = None
        for h in headers:
            nh = self._normalizar_texto_catalogo(h)
            if nh in aliases_nombre and col_nombre is None:
                col_nombre = h
            if nh in aliases_nom059 and col_nom059 is None:
                col_nom059 = h

        if not col_nombre or not col_nom059:
            QMessageBox.warning(
                self,
                "NOM-059",
                "El CSV de NOM-059 no contiene columnas reconocibles.\n"
                "Usa encabezados como: nombre_cientifico y nom_059.",
            )
            self._catalogo_nom059 = catalogo
            return self._catalogo_nom059

        for fila in lector:
            nombre = str(fila.get(col_nombre, "") or "").strip()
            categoria = str(fila.get(col_nom059, "") or "").strip() or "-"
            if not nombre:
                continue
            clave_exacta = self._normalizar_texto_catalogo(nombre)
            if clave_exacta and clave_exacta not in catalogo["exacto"]:
                catalogo["exacto"][clave_exacta] = categoria
            clave_binomio = self._binomio_normalizado(nombre)
            if clave_binomio and clave_binomio not in catalogo["binomio"]:
                catalogo["binomio"][clave_binomio] = categoria

        self._catalogo_nom059 = catalogo
        return self._catalogo_nom059

    def _autocompletar_nom059_en_datos(self, datos):
        """Completa NOM-059 desde CSV local solo en registros vacíos o '-' y persiste en BD."""
        if not datos:
            return datos

        catalogo = self._cargar_catalogo_nom059()
        if not catalogo.get("exacto") and not catalogo.get("binomio"):
            return datos

        actualizados = []
        for r in datos:
            nom_actual = str(r[23] or "").strip() if len(r) > 23 else ""
            if nom_actual and nom_actual != "-":
                actualizados.append(r)
                continue

            nom_encontrada = self._buscar_nom059(
                (r[20] or "") if len(r) > 20 else "",
                (r[26] or "") if len(r) > 26 else "",
                (r[18] or "") if len(r) > 18 else "",
            )
            if not nom_encontrada:
                actualizados.append(r)
                continue

            try:
                flora_id = r[0]
                actualizar_nom_059_flora(flora_id, nom_encontrada)
            except Exception:
                actualizados.append(r)
                continue

            r_list = list(r)
            r_list[23] = nom_encontrada
            actualizados.append(tuple(r_list))

        return actualizados

    def _buscar_nom059(self, *nombres_candidatos):
        catalogo = self._cargar_catalogo_nom059()
        exacto = catalogo.get("exacto", {})
        binomio = catalogo.get("binomio", {})

        for nombre in nombres_candidatos:
            clave = self._normalizar_texto_catalogo(nombre)
            if clave and clave in exacto:
                return exacto[clave]

        for nombre in nombres_candidatos:
            clave = self._binomio_normalizado(nombre)
            if clave and clave in binomio:
                return binomio[clave]
        return None

    def _cargar_csv_nom_059_local(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar CSV NOM-059",
            "",
            "Archivos CSV (*.csv)",
        )
        if not ruta:
            return
        try:
            os.makedirs(os.path.dirname(self._ruta_nom059_csv), exist_ok=True)
            shutil.copyfile(ruta, self._ruta_nom059_csv)
            catalogo = self._cargar_catalogo_nom059(forzar=True)
            total = len(catalogo.get("exacto", {}))
            QMessageBox.information(
                self,
                "NOM-059",
                f"CSV cargado correctamente.\nRegistros útiles detectados: {total}",
            )
            if self.estudio_id:
                self.cargar_datos(self.estudio_id, self._estudio_nombre)
        except Exception as exc:
            QMessageBox.warning(self, "NOM-059", f"No se pudo cargar el CSV.\n\n{exc}")

    def _consultar_gbif(self):
        nombre = self.fi_nombre_cientifico.text().strip()
        if not nombre:
            QMessageBox.warning(self, "GBIF", "Escribe un nombre científico antes de validar.")
            return
        self._btn_gbif.setEnabled(False)
        self._lbl_gbif_estado.setText("⏳ Consultando...")
        self._lbl_gbif_estado.setStyleSheet(
            "font-size:11px; color:#555; border:none; background:transparent;"
        )
        self._gbif_worker = _GBIFWorker(nombre, parent=self)
        self._gbif_worker.resultado.connect(self._on_gbif_resultado)
        self._gbif_worker.error.connect(self._on_gbif_error)
        self._gbif_worker.start()

    def _on_gbif_resultado(self, data):
        self._btn_gbif.setEnabled(True)
        match_type  = data.get("matchType", "NONE")
        confidence  = data.get("confidence", 0)
        sci_name    = data.get("scientificName", "")

        # ── Tier 3: < 80 % → rechazar
        if match_type == "NONE" or confidence < 80:
            self._lbl_gbif_estado.setText(f"❌ Sin coincidencia confiable ({confidence}%)")
            self._lbl_gbif_estado.setStyleSheet(
                "font-size:11px; color:#c0392b; border:none; background:transparent;"
            )
            QMessageBox.warning(
                self, "GBIF — Sin coincidencia",
                f"No se encontró coincidencia confiable.\n\n"
                f"Confianza obtenida: {confidence}%\n"
                "Umbral mínimo requerido: 80%\n\n"
                "Verifica el nombre o ingrésalo manualmente.",
            )
            return

        # ── Tier 2: 80–94 % → diálogo de confirmación
        if confidence < 95:
            nombre_escrito = self.fi_nombre_cientifico.text().strip()
            dlg = QDialog(self)
            dlg.setWindowTitle("Coincidencia aproximada — GBIF")
            dlg.setFixedWidth(480)
            dlg_lay = QVBoxLayout(dlg)
            dlg_lay.setSpacing(10)
            dlg_lay.setContentsMargins(20, 20, 20, 16)
            lbl_info = QLabel(
                f"<b>Se encontró una coincidencia aproximada</b><br><br>"
                f"<b>Nombre ingresado:</b>&nbsp; {nombre_escrito}<br>"
                f"<b>Nombre sugerido GBIF:</b>&nbsp; {sci_name}<br>"
                f"<b>Porcentaje de coincidencia:</b>&nbsp; {confidence}%"
            )
            lbl_info.setWordWrap(True)
            lbl_info.setStyleSheet("font-size:12px; color:#2c3e50;")
            dlg_lay.addWidget(lbl_info)
            btn_aceptar  = QPushButton("✔  Aceptar sugerencia — Llenar datos automáticamente")
            btn_rechazar = QPushButton("✖  Rechazar — No modificar datos")
            btn_aceptar.setStyleSheet(
                "QPushButton{background:#d5f5e3; border:1.5px solid #a9dfbf; border-radius:8px;"
                " padding:10px; font-size:12px; color:#1a5c3a; text-align:left;}"
                "QPushButton:hover{background:#abebc6;}"
            )
            btn_rechazar.setStyleSheet(
                "QPushButton{background:#fdedec; border:1.5px solid #f1948a; border-radius:8px;"
                " padding:10px; font-size:12px; color:#7b241c; text-align:left;}"
                "QPushButton:hover{background:#f1948a;}"
            )
            elegido = [None]
            btn_aceptar.clicked.connect(lambda: (elegido.__setitem__(0, "A"), dlg.accept()))
            btn_rechazar.clicked.connect(lambda: (elegido.__setitem__(0, "R"), dlg.accept()))
            dlg_lay.addWidget(btn_aceptar)
            dlg_lay.addWidget(btn_rechazar)
            dlg.exec()
            if elegido[0] != "A":
                self._lbl_gbif_estado.setText("↩ Rechazado")
                self._lbl_gbif_estado.setStyleSheet(
                    "font-size:11px; color:#7f8c8d; border:none; background:transparent;"
                )
                return

        # ── Tier 1 (≥95 %) o Tier 2 aceptado → aplicar datos
        self._aplicar_datos_gbif(data)

    def _aplicar_datos_gbif(self, data):
        """Rellena los campos del formulario con datos GBIF y guarda+propaga automáticamente."""
        confidence      = data.get("confidence", 0)
        sci_name         = data.get("scientificName", "")
        family           = data.get("family", "")
        genus            = data.get("genus", "")
        order            = data.get("order", "")
        uicn             = data.get("iucnRedListCategory", "")
        status           = data.get("status", "")
        nombre_aceptado  = data.get("species", "")
        alternatives     = data.get("alternatives", [])
        kingdom          = data.get("kingdom", "")
        taxonomic_status = data.get("taxonomicStatus", "")
        authorship       = data.get("authorship", "")
        published_in     = data.get("publishedIn", "")
        phylum           = data.get("phylum", "")
        taxon_class      = data.get("class", "")

        # Extraer nombres vernáculos en español de GBIF
        vernacular_names = data.get("_vernacularNames", [])
        nombres_espanol = []
        vistos = set()
        for vn in vernacular_names:
            lang = str(vn.get("language", "")).lower()
            if lang in ("spa", "es", "spanish", "español"):
                nombre = vn.get("vernacularName", "").strip()
                if nombre and nombre.lower() not in vistos:
                    vistos.add(nombre.lower())
                    nombres_espanol.append(nombre)
        # También incluir cualquier otro idioma si no hubo resultados en español
        if not nombres_espanol:
            for vn in vernacular_names:
                nombre = vn.get("vernacularName", "").strip()
                if nombre and nombre.lower() not in vistos:
                    vistos.add(nombre.lower())
                    nombres_espanol.append(nombre)

        nombre_comun_elegido = self._elegir_nombre_comun(
            nombres_espanol,
            actual=self.fi_nombre_comun_region.text().strip(),
        )

        # Diálogo de información taxonómica (taxonomicStatus, IUCN, etc.)
        # Usar valor GBIF si vino; si no, usar el que ya estaba en el formulario (de la BD)
        uicn_para_dialogo = uicn or self.fi_uicn.text().strip()
        self._mostrar_dialogo_taxonomia(
            sci_name=sci_name,
            family=family, genus=genus, order=order,
            kingdom=kingdom, phylum=phylum, taxon_class=taxon_class,
            authorship=authorship, published_in=published_in,
            uicn=uicn_para_dialogo,
            status=status, taxonomic_status=taxonomic_status,
            nombre_aceptado=nombre_aceptado,
            confidence=confidence,
            alternatives=alternatives,
        )

        # Rellenar campos del formulario
        self.fi_nombre_cientifico_gbif.setText(sci_name)
        if family:
            self.fi_familia.setText(family)
        if order:
            self.fi_orden.setText(order)
        if genus:
            self.fi_genero.setText(genus)
        if uicn:
            self.fi_uicn.setText(uicn)
        nom059 = self._buscar_nom059(
            sci_name,
            nombre_aceptado,
            self.fi_nombre_cientifico.text().strip(),
        )
        self.fi_nom_059.setText(nom059 if nom059 else "-")
        if nombre_comun_elegido is not None:
            self.fi_nombre_comun_region.setText(nombre_comun_elegido)

        # Guardar confianza para mostrarla en el estado final
        self._last_gbif_confidence = confidence

        self._lbl_gbif_estado.setText(f"✅ Confianza: {confidence}%")
        self._lbl_gbif_estado.setStyleSheet(
            "font-size:11px; color:#1a5c3a; border:none; background:transparent;"
        )

        # Guardar y propagar automáticamente
        if self._flora_id_activa:
            gbif_campos = {
                "nombre_cientifico_gbif": sci_name or None,
                "orden":   self.fi_orden.text().strip() or None,
                "familia": self.fi_familia.text().strip() or None,
                "genero":  self.fi_genero.text().strip() or None,
                "uicn":    self.fi_uicn.text().strip() or None,
                "nom_059": self.fi_nom_059.text().strip() or "-",
                "nombre_comun_region": self.fi_nombre_comun_region.text().strip() or None,
            }
            self._guardar_y_propagar_gbif(gbif_campos)

    # ── Diálogo informativo de taxonomía GBIF ────────────────────────────
    def _mostrar_dialogo_taxonomia(
        self, sci_name, family, genus, order, kingdom, phylum, taxon_class,
        authorship, published_in, uicn, status, taxonomic_status,
        nombre_aceptado, confidence, alternatives,
    ):
        """Muestra un diálogo con la información taxonómica completa obtenida de GBIF."""
        # Mapas de display
        _UICN_LABELS = {
            "LC": ("LC — Preocupación menor",      "#27ae60"),
            "NT": ("NT — Casi amenazada",           "#f39c12"),
            "VU": ("VU — Vulnerable",               "#e67e22"),
            "EN": ("EN — En peligro",               "#e74c3c"),
            "CR": ("CR — En peligro crítico",       "#c0392b"),
            "EW": ("EW — Extinta en estado silvestre", "#8e44ad"),
            "EX": ("EX — Extinta",                  "#2c3e50"),
            "DD": ("DD — Datos insuficientes",      "#7f8c8d"),
        }
        _TAXO_LABELS = {
            "ACCEPTED":             ("✅ ACEPTADO — nombre válido y vigente",         "#1a5c3a"),
            "SYNONYM":              ("⚠️ SINÓNIMO — existe un nombre más reciente",   "#d35400"),
            "HOMOTYPIC_SYNONYM":    ("⚠️ SINÓNIMO HOMOTÍPICO",                        "#d35400"),
            "HETEROTYPIC_SYNONYM":  ("⚠️ SINÓNIMO HETEROTÍPICO",                      "#d35400"),
            "PROPARTE_SYNONYM":     ("⚠️ SINÓNIMO PRO PARTE",                         "#d35400"),
            "DOUBTFUL":             ("❓ DUDOSO — validez incierta",                  "#7f8c8d"),
        }

        dlg = QDialog(self)
        dlg.setWindowTitle("Información Taxonómica — GBIF")
        dlg.setMinimumWidth(520)
        dlg.setMaximumWidth(700)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(0)
        lay.setContentsMargins(0, 0, 0, 0)

        # ── Cabecera verde ────────────────────────────────────
        header = QWidget()
        header.setStyleSheet("background:#1a5c3a; padding:14px 20px;")
        h_lay = QVBoxLayout(header)
        h_lay.setContentsMargins(20, 14, 20, 14)
        h_lay.setSpacing(2)
        lbl_h1 = QLabel("🌿  Resultado GBIF")
        lbl_h1.setStyleSheet("font-size:15px; font-weight:bold; color:white;")
        lbl_h2 = QLabel(sci_name or "—")
        lbl_h2.setStyleSheet("font-size:12px; color:#a8d5b5; font-style:italic;")
        h_lay.addWidget(lbl_h1)
        h_lay.addWidget(lbl_h2)
        lay.addWidget(header)

        # ── Cuerpo ────────────────────────────────────────────
        body = QWidget()
        body.setStyleSheet("background:white; padding:0;")
        b_lay = QVBoxLayout(body)
        b_lay.setContentsMargins(20, 16, 20, 8)
        b_lay.setSpacing(10)

        def _fila(etiqueta, valor, color_val="#2c3e50", negrita=False):
            """Añade una fila etiqueta: valor al body."""
            if not valor:
                return
            w = QWidget()
            fl = QHBoxLayout(w)
            fl.setContentsMargins(0, 0, 0, 0)
            fl.setSpacing(8)
            lbl_e = QLabel(etiqueta + ":")
            lbl_e.setStyleSheet(
                "font-size:11px; color:#7f8c8d; min-width:140px; max-width:140px;"
            )
            lbl_e.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            bold_css = "font-weight:bold;" if negrita else ""
            lbl_v = QLabel(valor)
            lbl_v.setWordWrap(True)
            lbl_v.setStyleSheet(f"font-size:12px; color:{color_val}; {bold_css}")
            fl.addWidget(lbl_e)
            fl.addWidget(lbl_v, 1)
            b_lay.addWidget(w)

        def _separador():
            sep = QFrame()
            sep.setFrameShape(QFrame.Shape.HLine)
            sep.setStyleSheet("color:#ecf0f1; margin:2px 0;")
            b_lay.addWidget(sep)

        # Confianza
        conf_color = "#27ae60" if confidence >= 95 else ("#f39c12" if confidence >= 80 else "#e74c3c")
        _fila("Confianza GBIF", f"{confidence}%", conf_color, negrita=True)
        _separador()

        # Clasificación taxonómica
        _fila("Nombre científico", sci_name)
        if authorship:
            _fila("Autor/Autoría", authorship)
        if published_in:
            _fila("Publicado en", published_in)
        _separador()
        _fila("Reino",   kingdom)
        _fila("Filo",    phylum)
        _fila("Clase",   taxon_class)
        _fila("Orden",   order)
        _fila("Familia", family, negrita=True)
        _fila("Género",  genus)
        _separador()

        # Estado taxonómico
        ts_key  = (taxonomic_status or status or "").upper()
        ts_text, ts_color = _TAXO_LABELS.get(ts_key, (ts_key or "—", "#2c3e50"))
        _fila("Estado taxonómico", ts_text, ts_color, negrita=True)
        if ts_key in ("SYNONYM", "HOMOTYPIC_SYNONYM", "HETEROTYPIC_SYNONYM", "PROPARTE_SYNONYM") \
                and nombre_aceptado:
            _fila("  → Nombre aceptado", nombre_aceptado, "#1a5c3a", negrita=True)
        _separador()

        # IUCN
        uicn_text, uicn_color = _UICN_LABELS.get((uicn or "").upper(), (uicn or "No disponible", "#7f8c8d"))
        _fila("IUCN (Lista Roja)", uicn_text, uicn_color, negrita=bool(uicn))

        # Homónimos en otros reinos
        homonimos = [
            a for a in alternatives
            if a.get("kingdom", "").lower() != (kingdom or "").lower()
            and a.get("confidence", 0) >= 70
        ]
        if homonimos:
            _separador()
            lbl_hom = QLabel("⚠️  Posibles homónimos en otros reinos:")
            lbl_hom.setStyleSheet("font-size:11px; color:#d35400; font-weight:bold;")
            b_lay.addWidget(lbl_hom)
            for h in homonimos[:3]:
                _fila(
                    f"  {h.get('canonicalName','')}",
                    f"Reino: {h.get('kingdom','')} — Clase: {h.get('class','')}",
                    "#d35400",
                )

        b_lay.addStretch()
        lay.addWidget(body)

        # ── Botón cerrar ──────────────────────────────────────
        btn_bar = QWidget()
        btn_bar.setStyleSheet("background:#f8f9fa; border-top:1px solid #ecf0f1;")
        btn_bar_lay = QHBoxLayout(btn_bar)
        btn_bar_lay.setContentsMargins(20, 10, 20, 10)
        btn_bar_lay.addStretch()
        btn_ok = QPushButton("✔  Entendido — Continuar")
        btn_ok.setStyleSheet(
            "QPushButton{background:#1a5c3a;color:white;border-radius:7px;"
            " padding:9px 22px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#27ae60;}"
        )
        btn_ok.clicked.connect(dlg.accept)
        btn_bar_lay.addWidget(btn_ok)
        lay.addWidget(btn_bar)

        dlg.exec()

    def _elegir_nombre_comun(self, nombres_gbif, actual=""):
        """
        Diálogo para elegir el Nombre Común Región.
        Regla de exclusividad mutua:
          - Seleccionar un nombre de la lista → deshabilita el campo de texto
          - Escribir en el campo de texto     → deselecciona la lista y la deshabilita
        Retorna el nombre elegido/escrito, o None si el usuario omite.
        """
        from PyQt6.QtWidgets import QScrollArea, QButtonGroup as _QBG, QRadioButton

        dlg = QDialog(self)
        dlg.setWindowTitle("Nombre Común Región — Seleccionar")
        dlg.setMinimumWidth(500)
        dlg_lay = QVBoxLayout(dlg)
        dlg_lay.setSpacing(10)
        dlg_lay.setContentsMargins(20, 20, 20, 16)

        # ── Encabezado ────────────────────────────────────────
        lbl_titulo = QLabel("🌿  Nombre Común Región")
        lbl_titulo.setStyleSheet("font-size:13px; font-weight:bold; color:#1a5c3a;")
        dlg_lay.addWidget(lbl_titulo)

        lbl_sub = QLabel(
            "Selecciona uno de los nombres encontrados en GBIF <b>o</b> "
            "escribe el tuyo propio — no puedes hacer ambas cosas a la vez."
        )
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("font-size:11px; color:#555;")
        dlg_lay.addWidget(lbl_sub)

        # ── Estado interno ────────────────────────────────────
        elegido_lista = [None]   # str cuando hay radio seleccionado, None si no
        radios = []              # lista de QRadioButton para poder actualizar estilos

        # ── Estilos de radio ──────────────────────────────────
        STYLE_RADIO_NORMAL = (
            "QRadioButton { font-size:12px; color:#1a3c5e; padding:4px 8px;"
            " border-radius:5px; }"
            "QRadioButton:hover { background:#dbeafe; }"
        )
        STYLE_RADIO_CHECKED = (
            "QRadioButton { font-size:12px; color:#0d4d22; font-weight:bold;"
            " padding:4px 8px; border-radius:5px;"
            " background:#c8f0d8; border:1.5px solid #27ae60; }"
        )

        def _actualizar_estilos_radios():
            for rb in radios:
                if rb.isChecked():
                    rb.setStyleSheet(STYLE_RADIO_CHECKED)
                else:
                    rb.setStyleSheet(STYLE_RADIO_NORMAL)

        # ── Sección lista GBIF ────────────────────────────────
        if nombres_gbif:
            sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
            sep.setStyleSheet("color:#c8d6e5; margin:2px 0;")
            dlg_lay.addWidget(sep)

            lbl_gbif = QLabel("📋  Nombres encontrados en GBIF (elige uno):")
            lbl_gbif.setStyleSheet("font-size:11px; font-weight:bold; color:#154360;")
            dlg_lay.addWidget(lbl_gbif)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFixedHeight(min(36 * len(nombres_gbif) + 12, 200))
            scroll.setStyleSheet(
                "QScrollArea { border:1.5px solid #aed6f1; border-radius:8px;"
                " background:#f4f9ff; }"
            )
            scroll_widget = QWidget()
            scroll_lay = QVBoxLayout(scroll_widget)
            scroll_lay.setContentsMargins(8, 6, 8, 6)
            scroll_lay.setSpacing(3)

            btn_group = _QBG(scroll_widget)
            btn_group.setExclusive(True)

            def _make_radio_slot(rb_self, nombre):
                def _slot(checked):
                    if not checked:
                        return
                    elegido_lista[0] = nombre
                    _actualizar_estilos_radios()
                    # Deshabilitar campo de texto y borrarlo
                    fi_propio.setEnabled(False)
                    fi_propio.blockSignals(True)
                    fi_propio.clear()
                    fi_propio.blockSignals(False)
                    fi_propio.setStyleSheet(
                        "border:1.5px solid #d5d8dc; border-radius:6px; padding:6px;"
                        " font-size:12px; background:#f2f3f4; color:#aaa;"
                    )
                    fi_propio.setPlaceholderText("Seleccionaste un nombre de la lista ↑")
                return _slot

            for nombre in nombres_gbif:
                rb = QRadioButton(nombre)
                rb.setStyleSheet(STYLE_RADIO_NORMAL)
                # conectar después de crear fi_propio → usamos lambda con captura
                btn_group.addButton(rb)
                scroll_lay.addWidget(rb)
                radios.append(rb)

            scroll.setWidget(scroll_widget)
            dlg_lay.addWidget(scroll)

            # Conectar slots ahora que radios[] está poblado
            for rb in radios:
                nombre_cap = rb.text()
                rb.toggled.connect(_make_radio_slot(rb, nombre_cap))

        else:
            lbl_no = QLabel("ℹ️  GBIF no devolvió nombres vernáculos para esta especie.")
            lbl_no.setStyleSheet("font-size:11px; color:#7f8c8d; font-style:italic;")
            dlg_lay.addWidget(lbl_no)

        # ── Sección campo libre ───────────────────────────────
        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet("color:#c8d6e5; margin:2px 0;")
        dlg_lay.addWidget(sep2)

        lbl_propio = QLabel("✏️  O escribe el nombre tú mismo:")
        lbl_propio.setStyleSheet("font-size:11px; font-weight:bold; color:#6c3483;")
        dlg_lay.addWidget(lbl_propio)

        STYLE_FI_ACTIVO = (
            "border:1.5px solid #c39bd3; border-radius:6px; padding:6px;"
            " font-size:12px;"
        )
        STYLE_FI_INACTIVO = (
            "border:1.5px solid #d5d8dc; border-radius:6px; padding:6px;"
            " font-size:12px; background:#f2f3f4; color:#aaa;"
        )

        fi_propio = QLineEdit()
        fi_propio.setPlaceholderText("Nombre común regional…")
        fi_propio.setStyleSheet(STYLE_FI_ACTIVO)
        if actual:
            fi_propio.setText(actual)
        dlg_lay.addWidget(fi_propio)

        # Escribir en el campo → deseleccionar lista y bloquearla
        def _on_fi_changed(txt):
            if not nombres_gbif:
                return
            if txt.strip():
                # Deseleccionar todos los radios y bloquear lista
                elegido_lista[0] = None
                for rb in radios:
                    rb.setAutoExclusive(False)
                    rb.setChecked(False)
                    rb.setAutoExclusive(True)
                    rb.setEnabled(False)
                    rb.setStyleSheet(
                        "QRadioButton { font-size:12px; color:#aaa; padding:4px 8px; }"
                    )
            else:
                # Campo vacío → re-habilitar lista
                for rb in radios:
                    rb.setEnabled(True)
                    rb.setStyleSheet(STYLE_RADIO_NORMAL)

        fi_propio.textChanged.connect(_on_fi_changed)

        # ── Botones ───────────────────────────────────────────
        sep3 = QFrame(); sep3.setFrameShape(QFrame.Shape.HLine)
        sep3.setStyleSheet("color:#c8d6e5; margin:2px 0;")
        dlg_lay.addWidget(sep3)

        btn_bar = QHBoxLayout()
        btn_bar.addStretch()

        btn_omitir = QPushButton("⬜  Omitir (no cambiar)")
        btn_omitir.setStyleSheet(
            "QPushButton{background:#dfe6e9;color:#555;border-radius:7px;"
            " padding:8px 14px;font-size:11px;border:none;}"
            "QPushButton:hover{background:#c8d6e5;}"
        )
        btn_aceptar = QPushButton("✔  Aceptar")
        btn_aceptar.setStyleSheet(
            "QPushButton{background:#27ae60;color:white;border-radius:7px;"
            " padding:8px 18px;font-size:12px;font-weight:bold;border:none;}"
            "QPushButton:hover{background:#1e8449;}"
        )

        resultado = [None]

        def _aceptar():
            texto_propio = fi_propio.text().strip()
            if texto_propio:
                resultado[0] = texto_propio
            elif elegido_lista[0]:
                resultado[0] = elegido_lista[0]
            else:
                resultado[0] = None
            dlg.accept()

        btn_omitir.clicked.connect(dlg.reject)
        btn_aceptar.clicked.connect(_aceptar)
        btn_bar.addWidget(btn_omitir)
        btn_bar.addWidget(btn_aceptar)
        dlg_lay.addLayout(btn_bar)

        if dlg.exec() == QDialog.DialogCode.Rejected:
            return None
        return resultado[0]

    def _guardar_y_propagar_gbif(self, gbif_campos):
        """Persiste los campos GBIF en la BD y los propaga a registros relacionados."""
        if not self._flora_id_activa:
            return
        try:
            self._ids_recien_actualizados.discard(self._flora_id_activa)

            # 1. Guardar en el registro actual (solo campos GBIF)
            guardar_gbif_en_flora(self._flora_id_activa, gbif_campos)
            self._ids_recien_actualizados.add(self._flora_id_activa)

            # 2. Propagar por nombre_cientifico_botanico (coincidencia exacta)
            nc_botanico = self.fi_nombre_cientifico.text().strip()
            if nc_botanico:
                ids_nc = propagar_gbif_por_nombre_cientifico(
                    nc_botanico, gbif_campos,
                    excluir_ids=[self._flora_id_activa],
                    estudio_id=self.estudio_id,
                )
                self._ids_recien_actualizados.update(ids_nc)

            # 3. Propagar por especie (coincidencia exacta normalizada, con gestión de conflictos)
            especie = self.fi_especie.text().strip()
            if especie:
                gbif_campos_con_nc = dict(gbif_campos)
                if nc_botanico:
                    gbif_campos_con_nc["nombre_cientifico"] = nc_botanico
                self._propagar_gbif_por_especie_con_confirmacion(especie, gbif_campos_con_nc)

            # 4. Buscar especies similares (≥ 95 % de similitud)
            especie = self.fi_especie.text().strip()
            if especie:
                self._verificar_similares_especie(especie, gbif_campos_con_nc if nc_botanico else gbif_campos)

            # 5. Refrescar tabla y aplicar colores
            ids_afectados = {self._flora_id_activa} | self._ids_recien_actualizados
            self._refrescar_filas_en_tabla(gbif_campos, ids_afectados)
            self._aplicar_colores_tabla()

            n_prop = len(self._ids_recien_actualizados) - 1  # excluir el propio registro
            conf   = getattr(self, "_last_gbif_confidence", 0)
            conf_txt = f"{conf}% — " if conf else ""
            if n_prop > 0:
                self._lbl_gbif_estado.setText(
                    f"✅ {conf_txt}Guardado — {n_prop} registro(s) propagados"
                )
            else:
                self._lbl_gbif_estado.setText(f"✅ {conf_txt}Guardado")
        except Exception as e:
            QMessageBox.warning(self, "Error GBIF", f"Error al guardar datos GBIF:\n{e}")

    def _propagar_gbif_por_especie_con_confirmacion(self, especie, gbif_campos):
        """Propaga campos GBIF a todos los registros con la misma especie. Maneja conflictos."""
        registros = buscar_valores_flora_por_especie(especie, self.estudio_id)
        otros = [(fid, ncr, nc) for fid, ncr, nc in registros if fid != self._flora_id_activa]
        if not otros:
            return

        otros_ids = {fid for fid, _, _ in otros}
        new_nc_gbif = str(gbif_campos.get("nombre_cientifico_gbif") or "").strip()

        # Detectar filas que ya tienen datos GBIF distintos
        filas_conflicto = []
        if new_nc_gbif:
            for r in self._datos_completos:
                if r[0] in otros_ids:
                    existente = str(r[26] or "").strip() if len(r) > 26 else ""
                    if existente and existente not in ("-", "") and existente != new_nc_gbif:
                        filas_conflicto.append(r[0])

        if filas_conflicto:
            dlg = QDialog(self)
            dlg.setWindowTitle("⚠️ Conflicto — Datos GBIF")
            dlg.setFixedWidth(520)
            dlg_lay = QVBoxLayout(dlg)
            dlg_lay.setSpacing(12)
            dlg_lay.setContentsMargins(20, 20, 20, 16)
            lbl = QLabel(
                f"<b>Especie:</b> {especie}<br><br>"
                f"Hay <b>{len(filas_conflicto)}</b> fila(s) con datos GBIF distintos al nuevo valor."
            )
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-size:12px; color:#2c3e50;")
            dlg_lay.addWidget(lbl)

            elegido = [None]
            for texto, letra, style in [
                ("↻  Reemplazar — Actualizar TODOS los registros con los nuevos datos GBIF",
                 "R", "background:#d5f5e3; border:1.5px solid #a9dfbf; color:#1a5c3a;"),
                ("⬜  Mantener — No tocar registros que ya tienen datos GBIF",
                 "M", "background:#dfe6e9; border:1.5px solid #bdc3c7; color:#2c3e50;"),
                ("🔶  Marcar conflictos — Destacar en naranja para revisión manual",
                 "C", "background:#fef9e7; border:1.5px solid #f9e79f; color:#7d6608;"),
            ]:
                btn = QPushButton(texto)
                btn.setStyleSheet(
                    f"QPushButton{{{style} border-radius:8px; padding:10px; text-align:left;}}"
                    "QPushButton:hover{filter:brightness(0.95);}"
                )
                btn.clicked.connect(lambda checked, l=letra: (elegido.__setitem__(0, l), dlg.accept()))
                dlg_lay.addWidget(btn)
            dlg.exec()

            if elegido[0] == "R":
                ids = propagar_gbif_por_especie(
                    especie, gbif_campos,
                    excluir_ids=[self._flora_id_activa],
                    estudio_id=self.estudio_id,
                )
                self._ids_recien_actualizados.update(ids)
            elif elegido[0] == "C":
                self._ids_conflicto.update(filas_conflicto)
                ids = propagar_gbif_por_especie(
                    especie, gbif_campos,
                    excluir_ids=[self._flora_id_activa] + filas_conflicto,
                    estudio_id=self.estudio_id,
                )
                self._ids_recien_actualizados.update(ids)
            # Opción M: no hacer nada
        else:
            ids = propagar_gbif_por_especie(
                especie, gbif_campos,
                excluir_ids=[self._flora_id_activa],
                estudio_id=self.estudio_id,
            )
            self._ids_recien_actualizados.update(ids)

    def _verificar_similares_especie(self, especie, gbif_campos):
        """Detecta especies similares (≥ 95 % de similitud) y pregunta si propagar."""
        import unicodedata
        from difflib import SequenceMatcher

        def _norm(txt):
            txt = txt.strip().lower()
            nfkd = unicodedata.normalize("NFKD", txt)
            return "".join(c for c in nfkd if not unicodedata.combining(c))

        esp_norm = _norm(especie)

        # Recopilar especies únicas cuyos nombres almacenados difieran
        # del confirmado (comparación exacta para capturar diferencias de capitalización)
        todas = {
            str(r[18] or "").strip()
            for r in self._datos_completos
            if r[18] and str(r[18]).strip() and str(r[18]).strip() != especie
        }

        def _es_similar(n_norm):
            ratio = SequenceMatcher(None, esp_norm, n_norm).ratio()
            if ratio >= 0.75:
                return True
            # Detectar cuando un nombre es prefijo/raíz del otro
            # (ej. "Barreta" vs "Barreta (Lindleya)")
            corto, largo = (esp_norm, n_norm) if len(esp_norm) <= len(n_norm) else (n_norm, esp_norm)
            if len(corto) >= 4 and largo.startswith(corto):
                return True
            return False

        similares = sorted(
            [(e, SequenceMatcher(None, esp_norm, _norm(e)).ratio()) for e in todas
             if _es_similar(_norm(e))],
            key=lambda x: -x[1],
        )
        if not similares:
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Coincidencias similares — Especie")
        dlg.setFixedWidth(540)
        dlg_lay = QVBoxLayout(dlg)
        dlg_lay.setSpacing(10)
        dlg_lay.setContentsMargins(20, 20, 20, 16)

        lbl = QLabel(
            f"Se encontraron registros con especie similar a «<b>{especie}</b>».<br>"
            "¿Desea aplicar los mismos datos GBIF a estos registros?"
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size:12px; color:#2c3e50;")
        dlg_lay.addWidget(lbl)

        lista = QListWidget()
        lista.setFixedHeight(120)
        for esp_sim, ratio in similares:
            n_reg = sum(1 for r in self._datos_completos if str(r[18] or "").strip() == esp_sim)
            item = QListWidgetItem(f"• {esp_sim}   ({ratio * 100:.0f}% similitud, {n_reg} reg.)")
            item.setData(Qt.ItemDataRole.UserRole, esp_sim)
            item.setCheckState(Qt.CheckState.Checked)
            lista.addItem(item)
        dlg_lay.addWidget(lista)

        elegido = [None]
        for texto, letra, style in [
            ("✔  Aplicar a todos los similares",
             "T", "background:#d5f5e3; border:1.5px solid #a9dfbf; color:#1a5c3a;"),
            ("☑  Aplicar solo a los marcados",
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
            especies_aplicar = [e for e, _ in similares]
        else:
            especies_aplicar = []
            for i in range(lista.count()):
                item = lista.item(i)
                if item.checkState() == Qt.CheckState.Checked:
                    esp_val = item.data(Qt.ItemDataRole.UserRole)
                    if esp_val:
                        especies_aplicar.append(esp_val)

        for esp_target in especies_aplicar:
            ids = propagar_gbif_por_especie(
                esp_target, gbif_campos,
                estudio_id=self.estudio_id,
            )
            self._ids_recien_actualizados.update(ids)
            self._ids_similares_sugeridos.update(ids)

    def _aplicar_colores_tabla(self):
        """Pinta las filas según su estado: verde=actualizada, azul=similar, naranja=conflicto."""
        COLOR_VERDE    = QColor("#d5f5e3")
        COLOR_AZUL     = QColor("#d6eaf8")
        COLOR_CONFLICTO = QColor("#fdebd0")

        for row, r in enumerate(self._datos_visibles):
            fid = r[0]
            if fid in self._ids_conflicto:
                color = COLOR_CONFLICTO
            elif fid in self._ids_similares_sugeridos:
                color = COLOR_AZUL
            elif fid in self._ids_recien_actualizados:
                color = COLOR_VERDE
            else:
                continue
            for col in range(self.tabla_flora.columnCount()):
                item = self.tabla_flora.item(row, col)
                if item:
                    item.setBackground(color)

    def _on_gbif_error(self, msg):
        self._btn_gbif.setEnabled(True)
        self._lbl_gbif_estado.setText("⚠️ Sin conexión")
        self._lbl_gbif_estado.setStyleSheet(
            "font-size:11px; color:#e67e22; border:none; background:transparent;"
        )

    def _guardar_cambios_inline(self):
        if not self._flora_id_activa:
            QMessageBox.warning(self, "Aviso", "Selecciona una fila de flora para modificar.")
            return
        try:
            if self.estudio_id:
                _gestor_historial.registrar_cambio(
                    self.estudio_id, "Editar flora asociada"
                )
            # Limpiar indicadores visuales de la sesión anterior
            self._ids_recien_actualizados.clear()
            self._ids_conflicto.clear()
            self._ids_similares_sugeridos.clear()

            especie = self.fi_especie.text().strip()
            nuevo_ncr = self.fi_nombre_comun_region.text().strip()
            nuevo_nc = self.fi_nombre_cientifico.text().strip()

            datos = {
                "especie": especie,
                "nombre_comun_region": nuevo_ncr,
                "nombre_cientifico": nuevo_nc,
                "familia": self.fi_familia.text(),
                "nom_059": self.fi_nom_059.text(),
                "uicn": self.fi_uicn.text(),
                "cites": self.fi_cites.text(),
                "nombre_cientifico_gbif": self.fi_nombre_cientifico_gbif.text().strip() or None,
                "orden": self.fi_orden.text().strip() or None,
                "genero": self.fi_genero.text().strip() or None,
            }
            actualizar_flora_asociada(self._flora_id_activa, datos)

            # Propagar campos que cambiaron
            if especie:
                if nuevo_ncr != self._original_ncr:
                    self._propagar_campo(especie, "nombre_comun_region", nuevo_ncr)
                if nuevo_nc != self._original_nc:
                    self._propagar_campo(especie, "nombre_cientifico", nuevo_nc)
                    # Renombrar carpeta de fotos si el nombre científico es válido
                    if nuevo_nc and nuevo_nc not in ("-", ""):
                        self._renombrar_carpeta_especie(especie, nuevo_nc)

            # Propagar campos GBIF si cambiaron (se propagan por nombre_cientifico_botanico)
            nuevo_gbif = datos.get("nombre_cientifico_gbif") or ""
            nuevo_orden = datos.get("orden") or ""
            nuevo_familia = datos.get("familia") or ""
            nuevo_genero = datos.get("genero") or ""
            gbif_cambio = (
                nuevo_gbif != self._original_gbif or
                nuevo_orden != self._original_orden or
                nuevo_familia != self._original_familia or
                nuevo_genero != self._original_genero
            )
            if gbif_cambio and nuevo_nc:
                gbif_campos = {
                    "nombre_cientifico_gbif": nuevo_gbif or None,
                    "orden": nuevo_orden or None,
                    "familia": nuevo_familia or None,
                    "genero": nuevo_genero or None,
                }
                ids_gbif = propagar_gbif_por_nombre_cientifico(
                    nuevo_nc, gbif_campos,
                    excluir_ids=[self._flora_id_activa],
                    estudio_id=self.estudio_id,
                )
                self._ids_recien_actualizados.update(ids_gbif)

            QMessageBox.information(self, "Éxito", "Flora actualizada correctamente.")
            self.panel_edicion.setVisible(False)
            # Actualiza solo las columnas editables de todas las filas afectadas
            ids_afectados = {self._flora_id_activa} | self._ids_recien_actualizados
            self._refrescar_filas_en_tabla(datos, ids_afectados)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al guardar:\n{e}")

    # Columnas de la tabla que pueden cambiar desde el editor (col_tabla → índice_en_tupla_BD)
    # Headers: 0=Fecha…14=Responsable, 15=Especie, 16=NCRegión, 17=NCBotánico,
    #          18=Orden, 19=Familia, 20=Género, 21=NC GBIF, 22=UICN, 23=CITES, 24=NOM-059
    _COLS_EDITABLES = {
        15: 18,  # especie
        16: 19,  # nombre_comun_region
        17: 20,  # nombre_cientifico_botanico
        18: 27,  # orden
        19: 22,  # familia
        20: 28,  # genero
        21: 26,  # nombre_cientifico_gbif
        22: 24,  # uicn
        23: 25,  # cites
        24: 23,  # nom_059
    }
    # Mapa campo del dict datos → índice en la tupla de BD
    _CAMPO_IDX = {
        "especie": 18, "nombre_comun_region": 19, "nombre_cientifico": 20,
        "familia": 22, "nom_059": 23, "uicn": 24, "cites": 25,
        "nombre_cientifico_gbif": 26, "orden": 27, "genero": 28,
    }

    def _refrescar_filas_en_tabla(self, datos, ids_afectados):
        """Actualiza solo las columnas editables de las filas cuyo flora_id esté en ids_afectados."""
        for lista in (self._datos_visibles, self._datos_completos):
            for i, r in enumerate(lista):
                if r[0] in ids_afectados:
                    r_list = list(r)
                    for campo, idx in self._CAMPO_IDX.items():
                        if idx < len(r_list) and campo in datos:
                            r_list[idx] = datos.get(campo)
                    lista[i] = tuple(r_list)

        for row, r in enumerate(self._datos_visibles):
            if r[0] not in ids_afectados:
                continue
            for col, r_idx in self._COLS_EDITABLES.items():
                val = r[r_idx] if r_idx < len(r) else "-"
                txt = str(val or "-")
                item = self.tabla_flora.item(row, col)
                if item is None:
                    item = QTableWidgetItem(txt)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.tabla_flora.setItem(row, col, item)
                else:
                    item.setText(txt)

    # ──────────────────────────────────────────────────────
    #  Propagación automática por especie
    # ──────────────────────────────────────────────────────

    def _propagar_campo(self, especie, campo, nuevo_valor):
        """Propaga 'campo' a todas las filas con la misma especie. Maneja conflictos."""
        registros = buscar_valores_flora_por_especie(especie, self.estudio_id)
        # registros = [(flora_id, nombre_comun_region, nombre_cientifico), ...]
        otros = [(fid, ncr, nc) for fid, ncr, nc in registros if fid != self._flora_id_activa]

        if not otros:
            return  # Solo este registro, nada que propagar

        # Detectar conflicto: ¿ya hay un valor distinto al nuevo en otras filas?
        idx = 1 if campo == "nombre_comun_region" else 2
        valores_existentes = {
            reg[idx] for reg in otros
            if reg[idx] and reg[idx] not in ("-", "", None)
        }
        valores_distintos = valores_existentes - {nuevo_valor}

        if valores_distintos:
            nombre_campo = "Nombre Común Región" if campo == "nombre_comun_region" else "Nombre Científico"
            valor_conflicto = next(iter(valores_distintos))

            dlg = QDialog(self)
            dlg.setWindowTitle(f"⚠️ Conflicto — {nombre_campo}")
            dlg.setFixedWidth(500)
            dlg_layout = QVBoxLayout(dlg)
            dlg_layout.setSpacing(12)
            dlg_layout.setContentsMargins(20, 20, 20, 16)

            lbl = QLabel(
                f"<b>Especie:</b> {especie}<br><br>"
                f"Hay filas con <b>{nombre_campo}</b> = «{valor_conflicto}»<br>"
                f"pero el nuevo valor es «{nuevo_valor}»."
            )
            lbl.setWordWrap(True)
            dlg_layout.addWidget(lbl)

            btn_a = QPushButton("A — Mantener valor anterior en las otras filas")
            btn_b = QPushButton("B — Reemplazar en TODAS las filas de esta Especie")
            btn_c = QPushButton("C — Mantener ambos (marcar filas en conflicto)")
            btn_a.setStyleSheet(
                "QPushButton{background:#dfe6e9; border-radius:8px; padding:10px; text-align:left; border:1px solid #bdc3c7;}"
                "QPushButton:hover{background:#c8d6e5;}"
            )
            btn_b.setStyleSheet(
                "QPushButton{background:#d5f5e3; border-radius:8px; padding:10px; text-align:left; border:1px solid #a9dfbf;}"
                "QPushButton:hover{background:#abebc6;}"
            )
            btn_c.setStyleSheet(
                "QPushButton{background:#fef9e7; border-radius:8px; padding:10px; text-align:left; border:1px solid #f9e79f;}"
                "QPushButton:hover{background:#fce97a;}"
            )

            resultado = [None]
            btn_a.clicked.connect(lambda: (resultado.__setitem__(0, "A"), dlg.accept()))
            btn_b.clicked.connect(lambda: (resultado.__setitem__(0, "B"), dlg.accept()))
            btn_c.clicked.connect(lambda: (resultado.__setitem__(0, "C"), dlg.accept()))

            dlg_layout.addWidget(btn_a)
            dlg_layout.addWidget(btn_b)
            dlg_layout.addWidget(btn_c)
            dlg.exec()

            if resultado[0] == "B":
                ids_actualizados = propagar_flora_por_especie(
                    especie, campo, nuevo_valor,
                    excluir_ids={self._flora_id_activa},
                    estudio_id=self.estudio_id,
                )
                self._ids_recien_actualizados.update(ids_actualizados)
            elif resultado[0] == "C":
                ids_conflicto = [
                    fid for fid, ncr, nc in otros
                    if (campo == "nombre_comun_region" and ncr and ncr not in ("-", "") and ncr != nuevo_valor)
                    or (campo == "nombre_cientifico" and nc and nc not in ("-", "") and nc != nuevo_valor)
                ]
                self._ids_conflicto.update(ids_conflicto)
            # Opción A: no hacer nada — se mantiene el valor anterior en las demás filas
        else:
            # Sin conflicto → propagar a todas las filas con la misma especie
            ids_actualizados = propagar_flora_por_especie(
                especie, campo, nuevo_valor,
                excluir_ids={self._flora_id_activa},
                estudio_id=self.estudio_id,
            )
            self._ids_recien_actualizados.update(ids_actualizados)

    # ──────────────────────────────────────────────────────
    #  Renombrado de carpeta de fotos al asignar nombre científico
    # ──────────────────────────────────────────────────────

    def _renombrar_carpeta_especie(self, especie_vieja, nombre_cientifico_nuevo):
        """Renombra la carpeta de fotos de la especie al nombre científico asignado."""
        if not self.estudio_id:
            return
        try:
            estudio = obtener_estudio_por_id(self.estudio_id)
            ruta_proyecto = estudio.get("ruta_proyecto") if estudio else None
            if not ruta_proyecto:
                return

            base_flora = os.path.join(ruta_proyecto, "Anexo_Fotografico_Flora_Asociada")
            if not os.path.isdir(base_flora):
                return

            def _sanitizar(nombre):
                return nombre_seguro(nombre, max_len=60)

            carpeta_vieja = _sanitizar(especie_vieja)
            carpeta_nueva = _sanitizar(nombre_cientifico_nuevo)

            if carpeta_vieja == carpeta_nueva:
                return

            renombradas = []
            ya_existe = []

            for entry in os.scandir(base_flora):
                if not entry.is_dir():
                    continue
                ruta_v = os.path.join(entry.path, carpeta_vieja)
                ruta_n = os.path.join(entry.path, carpeta_nueva)
                if os.path.isdir(ruta_v):
                    if os.path.isdir(ruta_n):
                        ya_existe.append(entry.name)
                    else:
                        os.rename(ruta_v, ruta_n)
                        renombradas.append(entry.name)

            if renombradas or ya_existe:
                msg = ""
                if renombradas:
                    msg += (
                        f"Carpeta de fotos renombrada a «{carpeta_nueva}» en:\n"
                        + "\n".join(f"  • {r}" for r in renombradas)
                    )
                if ya_existe:
                    if msg:
                        msg += "\n\n"
                    msg += (
                        f"⚠️ Ya existe una carpeta «{carpeta_nueva}» en:\n"
                        + "\n".join(f"  • {r}" for r in ya_existe)
                        + "\n(No se renombró en esos rodales)"
                    )
                QMessageBox.information(self, "Carpeta de fotos", msg)
        except Exception as e:
            QMessageBox.warning(self, "Error al renombrar carpeta",
                                f"No se pudo renombrar la carpeta de fotos:\n{e}")

    def importar_datos(self):
        """Abre el diálogo de importación de datos desde CSV/Excel"""
        if self.estudio_id is None:
            QMessageBox.warning(self, "Sin estudio", "Abre un estudio antes de importar datos.")
            return
        dialogo = DialogoImportarDatos(self, modo="flora", estudio_id=self.estudio_id)
        if dialogo.exec():
            self.actualizar_datos()

    def exportar_datos(self):
        """Exporta la BD de Flora Asociada a Excel, CSV o PDF."""
        if not self._datos_completos:
            QMessageBox.warning(self, "Sin datos", "No hay datos cargados para exportar.")
            return

        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QButtonGroup, QLabel as _QLabel
        import os, csv

        # ── Paso 1: elegir formato — tarjetas visuales
        dlg = QDialog(self)
        dlg.setWindowTitle("Exportar — Elige formato")
        dlg.setFixedWidth(380)
        dlg_layout = QVBoxLayout(dlg)
        dlg_layout.setSpacing(12)
        dlg_layout.setContentsMargins(18, 18, 18, 14)

        lbl_tit = _QLabel("¿En qué formato deseas exportar?")
        lbl_tit.setStyleSheet("font-size: 13px; font-weight: bold; color: #1a3a28; margin-bottom: 2px;")
        dlg_layout.addWidget(lbl_tit)

        _CARD = """
            QPushButton {
                background-color: #f4fbf6;
                border: 2px solid #b8d8c0;
                border-radius: 10px;
                padding: 16px 8px;
                font-size: 13px;
                color: #334a3a;
                min-height: 80px;
            }
            QPushButton:hover {
                border: 2.5px solid #27ae60;
                background-color: #e6f9ed;
                color: #145a2e;
            }
            QPushButton:checked {
                background-color: #c8f0d8;
                border: 3px solid #27ae60;
                color: #0d4d22;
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

        sep = _QLabel(); sep.setFixedHeight(1)
        sep.setStyleSheet("background: #b8d8c0; margin: 2px 0;")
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
        filtro_str = {"xlsx": "Excel (*.xlsx)", "csv": "CSV (*.csv)", "pdf": "PDF (*.pdf)"}[fmt]

        # ── Paso 2: elegir ubicación
        base_dir = os.path.join(
            os.path.dirname(sys.executable) if getattr(sys, 'frozen', False)
            else os.path.dirname(os.path.dirname(__file__)),
            "datos", "BD_Flora_Asociada"
        )
        os.makedirs(base_dir, exist_ok=True)

        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar archivo de Flora Asociada",
            os.path.join(base_dir, f"BD_Flora_General.{fmt}"),
            filtro_str,
        )
        if not ruta:
            return

        if not ruta.lower().endswith(f".{fmt}"):
            ruta += f".{fmt}"

        headers = [
            "Estudio", "Fecha", "Rodal", "Sub-Rodal", "Sitio Plano", "Sitio GPS",
            "Coordenada X", "Coordenada Y", "Altura", "Paraje", "Erosión", "Exposición",
            "Pendiente (°)", "Vegetación", "GPS Utilizado", "Responsable",
            "Especie", "Nombre Común Región", "Nombre científico botánico",
            "Orden", "Familia", "Género",
            "Nombre científico GBIF",
            "UICN", "CITES", "NOM-059-SEMARNAT-2010",
        ]
        rows_data = []
        for r in self._datos_completos:
            rows_data.append([
                r[2] or "-", r[3] or "-", r[4] or "-", r[5] or "-", r[6] or "-",
                r[7] or "-", r[8] or "-", r[9] or "-", r[10] or "-", r[11] or "-",
                r[12] or "-", r[13] or "-", r[14] or "-", r[15] or "-", r[16] or "-",
                r[17] or "-", r[18] or "-", r[19] or "-", r[20] or "-",
                r[27] or "-" if len(r) > 27 else "-",   # Orden
                r[22] or "-",                            # Familia
                r[28] or "-" if len(r) > 28 else "-",   # Género
                r[26] or "-" if len(r) > 26 else "-",   # Nombre científico GBIF
                r[24] or "-", r[25] or "-", r[23] or "-",
            ])

        def _escribir_excel(filepath, rows):
            try:
                import openpyxl
                from openpyxl.styles import Font, PatternFill, Alignment
                wb = openpyxl.Workbook(); ws = wb.active
                ws.append(headers)
                for cell in ws[1]:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="1a5c3a")
                    cell.alignment = Alignment(horizontal="center")
                for row in rows: ws.append(row)
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width = max(12, len(str(col[0].value or "")) + 4)
                wb.save(filepath); return True
            except ImportError: return False

        def _escribir_csv(filepath, rows):
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f); writer.writerow(headers); writer.writerows(rows)
            return True

        def _escribir_pdf(filepath, rows):
            try:
                from reportlab.lib.pagesizes import landscape, A4
                from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
                from reportlab.lib.styles import getSampleStyleSheet
                from reportlab.lib import colors
                from reportlab.lib.units import mm

                page_w, _ = landscape(A4)
                margin = 10 * mm
                usable_w = page_w - 2 * margin

                styles = getSampleStyleSheet()
                cell_style = styles["Normal"].clone("cell")
                cell_style.fontSize = 6; cell_style.leading = 8; cell_style.wordWrap = "CJK"
                hdr_style = styles["Normal"].clone("hdr")
                hdr_style.fontSize = 6; hdr_style.leading = 8
                hdr_style.textColor = colors.white; hdr_style.wordWrap = "CJK"

                _PESOS = {
                    "Estudio": 8, "Fecha": 5, "Rodal": 3, "Sub-Rodal": 3,
                    "Sitio Plano": 4, "Sitio GPS": 4, "Coordenada X": 6, "Coordenada Y": 6,
                    "Altura": 3, "Paraje": 5, "Erosión": 4, "Exposición": 4,
                    "Pendiente (°)": 4, "Vegetación": 4, "GPS Utilizado": 6, "Responsable": 5,
                    "Especie": 6, "Nombre Común Región": 7, "Nombre científico botánico": 7,
                    "Orden": 5, "Familia": 5, "Género": 4,
                    "Nombre científico GBIF": 7,
                    "UICN": 3, "CITES": 3, "NOM-059-SEMARNAT-2010": 6,
                }
                total_peso = sum(_PESOS.get(h, 4) for h in headers)
                col_widths = [usable_w * _PESOS.get(h, 4) / total_peso for h in headers]

                hdr_row = [Paragraph(str(h), hdr_style) for h in headers]
                data_rows = [[Paragraph(str(v), cell_style) for v in r] for r in rows]

                doc = SimpleDocTemplate(
                    filepath, pagesize=landscape(A4),
                    leftMargin=margin, rightMargin=margin,
                    topMargin=margin, bottomMargin=margin,
                )
                t = Table([hdr_row] + data_rows, colWidths=col_widths, repeatRows=1)
                t.setStyle(TableStyle([
                    ("BACKGROUND",    (0, 0), (-1, 0),  colors.HexColor("#1a5c3a")),
                    ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.white, colors.HexColor("#d8f6d9")]),
                    ("GRID",          (0, 0), (-1, -1), 0.3, colors.grey),
                    ("VALIGN",        (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING",   (0, 0), (-1, -1), 2),
                    ("RIGHTPADDING",  (0, 0), (-1, -1), 2),
                    ("TOPPADDING",    (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]))
                doc.build([t]); return True
            except ImportError: return False

        writers = {"xlsx": _escribir_excel, "csv": _escribir_csv, "pdf": _escribir_pdf}
        ok = writers[fmt](ruta, rows_data)
        if ok:
            QMessageBox.information(self, "Exportación completa",
                f"Archivo generado en:\n{os.path.dirname(ruta)}\n\n• {os.path.basename(ruta)}")
        else:
            QMessageBox.warning(self, "Error de exportación",
                "No se pudo exportar. Verifica que tengas instalado:\n• openpyxl (para Excel)\n• reportlab (para PDF)")

    def cargar_datos(self, estudio_id=None, estudio_nombre=None):
        """Lanza la carga de flora en un hilo de fondo para no bloquear la UI."""
        if estudio_id is not None:
            self.estudio_id = estudio_id
        if estudio_nombre is not None:
            self._estudio_nombre = estudio_nombre
        if self.estudio_id is None:
            return
        if self._estudio_nombre:
            self.titulo.setText(f"🌿 Base de Datos - Flora Asociada - Estudio Tecnico {self._estudio_nombre}")

        # Evitar lanzar dos cargas simultáneas
        if self._carga_worker and self._carga_worker.isRunning():
            return

        self.barra_progreso.setVisible(True)

        self._carga_worker = _CargaWorker(self.estudio_id, parent=self)
        self._carga_worker.terminado.connect(self._on_carga_terminada)
        self._carga_worker.error.connect(self._on_carga_error)
        self._carga_worker.start()

    def _on_carga_error(self, mensaje):
        self.barra_progreso.setVisible(False)
        QMessageBox.warning(self, "Error", f"No se pudo cargar los datos:\n{mensaje}")

    def _on_carga_terminada(self, datos):
        """Recibe los datos del worker y puebla la tabla en el hilo principal."""
        self.barra_progreso.setVisible(False)
        datos = self._autocompletar_nom059_en_datos(datos)
        self._datos_completos = datos
        self._flora_id_activa = None
        self.panel_edicion.setVisible(False)

        if not datos:
            self.tabla_flora.setColumnCount(0)
            self.tabla_flora.setRowCount(0)
            return

        # Definir headers fijos
        headers = [
            "Fecha", "Rodal", "Sub-Rodal", "Sitio Plano", "Sitio GPS",
            "Coordenada X", "Coordenada Y", "Altura", "Paraje", "Erosión", "Exposición",
            "Pendiente (°)", "Vegetación", "GPS Utilizado", "Responsable",
            "Especie", "Nombre Común Región", "Nombre científico botánico",
            "Orden", "Familia", "Género",
            "Nombre científico GBIF",
            "UICN", "CITES", "NOM-059-SEMARNAT-2010",
        ]

        _COL_GBIF  = {"Nombre científico GBIF", "Orden", "Familia", "Género"}
        _COL_NORMA = {"UICN", "CITES", "NOM-059-SEMARNAT-2010"}

        # Configurar columnas — ResizeToContents solo al final, no en cada setItem
        self.tabla_flora.setColumnCount(len(headers))
        self.tabla_flora.setHorizontalHeaderLabels(headers)
        hh = self.tabla_flora.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)

        for col, h in enumerate(headers):
            item = self.tabla_flora.horizontalHeaderItem(col)
            if item is None:
                item = QTableWidgetItem(h)
                self.tabla_flora.setHorizontalHeaderItem(col, item)
            if h in _COL_GBIF:
                item.setBackground(QColor("#d6eaf8"))
            elif h in _COL_NORMA:
                item.setBackground(QColor("#d5f5e3"))

        # Poblar filtros
        self._poblar_filtros(datos)

        self._datos_visibles = list(datos)

        # Llenar tabla de una sola vez con updates desactivados
        self.tabla_flora.setUpdatesEnabled(False)
        self.tabla_flora.setRowCount(len(self._datos_visibles))

        for row, registro in enumerate(self._datos_visibles):
            valores = [
                _limpiar_fecha(str(registro[3] or "-")), registro[4] or "-",
                registro[5] or "-", registro[6] or "-", registro[7] or "-",
                registro[8] or "-", registro[9] or "-", registro[10] or "-",
                registro[11] or "-", registro[12] or "-", registro[13] or "-",
                registro[14] or "-", registro[15] or "-", registro[16] or "-",
                registro[17] or "-",
                registro[18] or "-", registro[19] or "-", registro[20] or "-",
                (registro[27] or "-") if len(registro) > 27 else "-",
                registro[22] or "-",
                (registro[28] or "-") if len(registro) > 28 else "-",
                (registro[26] or "-") if len(registro) > 26 else "-",
                registro[24] or "-", registro[25] or "-", registro[23] or "-",
            ]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla_flora.setItem(row, col, item)

        # Indicadores visuales de propagación
        if self._ids_recien_actualizados or self._ids_conflicto:
            verde    = QColor("#d4edda")
            amarillo = QColor("#fff3cd")
            for row, registro in enumerate(self._datos_visibles):
                flora_id = registro[0]
                if flora_id in self._ids_conflicto:
                    color = amarillo
                elif flora_id in self._ids_recien_actualizados:
                    color = verde
                else:
                    continue
                for col in range(self.tabla_flora.columnCount()):
                    item = self.tabla_flora.item(row, col)
                    if item:
                        item.setBackground(color)

        self.tabla_flora.setUpdatesEnabled(True)
        # Ajustar anchos UNA sola vez al final
        self.tabla_flora.resizeColumnsToContents()
        self.tabla_flora.viewport().update()

        self._actualizar_badges()

