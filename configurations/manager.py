"""Carga y validación de una configuración JSON por ejecución."""

import json
import logging
from pathlib import Path

from .validator import Config, validate_document


def load_config(config_path: Path) -> Config:
    """Lee y valida el archivo una vez, convirtiendo su ruta relativa a absoluta."""
    if not config_path.is_absolute():
        config_path = config_path.resolve()
    with config_path.open('r', encoding='utf-8') as file:
        data = json.load(file)

    config = validate_document(data)
    logging.info("Config loaded successfully from: %s", config_path)
    return config
