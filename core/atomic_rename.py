"""Renombrado exclusivo mediante la operación nativa del sistema."""

import ctypes
import errno
import os
import sys
from functools import cache
from pathlib import Path


_AT_FDCWD = -100
_RENAME_NOREPLACE = 1  # Linux
_RENAME_EXCL = 4  # Darwin


@cache
def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def rename_without_overwrite(source: Path, target: Path) -> None:
    if sys.platform == "win32":
        # En Windows os.rename rechaza un destino ocupado.
        os.rename(source, target)
        return

    old, new = os.fsencode(source), os.fsencode(target)
    libc = _libc()
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        result = libc.renameat2(_AT_FDCWD, old, _AT_FDCWD, new, _RENAME_NOREPLACE)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        result = libc.renamex_np(old, new, _RENAME_EXCL)
    else:
        raise OSError(errno.ENOTSUP, "Renombrado exclusivo no disponible")
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)
