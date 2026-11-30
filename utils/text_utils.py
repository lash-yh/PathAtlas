import unicodedata as udd
import re
import sys
from pathlib import Path
from typing import Literal


type NamingConvention = Literal[
    "kebab-case", "snake_case", "camelCase", "CamelCase", "PascalCase",
    "SCREAMING_SNAKE_CASE",
]

NAMING_CONVENTIONS: tuple[NamingConvention, ...] = (
    "kebab-case", "snake_case", "camelCase", "CamelCase", "PascalCase",
    "SCREAMING_SNAKE_CASE",
)


_INVALID_CHARACTERS = frozenset('<>:"/\\|?*')
if sys.platform.startswith('linux'):
    _INVALID_CHARACTERS -= frozenset('?*')


def clean_name(name: str, convention: NamingConvention = "kebab-case") -> str:
    """Normaliza tildes, mayúsculas y espacios conservando signos compatibles.

    Conserva símbolos como +, #, % y paréntesis. Los caracteres
    reservados <>:"/\\| y los de control se sustituyen por espacios.
    Las comillas, puntos, comas, el punto medio ·, la viñeta • y los signos *?!¡¿
    se convierten en separadores, igual que los espacios.
    """
    if convention not in NAMING_CONVENTIONS:
        raise ValueError(f"Unknown naming convention: {convention}")
    # Los UUID de colisión permanecen intactos incluso con nombres en mayúsculas.
    collision = re.search(r"(?<=.)\([0-9a-f]{32}\)$", name, flags=re.IGNORECASE)
    collision_suffix = collision.group().lower() if collision else ""
    title = name[:collision.start()] if collision else name
    normalized = udd.normalize('NFKD', title)
    without_accents = "".join(c for c in normalized if udd.category(c) != 'Mn')
    cleaned = "".join(
        " " if c in _INVALID_CHARACTERS or udd.category(c).startswith('C') else c
        for c in without_accents
    )
    # No convertir un año pegado al título en un prefijo numérico eliminable.
    leading_digits = re.match(r"^\d+", cleaned)
    prefix_length = leading_digits.end() if leading_digits else 0
    cleaned = cleaned[:prefix_length] + re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])",
        " ", cleaned[prefix_length:],
    )
    if convention in {"camelCase", "CamelCase", "PascalCase"}:
        cleaned = re.sub(r"(?<=[^a-zA-Z0-9])(?=[A-Z])", " ", cleaned)
    words = re.sub(r"[\s_·•'\".,*?!¡¿-]+", ' ', cleaned).lower().split()
    if not words:
        return ""
    if convention == "kebab-case":
        result = "-".join(words)
    elif convention == "snake_case":
        result = "_".join(words)
    elif convention == "SCREAMING_SNAKE_CASE":
        result = "_".join(words).upper()
    else:
        capitalized = [word[0].upper() + word[1:] for word in words]
        result = "".join(capitalized)
        if convention == "camelCase":
            result = words[0] + "".join(capitalized[1:])
    return result + collision_suffix


def clean_file_name(path_file: Path, convention: NamingConvention = "kebab-case") -> str:
    """Limpia el nombre y la extensión; devuelve vacío si falta un nombre válido."""
    name = clean_name(path_file.stem, convention)
    if not name:
        return ""
    extension = clean_name(path_file.suffix[1:])
    return f"{name}.{extension}" if extension else name


def clean_directory_name(
    path_dir: Path, convention: NamingConvention = "kebab-case",
) -> str:
    """Limpia el nombre eliminando los prefijos numéricos iniciales."""
    title = re.sub(r'^(?:\d+[\s_\.·•-]+)+', '', path_dir.name).strip()
    return clean_name(title, convention)
