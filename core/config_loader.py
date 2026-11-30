"""Carga y validación de una configuración TOML por ejecución."""
import logging
import tomlkit
from pathlib import Path
from typing import TypedDict, cast
from utils.text_utils import NAMING_CONVENTIONS, NamingConvention


class NamingConfig(TypedDict):
    files: NamingConvention
    directories: NamingConvention


class Config(TypedDict):
    mount_point_label: str | None
    ignore: list[str]
    naming: NamingConfig


def load_config(config_path: Path) -> Config:
    """Lee el TOML una vez; las consultas posteriores usan el resultado en memoria.

    Propaga errores de lectura y genera ValueError si el esquema es inválido.
    Las claves opcionales usan valores predeterminados. TOML admite comentarios
    nativos y las claves adicionales se ignoran.
    """
    with config_path.open('r', encoding='utf-8') as file:
        data = tomlkit.load(file).unwrap()

    ignore = data.get("ignore", [])
    if not isinstance(ignore, list) or not all(isinstance(name, str) for name in ignore):
        raise ValueError("Config 'ignore' must be a list of strings")
    label = data.get("mount_point_label")
    if label is not None and (not isinstance(label, str) or not label.strip()):
        raise ValueError("Config 'mount_point_label' must be a non-empty string")

    naming = data.get("naming", {})
    if not isinstance(naming, dict):
        raise ValueError("Config 'naming' must be a table")
    conventions: NamingConfig = {"files": "kebab-case", "directories": "kebab-case"}
    for key in ("files", "directories"):
        value = naming.get(key, "kebab-case")
        if not isinstance(value, str) or value not in NAMING_CONVENTIONS:
            raise ValueError(
                f"Config 'naming.{key}' must be one of: {', '.join(NAMING_CONVENTIONS)}"
            )
        conventions[key] = cast(NamingConvention, value)

    logging.info("Config loaded successfully from: %s", config_path)
    return {"mount_point_label": label, "ignore": ignore, "naming": conventions}
