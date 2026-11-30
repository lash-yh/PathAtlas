"""Lectura y escritura de instantáneas de directorios en JSON."""

import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from core.traversal import DirectoryTree


@contextmanager
def _snapshot_lock(path: Path) -> Iterator[None]:
    """Serializa lectura y reemplazo aunque cambie el inodo de la instantánea."""
    if os.name == "nt":
        import msvcrt

        # El archivo de bloqueo permanece para que todos abran la misma entrada.
        lock_path = path.with_name(f".{path.name}.lock")
        with lock_path.open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            yield
    else:
        import fcntl

        directory = os.open(path.parent, os.O_RDONLY)
        try:
            fcntl.flock(directory, fcntl.LOCK_EX)
            yield
        finally:
            os.close(directory)


def save_structure_directories(structure_path: Path | None, new_structure: DirectoryTree) -> None:
    if structure_path is None:
        return

    try:
        with _snapshot_lock(structure_path):
            _update_snapshot(structure_path, new_structure)
    except (OSError, ValueError, TypeError) as error:
        logging.error("Error al guardar la estructura de directorios en %s: %s", structure_path, error)


def _update_snapshot(structure_path: Path, new_structure: DirectoryTree) -> None:
    temporary_path: Path | None = None
    try:
        try:
            with structure_path.open(encoding="utf-8") as source:
                structure = json.load(source)
        except FileNotFoundError:
            structure = {}
        if not isinstance(structure, dict):
            logging.error("La instantánea %s debe contener un objeto JSON", structure_path)
            return
        structure.update(new_structure)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=structure_path.parent, delete=False,
        ) as output:
            temporary_path = Path(output.name)
            json.dump(structure, output, indent=4, ensure_ascii=False)
        temporary_path.replace(structure_path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
