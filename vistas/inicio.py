from PyQt6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt
import os
import sys

_BASE = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PantallaInicio(QWidget):
    def __init__(self, cambiar_vista):
        super().__init__()

        self.cambiar_vista = cambiar_vista
        self.setStyleSheet("background-color: #f7f9fb;")

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 30, 40, 20)
        layout.setSpacing(0)

        # ======================
        # LOGO
        # ======================
        logo = QLabel()
        pixmap = QPixmap(os.path.join(_BASE, "Assets", "GDSA_Logo_Oficial-04.png"))
        pixmap = pixmap.scaled(
            860, 230,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        logo.setPixmap(pixmap)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # ======================
        # TARJETA DE BIENVENIDA
        # ======================
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #eafaf1, stop:1 #eaf4fb);
                border: 1.5px solid #b2dfdb;
                border-radius: 18px;
            }
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 28, 36, 28)
        card_layout.setSpacing(14)

        titulo_emoji = QLabel("🌲🌿🌲")
        titulo_emoji.setAlignment(Qt.AlignmentFlag.AlignCenter)
        titulo_emoji.setStyleSheet("font-size: 36px; background: transparent; border: none;")
        card_layout.addWidget(titulo_emoji)

        texto = QLabel("¡Bienvenido al Sistema de Inventario Forestal!")
        texto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        texto.setStyleSheet("""
            font-size: 24px;
            font-weight: bold;
            color: #1a5c3a;
            background: transparent;
            border: none;
        """)
        card_layout.addWidget(texto)

        subtexto = QLabel("📋 Base de datos para los Estudios Técnicos Forestales del Noreste de México")
        subtexto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtexto.setStyleSheet("""
            font-size: 14px;
            color: #2c7a4b;
            background: transparent;
            border: none;
        """)
        subtexto.setWordWrap(True)
        card_layout.addWidget(subtexto)

        separador = QFrame()
        separador.setFrameShape(QFrame.Shape.HLine)
        separador.setStyleSheet("background-color: #b2dfdb; border: none; max-height: 1px; margin: 4px 40px;")
        card_layout.addWidget(separador)

        features_label = QLabel(
            "🗺️ Mapas interactivos  &nbsp;&nbsp;|&nbsp;&nbsp; "
            "📊 Estadísticas de sitios  &nbsp;&nbsp;|&nbsp;&nbsp; "
            "🌿 Flora asociada  &nbsp;&nbsp;|&nbsp;&nbsp; "
            "📤 Importar / 📥 Exportar datos"
        )
        features_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        features_label.setTextFormat(Qt.TextFormat.RichText)
        features_label.setStyleSheet("""
            font-size: 12px;
            color: #555;
            background: transparent;
            border: none;
        """)
        card_layout.addWidget(features_label)

        # ======================
        # FOOTER (VERSIÓN + CRÉDITOS)
        # ======================
        creditos = QLabel("""
        <table width="100%">
        <tr>
        <td align="left" style="vertical-align:bottom; font-size:11px; color:#7f8c8d;">
        🔖 Versión: Beta 1.1
        </td>
        <td align="right" style="font-size:11px; color:#7f8c8d;">
        ✏️ Elaboró:<br>
        Ing. Eutropio Sanchez Sanchez<br>
        L.C.A Manuel Rivera Miramontes<br>
        Biol. Ariel Armando Delgadillo Escobar
        </td>
        </tr>
        </table>
        """)
        creditos.setTextFormat(Qt.TextFormat.RichText)

        # ======================
        # ARMADO FINAL
        # ======================
        layout.addStretch()
        layout.addWidget(logo)
        layout.addSpacing(18)
        layout.addWidget(card)
        layout.addStretch()
        layout.addWidget(creditos)

        self.setLayout(layout)