import re


_RESERVADOS_WINDOWS = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def nombre_seguro(valor, fallback="Sin_nombre", max_len=80):
    """Convierte texto libre en un nombre seguro para carpetas/archivos."""
    texto = str(valor or "").strip()
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", texto)
    texto = re.sub(r"\s+", "_", texto)
    texto = texto.strip(" ._")
    if not texto:
        texto = fallback
    if texto.upper() in _RESERVADOS_WINDOWS:
        texto = f"{texto}_"
    return texto[:max_len]
