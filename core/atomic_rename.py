"""Renombrado exclusivo mediante la operación nativa del sistema."""

import ctypes
import errno
import os
import sys
from functools import cache
from pathlib import Path


_AT_FDCWD = -100
_RENAME_NOREPLACE = 1  # Linux


@cache
def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def rename_without_overwrite(source: Path, target: Path) -> None:
    if not sys.platform.startswith("linux"):
        raise OSError(errno.ENOTSUP, "PathAtlas solo admite Linux")
    libc = _libc()
    if not hasattr(libc, "renameat2"):
        raise OSError(errno.ENOTSUP, "Renombrado exclusivo no disponible")
    result = libc.renameat2(
        _AT_FDCWD, os.fsencode(source), _AT_FDCWD, os.fsencode(target), _RENAME_NOREPLACE,
    )
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), target)
