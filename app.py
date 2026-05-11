import os
import sys
import logging

# Directorio base: junto al exe cuando empaquetado, junto a este archivo en desarrollo
_BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))

os.environ["QT_LOGGING_RULES"] = "*.debug=false;qt.webengine*=false;qt.gui.fonts=false"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-logging --log-level=3")
os.makedirs(os.path.join(_BASE, "data"), exist_ok=True)
logging.basicConfig(
    filename=os.path.join(_BASE, "data", "sistema_forestal.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from database import (
    crear_backup_manual,
    eliminar_estudio,
    listar_backups,
    listar_estudios,
    obtener_estudio_por_id,
    restaurar_backup,
)
from historial import gestor
from vistas.base_datos_especies import PantallaBaseDatosEspecies
from vistas.base_datos_flora import PantallaBaseDatosFlora
from vistas.calculadora_muestreo import PantallaCalculadoraMuestreo
from vistas.captura_datos import PantallaCapturaDatos
from vistas.estadisticas_sitios import PantallaEstadisticasSitios
from vistas.existencias_individuos import PantallaExistencias
from vistas.informacion_estudio import PantallaInformacionBasica
from vistas.inicio import PantallaInicio
from vistas.nuevo_estudio import PantallaNuevoEstudio


class App(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Sistema Forestal ETFNM")
        self.ultimo_estudio = None

        main_layout = QHBoxLayout(self)

        sidebar = QVBoxLayout()

        titulo = QLabel("🌲 Sistema Forestal")
        titulo.setStyleSheet("""
            font-size: 18px;
            font-weight: bold;
            color: white;
            padding: 8px 4px 4px 4px;
            letter-spacing: 1px;
        """)
        sidebar.addWidget(titulo)

        subtitulo = QLabel("ETFNM — Inventario Forestal")
        subtitulo.setStyleSheet("font-size: 10px; color: #a0c4b8; padding-bottom: 4px;")
        sidebar.addWidget(subtitulo)

        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #3d566e; margin: 4px 0px;")
        sidebar.addWidget(sep)
        sidebar.addSpacing(6)

        self.btn_inicio = QPushButton("🏠  Inicio")
        self.btn_inicio.clicked.connect(lambda: self.cambiar_vista("inicio"))
        sidebar.addWidget(self.btn_inicio)
        sidebar.addSpacing(15)

        self.btn_archivo = QToolButton()
        self.btn_archivo.setText("📁  ARCHIVO  [+]")
        self.btn_archivo.setCheckable(True)
        self.btn_archivo.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.btn_archivo.clicked.connect(self.toggle_archivo)
        sidebar.addWidget(self.btn_archivo)

        self.archivo_container = QWidget()
        archivo_layout = QVBoxLayout(self.archivo_container)
        archivo_layout.setContentsMargins(20, 0, 0, 0)

        self.btn_nuevo = QPushButton("📄  Nuevo estudio")
        self.btn_nuevo.clicked.connect(lambda: self.cambiar_vista("nuevo_estudio"))
        archivo_layout.addWidget(self.btn_nuevo)

        self.btn_abrir = QPushButton("📂  Abrir estudio")
        self.btn_abrir.clicked.connect(self.abrir_estudio)
        archivo_layout.addWidget(self.btn_abrir)

        self.btn_eliminar = QPushButton("🗑️  Eliminar estudio")
        self.btn_eliminar.setEnabled(False)
        self.btn_eliminar.clicked.connect(self.eliminar_estudio_actual)
        archivo_layout.addWidget(self.btn_eliminar)

        self.btn_backup = QPushButton("Backup: crear copia")
        self.btn_backup.clicked.connect(self.crear_backup_manual)
        archivo_layout.addWidget(self.btn_backup)

        self.btn_restaurar = QPushButton("Backup: restaurar copia")
        self.btn_restaurar.clicked.connect(self.restaurar_backup)
        archivo_layout.addWidget(self.btn_restaurar)

        self.archivo_container.setVisible(False)
        sidebar.addWidget(self.archivo_container)

        self.btn_info = QPushButton("📋  Información del estudio")
        self.btn_info.setEnabled(False)
        self.btn_info.clicked.connect(lambda: self.cambiar_vista("info"))
        sidebar.addWidget(self.btn_info)

        self.btn_estadisticas = QPushButton("📊  Resumen diario de Sitios")
        self.btn_estadisticas.setEnabled(False)
        self.btn_estadisticas.clicked.connect(lambda: self.cambiar_vista("estadisticas"))
        sidebar.addWidget(self.btn_estadisticas)
        sidebar.addSpacing(20)

        sep2 = QLabel()
        sep2.setFixedHeight(1)
        sep2.setStyleSheet("background-color: #3d566e; margin: 4px 0px;")
        sidebar.addWidget(sep2)

        lbl_trabajo = QLabel("⚙️  TRABAJO")
        lbl_trabajo.setStyleSheet("color: #a0c4b8; font-weight: bold; font-size: 11px; padding-top: 4px;")
        sidebar.addWidget(lbl_trabajo)

        self.btn_captura = QPushButton("📝  Captura de Datos")
        self.btn_captura.clicked.connect(lambda: self.cambiar_vista("captura"))
        sidebar.addWidget(self.btn_captura)

        self.btn_calculadora = QPushButton("🧮  Calculadora de Muestreo")
        self.btn_calculadora.clicked.connect(lambda: self.cambiar_vista("calculadora"))
        sidebar.addWidget(self.btn_calculadora)

        self.btn_existencias = QPushButton("📈  Estimacion de Existencias")
        self.btn_existencias.clicked.connect(lambda: self.cambiar_vista("existencias"))
        sidebar.addWidget(self.btn_existencias)

        self.btn_bd = QToolButton()
        self.btn_bd.setText("🗄️  BASES DE DATOS  [+]")
        self.btn_bd.setCheckable(True)
        self.btn_bd.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.btn_bd.clicked.connect(self.toggle_bd)
        sidebar.addWidget(self.btn_bd)

        self.bd_container = QWidget()
        bd_layout = QVBoxLayout(self.bd_container)
        bd_layout.setContentsMargins(20, 0, 0, 0)

        self.btn_bd_especies = QPushButton("🌲  BD Especies de Interés")
        self.btn_bd_especies.setEnabled(False)
        self.btn_bd_especies.clicked.connect(lambda: self.cambiar_vista("bd_especies"))
        bd_layout.addWidget(self.btn_bd_especies)

        self.btn_bd_flora = QPushButton("🌿  BD Flora Asociada")
        self.btn_bd_flora.setEnabled(False)
        self.btn_bd_flora.clicked.connect(lambda: self.cambiar_vista("bd_flora"))
        bd_layout.addWidget(self.btn_bd_flora)

        self.bd_container.setVisible(False)
        sidebar.addWidget(self.bd_container)

        self.btn_reportes = QPushButton("📑  Reportes")
        self.btn_reportes.setEnabled(False)
        self.btn_reportes.setToolTip("Modulo pendiente de implementar.")
        sidebar.addWidget(self.btn_reportes)

        sidebar.addStretch()

        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        sidebar_widget.setStyleSheet(
            """
            QWidget {
                background-color: #1e2d3d;
            }
            QPushButton {
                text-align: left;
            }
            QToolButton {
                text-align: left;
            }
            """
        )
        sidebar_widget.setContentsMargins(0, 0, 0, 0)
        sidebar.setContentsMargins(14, 14, 14, 14)
        sidebar_widget.setFixedWidth(260)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background-color: white;")

        self.inicio = PantallaInicio(self.cambiar_vista)
        self.nuevo_estudio = PantallaNuevoEstudio(self.cambiar_vista)
        self.info_estudio = PantallaInformacionBasica()
        self.captura = PantallaCapturaDatos()
        self.captura.sitio_guardado.connect(self._on_sitio_guardado)
        self.calculadora = PantallaCalculadoraMuestreo()
        self.existencias = PantallaExistencias()
        self.bd_especies = PantallaBaseDatosEspecies()
        self.bd_flora = PantallaBaseDatosFlora()
        self.estadisticas = PantallaEstadisticasSitios()

        self.stack.addWidget(self.inicio)
        self.stack.addWidget(self.nuevo_estudio)
        self.stack.addWidget(self.info_estudio)
        self.stack.addWidget(self.captura)
        self.stack.addWidget(self.calculadora)
        self.stack.addWidget(self.existencias)
        self.stack.addWidget(self.bd_especies)
        self.stack.addWidget(self.bd_flora)
        self.stack.addWidget(self.estadisticas)

        main_layout.addWidget(sidebar_widget)

        # ── Área derecha: toolbar permanente + stack de vistas
        right_w = QWidget()
        right_w.setStyleSheet("background: white;")
        right_lay = QVBoxLayout(right_w)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)
        right_lay.addWidget(self._crear_toolbar_frame())
        right_lay.addWidget(self.stack)
        main_layout.addWidget(right_w)

        self.stack.setCurrentWidget(self.inicio)
        self.reset_botones()
        self.btn_inicio.setStyleSheet(self.estilo_activo())

        # Conectar gestor de historial al toolbar
        gestor.on_cambio = self.actualizar_barra_historial
        self.actualizar_barra_historial()

    # ── Toolbar permanente ────────────────────────────────────────────────────

    def _crear_toolbar_frame(self) -> QFrame:
        _BTN = (
            "QPushButton { background: transparent; border: 1px solid transparent; "
            "border-radius: 5px; padding: 3px 11px; font-size: 13px; color: #2c3e50; }"
            "QPushButton:hover { background: #dde8f0; border: 1px solid #aed6f1; }"
            "QPushButton:pressed { background: #c5d8e8; }"
            "QPushButton:disabled { color: #b0bec5; }"
        )
        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: #f0f3f7; border-bottom: 1.5px solid #d0d8e4; }"
        )
        frame.setFixedHeight(42)
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(4)

        self._btn_deshacer = QPushButton("◀  Deshacer")
        self._btn_deshacer.setStyleSheet(_BTN)
        self._btn_deshacer.setToolTip("Deshacer último cambio")
        self._btn_deshacer.setEnabled(False)
        self._btn_deshacer.clicked.connect(self._deshacer)
        lay.addWidget(self._btn_deshacer)

        self._btn_rehacer = QPushButton("Rehacer  ▶")
        self._btn_rehacer.setStyleSheet(_BTN)
        self._btn_rehacer.setToolTip("Rehacer cambio deshecho")
        self._btn_rehacer.setEnabled(False)
        self._btn_rehacer.clicked.connect(self._rehacer)
        lay.addWidget(self._btn_rehacer)

        def _sep():
            s = QFrame()
            s.setFrameShape(QFrame.Shape.VLine)
            s.setStyleSheet("QFrame { border: none; background: #c0ccd8; }")
            s.setFixedWidth(1)
            s.setFixedHeight(22)
            return s

        lay.addWidget(_sep())

        self._btn_backup_toolbar = QPushButton("💾  Guardar copia")
        self._btn_backup_toolbar.setStyleSheet(_BTN)
        self._btn_backup_toolbar.setToolTip("Crear un backup manual ahora")
        self._btn_backup_toolbar.clicked.connect(self.crear_backup_manual)
        lay.addWidget(self._btn_backup_toolbar)

        lay.addWidget(_sep())

        self._btn_historial = QPushButton("📋  Historial")
        self._btn_historial.setStyleSheet(_BTN)
        self._btn_historial.setToolTip("Ver y restaurar estados anteriores del estudio")
        self._btn_historial.setEnabled(False)
        self._btn_historial.clicked.connect(self._mostrar_historial)
        lay.addWidget(self._btn_historial)

        lay.addStretch()

        self._lbl_estudio_barra = QLabel("Sin estudio abierto")
        self._lbl_estudio_barra.setStyleSheet(
            "color: #5d7082; font-size: 11px; font-style: italic;"
        )
        lay.addWidget(self._lbl_estudio_barra)

        return frame

    def actualizar_barra_historial(self):
        """Actualiza el estado de los botones del toolbar según el estudio activo."""
        eid = self.ultimo_estudio.get("id_estudio") if self.ultimo_estudio else None
        puede_des = eid is not None and gestor.puede_deshacer(eid)
        puede_re = eid is not None and gestor.puede_rehacer(eid)

        self._btn_deshacer.setEnabled(puede_des)
        self._btn_rehacer.setEnabled(puede_re)

        n_des = gestor.n_deshacer(eid) if eid else 0
        n_re  = gestor.n_rehacer(eid)  if eid else 0
        self._btn_deshacer.setToolTip(
            f"Deshacer  ({n_des} paso{'s' if n_des != 1 else ''} disponibles)"
        )
        self._btn_rehacer.setToolTip(
            f"Rehacer  ({n_re} paso{'s' if n_re != 1 else ''} disponibles)"
        )
        self._btn_historial.setEnabled(eid is not None)

        if self.ultimo_estudio:
            nombre = self.ultimo_estudio.get("nombre", "")
            self._lbl_estudio_barra.setText(f"🗂  {nombre}")
        else:
            self._lbl_estudio_barra.setText("Sin estudio abierto")

    def _deshacer(self):
        if not self.ultimo_estudio:
            return
        eid = self.ultimo_estudio["id_estudio"]
        desc = gestor.deshacer(eid)
        if desc:
            self._refrescar_vista_actual()

    def _rehacer(self):
        if not self.ultimo_estudio:
            return
        eid = self.ultimo_estudio["id_estudio"]
        desc = gestor.rehacer(eid)
        if desc:
            self._refrescar_vista_actual()

    def _refrescar_vista_actual(self):
        """Recarga los datos de la vista activa después de un undo/redo."""
        if not self.ultimo_estudio:
            return
        eid = self.ultimo_estudio["id_estudio"]
        w = self.stack.currentWidget()
        if w is self.bd_especies:
            self.bd_especies.actualizar_datos()
        elif w is self.bd_flora:
            self.bd_flora.actualizar_datos()
        elif w is self.captura:
            self.captura.set_estudio(
                eid,
                self.ultimo_estudio.get("nombre"),
                self.ultimo_estudio,
            )
        elif w is self.estadisticas:
            self.estadisticas.cargar_datos()
        elif w is self.info_estudio:
            self.info_estudio.cargar_datos(self.ultimo_estudio)

    def _mostrar_historial(self):
        """Abre el diálogo de historial de cambios para el estudio actual."""
        if not self.ultimo_estudio:
            return
        eid = self.ultimo_estudio["id_estudio"]
        entradas = gestor.obtener_historial_log(eid)

        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem,
            QDialogButtonBox, QHeaderView, QLabel as _QL,
        )
        from PyQt6.QtCore import Qt as _Qt

        dlg = QDialog(self)
        dlg.setWindowTitle("📋  Historial de cambios")
        dlg.setMinimumWidth(620)
        dlg.setMinimumHeight(400)
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)

        lbl = _QL(
            "Cada fila es un estado anterior del estudio. "
            "Selecciona uno y pulsa «Restaurar» para volver a ese punto."
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size:11px; color:#5d7082; font-style:italic;")
        v.addWidget(lbl)

        if not entradas:
            lbl_vacio = _QL("No hay entradas en el historial aún.")
            lbl_vacio.setStyleSheet("font-size:13px; color:#7f8c8d; padding:20px;")
            lbl_vacio.setAlignment(_Qt.AlignmentFlag.AlignCenter)
            v.addWidget(lbl_vacio)
        else:
            tbl = QTableWidget(len(entradas), 2)
            tbl.setHorizontalHeaderLabels(["Fecha y hora", "Descripción"])
            tbl.horizontalHeader().setSectionResizeMode(
                0, QHeaderView.ResizeMode.ResizeToContents
            )
            tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            tbl.verticalHeader().setVisible(False)
            tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            tbl.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
            tbl.setAlternatingRowColors(True)
            tbl.setStyleSheet(
                "QTableWidget { border: 1px solid #d0d8e4; border-radius: 6px; }"
                "QTableWidget::item { padding: 4px 8px; }"
                "QTableWidget::item:selected { background: #1abc9c; color: white; }"
            )
            for i, (hid, ts, desc) in enumerate(entradas):
                ts_item = QTableWidgetItem(ts or "")
                desc_item = QTableWidgetItem(desc or "")
                ts_item.setData(_Qt.ItemDataRole.UserRole, hid)
                tbl.setItem(i, 0, ts_item)
                tbl.setItem(i, 1, desc_item)
            tbl.selectRow(0)
            v.addWidget(tbl)

        btns = QDialogButtonBox()
        btn_restaurar = btns.addButton(
            "↩  Restaurar este estado", QDialogButtonBox.ButtonRole.ActionRole
        )
        btn_cerrar = btns.addButton("Cerrar", QDialogButtonBox.ButtonRole.RejectRole)
        btn_restaurar.setStyleSheet(
            "QPushButton { background:#27ae60; color:white; border-radius:7px; "
            "padding:6px 14px; font-weight:bold; }"
            "QPushButton:hover { background:#1e8449; }"
        )
        btn_restaurar.setEnabled(bool(entradas))

        def _restaurar():
            row = tbl.currentRow()
            if row < 0:
                QMessageBox.warning(
                    dlg, "Selección vacía",
                    "Selecciona una entrada del historial primero."
                )
                return
            hid = tbl.item(row, 0).data(_Qt.ItemDataRole.UserRole)
            ts_txt = tbl.item(row, 0).text()
            desc_txt = tbl.item(row, 1).text()
            confirm = QMessageBox.question(
                dlg, "Confirmar restauración",
                f"¿Restaurar el estudio al estado del:\n"
                f"  {ts_txt}\n  {desc_txt}\n\n"
                "El estado actual quedará disponible como nuevo paso de Deshacer.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return
            if gestor.restaurar_desde_log(eid, hid):
                QMessageBox.information(dlg, "Restaurado", "Estado restaurado correctamente.")
                dlg.accept()
                self._refrescar_vista_actual()
                self.actualizar_barra_historial()
            else:
                QMessageBox.warning(dlg, "Error", "No se pudo restaurar el estado.")

        btn_restaurar.clicked.connect(_restaurar)
        btns.rejected.connect(dlg.reject)
        v.addWidget(btns)
        dlg.exec()

    def toggle_archivo(self):
        visible = self.archivo_container.isVisible()
        self.archivo_container.setVisible(not visible)
        self.btn_archivo.setText("📁  ARCHIVO  [-]" if not visible else "📁  ARCHIVO  [+]")

    def toggle_bd(self):
        visible = self.bd_container.isVisible()
        self.bd_container.setVisible(not visible)
        self.btn_bd.setText("🗄️  BASES DE DATOS  [-]" if not visible else "🗄️  BASES DE DATOS  [+]")

    def estilo_normal(self):
        return """
            QPushButton {
                background-color: #263d54;
                color: #cde8e0;
                border-radius: 8px;
                padding: 9px 8px;
                text-align: left;
                border: 1.5px solid transparent;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #2e4f6a;
                border: 1.5px solid #1abc9c;
                color: white;
            }
            QPushButton:pressed {
                background-color: #1e2d3d;
            }
            QPushButton:disabled {
                color: #556677;
                background-color: #243040;
                border: 1.5px solid transparent;
            }
        """

    def estilo_activo(self):
        return """
            QPushButton {
                background-color: #1abc9c;
                color: white;
                border-radius: 8px;
                padding: 9px 8px;
                font-weight: bold;
                text-align: left;
                border: 1.5px solid #16a085;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #16a085;
                border: 1.5px solid #e0e0e0;
            }
            QPushButton:pressed {
                background-color: #148f77;
            }
        """

    def estilo_padre_activo(self):
        return """
            QToolButton {
                color: #1abc9c;
                font-weight: bold;
            }
            QToolButton:hover {
                color: #16a085;
                border: 1px solid #1abc9c;
            }
        """

    def reset_botones(self):
        for btn in [
            self.btn_inicio,
            self.btn_nuevo,
            self.btn_abrir,
            self.btn_backup,
            self.btn_restaurar,
            self.btn_info,
            self.btn_captura,
            self.btn_calculadora,
            self.btn_existencias,
            self.btn_bd_especies,
            self.btn_bd_flora,
            self.btn_estadisticas,
            self.btn_reportes,
        ]:
            btn.setStyleSheet(self.estilo_normal())

        self.btn_archivo.setStyleSheet("color: white;")
        self.btn_bd.setStyleSheet("color: white;")

    def habilitar_vistas_estudio(self, habilitar):
        self.btn_info.setEnabled(habilitar)
        self.btn_eliminar.setEnabled(habilitar)
        self.btn_bd_especies.setEnabled(habilitar)
        self.btn_bd_flora.setEnabled(habilitar)
        self.btn_estadisticas.setEnabled(habilitar)

    def crear_backup_manual(self):
        try:
            ruta = crear_backup_manual("manual")
        except Exception as e:
            QMessageBox.warning(self, "Backup", f"No se pudo crear el backup:\n{e}")
            return

        if not ruta:
            QMessageBox.information(self, "Backup", "Todavia no hay una base de datos para respaldar.")
            return

        QMessageBox.information(
            self,
            "Backup",
            f"Backup creado correctamente:\n{os.path.basename(ruta)}",
        )

    def restaurar_backup(self):
        backups = listar_backups()
        if not backups:
            QMessageBox.information(self, "Restaurar backup", "No hay backups guardados.")
            return

        opciones = [
            f"{backup['fecha'].strftime('%Y-%m-%d %H:%M:%S')} - {backup['nombre']}"
            for backup in backups
        ]
        opcion, ok = QInputDialog.getItem(
            self,
            "Restaurar backup",
            "Selecciona el punto al que deseas regresar:",
            opciones,
            0,
            False,
        )
        if not ok or not opcion:
            return

        indice = opciones.index(opcion)
        backup = backups[indice]
        confirm = QMessageBox.question(
            self,
            "Restaurar backup",
            "Se reemplazara la base de datos actual por el backup seleccionado.\n\n"
            "Antes de restaurar se creara otro backup del estado actual.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            restaurar_backup(backup["ruta"])
        except Exception as e:
            QMessageBox.warning(self, "Restaurar backup", f"No se pudo restaurar el backup:\n{e}")
            return

        self.ultimo_estudio = None
        self.habilitar_vistas_estudio(False)
        self.cambiar_vista("inicio")
        QMessageBox.information(
            self,
            "Restaurar backup",
            "Backup restaurado correctamente. Vuelve a abrir el estudio que deseas usar.",
        )
        self.actualizar_barra_historial()

    def eliminar_estudio_actual(self):
        if not self.ultimo_estudio or not self.ultimo_estudio.get("id_estudio"):
            return

        confirm = QMessageBox.question(
            self,
            "Eliminar estudio",
            "¿Seguro que deseas eliminar este estudio?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            eliminar_estudio(self.ultimo_estudio["id_estudio"])
            QMessageBox.information(self, "Eliminar estudio", "Estudio eliminado correctamente.")
        except Exception as e:
            QMessageBox.warning(self, "Eliminar estudio", f"No se pudo eliminar el estudio:\n{e}")
            return

        self.ultimo_estudio = None
        self.habilitar_vistas_estudio(False)
        self.cambiar_vista("inicio")
        self.actualizar_barra_historial()

    def abrir_estudio(self):
        estudios = listar_estudios()
        if not estudios:
            QMessageBox.information(self, "Abrir estudio", "No hay estudios guardados.")
            return

        opciones = [
            f"{e['nombre']}  |  ID {e['id_estudio']}  |  {e.get('superficie') or 0} ha"
            for e in estudios
        ]
        dlg = QInputDialog(self)
        dlg.setWindowTitle("Abrir estudio")
        dlg.setLabelText("Seleccione un estudio:")
        dlg.setComboBoxItems(opciones)
        dlg.setComboBoxEditable(False)
        dlg.setStyleSheet(
            "QWidget { background: white; color: #2c3e50; }"
            "QLabel { color: #2c3e50; font-size: 13px; }"
            "QComboBox { color: #2c3e50; background: white; border: 1px solid #bdc3c7;"
            "  border-radius: 5px; padding: 4px 8px; }"
            "QComboBox QAbstractItemView { color: #2c3e50; background: white;"
            "  selection-background-color: #3498db; selection-color: white; }"
            "QPushButton { background: #3498db; color: white; border-radius: 6px;"
            "  padding: 6px 16px; font-weight: bold; border: none; }"
            "QPushButton:hover { background: #2980b9; }"
        )
        ok = dlg.exec()
        opcion = dlg.textValue()
        if not ok or not opcion:
            return

        try:
            estudio_id = estudios[opciones.index(opcion)]["id_estudio"]
        except (ValueError, IndexError):
            return
        estudio = obtener_estudio_por_id(estudio_id)
        if not estudio:
            QMessageBox.warning(self, "Abrir estudio", "No se pudo cargar el estudio seleccionado.")
            return

        self.ultimo_estudio = estudio
        self.habilitar_vistas_estudio(True)
        self.cambiar_vista("info")
        self.actualizar_barra_historial()

    def cambiar_vista(self, nombre, datos=None):
        self.reset_botones()

        if nombre == "inicio":
            self.stack.setCurrentWidget(self.inicio)
            self.btn_inicio.setStyleSheet(self.estilo_activo())
            return

        if nombre == "nuevo_estudio":
            self.stack.setCurrentWidget(self.nuevo_estudio)
            self.btn_nuevo.setStyleSheet(self.estilo_activo())
            self.btn_archivo.setStyleSheet(self.estilo_padre_activo())
            self.archivo_container.setVisible(True)
            self.btn_archivo.setText("📁  ARCHIVO  [-]")
            return

        if nombre == "info":
            if datos:
                self.ultimo_estudio = datos
                self.habilitar_vistas_estudio(True)

            if self.ultimo_estudio:
                self.info_estudio.cargar_datos(self.ultimo_estudio)

            self.stack.setCurrentWidget(self.info_estudio)
            self.btn_info.setStyleSheet(self.estilo_activo())
            return

        if nombre == "captura":
            if not self.ultimo_estudio:
                QMessageBox.warning(
                    self,
                    "Estudio requerido",
                    "Debe abrir un estudio antes de capturar datos.",
                )
                return
            self.captura.set_estudio(
                    self.ultimo_estudio.get("id_estudio"),
                    self.ultimo_estudio.get("nombre"),
                    self.ultimo_estudio,
                )
            self.stack.setCurrentWidget(self.captura)
            self.btn_captura.setStyleSheet(self.estilo_activo())
            return

        if nombre == "calculadora":
            if self.ultimo_estudio:
                self.calculadora.set_estudio(self.ultimo_estudio)
            self.stack.setCurrentWidget(self.calculadora)
            self.btn_calculadora.setStyleSheet(self.estilo_activo())
            return

        if nombre == "existencias":
            if self.ultimo_estudio:
                self.existencias.set_estudio(self.ultimo_estudio)
            self.stack.setCurrentWidget(self.existencias)
            self.btn_existencias.setStyleSheet(self.estilo_activo())
            return

        if nombre == "bd_especies":
            if not self.ultimo_estudio:
                QMessageBox.warning(
                    self,
                    "Estudio requerido",
                    "Debe abrir un estudio para ver la base de datos de especies.",
                )
                return

            self.bd_especies.cargar_datos(
                self.ultimo_estudio.get("id_estudio"),
                self.ultimo_estudio.get("nombre"),
            )
            self.stack.setCurrentWidget(self.bd_especies)
            self.btn_bd_especies.setStyleSheet(self.estilo_activo())
            self.btn_bd.setStyleSheet(self.estilo_padre_activo())
            self.bd_container.setVisible(True)
            self.btn_bd.setText("🗄️  BASES DE DATOS  [-]")
            return

        if nombre == "bd_flora":
            if not self.ultimo_estudio:
                QMessageBox.warning(
                    self,
                    "Estudio requerido",
                    "Debe abrir un estudio para ver la base de datos de flora.",
                )
                return

            self.bd_flora.cargar_datos(
                self.ultimo_estudio.get("id_estudio"),
                self.ultimo_estudio.get("nombre"),
            )
            self.stack.setCurrentWidget(self.bd_flora)
            self.btn_bd_flora.setStyleSheet(self.estilo_activo())
            self.btn_bd.setStyleSheet(self.estilo_padre_activo())
            self.bd_container.setVisible(True)
            self.btn_bd.setText("🗄️  BASES DE DATOS  [-]")
            return

        if nombre == "estadisticas":
            if not self.ultimo_estudio:
                QMessageBox.warning(
                    self,
                    "Estudio requerido",
                    "Debe abrir un estudio para ver el resumen diario.",
                )
                return

            self.estadisticas.set_estudio(self.ultimo_estudio.get("id_estudio"))
            self.estadisticas.cargar_datos()
            self.stack.setCurrentWidget(self.estadisticas)
            self.btn_estadisticas.setStyleSheet(self.estilo_activo())

    def _on_sitio_guardado(self):
        """Actualiza el mapa de Resumen diario si está visible."""
        if self.stack.currentWidget() is self.estadisticas:
            self.estadisticas.cargar_datos()


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # ── Verificar integridad de la base de datos antes de cargar la UI ──
    from database import verificar_bd
    ok, error_msg = verificar_bd()
    if not ok:
        QMessageBox.critical(
            None,
            "Error de base de datos",
            f"No se pudo inicializar la base de datos.\n\n{error_msg}\n\n"
            "Verifique que la carpeta 'data/' sea accesible y el archivo no esté dañado.\n"
            "El programa se cerrará."
        )
        sys.exit(1)

    app.setStyleSheet("""
        QLineEdit {
            color: black;
            background-color: white;
        }
        QComboBox {
            color: black;
            background-color: white;
        }
        QSpinBox {
            color: black;
            background-color: white;
        }
        QPushButton {
            font-family: 'Segoe UI', Arial, sans-serif;
        }
        QPushButton:hover {
            border: 1.5px solid rgba(26,188,156,0.7);
            background-color: rgba(26,188,156,0.12);
        }
        QPushButton:pressed {
            background-color: rgba(26,188,156,0.25);
        }
        QToolButton {
            font-family: 'Segoe UI', Arial, sans-serif;
            color: #a0c8b8;
            font-weight: bold;
            font-size: 12px;
            background: transparent;
            border: none;
            padding: 6px 4px;
            text-align: left;
        }
        QToolButton:hover {
            border: 1.5px solid rgba(26,188,156,0.5);
            background-color: rgba(255,255,255,0.08);
            border-radius: 6px;
            color: white;
        }
        QToolButton:pressed {
            background-color: rgba(255,255,255,0.15);
        }
        QScrollBar:vertical {
            background: #1e2d3d;
            width: 8px;
            border-radius: 4px;
        }
        QScrollBar::handle:vertical {
            background: #1abc9c;
            border-radius: 4px;
            min-height: 20px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }
    """)
    ventana = App()
    ventana.showMaximized()
    sys.exit(app.exec())
