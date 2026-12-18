import unicodedata as udd
import re
import sys
from pathlib import Path


# Política de normalización; no representa los caracteres prohibidos por Linux.
_INVALID_CHARACTERS = frozenset('<>:"/\\|?*')
if sys.platform.startswith('linux'):
    _INVALID_CHARACTERS -= frozenset('?*')


def clean_name(name: str) -> str:
    """Normaliza tildes, mayúsculas y espacios conservando signos compatibles.

    Conserva símbolos como +, #, !, %, paréntesis y puntos. Los caracteres
    reservados <>:"/\\| y los de control se sustituyen por espacios.
    El punto medio · y la viñeta • se convierten en separadores, como los espacios.
    En Linux también se conservan ? y *; en otros sistemas se filtran.
    """
    normalized = udd.normalize('NFKD', name)
    without_accents = "".join(c for c in normalized if udd.category(c) != 'Mn')
    cleaned = "".join(
        " " if c in _INVALID_CHARACTERS or udd.category(c).startswith('C') else c
        for c in without_accents
    )
    cleaned = re.sub(r'[\s_·•-]+', '-', cleaned.lower())
    return cleaned.lstrip('-').rstrip('-.')


def clean_file_name(path_file: Path) -> str:
    """Limpia el nombre y la extensión; devuelve vacío si falta un nombre válido."""
    # Al quitar puntos finales puede quedar visible la extensión real.
    name = clean_name(path_file.name)
    stem, dot, extension = name.rpartition(".")
    if not dot or (not stem and path_file.name.startswith(".")):
        return name

    # Una base vacía como la de "---.TXT" no debe generar un archivo oculto.
    stem = stem.rstrip("-.")
    return f"{stem}.{extension}" if stem else ""


def clean_directory_name(path_dir: Path) -> str:
    """Normaliza el directorio conservando la numeración y los ceros iniciales."""
    return clean_name(path_dir.name)
