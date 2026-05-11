# -*- coding: utf-8 -*-
"""
utils_coordenadas.py
====================
Módulo de conversión entre sistemas de coordenadas para el
Sistema Forestal ETFNM.

Sistemas soportados:
  - Grados Decimales          (DD)   →  almacena directamente
  - Grados, Minutos, Segundos (GMS)  →  convierte a DD antes de guardar
  - UTM                              →  convierte a DD antes de guardar

El resultado siempre se almacena como Grados Decimales con 6 decimales.
"""

import math


# ---------------------------------------------------------------------------
# Conversiones matemáticas
# ---------------------------------------------------------------------------

def gms_a_dd(grados: float, minutos: float, segundos: float, hemisferio: str) -> float:
    """
    Convierte Grados-Minutos-Segundos a Grados Decimales.

    Parámetros
    ----------
    grados    : grados enteros (>= 0)
    minutos   : minutos enteros (0-59)
    segundos  : segundos con decimales (0-59.9999)
    hemisferio: 'N', 'S', 'E', 'O' (o 'W')

    Retorna
    -------
    float: valor en grados decimales (negativo para S y O/W)

    Lanza
    -----
    ValueError si los valores están fuera de rango.
    """
    h = hemisferio.strip().upper()
    if h not in ("N", "S", "E", "O", "W"):
        raise ValueError(f"Hemisferio '{hemisferio}' no reconocido. Use N, S, E u O.")

    if not (0 <= minutos < 60):
        raise ValueError(f"Minutos debe estar entre 0 y 59 (recibido: {minutos})")
    if not (0 <= segundos < 60):
        raise ValueError(f"Segundos debe estar entre 0 y 59.9999 (recibido: {segundos})")

    dd = abs(grados) + (minutos / 60.0) + (segundos / 3600.0)

    if h in ("S", "O", "W"):
        dd = -dd

    return round(dd, 6)


def utm_a_dd(easting: float, northing: float, zona: int,
             hemisferio_norte: bool = True) -> tuple:
    """
    Convierte coordenadas UTM a Grados Decimales (WGS84).

    Parámetros
    ----------
    easting         : coordenada Este en metros
    northing        : coordenada Norte en metros
    zona            : número de zona UTM (1-60)
    hemisferio_norte: True = Norte, False = Sur

    Retorna
    -------
    (latitud_dd, longitud_dd) como floats con 6 decimales
    """
    # Parámetros WGS84
    a  = 6_378_137.0
    f  = 1 / 298.257_223_563
    b  = a * (1 - f)
    e2 = 1 - (b / a) ** 2
    e  = math.sqrt(e2)

    k0 = 0.9996
    E0 = 500_000.0
    N0 = 0.0 if hemisferio_norte else 10_000_000.0

    x = easting - E0
    y = northing - N0

    M  = y / k0
    mu = M / (a * (1 - e2/4 - 3*e2**2/64 - 5*e2**3/256))

    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))

    phi1 = (
        mu
        + (3*e1/2 - 27*e1**3/32)    * math.sin(2*mu)
        + (21*e1**2/16 - 55*e1**4/32) * math.sin(4*mu)
        + (151*e1**3/96)               * math.sin(6*mu)
        + (1097*e1**4/512)             * math.sin(8*mu)
    )

    N1 = a / math.sqrt(1 - e2 * math.sin(phi1)**2)
    T1 = math.tan(phi1)**2
    C1 = (e2 / (1 - e2)) * math.cos(phi1)**2
    R1 = a * (1 - e2) / (1 - e2 * math.sin(phi1)**2)**1.5
    D  = x / (N1 * k0)

    lat = phi1 - (N1 * math.tan(phi1) / R1) * (
        D**2/2
        - (5 + 3*T1 + 10*C1 - 4*C1**2 - 9*e2/(1-e2)) * D**4/24
        + (61 + 90*T1 + 298*C1 + 45*T1**2 - 252*e2/(1-e2) - 3*C1**2) * D**6/720
    )

    lon_central = (zona - 1) * 6 - 180 + 3

    lon = (
        D
        - (1 + 2*T1 + C1) * D**3/6
        + (5 - 2*C1 + 28*T1 - 3*C1**2 + 8*e2/(1-e2) + 24*T1**2) * D**5/120
    ) / math.cos(phi1)

    lat_dd = round(math.degrees(lat), 6)
    lon_dd = round(math.degrees(lon) + lon_central, 6)

    return lat_dd, lon_dd


# ---------------------------------------------------------------------------
# Validadores de campos de texto
# ---------------------------------------------------------------------------

def validar_dd(texto: str, tipo: str) -> tuple:
    """
    Valida y extrae un float desde texto en Grados Decimales.
    Retorna (valor, None) si válido, o (None, mensaje_error) si no.
    tipo: 'lat' o 'lon'
    """
    t = texto.strip().replace(",", ".")
    if not t or t == "-":
        return None, "Campo vacío"
    try:
        val = float(t)
    except ValueError:
        return None, "Valor no numérico"

    if tipo == "lat" and not (-90.0 <= val <= 90.0):
        return None, f"Latitud fuera de rango ({val}). Debe estar entre -90 y 90."
    if tipo == "lon" and not (-180.0 <= val <= 180.0):
        return None, f"Longitud fuera de rango ({val}). Debe estar entre -180 y 180."

    return round(val, 6), None


def validar_gms_campos(g_txt, m_txt, s_txt, hemisferio) -> tuple:
    """
    Valida campos GMS individuales y retorna (dd_float, None) o (None, mensaje).
    """
    try:
        g = float(g_txt.strip() or "0")
        m = float(m_txt.strip() or "0")
        s = float(s_txt.strip() or "0")
    except ValueError:
        return None, "Grados, minutos y segundos deben ser numéricos."

    try:
        dd = gms_a_dd(g, m, s, hemisferio)
    except ValueError as e:
        return None, str(e)

    return dd, None


def validar_utm_campos(e_txt, n_txt, zona_val: int, es_norte: bool) -> tuple:
    """
    Valida campos UTM y retorna ((lat, lon), None) o (None, mensaje).
    """
    try:
        easting  = float(str(e_txt).strip().replace(",", ""))
        northing = float(str(n_txt).strip().replace(",", ""))
    except ValueError:
        return None, "Easting y Northing deben ser numéricos."

    if not (1 <= zona_val <= 60):
        return None, f"Zona UTM inválida: {zona_val}."
    if not (100_000 <= easting <= 900_000):
        return None, f"Easting fuera de rango: {easting} (100,000 – 900,000 m)."
    if not (0 <= northing <= 10_000_000):
        return None, f"Northing fuera de rango: {northing} (0 – 10,000,000 m)."

    try:
        lat, lon = utm_a_dd(easting, northing, zona_val, es_norte)
    except Exception as e:
        return None, f"Error en conversión UTM: {e}"

    return (lat, lon), None


# ---------------------------------------------------------------------------
# Zonas UTM de México — para el ComboBox de la interfaz
# ---------------------------------------------------------------------------
ZONAS_UTM_MEXICO = [
    ("Zona 11N  (Baja California Norte)",                  11),
    ("Zona 12N  (Baja Cal. Sur, Sonora, Sinaloa)",         12),
    ("Zona 13N  (Chihuahua, Durango, Zacatecas, Nayarit)", 13),
    ("Zona 14N  (SLP, Jalisco, CDMX, centro)",             14),
    ("Zona 15N  (Veracruz, Oaxaca, Campeche, oriente)",    15),
    ("Zona 16N  (Quintana Roo, Yucatán)",                  16),
]
