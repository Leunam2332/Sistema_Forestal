import json

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
from PyQt6.QtWebEngineWidgets import QWebEngineView

from database import obtener_datos_mapa_estudio


class PantallaMapaEstudio(QWidget):
    def __init__(self):
        super().__init__()
        self.estudio_id = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)

        header_layout = QHBoxLayout()
        self.etiqueta = QLabel("Mapa satelital del estudio")
        self.etiqueta.setStyleSheet("font-weight: bold; font-size: 16px;")
        self.btn_refrescar = QPushButton("🔄 Refrescar")
        self.btn_refrescar.clicked.connect(self.cargar_datos)

        header_layout.addWidget(self.etiqueta)
        header_layout.addStretch()
        header_layout.addWidget(self.btn_refrescar)

        layout.addLayout(header_layout)

        self.web_view = QWebEngineView()
        layout.addWidget(self.web_view)

        self.setLayout(layout)
        self.web_view.setHtml(
            "<html><body><h2>Abra un estudio para ver el mapa satelital.</h2></body></html>"
        )

    def set_estudio(self, estudio_id):
        self.estudio_id = estudio_id

    def cargar_datos(self):
        if not self.estudio_id:
            return

        datos = obtener_datos_mapa_estudio(self.estudio_id)
        if not datos["puntos"]:
            self.web_view.setHtml(
                "<html><body><h2>No hay sitios con coordenadas válidas para mostrar.</h2></body></html>"
            )
            return

        html = self.construir_html(datos)
        self.web_view.setHtml(html, QUrl("https://js.arcgis.com/4.26/"))

    def construir_html(self, datos):
        json_data = json.dumps(datos)
        html_template = """<!DOCTYPE html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <title>Mapa satelital del estudio</title>
  <style>
    html, body, #viewDiv {
      height: 100%;
      width: 100%;
      margin: 0;
      padding: 0;
      font-family: Arial, sans-serif;
    }
    #infoBox {
      position: absolute;
      top: 10px;
      left: 10px;
      z-index: 99;
      padding: 12px;
      background: rgba(255,255,255,0.9);
      border-radius: 6px;
      box-shadow: 0 0 10px rgba(0,0,0,0.15);
      max-width: 320px;
    }
  </style>
  <link rel=\"stylesheet\" href=\"https://js.arcgis.com/4.26/esri/themes/light/main.css\" />
  <script src=\"https://js.arcgis.com/4.26/\"></script>
</head>
<body>
  <div id=\"viewDiv\"></div>
  <script>
    const datos = JSON.parse(`{{JSON_DATA}}`);
    const puntos = datos.puntos;
    const limites = datos.limites;

    require([
      "esri/Map",
      "esri/views/MapView",
      "esri/Graphic",
      "esri/layers/GraphicsLayer",
      "esri/geometry/Point",
      "esri/geometry/Extent",
      "esri/symbols/SimpleMarkerSymbol",
      "esri/Color"
    ], function(Map, MapView, Graphic, GraphicsLayer, Point, Extent, SimpleMarkerSymbol, Color) {
      const map = new Map({ basemap: "satellite" });
      const view = new MapView({
        container: "viewDiv",
        map: map,
        center: [puntos[0].coord_x, puntos[0].coord_y],
        zoom: 12
      });

      const layer = new GraphicsLayer();
      puntos.forEach(item => {
        const point = {
          type: "point",
          longitude: item.coord_x,
          latitude: item.coord_y,
          spatialReference: { wkid: 4326 }
        };

        const symbol = new SimpleMarkerSymbol({
          color: new Color([255, 215, 0, 0.9]),
          outline: {
            color: new Color([0, 0, 0, 0.8]),
            width: 1.5
          },
          size: 12
        });

        const graphic = new Graphic({
          geometry: point,
          symbol: symbol,
          popupTemplate: {
            title: "Sitio {sitio}",
            content: [
              {
                type: "text",
                text: "<b>Fecha:</b> {fecha}<br><b>Rodal:</b> {rodal}<br><b>Responsable:</b> {responsable}"
              }
            ]
          },
          attributes: {
            sitio: item.sitio || "Sin nombre",
            fecha: item.fecha || "-",
            rodal: item.rodal || "-",
            responsable: item.responsable || "-"
          }
        });
        layer.add(graphic);
      });

      map.add(layer);

      if (limites && limites.norte !== null && limites.sur !== null && limites.este !== null && limites.oeste !== null) {
        view.extent = new Extent({
          xmin: limites.oeste,
          ymin: limites.sur,
          xmax: limites.este,
          ymax: limites.norte,
          spatialReference: { wkid: 4326 }
        });
      } else {
        const xs = puntos.map(p => p.coord_x);
        const ys = puntos.map(p => p.coord_y);
        const padding = 0.01;
        view.extent = new Extent({
          xmin: Math.min(...xs) - padding,
          ymin: Math.min(...ys) - padding,
          xmax: Math.max(...xs) + padding,
          ymax: Math.max(...ys) + padding,
          spatialReference: { wkid: 4326 }
        });
      }
    });
  </script>
</body>
</html>"""
        return html_template.replace("{{JSON_DATA}}", json_data)
