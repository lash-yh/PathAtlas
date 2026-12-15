"""Validación de las opciones de PathAtlas."""

from typing import TypedDict


class Config(TypedDict):
    ignore: list[str]


def validate_document(data: object) -> Config:
    """Valida las exclusiones y descarta las claves adicionales."""
    if not isinstance(data, dict):
        raise ValueError("Config must be a JSON object")
    ignore = data.get("ignore", [])
    if not isinstance(ignore, list) or not all(isinstance(name, str) for name in ignore):
        raise ValueError("Config 'ignore' must be a list of strings")
    return {"ignore": ignore}
