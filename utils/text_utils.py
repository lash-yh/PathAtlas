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


_COLLISION_SUFFIX = re.compile(r"(?<=.)\([0-9a-f]{32}\)$", re.IGNORECASE)
_LEADING_DIGITS = re.compile(r"\d+")
_CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_SYMBOL_BEFORE_CAPITAL = re.compile(r"(?<=[^a-zA-Z0-9])(?=[A-Z])")
_SEPARATORS = re.compile(r"""[\s_·•'".,*?!¡¿-]+""")
_DIRECTORY_PREFIX = re.compile(r"^(?:\d+ )+")


def clean_name(name: str, convention: NamingConvention = "kebab-case") -> str:
    """Normaliza tildes, mayúsculas y espacios conservando signos compatibles.

    Conserva símbolos como +, #, % y paréntesis. Los caracteres
    reservados <>:"/\\| y los de control se sustituyen por espacios.
    Las comillas, puntos, comas, el punto medio ·, la viñeta • y los signos *?!¡¿
    se convierten en separadores, igual que los espacios.
    """
    return _clean_name(name, convention, strip_directory_prefix=False)


def _clean_name(name: str, convention: NamingConvention, *, strip_directory_prefix: bool) -> str:
    if convention not in NAMING_CONVENTIONS:
        raise ValueError(f"Unknown naming convention: {convention}")
    # Los UUID de colisión permanecen intactos incluso con nombres en mayúsculas.
    collision = _COLLISION_SUFFIX.search(name)
    collision_suffix = collision.group().lower() if collision else ""
    title = name[:collision.start()] if collision else name
    characters: list[str] = []
    for char in udd.normalize("NFKD", title):
        category = udd.category(char)
        if category == "Mn":
            continue
        if char in _INVALID_CHARACTERS or category.startswith("C"):
            char = " "
        characters.append(char)

    cleaned = _SEPARATORS.sub(" ", "".join(characters))
    if strip_directory_prefix:
        cleaned = _DIRECTORY_PREFIX.sub("", cleaned.lstrip())
        if not cleaned and collision_suffix:
            # Tras quitar la numeración, el UUID puede ser el título completo.
            cleaned, collision_suffix = collision_suffix, ""
    # No convertir un año pegado al título en un prefijo numérico eliminable.
    leading_digits = _LEADING_DIGITS.match(cleaned)
    prefix_length = leading_digits.end() if leading_digits else 0
    cleaned = cleaned[:prefix_length] + _CASE_BOUNDARY.sub(" ", cleaned[prefix_length:])
    if convention in {"camelCase", "CamelCase", "PascalCase"}:
        cleaned = _SYMBOL_BEFORE_CAPITAL.sub(" ", cleaned)
    words = cleaned.lower().split()
    if not words:
        return ""

    match convention:
        case "kebab-case":
            result = "-".join(words)
        case "snake_case":
            result = "_".join(words)
        case "SCREAMING_SNAKE_CASE":
            result = "_".join(words).upper()
        case "camelCase":
            result = words[0] + "".join(w[0].upper() + w[1:] for w in words[1:])
        case "CamelCase" | "PascalCase":
            result = "".join(w[0].upper() + w[1:] for w in words)
        case _:
            raise ValueError(f"Unknown naming convention: {convention}")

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
    return _clean_name(path_dir.name, convention, strip_directory_prefix=True)
