import os
import re as _re
from collections import defaultdict

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QFileDialog, QMessageBox, QScrollArea, QWidget,
    QGridLayout, QProgressDialog,
)
from PyQt6.QtCore import Qt, QThread, QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication

# ── Columnas destino para Especies de Interés ───────────────────────────────


def _normalizar_fecha(valor):
    """Elimina la parte de hora de fechas importadas (p.ej. '2026-04-27 00:00:00' → '2026-04-27')."""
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


COLUMNAS_DESTINO_ESPECIES = [
    ("(ignorar)", None),
    # Encabezado del sitio
    ("Fecha", "fecha"),
    ("Rodal", "rodal"),
    ("Sub-Rodal", "sub_rodal"),
    ("Sitio Plano", "sitio_plano"),
    ("Sitio GPS", "sitio_gps"),
    ("Coordenada X", "coord_x"),
    ("Coordenada Y", "coord_y"),
    ("Altitud (m)", "altitud"),
    ("Paraje", "paraje"),
    ("Erosión", "erosion"),
    ("Exposición", "exposicion"),
    ("Pendiente (%)", "pendiente"),
    ("Vegetación", "vegetacion"),
    ("Tipo de Suelo", "tipo_suelo"),
    ("GPS Utilizado", "gps_utilizado"),
    ("Responsable", "responsable"),
    # Datos de la especie
    ("No. Individuos", "numero"),
    ("Nombre Común", "nombre_comun"),
    ("Nombre Científico", "nombre_cientifico"),
    ("Altura Promedio", "altura_promedio"),
    ("Cobertura N-S", "cob_ns"),
    ("Cobertura E-O", "cob_eo"),
    ("Cobertura Promedio", "cobertura_promedio"),
    ("Cladodios / Raquetas  (solo Nopal)", "cladodios_raquetas"),
    ("Diámetro Normal", "diametro_normal"),
    ("Diámetro Basal", "diametro_basal"),
    ("Conos / Piñas  (solo Pino)", "no_conos"),
    ("Cladodios/Raquetas ↔ Conos/Piñas  [auto especie]", "auto_conos_raquetas"),
    ("% de Plaga", "porcentaje_plaga"),
    ("Estadio", "estado"),
]

# ── Columnas destino para Flora Asociada ────────────────────────────────────
COLUMNAS_DESTINO_FLORA = [
    ("(ignorar)", None),
    # Encabezado del sitio
    ("Fecha", "fecha"),
    ("Rodal", "rodal"),
    ("Sub-Rodal", "sub_rodal"),
    ("Sitio Plano", "sitio_plano"),
    ("Sitio GPS", "sitio_gps"),
    ("Coordenada X", "coord_x"),
    ("Coordenada Y", "coord_y"),
    ("Altitud (m)", "altitud"),
    ("Paraje", "paraje"),
    ("Erosión", "erosion"),
    ("Exposición", "exposicion"),
    ("Pendiente (%)", "pendiente"),
    ("Vegetación", "vegetacion"),
    ("Tipo de Suelo", "tipo_suelo"),
    ("GPS Utilizado", "gps_utilizado"),
    ("Responsable", "responsable"),
    # Datos de la especie de flora
    ("Especie", "especie"),
    ("Nombre Común (Región)", "nombre_comun_region"),
    ("Nombre Científico", "nombre_cientifico"),
    ("Especie con Autoridad", "especie_con_autoridad"),
    ("Familia", "familia"),
    ("NOM-059", "nom_059"),
    ("UICN", "uicn"),
    ("CITES", "cites"),
]

# Campos que corresponden a captura_encabezado
CAMPOS_ENCABEZADO = {
    "fecha", "rodal", "sub_rodal", "sitio_plano", "sitio_gps",
    "coord_x", "coord_y", "altitud", "paraje", "erosion",
    "exposicion", "pendiente", "vegetacion", "tipo_suelo",
    "gps_utilizado", "responsable",
}

# Palabras clave para auto-mapeo {campo_db: [keywords]}
_AUTO_KEYWORDS = {
    "fecha": ["fecha", "date"],
    "rodal": ["rodal"],
    "sub_rodal": ["sub_rodal", "subrodal", "sub rodal", "sub-rodal"],
    "sitio_plano": ["sitio_plano", "sitio plano", "sitio"],
    "sitio_gps": ["sitio_gps", "sitio gps"],
    "coord_x": ["coord_x", "coordenada x", "longitud", "longitude", "este"],
    "coord_y": ["coord_y", "coordenada y", "latitud", "latitude", "norte"],
    "altitud": ["altitud (m)", "altitud", "altitude", "elevacion", "msnm"],
    "paraje": ["paraje"],
    "erosion": ["erosion", "erosión"],
    "exposicion": ["exposicion", "exposición"],
    "pendiente": ["pendiente", "slope"],
    "vegetacion": ["vegetacion", "vegetación"],
    "tipo_suelo": ["tipo_suelo", "suelo", "soil"],
    "gps_utilizado": ["gps_utilizado", "gps utilizado"],
    "responsable": ["responsable"],
    "numero": ["numero", "número", "no.", "no_indv", "individuos"],
    "nombre_comun": ["nombre_comun", "nombre comun", "nombre común", "comun"],
    "nombre_cientifico": ["nombre_cientifico", "cientifico", "científico"],
    "altura_promedio": ["altura", "altura_promedio", "alt"],
    "cob_ns": ["cob_ns", "n-s", "norte sur"],
    "cob_eo": ["cob_eo", "e-o", "este oeste"],
    "cobertura_promedio": ["cobertura_prom", "cobertura promedio"],
    "cladodios_raquetas": ["cladodios", "raquetas"],
    "diametro_normal": ["diametro_normal", "diámetro normal", " dn"],
    "diametro_basal": ["diametro_basal", "diámetro basal", " db"],
    "no_conos": ["no_conos", "num_conos"],
    "auto_conos_raquetas": ["conos", "piñas", "raquetas", "cladodios", "conos/raquetas", "raquetas/conos"],
    "porcentaje_plaga": ["plaga", "% plaga"],
    "estado": ["estadio", "estado"],
    "especie": ["especie"],
    "nombre_comun_region": ["nombre_comun_region", "comun region", "región"],
    "especie_con_autoridad": ["autoridad", "con autoridad"],
    "familia": ["familia", "family"],
    "nom_059": ["nom", "nom-059", "nom059"],
    "uicn": ["uicn", "iucn"],
    "cites": ["cites"],
}


class _LectorWorker(QObject):
    """Lee el archivo CSV/Excel en un hilo secundario."""
    terminado = pyqtSignal(object, str)   # (DataFrame, nombre_archivo)
    error     = pyqtSignal(str)

    def __init__(self, archivo):
        super().__init__()
        self.archivo = archivo

    def run(self):
        try:
            import pandas as pd
            import csv as csv_mod

            ext = os.path.splitext(self.archivo)[1].lower()
            if ext == ".csv":
                with open(self.archivo, "r", encoding="utf-8-sig", errors="replace") as f:
                    muestra = f.read(4096)
                try:
                    dialecto = csv_mod.Sniffer().sniff(muestra, delimiters=",;\t|")
                    sep = dialecto.delimiter
                except Exception:
                    sep = ","
                df = pd.read_csv(self.archivo, sep=sep, encoding="utf-8-sig", dtype=str)
            else:
                df = pd.read_excel(self.archivo, dtype=str)

            df = df.fillna("")
            nombre = os.path.basename(self.archivo)
            self.terminado.emit(df, nombre)
        except Exception as e:
            self.error.emit(str(e))


class _ImportadorWorker(QObject):
    """— eliminado, importación ahora es síncrona —"""
    pass


class DialogoImportarDatos(QDialog):
    def __init__(self, parent=None, modo="especies", estudio_id=None):
        super().__init__(parent)
        self.modo = modo
        self.estudio_id = estudio_id
        self.df = None
        self.combos_mapeo = []   # list of (csv_col, QComboBox, columnas_destino)
        self._hilo_lector    = None
        self._hilo_importador = None

        titulo = ("Importar Especies de Interés" if modo == "especies"
                  else "Importar Flora Asociada")
        self.setWindowTitle(titulo)
        self.setMinimumSize(720, 520)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        # ── Selección de archivo ──────────────────────────────────────────
        archivo_row = QHBoxLayout()
        btn_elegir = QPushButton("📂  Elegir archivo  (CSV / Excel)")
        btn_elegir.setStyleSheet(
            "QPushButton{background-color:#2980b9; color:white; border-radius:6px; padding:8px 14px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#3498db; border:1.5px solid #e0e0e0;}"
        )
        btn_elegir.clicked.connect(self.elegir_archivo)
        self.lbl_archivo = QLabel("Ningún archivo seleccionado")
        self.lbl_archivo.setStyleSheet("color:#7f8c8d; font-style:italic;")
        archivo_row.addWidget(btn_elegir)
        archivo_row.addWidget(self.lbl_archivo, 1)
        layout.addLayout(archivo_row)

        # ── Cabecera de mapeo ─────────────────────────────────────────────
        self.lbl_mapeo = QLabel("📋  Asigna cada columna del archivo a su campo destino")
        self.lbl_mapeo.setStyleSheet("font-weight:bold; font-size:13px;")
        self.lbl_mapeo.setVisible(False)
        layout.addWidget(self.lbl_mapeo)

        # ── Scroll con la grilla de mapeo ─────────────────────────────────
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setVisible(False)
        self.mapeo_widget = QWidget()
        self.mapeo_layout = QGridLayout(self.mapeo_widget)
        self.mapeo_layout.setSpacing(8)
        self.mapeo_layout.setContentsMargins(8, 8, 8, 8)
        self.scroll.setWidget(self.mapeo_widget)
        layout.addWidget(self.scroll)

        # ── Opciones de importación ───────────────────────────────────────
        from PyQt6.QtWidgets import QCheckBox as _QCB
        self.chk_omitir_duplicados = _QCB(
            "🔍  Omitir registros ya existentes  (evita duplicar sitios y especies)"
        )
        self.chk_omitir_duplicados.setChecked(True)
        self.chk_omitir_duplicados.setStyleSheet("font-size:12px; padding:4px 0;")
        layout.addWidget(self.chk_omitir_duplicados)

        # ── Botones de acción ─────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        btn_cancelar = QPushButton("Cancelar")
        btn_cancelar.setStyleSheet(
            "QPushButton{background-color:#e74c3c; color:white; border-radius:6px; padding:8px 14px; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#c0392b; border:1.5px solid #e0e0e0;}"
        )
        btn_cancelar.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancelar)

        self.btn_importar = QPushButton("✅  Importar datos")
        self.btn_importar.setStyleSheet(
            "QPushButton{background-color:#27ae60; color:white; border-radius:6px; padding:8px 14px; font-weight:bold; border:1.5px solid transparent;}"
            "QPushButton:hover{background-color:#2ecc71; border:1.5px solid #e0e0e0;}"
        )
        self.btn_importar.setEnabled(False)
        self.btn_importar.clicked.connect(self.ejecutar_importacion)
        btn_row.addWidget(self.btn_importar)

        layout.addLayout(btn_row)

    # ── Leer archivo (hilo secundario) ───────────────────────────────────
    def elegir_archivo(self):
        if self._lector_activo():
            return
        archivo, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar archivo de datos", "",
            "Archivos de datos (*.csv *.xlsx *.xls)"
        )
        if not archivo:
            return

        try:
            import pandas  # noqa: F401
        except ImportError:
            QMessageBox.critical(
                self, "Dependencia faltante",
                "Se requiere la librería 'pandas' para importar datos.\n"
                "Instálala con:  pip install pandas openpyxl"
            )
            return

        self.lbl_archivo.setText("⏳  Leyendo archivo…")
        self.lbl_archivo.setStyleSheet("color:#e67e22; font-style:italic;")
        self.btn_importar.setEnabled(False)

        worker = _LectorWorker(archivo)
        hilo   = QThread(self)
        worker.moveToThread(hilo)
        hilo.started.connect(worker.run)
        worker.terminado.connect(hilo.quit)
        worker.terminado.connect(worker.deleteLater)
        worker.error.connect(hilo.quit)
        worker.error.connect(worker.deleteLater)
        hilo.finished.connect(hilo.deleteLater)
        hilo.finished.connect(self._limpiar_hilo_lector)
        worker.terminado.connect(self._on_archivo_leido)
        worker.error.connect(self._on_error_lectura)
        self._hilo_lector   = hilo
        self._worker_lector = worker   # evita que GC lo elimine antes de terminar
        hilo.start()

    def _lector_activo(self):
        return self._hilo_lector is not None and self._hilo_lector.isRunning()

    def _limpiar_hilo_lector(self):
        self._hilo_lector = None
        self._worker_lector = None

    def reject(self):
        if self._lector_activo():
            QMessageBox.information(self, "Lectura en curso", "Espera a que termine de leerse el archivo.")
            return
        super().reject()

    def closeEvent(self, event):
        if self._lector_activo():
            QMessageBox.information(self, "Lectura en curso", "Espera a que termine de leerse el archivo.")
            event.ignore()
            return
        super().closeEvent(event)

    def _on_archivo_leido(self, df, nombre):
        self.df = df
        self.lbl_archivo.setText(f"✅  {nombre}  —  {len(df):,} filas")
        self.lbl_archivo.setStyleSheet("color:#27ae60; font-weight:bold;")
        self._construir_mapeo()
        self.btn_importar.setEnabled(True)

    def _on_error_lectura(self, mensaje):
        self.lbl_archivo.setText("Error al leer el archivo")
        self.lbl_archivo.setStyleSheet("color:#e74c3c;")
        QMessageBox.critical(self, "Error al leer archivo", mensaje)

    # ── Construir grilla de mapeo ─────────────────────────────────────────
    def _construir_mapeo(self):
        # Limpiar layout anterior
        while self.mapeo_layout.count():
            item = self.mapeo_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.combos_mapeo.clear()

        columnas_destino = (COLUMNAS_DESTINO_ESPECIES if self.modo == "especies"
                            else COLUMNAS_DESTINO_FLORA)

        # Cabecera de la grilla
        for col, texto in enumerate(("Columna del archivo", "Campo de destino")):
            lbl = QLabel(texto)
            lbl.setStyleSheet("font-weight:bold; background-color:#2c3e50; color:white; padding:4px 8px;")
            self.mapeo_layout.addWidget(lbl, 0, col)

        for i, csv_col in enumerate(self.df.columns):
            lbl_csv = QLabel(csv_col)
            lbl_csv.setStyleSheet("padding:3px 6px;")

            combo = QComboBox()
            for label, _ in columnas_destino:
                combo.addItem(label)
            idx_auto = self._auto_mapear(csv_col, columnas_destino)
            combo.setCurrentIndex(idx_auto)

            self.mapeo_layout.addWidget(lbl_csv, i + 1, 0)
            self.mapeo_layout.addWidget(combo, i + 1, 1)
            self.combos_mapeo.append((csv_col, combo, columnas_destino))

            # Color inicial
            self._colorear_fila(lbl_csv, combo, idx_auto)
            # Actualizar color al cambiar
            combo.currentIndexChanged.connect(
                lambda idx, lbl=lbl_csv, cb=combo: self._colorear_fila(lbl, cb, idx)
            )

        self.lbl_mapeo.setVisible(True)
        self.scroll.setVisible(True)

    def _colorear_fila(self, lbl, combo, idx):
        """Resalta la fila según si la columna está mapeada o ignorada."""
        if idx == 0:  # "(ignorar)"
            bg_lbl   = "background:#fff3cd; color:#856404; padding:3px 6px; border-radius:4px;"
            bg_combo = "background:#fff3cd;"
        else:
            bg_lbl   = "background:#d4edda; color:#155724; padding:3px 6px; border-radius:4px;"
            bg_combo = "background:#d4edda;"
        lbl.setStyleSheet(bg_lbl)
        combo.setStyleSheet(bg_combo)

    def _auto_mapear(self, csv_col, columnas_destino):
        csv_lower = csv_col.lower().strip()
        for campo, keywords in _AUTO_KEYWORDS.items():
            for kw in keywords:
                if kw in csv_lower or csv_lower == kw:
                    for idx, (_, db_campo) in enumerate(columnas_destino):
                        if db_campo == campo:
                            return idx
        return 0

    # ── Ejecutar importación (síncrona) ──────────────────────────────────
    def ejecutar_importacion(self):
        if self.df is None or self.df.empty:
            return

        # Construir mapeo final csv_col -> db_campo
        mapeo = {}
        for csv_col, combo, columnas_destino in self.combos_mapeo:
            idx = combo.currentIndex()
            _, db_campo = columnas_destino[idx]
            if db_campo is not None:
                mapeo[csv_col] = db_campo

        if not mapeo:
            QMessageBox.warning(self, "Sin mapeo",
                                "Debes mapear al menos una columna antes de importar.")
            return

        # Convertir DataFrame a lista de dicts
        registros = self.df.rename(columns=mapeo).to_dict("records")
        campos_mapeados = set(mapeo.values())
        filas_mapeadas = [
            {k: (_normalizar_fecha(str(v).strip()) if k == "fecha" else str(v).strip())
             for k, v in r.items() if k in campos_mapeados}
            for r in registros
        ]

        # Diálogo de progreso (indeterminado al inicio)
        progreso = QProgressDialog("Preparando importación…", None, 0, 0, self)
        progreso.setWindowTitle("Importando…")
        progreso.setWindowModality(Qt.WindowModality.ApplicationModal)
        progreso.setMinimumDuration(0)
        progreso.show()
        QApplication.processEvents()

        self.btn_importar.setEnabled(False)

        try:
            from database import importar_capturas_batch

            # Agrupar por (rodal, sitio_plano, fecha)
            grupos  = defaultdict(list)
            encabs  = {}
            for fila in filas_mapeadas:
                clave = (fila.get("rodal", ""), fila.get("sitio_plano", ""), fila.get("fecha", ""))
                grupos[clave].append(fila)
                if clave not in encabs:
                    encabs[clave] = {k: v for k, v in fila.items() if k in CAMPOS_ENCABEZADO}

            total_grupos = len(grupos)
            grupos_especies = []
            grupos_flora    = []

            progreso.setMaximum(total_grupos)

            for i, (clave, filas_grupo) in enumerate(grupos.items()):
                progreso.setValue(i)
                progreso.setLabelText(f"Procesando sitios… {i + 1} de {total_grupos}")
                QApplication.processEvents()

                if self.modo == "especies":
                    filas_esp = []
                    for f in filas_grupo:
                        cladodios_val = f.get("cladodios_raquetas", "")
                        conos_val     = f.get("no_conos", "")
                        auto_val      = f.get("auto_conos_raquetas", "")
                        if auto_val:
                            nombre_c = (f.get("nombre_comun", "") or "").lower()
                            nombre_s = (f.get("nombre_cientifico", "") or "").lower()
                            if ("pino" in nombre_c or "pinus" in nombre_c or
                                    "pino" in nombre_s or "pinus" in nombre_s):
                                conos_val = auto_val
                            else:
                                cladodios_val = auto_val

                        _cob_ns_v = f.get("cob_ns", "0") or "0"
                        _cob_eo_v = f.get("cob_eo", "0") or "0"
                        _cob_pr_v = f.get("cobertura_promedio", "0") or "0"
                        if _cob_pr_v in ("", "0", "-"):
                            try:
                                _cob_pr_v = str(round((float(_cob_ns_v) + float(_cob_eo_v)) / 2, 1))
                            except (ValueError, TypeError):
                                pass
                        filas_esp.append({
                            "numero":             f.get("numero", "-")            or "-",
                            "nombre_comun":       f.get("nombre_comun", "-")      or "-",
                            "nombre_cientifico":  f.get("nombre_cientifico", "-") or "-",
                            "altura_promedio":    f.get("altura_promedio", "0")   or "0",
                            "cob_ns":             _cob_ns_v,
                            "cob_eo":             _cob_eo_v,
                            "cobertura_promedio": _cob_pr_v,
                            "cladodios_raquetas": cladodios_val,
                            "diametro_normal":    f.get("diametro_normal", "0")   or "0",
                            "diametro_basal":     f.get("diametro_basal", "0")    or "0",
                            "no_conos":           conos_val,
                            "porcentaje_plaga":   f.get("porcentaje_plaga", "0")  or "0",
                            "estado":             f.get("estado", "-")            or "-",
                        })
                    grupos_especies.append({"encabezado": encabs[clave], "filas": filas_esp})
                else:
                    items_flora = [
                        {
                            "especie":               (f.get("especie") or "").strip(),
                            "nombre_comun_region":   (f.get("nombre_comun_region") or "").strip(),
                            "nombre_cientifico":     (f.get("nombre_cientifico") or "").strip(),
                            "especie_con_autoridad": (f.get("especie_con_autoridad") or "").strip(),
                            "familia":               (f.get("familia") or "").strip(),
                            "nom_059":               (f.get("nom_059") or "").strip(),
                            "uicn":                  (f.get("uicn") or "").strip(),
                            "cites":                 (f.get("cites") or "").strip(),
                        }
                        for f in filas_grupo
                    ]
                    grupos_flora.append({"encabezado": encabs[clave], "flora": items_flora})

            progreso.setLabelText("Guardando en base de datos…")
            QApplication.processEvents()

            omitir_dup = self.chk_omitir_duplicados.isChecked()
            resultado = importar_capturas_batch(
                self.estudio_id, grupos_especies, grupos_flora,
                omitir_duplicados=omitir_dup,
            )

            total_filas = resultado.get("insertados", 0)
            omitidos    = resultado.get("omitidos", 0)

            progreso.close()
            msg = f"Se importaron {total_filas:,} registro(s) correctamente."
            if omitidos:
                msg += f"\n\n⚠ Se omitieron {omitidos:,} registro(s) que ya existían en la base de datos."
            QMessageBox.information(self, "Importación completada", msg)
            self.accept()

        except Exception as e:
            progreso.close()
            self.btn_importar.setEnabled(True)
            QMessageBox.critical(self, "Error durante la importación", str(e))

    # ── Lógica de importación de especies ────────────────────────────────
    # (ahora en _ImportadorWorker — se mantienen los métodos legacy por compatibilidad)
    def _importar_especies(self, filas_mapeadas, guardar_captura_fn):
        from collections import defaultdict

        grupos = defaultdict(list)
        encabezados_grupo = {}

        for fila in filas_mapeadas:
            clave = (fila.get("rodal", ""), fila.get("sitio_plano", ""), fila.get("fecha", ""))
            grupos[clave].append(fila)
            if clave not in encabezados_grupo:
                encabezados_grupo[clave] = {k: v for k, v in fila.items()
                                            if k in CAMPOS_ENCABEZADO}

        importados = 0
        for clave, filas_grupo in grupos.items():
            filas_especie = []
            for f in filas_grupo:
                _cob_ns_s  = f.get("cob_ns", "0") or "0"
                _cob_eo_s  = f.get("cob_eo", "0") or "0"
                _cob_pr_s  = f.get("cobertura_promedio", "0") or "0"
                if _cob_pr_s in ("", "0", "-"):
                    try:
                        _cob_pr_s = str(round((float(_cob_ns_s) + float(_cob_eo_s)) / 2, 1))
                    except (ValueError, TypeError):
                        pass
                filas_especie.append({
                    "numero": f.get("numero", "-") or "-",
                    "nombre_comun": f.get("nombre_comun", "-") or "-",
                    "nombre_cientifico": f.get("nombre_cientifico", "-") or "-",
                    "altura_promedio": f.get("altura_promedio", "0") or "0",
                    "cob_ns": _cob_ns_s,
                    "cob_eo": _cob_eo_s,
                    "cobertura_promedio": _cob_pr_s,
                    "cladodios_raquetas": f.get("cladodios_raquetas", ""),
                    "diametro_normal": f.get("diametro_normal", "0") or "0",
                    "diametro_basal": f.get("diametro_basal", "0") or "0",
                    "no_conos": f.get("no_conos", ""),
                    "porcentaje_plaga": f.get("porcentaje_plaga", "0") or "0",
                    "estado": f.get("estado", "-") or "-",
                })
            guardar_captura_fn(self.estudio_id, encabezados_grupo[clave], filas_especie)
            importados += len(filas_especie)

        return importados

    # ── Lógica de importación de flora ───────────────────────────────────
    def _importar_flora(self, filas_mapeadas, guardar_captura_fn, guardar_flora_fn):
        from collections import defaultdict

        grupos = defaultdict(list)
        encabezados_grupo = {}

        for fila in filas_mapeadas:
            clave = (fila.get("rodal", ""), fila.get("sitio_plano", ""), fila.get("fecha", ""))
            grupos[clave].append(fila)
            if clave not in encabezados_grupo:
                encabezados_grupo[clave] = {k: v for k, v in fila.items()
                                            if k in CAMPOS_ENCABEZADO}

        importados = 0
        for clave, filas_grupo in grupos.items():
            captura_id = guardar_captura_fn(self.estudio_id, encabezados_grupo[clave], [])
            flora_items = [
                {
                    "especie": f.get("especie", "") or "",
                    "nombre_comun_region": f.get("nombre_comun_region", "") or "",
                    "nombre_cientifico": f.get("nombre_cientifico", "") or "",
                    "especie_con_autoridad": f.get("especie_con_autoridad", "") or "",
                    "familia": f.get("familia", "") or "",
                    "nom_059": f.get("nom_059", "") or "",
                    "uicn": f.get("uicn", "") or "",
                    "cites": f.get("cites", "") or "",
                }
                for f in filas_grupo
            ]
            guardar_flora_fn(captura_id, flora_items)
            importados += len(flora_items)

        return importados
