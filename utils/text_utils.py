import unicodedata as udd
import re
import sys
from pathlib import Path
from pathvalidate import sanitize_filename


_INVALID_CHARACTERS = frozenset('<>:"/\\|?*')
if sys.platform.startswith('linux'):
    _INVALID_CHARACTERS -= frozenset('?*')


# NAMING_CONVENTIONS: tuple[NamingConvention, ...] = (
#     "kebab-case", "snake_case", "camelCase", "CamelCase", "PascalCase",
#     "SCREAMING_SNAKE_CASE",
# )


# Política de normalización; no representa los caracteres prohibidos por Linux.
# _INVALID_CHARACTERS = frozenset('<>:"/\\|')


# _COLLISION_SUFFIX = re.compile(r"(?<=.)\([0-9a-f]{32}\)$", re.IGNORECASE)
# _LEADING_DIGITS = re.compile(r"\d+")
# _CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
# _SYMBOL_BEFORE_CAPITAL = re.compile(r"(?<=[^a-zA-Z0-9])(?=[A-Z])")
# _SEPARATORS = re.compile(r"""[\s_·•'".,*?!¡¿-]+""")
# _DIRECTORY_PREFIX = re.compile(r"^(?:\d+ )+")


# def clean_name(name: str, convention: NamingConvention = "kebab-case") -> str:
"""Normaliza tildes, mayúsculas y espacios conservando signos compatibles.

    Conserva símbolos como +, #, % y paréntesis. Los caracteres
    reservados <>:"/\\| y los de control se sustituyen por espacios.
    Las comillas, puntos, comas, el punto medio ·, la viñeta • y los signos *?!¡¿
    se convierten en separadores, igual que los espacios.
"""
#    return _clean_name(name, convention, strip_directory_prefix=False)


# def _clean_name(name: str, *, strip_directory_prefix: bool) -> str:
#     # Los UUID de colisión permanecen intactos incluso con nombres en mayúsculas.
#     collision = _COLLISION_SUFFIX.search(name)
#     collision_suffix = collision.group().lower() if collision else ""
#     title = name[:collision.start()] if collision else name
#     characters: list[str] = []
#     for char in udd.normalize("NFKD", title):
#         category = udd.category(char)
#         if category == "Mn":
#             continue
#         if char in _INVALID_CHARACTERS or category.startswith("C"):
#             char = " "
#         characters.append(char)

    # cleaned = _SEPARATORS.sub(" ", "".join(characters))
    # if strip_directory_prefix:
    #     cleaned = _DIRECTORY_PREFIX.sub("", cleaned.lstrip())
    #     if not cleaned and collision_suffix:
            # Tras quitar la numeración, el UUID puede ser el título completo.
            # cleaned, collision_suffix = collision_suffix, ""
    # No convertir un año pegado al título en un prefijo numérico eliminable.
    # leading_digits = _LEADING_DIGITS.match(cleaned)
    # prefix_length = leading_digits.end() if leading_digits else 0
    # cleaned = cleaned[:prefix_length] + _CASE_BOUNDARY.sub(" ", cleaned[prefix_length:])
    # words = cleaned.lower().split()
    # if not words:
    #     return ""
    #
    # return "-".join(words) + collision_suffix


def clean_name(name: str) -> str:
    """Normaliza tildes, mayúsculas y espacios conservando signos compatibles.

    Conserva símbolos como +, #, !, %, paréntesis y puntos. Los caracteres
    reservados <>:"/\\| y los de control se sustituyen por espacios.
    El punto medio · se convierte en un separador, igual que los espacios.
    En Linux también se conservan ? y *; en otros sistemas se filtran.
    """
    normalized = udd.normalize('NFKD', name)
    without_accents = "".join(c for c in normalized if udd.category(c) != 'Mn')
    cleaned = "".join(
        " " if c in _INVALID_CHARACTERS or udd.category(c).startswith('C') else c
        for c in without_accents
    )
    cleaned = re.sub(r'[\s_·-]+', '-', cleaned.lower())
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
