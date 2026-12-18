# import enum
import os
from pathlib import Path
from typing import Final, Literal


DEFAULT_MIN_LEN: Final = 1
INVALID_CHAR_ERR_MSG_TMPL: Final = "invalids=({invalid})"

def _get_limits_bytes(
    directory: Path, limit: Literal["PC_NAME_MAX", "PC_PATH_MAX"]
) -> int | None:
    """Consulta un límite del sistema; devuelve None si no está disponible.

    Los límites se expresan en bytes. PC_PATH_MAX incluye el terminador nulo.
    Una ruta inaccesible o un límite indeterminado también devuelve None.
    """
    if directory is None:
        raise ValueError("directory cannot be None")
    if limit not in ("PC_NAME_MAX", "PC_PATH_MAX"):
        raise ValueError(f"unsupported limit: {limit!r}")

    try:
        value = os.pathconf(directory, limit)
    except (OSError, ValueError, AttributeError):
        # Ruta inaccesible, consulta no soportada o pathconf no disponible.
        return None

    return None if value == -1 else value


def get_limits_bytes_name(directory: Path) -> int | None:
    """Devuelve el límite en bytes de un nombre, si está disponible."""
    return _get_limits_bytes(directory, "PC_NAME_MAX")


def get_limit_bytes_path(directory: Path) -> int | None:
    """Devuelve PC_PATH_MAX en bytes, incluido el terminador nulo."""
    return _get_limits_bytes(directory, "PC_PATH_MAX")


def _resolve_max_len(max_len: int, limit: int | None) -> int:
    """Combina el límite solicitado con el consultado, sin valores fijos."""
    if limit is None:
        if max_len <= 0:
            raise ValueError("filesystem limit unavailable; provide an explicit max_len")
        return max_len
    if limit < 1:
        raise ValueError("filesystem limit must be positive")
    return limit if max_len <= 0 else min(max_len, limit)



#
# _NTFS_RESERVED_FILE_NAMES: Final = (
#     "$Mft",
#     "$MftMirr",
#     "$LogFile",
#     "$Volume",
#     "$AttrDef",
#     "$Bitmap",
#     "$Boot",
#     "$BadClus",
#     "$Secure",
#     "$Upcase",
#     "$Extend",
#     "$Quota",
#     "$ObjId",
#     "$Reparse",
# )  # Only in root directory


# @enum.unique
# class Platform(enum.Enum):
#      """
#      Platform specifier enumeration.
#      """

    #: POSIX compatible platform.
     # POSIX = "POSIX"

    #: platform independent. note that absolute paths cannot specify this.
     # UNIVERSAL = "universal"
     #
     # LINUX = "Linux"
     # WINDOWS = "Windows"
     # MACOS = "macOS"
