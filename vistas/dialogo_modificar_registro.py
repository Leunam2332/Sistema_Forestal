from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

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

from database import actualizar_captura_fila, actualizar_datos_generales_sitio, eliminar_captura_completa, eliminar_fila_especie, obtener_capturas_filtradas


class DialogoModificarRegistro(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modificar Registro")
        self.resize(1400, 700)
        self.estudio_id = getattr(parent, "estudio_id", None)
        self.registro_seleccionado = None
        self._resultados = []

        layout = QVBoxLayout(self)

        busqueda_layout = QHBoxLayout()
        busqueda_layout.setSpacing(10)

        busqueda_layout.addWidget(QLabel("Fecha:"))
        self.input_fecha = QLineEdit()
        self.input_fecha.setPlaceholderText("Ej. 2026-04")
        busqueda_layout.addWidget(self.input_fecha)

        busqueda_layout.addWidget(QLabel("Rodal:"))
        self.input_rodal = QLineEdit()
        self.input_rodal.setPlaceholderText("Ej. Rodal 1")
        busqueda_layout.addWidget(self.input_rodal)

        busqueda_layout.addWidget(QLabel("Sitio Plano:"))
        self.input_sitio_plano = QLineEdit()
        self.input_sitio_plano.setPlaceholderText("Ej. 025")
        busqueda_layout.addWidget(self.input_sitio_plano)

        busqueda_layout.addWidget(QLabel("Nombre Común:"))
        self.input_nombre_comun = QLineEdit()
        self.input_nombre_comun.setPlaceholderText("Ej. Pino")
        busqueda_layout.addWidget(self.input_nombre_comun)

        busqueda_layout.addWidget(QLabel("Responsable:"))
        self.input_responsable = QLineEdit()
        self.input_responsable.setPlaceholderText("Ej. Juan")
        busqueda_layout.addWidget(self.input_responsable)

        btn_buscar = QPushButton("Buscar")
        btn_buscar.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:8px;")
        btn_buscar.clicked.connect(self.buscar_registros)
        busqueda_layout.addWidget(btn_buscar)

        layout.addLayout(busqueda_layout)

        self.tabla_resultados = QTableWidget()
        self.tabla_resultados.setColumnCount(10)
        self.tabla_resultados.setHorizontalHeaderLabels([
            "Captura ID", "Fila ID", "Fecha", "Rodal", "Sitio Plano",
            "Nombre Común", "Nombre Científico", "Responsable", "Altura", "Estado"
        ])
        self.tabla_resultados.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_resultados.verticalHeader().setVisible(False)
        self.tabla_resultados.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_resultados.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tabla_resultados.itemSelectionChanged.connect(self.al_seleccionar_registro)
        layout.addWidget(self.tabla_resultados)

        edicion_layout = QVBoxLayout()
        lbl_edicion = QLabel("Datos del Registro Activo:")
        lbl_edicion.setStyleSheet("font-weight:bold;")
        edicion_layout.addWidget(lbl_edicion)

        datos_layout = QHBoxLayout()
        datos_layout.addWidget(QLabel("Nombre Común:"))
        self.edit_nombre_comun = QLineEdit()
        self.edit_nombre_comun.setReadOnly(True)
        datos_layout.addWidget(self.edit_nombre_comun)

        datos_layout.addWidget(QLabel("Nombre Científico:"))
        self.edit_nombre_cientifico = QLineEdit()
        self.edit_nombre_cientifico.setReadOnly(True)
        datos_layout.addWidget(self.edit_nombre_cientifico)

        datos_layout.addWidget(QLabel("Altura:"))
        self.edit_altura = QLineEdit()
        datos_layout.addWidget(self.edit_altura)
        edicion_layout.addLayout(datos_layout)

        datos_layout2 = QHBoxLayout()
        datos_layout2.addWidget(QLabel("Cob. (N-S):"))
        self.edit_cob_ns = QLineEdit()
        datos_layout2.addWidget(self.edit_cob_ns)

        datos_layout2.addWidget(QLabel("Cob. (E-O):"))
        self.edit_cob_eo = QLineEdit()
        datos_layout2.addWidget(self.edit_cob_eo)

        datos_layout2.addWidget(QLabel("Cladodios/Raquetas:"))
        self.edit_cladodios = QLineEdit()
        datos_layout2.addWidget(self.edit_cladodios)

        datos_layout2.addWidget(QLabel("Diámetro Normal:"))
        self.edit_diametro_normal = QLineEdit()
        datos_layout2.addWidget(self.edit_diametro_normal)
        edicion_layout.addLayout(datos_layout2)

        datos_layout3 = QHBoxLayout()
        datos_layout3.addWidget(QLabel("Diámetro Basal:"))
        self.edit_diametro_basal = QLineEdit()
        datos_layout3.addWidget(self.edit_diametro_basal)

        datos_layout3.addWidget(QLabel("Conos/Piñas:"))
        self.edit_conos = QLineEdit()
        datos_layout3.addWidget(self.edit_conos)

        datos_layout3.addWidget(QLabel("% Plaga:"))
        self.edit_plaga = QLineEdit()
        datos_layout3.addWidget(self.edit_plaga)

        datos_layout3.addWidget(QLabel("Estado:"))
        self.edit_estado = QLineEdit()
        datos_layout3.addWidget(self.edit_estado)

        datos_layout3.addWidget(QLabel("Pendiente °:"))
        self.edit_pendiente = QComboBox()
        self.edit_pendiente.setEditable(True)
        self.edit_pendiente.addItems(["-"] + [str(i) for i in range(91)])
        datos_layout3.addWidget(self.edit_pendiente)
        edicion_layout.addLayout(datos_layout3)

        lbl_generales = QLabel("Datos Generales del Sitio  (se aplican a todos los registros del sitio):")
        lbl_generales.setStyleSheet("font-weight:bold; color:#2c3e50; margin-top:6px;")
        edicion_layout.addWidget(lbl_generales)

        datos_layout4 = QHBoxLayout()
        datos_layout4.addWidget(QLabel("Paraje:"))
        self.edit_paraje = QLineEdit()
        datos_layout4.addWidget(self.edit_paraje)

        datos_layout4.addWidget(QLabel("Erosión:"))
        self.edit_erosion = QLineEdit()
        datos_layout4.addWidget(self.edit_erosion)

        datos_layout4.addWidget(QLabel("Exposición:"))
        self.edit_exposicion = QComboBox()
        self.edit_exposicion.setEditable(True)
        self.edit_exposicion.addItems(_EXPOSICION_OPTS)
        datos_layout4.addWidget(self.edit_exposicion)

        datos_layout4.addWidget(QLabel("Vegetación:"))
        self.edit_vegetacion = QLineEdit()
        datos_layout4.addWidget(self.edit_vegetacion)

        datos_layout4.addWidget(QLabel("GPS Utilizado:"))
        self.edit_gps_utilizado = QLineEdit()
        datos_layout4.addWidget(self.edit_gps_utilizado)
        edicion_layout.addLayout(datos_layout4)

        layout.addLayout(edicion_layout)

        botones_layout = QHBoxLayout()
        botones_layout.addStretch()

        btn_eliminar_especie = QPushButton("Eliminar Especie")
        btn_eliminar_especie.setStyleSheet("background-color:#e74c3c; color:white; border-radius:8px; padding:10px;")
        btn_eliminar_especie.clicked.connect(self.eliminar_especie)
        botones_layout.addWidget(btn_eliminar_especie)

        btn_eliminar_sitio = QPushButton("Eliminar Sitio Completo")
        btn_eliminar_sitio.setStyleSheet("background-color:#c0392b; color:white; border-radius:8px; padding:10px;")
        btn_eliminar_sitio.clicked.connect(self.eliminar_sitio_completo)
        botones_layout.addWidget(btn_eliminar_sitio)

        btn_guardar = QPushButton("Guardar Cambios")
        btn_guardar.setStyleSheet("background-color:#2ecc71; color:white; border-radius:8px; padding:10px;")
        btn_guardar.clicked.connect(self.guardar_cambios)
        botones_layout.addWidget(btn_guardar)

        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.setStyleSheet("background-color:#95a5a6; color:white; border-radius:8px; padding:10px;")
        btn_cerrar.clicked.connect(self.close)
        botones_layout.addWidget(btn_cerrar)

        layout.addLayout(botones_layout)

    def buscar_registros(self):
        fecha = self.input_fecha.text().strip() or None
        rodal = self.input_rodal.text().strip() or None
        sitio_plano = self.input_sitio_plano.text().strip() or None
        nombre_comun = self.input_nombre_comun.text().strip() or None
        responsable = self.input_responsable.text().strip() or None

        try:
            resultados = obtener_capturas_filtradas(
                fecha,
                rodal,
                sitio_plano,
                nombre_comun,
                responsable,
                self.estudio_id,
            )
            self.mostrar_resultados(resultados)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error en búsqueda:\n{e}")

    def mostrar_resultados(self, resultados):
        self._resultados = resultados
        self.registro_seleccionado = None
        self.tabla_resultados.clearSelection()
        self.tabla_resultados.setRowCount(len(resultados))

        for row, registro in enumerate(resultados):
            valores = [
                str(registro[0]),
                str(registro[1]) if registro[1] else "-",
                registro[3] or "-",
                registro[4] or "-",
                registro[6] or "-",
                registro[19] or "-",
                registro[20] or "-",
                registro[17] or "-",
                registro[21] or "-",
                registro[25] or "-",
            ]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla_resultados.setItem(row, col, item)

        self.limpiar_formulario_edicion()

    def filas_seleccionadas(self):
        return sorted({index.row() for index in self.tabla_resultados.selectionModel().selectedRows()})

    def registros_seleccionados(self):
        return [self._resultados[row] for row in self.filas_seleccionadas() if row < len(self._resultados)]

    def limpiar_formulario_edicion(self):
        self.edit_nombre_comun.clear()
        self.edit_nombre_cientifico.clear()
        self.edit_altura.clear()
        self.edit_cob_ns.clear()
        self.edit_cob_eo.clear()
        self.edit_cladodios.clear()
        self.edit_diametro_normal.clear()
        self.edit_diametro_basal.clear()
        self.edit_conos.clear()
        self.edit_plaga.clear()
        self.edit_estado.clear()
        self.edit_paraje.clear()
        self.edit_erosion.clear()
        self.edit_pendiente.setCurrentIndex(0)
        self.edit_exposicion.setCurrentIndex(0)
        self.edit_vegetacion.clear()
        self.edit_gps_utilizado.clear()

    def al_seleccionar_registro(self):
        filas = self.filas_seleccionadas()
        if not filas:
            self.registro_seleccionado = None
            self.limpiar_formulario_edicion()
            return

        fila_actual = self.tabla_resultados.currentRow()
        if fila_actual < 0:
            fila_actual = filas[0]

        registro = self._resultados[fila_actual]
        self.registro_seleccionado = {
            "captura_id": int(registro[0]),
            "fila_id": int(registro[1]) if registro[1] is not None else None,
            "numero": registro[18] or "-",
            "nombre_comun": registro[19] or "-",
            "nombre_cientifico": registro[20] or "-",
            "sitio_plano": registro[6] or "",
            "coord_x": registro[8] or "",
            "coord_y": registro[9] or "",
        }

        self.edit_nombre_comun.setText(registro[19] or "-")
        self.edit_nombre_cientifico.setText(registro[20] or "-")
        self.edit_altura.setText(registro[21] or "-")
        self.edit_cob_ns.setText(registro[22] or "-")
        self.edit_cob_eo.setText(registro[23] or "-")
        self.edit_cladodios.setText(registro[25] or "-")
        self.edit_estado.setText(registro[26] or "-")
        self.edit_diametro_normal.setText(registro[27] or "-")
        self.edit_diametro_basal.setText(registro[28] or "-")
        self.edit_conos.setText(registro[29] or "-")
        self.edit_plaga.setText(registro[30] or "-")
        self.edit_paraje.setText(registro[11] or "-")
        self.edit_erosion.setText(registro[12] or "-")
        self.edit_pendiente.setCurrentText(str(registro[14] or "-"))
        self.edit_exposicion.setCurrentText(_normalizar_exposicion(registro[13] or "-"))
        self.edit_vegetacion.setText(registro[15] or "-")
        self.edit_gps_utilizado.setText(registro[16] or "-")

    def guardar_cambios(self):
        if not self.registro_seleccionado or not self.registro_seleccionado.get("fila_id"):
            QMessageBox.warning(self, "Aviso", "Selecciona una fila de especie para modificar.")
            return

        try:
            cob_ns = self.edit_cob_ns.text() or "-"
            cob_eo = self.edit_cob_eo.text() or "-"
            cobertura_promedio = "-"
            if cob_ns not in ("", "-") and cob_eo not in ("", "-"):
                try:
                    cobertura_promedio = str(round((float(cob_ns) + float(cob_eo)) / 2, 1))
                except ValueError:
                    cobertura_promedio = "-"

            datos_fila = {
                "numero": self.registro_seleccionado["numero"],
                "nombre_comun": self.edit_nombre_comun.text(),
                "nombre_cientifico": self.edit_nombre_cientifico.text(),
                "altura_promedio": self.edit_altura.text() or "-",
                "cob_ns": cob_ns,
                "cob_eo": cob_eo,
                "cobertura_promedio": cobertura_promedio,
                "cladodios_raquetas": self.edit_cladodios.text() or "-",
                "estado": self.edit_estado.text() or "-",
                "diametro_normal": self.edit_diametro_normal.text() or "-",
                "diametro_basal": self.edit_diametro_basal.text() or "-",
                "no_conos": self.edit_conos.text() or "-",
                "porcentaje_plaga": self.edit_plaga.text() or "-",
            }

            actualizar_captura_fila(self.registro_seleccionado["fila_id"], datos_fila)

            datos_generales = {
                "paraje": self.edit_paraje.text() or "-",
                "erosion": self.edit_erosion.text() or "-",
                "pendiente": self.edit_pendiente.currentText() or "-",
                "exposicion": self.edit_exposicion.currentText() or "-",
                "vegetacion": self.edit_vegetacion.text() or "-",
                "gps_utilizado": self.edit_gps_utilizado.text() or "-",
            }
            actualizar_datos_generales_sitio(
                self.estudio_id,
                self.registro_seleccionado["sitio_plano"],
                self.registro_seleccionado["coord_x"],
                self.registro_seleccionado["coord_y"],
                datos_generales,
            )

            QMessageBox.information(self, "Éxito", "Registro actualizado correctamente.")
            self.buscar_registros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al guardar:\n{e}")

    def eliminar_especie(self):
        registros = [r for r in self.registros_seleccionados() if r[1] is not None]
        if not registros:
            QMessageBox.warning(self, "Aviso", "Selecciona una o varias filas de especie para eliminar.")
            return

        confirm = QMessageBox.question(
            self,
            "Eliminar especies",
            f"¿Seguro que deseas eliminar {len(registros)} especie(s) seleccionada(s)?\n\nSe creará un backup automático antes del cambio.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            for registro in registros:
                eliminar_fila_especie(registro[1])
            QMessageBox.information(self, "Éxito", "Especies eliminadas correctamente.")
            self.buscar_registros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al eliminar especies:\n{e}")

    def eliminar_sitio_completo(self):
        captura_ids = sorted({registro[0] for registro in self.registros_seleccionados()})
        if not captura_ids:
            QMessageBox.warning(self, "Aviso", "Selecciona una o varias filas para eliminar el sitio.")
            return

        confirm = QMessageBox.question(
            self,
            "Eliminar sitio completo",
            f"¿Seguro que deseas eliminar {len(captura_ids)} sitio(s) completo(s)?\n\nEsto eliminará datos generales, especies y flora asociada.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            for captura_id in captura_ids:
                eliminar_captura_completa(captura_id)
            QMessageBox.information(self, "Éxito", "Sitios eliminados correctamente.")
            self.buscar_registros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al eliminar los sitios:\n{e}")
