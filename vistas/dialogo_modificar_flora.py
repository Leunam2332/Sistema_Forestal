from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
)
from PyQt6.QtCore import Qt
from database import obtener_flora_filtrada, actualizar_flora_asociada


class DialogoModificarFlora(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modificar Flora Asociada")
        self.resize(1400, 700)
        self.estudio_id = getattr(parent, "estudio_id", None)
        self.resultados = []
        self.registro_seleccionado = None

        layout = QVBoxLayout(self)

        # ==================== BÚSQUEDA ====================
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

        busqueda_layout.addWidget(QLabel("Especie/Región:"))
        self.input_especie = QLineEdit()
        self.input_especie.setPlaceholderText("Ej. Quercus")
        busqueda_layout.addWidget(self.input_especie)

        busqueda_layout.addWidget(QLabel("Responsable:"))
        self.input_responsable = QLineEdit()
        self.input_responsable.setPlaceholderText("Ej. Juan")
        busqueda_layout.addWidget(self.input_responsable)

        btn_buscar = QPushButton("🔍 Buscar")
        btn_buscar.setStyleSheet("background-color:#3498db; color:white; border-radius:8px; padding:8px;")
        btn_buscar.clicked.connect(self.buscar_registros)
        busqueda_layout.addWidget(btn_buscar)

        layout.addLayout(busqueda_layout)

        # ==================== TABLA DE RESULTADOS ====================
        self.tabla_resultados = QTableWidget()
        self.tabla_resultados.setColumnCount(10)
        self.tabla_resultados.setHorizontalHeaderLabels([
            "Flora ID", "Captura ID", "Fecha", "Rodal", "Sitio Plano",
            "Especie", "Nombre Común Región", "Nombre Científico", "Familia", "UICN"
        ])
        self.tabla_resultados.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_resultados.verticalHeader().setVisible(False)
        self.tabla_resultados.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_resultados.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabla_resultados.itemSelectionChanged.connect(self.al_seleccionar_registro)
        layout.addWidget(self.tabla_resultados)

        # ==================== FORMULARIO DE EDICIÓN ====================
        edicion_layout = QVBoxLayout()
        lbl_edicion = QLabel("Datos de Flora Seleccionada:")
        lbl_edicion.setStyleSheet("font-weight:bold;")
        edicion_layout.addWidget(lbl_edicion)

        fila1 = QHBoxLayout()
        fila1.addWidget(QLabel("Especie:"))
        self.edit_especie = QLineEdit()
        fila1.addWidget(self.edit_especie)
        fila1.addWidget(QLabel("Nombre Común Región:"))
        self.edit_nombre_comun_region = QLineEdit()
        fila1.addWidget(self.edit_nombre_comun_region)
        edicion_layout.addLayout(fila1)

        fila2 = QHBoxLayout()
        fila2.addWidget(QLabel("Nombre Científico:"))
        self.edit_nombre_cientifico = QLineEdit()
        fila2.addWidget(self.edit_nombre_cientifico)
        edicion_layout.addLayout(fila2)

        fila3 = QHBoxLayout()
        fila3.addWidget(QLabel("Familia:"))
        self.edit_familia = QLineEdit()
        fila3.addWidget(self.edit_familia)
        fila3.addWidget(QLabel("NOM-059:"))
        self.edit_nom_059 = QLineEdit()
        fila3.addWidget(self.edit_nom_059)
        fila3.addWidget(QLabel("UICN:"))
        self.edit_uicn = QLineEdit()
        fila3.addWidget(self.edit_uicn)
        fila3.addWidget(QLabel("CITES:"))
        self.edit_cites = QLineEdit()
        fila3.addWidget(self.edit_cites)
        edicion_layout.addLayout(fila3)

        layout.addLayout(edicion_layout)

        # ==================== BOTONES ====================
        botones_layout = QHBoxLayout()
        botones_layout.addStretch()

        btn_guardar = QPushButton("💾 Guardar Cambios")
        btn_guardar.setStyleSheet("background-color:#2ecc71; color:white; border-radius:8px; padding:10px;")
        btn_guardar.clicked.connect(self.guardar_cambios)
        botones_layout.addWidget(btn_guardar)

        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.setStyleSheet("background-color:#95a5a6; color:white; border-radius:8px; padding:10px;")
        btn_cerrar.clicked.connect(self.close)
        botones_layout.addWidget(btn_cerrar)

        layout.addLayout(botones_layout)

        # Cargar registros del estudio al abrir
        self.buscar_registros()

    def buscar_registros(self):
        fecha = self.input_fecha.text().strip() or None
        rodal = self.input_rodal.text().strip() or None
        sitio_plano = self.input_sitio_plano.text().strip() or None
        especie = self.input_especie.text().strip() or None
        responsable = self.input_responsable.text().strip() or None

        try:
            self.resultados = obtener_flora_filtrada(fecha, rodal, sitio_plano, especie, responsable, self.estudio_id)
            self.mostrar_resultados(self.resultados)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error en búsqueda:\n{e}")

    def mostrar_resultados(self, resultados):
        self.tabla_resultados.setRowCount(len(resultados))

        for row, registro in enumerate(resultados):
            valores = [
                str(registro[0]),
                str(registro[1]) if registro[1] else "-",
                registro[3] or "-",
                registro[4] or "-",
                registro[6] or "-",
                registro[18] or "-",
                registro[19] or "-",
                registro[20] or "-",
                registro[22] or "-",
                registro[24] or "-",
            ]

            for col, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tabla_resultados.setItem(row, col, item)

    def al_seleccionar_registro(self):
        fila_actual = self.tabla_resultados.currentRow()
        if fila_actual < 0 or fila_actual >= len(self.resultados):
            return

        registro = self.resultados[fila_actual]
        self.registro_seleccionado = registro

        self.edit_especie.setText(registro[18] or "")
        self.edit_nombre_comun_region.setText(registro[19] or "")
        self.edit_nombre_cientifico.setText(registro[20] or "")
        self.edit_familia.setText(registro[22] or "")
        self.edit_nom_059.setText(registro[23] or "")
        self.edit_uicn.setText(registro[24] or "")
        self.edit_cites.setText(registro[25] or "")

    def guardar_cambios(self):
        if not self.registro_seleccionado:
            QMessageBox.warning(self, "Aviso", "Selecciona un registro para modificar.")
            return

        try:
            flora_id = self.registro_seleccionado[0]
            datos = {
                "especie": self.edit_especie.text() or "-",
                "nombre_comun_region": self.edit_nombre_comun_region.text() or "-",
                "nombre_cientifico": self.edit_nombre_cientifico.text() or "-",
                "familia": self.edit_familia.text() or "-",
                "nom_059": self.edit_nom_059.text() or "-",
                "uicn": self.edit_uicn.text() or "-",
                "cites": self.edit_cites.text() or "-",
            }

            actualizar_flora_asociada(flora_id, datos)
            QMessageBox.information(self, "Éxito", "Registro de flora actualizado correctamente.")
            self.buscar_registros()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al guardar:\n{e}")
