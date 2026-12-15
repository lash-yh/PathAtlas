"""API interna de configuración de PathAtlas."""

from .manager import load_config
from .validator import Config

__all__ = ["Config", "load_config"]
