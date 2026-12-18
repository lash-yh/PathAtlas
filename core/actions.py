"""Resolución de colisiones, orden y ejecución segura de renombrados."""

import errno
import logging
import os
import secrets
import sys
from collections.abc import Iterable
from itertools import count, islice
from pathlib import Path

from utils.text_utils import clean_directory_name, clean_file_name
from validation._const import (
    _resolve_max_len, get_limit_bytes_path, get_limits_bytes_name,
)
from validation.error import ErrorReason, ValidationError


_MAX_NUMBERED_PATH_ATTEMPTS = 50
_MAX_UNIQUE_PATH_ATTEMPTS = 100


def _absolute_entry_path(path: Path) -> Path:
    """Resuelve la ruta relativa sin seguir un enlace simbólico en su nombre final."""
    if path.is_absolute():
        return path
    if path.name == "..":
        return path.resolve()
    return path.parent.resolve() / path.name


def _unique_path(
    base_path: Path, reserved_paths: set[Path] | None = None,
    is_directory: bool = False,
) -> Path:
    """Devuelve un destino absoluto con hasta 50 sufijos numéricos y 100 tokens."""
    base_path = _absolute_entry_path(base_path)
    reserved = {_absolute_entry_path(path) for path in (reserved_paths or ())}
    return _unique_absolute_path(base_path, reserved, is_directory)


def _unique_absolute_path(
    base_path: Path, reserved: set[Path], is_directory: bool,
    source_path: Path | None = None,
) -> Path:
    """Busca un destino absoluto dentro de los límites en bytes del directorio padre."""
    name_max = _resolve_max_len(-1, get_limits_bytes_name(base_path.parent))
    path_limit = get_limit_bytes_path(base_path.parent)
    path_max = _resolve_max_len(-1, None if path_limit is None else path_limit - 1)
    _validate_path_size(base_path, name_max, path_max)
    if base_path not in reserved and not base_path.is_symlink():
        if not base_path.exists() or (
            source_path is not None and base_path.samefile(source_path)
        ):
            return base_path
    stem = base_path.name if is_directory else base_path.stem
    suffix = "" if is_directory else base_path.suffix
    for number in islice(count(1), _MAX_NUMBERED_PATH_ATTEMPTS):
        candidate = base_path.parent / f"{stem}({number}){suffix}"
        _validate_path_size(candidate, name_max, path_max)
        if candidate not in reserved and not (candidate.is_symlink() or candidate.exists()):
            return candidate
    for _ in range(_MAX_UNIQUE_PATH_ATTEMPTS):
        candidate = base_path.parent / f"{stem}({secrets.token_hex(4)}){suffix}"
        _validate_path_size(candidate, name_max, path_max)
        if candidate not in reserved and not (candidate.is_symlink() or candidate.exists()):
            return candidate
    raise FileExistsError(
        errno.EEXIST,
        f"Could not find a unique path after {_MAX_NUMBERED_PATH_ATTEMPTS} numbered "
        f"and {_MAX_UNIQUE_PATH_ATTEMPTS} token attempts",
        str(base_path),
    )


def _validate_path_size(path: Path, name_max: int, path_max: int) -> None:
    """Valida solo tamaños; conserva las reglas de normalización de text_utils."""
    for value, limit, kind in (
        (path.name, name_max, "filename"),
        (str(path), path_max, "file path"),
    ):
        byte_count = len(os.fsencode(value))
        if byte_count > limit:
            raise ValidationError(
                description=f"{kind} is too long: expected<={limit} bytes, actual={byte_count} bytes",
                reason=ErrorReason.INVALID_LENGTH,
                fs_encoding=sys.getfilesystemencoding(),
                byte_count=byte_count,
                value=value,
            )


def resolve_name_path(
    base_path: Path, reserved_paths: set[Path] | None = None,
) -> Path | None:
    """Devuelve un destino absoluto tras limpiar el nombre y resolver colisiones.

    Omite enlaces simbólicos como origen. Un nombre vacío o inválido genera
    ValueError para que el plan lo registre y continúe con el resto del lote.
    """
    base_path = _absolute_entry_path(base_path)
    reserved = {_absolute_entry_path(path) for path in (reserved_paths or ())}
    return _resolve_absolute_name_path(base_path, reserved)


def _resolve_absolute_name_path(base_path: Path, reserved_paths: set[Path]) -> Path | None:
    """Resuelve un nombre con las rutas del origen y las reservas ya absolutas."""
    if base_path.is_symlink():
        return None

    new_name = ""

    is_directory = base_path.is_dir()
    if is_directory:
        new_name: str = clean_directory_name(base_path)
    elif base_path.is_file():
        new_name: str = clean_file_name(base_path)

    if not new_name or new_name in {".", ".."}:
        raise ValueError(f"new name is empty: {base_path}")

    final_name: Path = base_path.parent / new_name

    if  final_name.name == base_path.name:
        return final_name

    return _unique_absolute_path(final_name, reserved_paths, is_directory, base_path)


def organize_for_depth_and_alphabetical(list_items: Iterable[Path]) -> list[Path]:
    """Convierte a rutas absolutas y ordena de mayor profundidad a menor."""
    absolute_items = (_absolute_entry_path(item) for item in list_items)
    return sorted(absolute_items, key=lambda part: (-len(part.parts), part))


def build_rename_plan(list_items: Iterable[Path]) -> list[tuple[Path, Path]]:
    """Valida el lote y reserva destinos, usando rutas absolutas en todo el plan."""
    plan: list[tuple[Path, Path]] = []
    reserved_paths: set[Path] = set()
    for item in list_items:
        try:
            item = _absolute_entry_path(item)
            new_path = _resolve_absolute_name_path(item, reserved_paths)
            if new_path and new_path != item:
                reserved_paths.add(new_path)
                plan.append((item, new_path))
        except ValueError as error:
            logging.error("Invalid name — skipping %s: %s", item, error)
        except PermissionError:
            logging.error("Permission denied — cannot access item: %s", item)
        except OSError as error:
            logging.error("OS error while validating %s: %s", item, error)
    return plan


def _confirm_name_loss(item: Path, new_path: Path, is_dry_run: bool) -> bool:
    """Advierte de la reducción de longitud sin contar sufijos de colisión."""
    cleaned_name = clean_directory_name(item) if item.is_dir() else clean_file_name(item)
    lost_characters = len(item.name) - len(cleaned_name)
    if lost_characters <= 4:
        return True

    logging.warning(
        "Pérdida de caracteres en %s: original=%r (%d caracteres), "
        "nuevo=%r; nombre limpio=%r (%d caracteres). "
        "Pérdida: %d caracteres (%.1f%%), antes de sufijos de colisión.",
        item, item.name, len(item.name), new_path.name, cleaned_name,
        len(cleaned_name), lost_characters, lost_characters / len(item.name) * 100,
    )
    if is_dry_run:
        return True
    try:
        answer = input("¿Confirmar este renombrado? [s/N]: ").strip().casefold()
    except (EOFError, OSError):
        logging.warning("Sin respuesta disponible — se omite %s", item)
        return False
    if answer in {"s", "si", "sí", "y", "yes"}:
        return True
    logging.info("Renombrado rechazado — se omite %s", item)
    return False


def rename_files_and_directories(list_items: Iterable[Path], is_dry_run: bool) -> None:
    plan = build_rename_plan(list_items)
    for item, new_path in plan:
        try:
            if not _confirm_name_loss(item, new_path, is_dry_run):
                continue
            if is_dry_run:
                logging.info(
                    "[DRY RUN] Would rename: %s -> %s", item, new_path,
                    extra={"rename_source": item, "rename_target": new_path},
                )
                continue
            # Un destino puede aparecer después de validar el plan.
            # No recalcularlo: la ejecución debe respetar la vista previa.
            if new_path.is_symlink() or new_path.exists():
                if new_path.is_symlink() or not new_path.samefile(item):
                    logging.error("Destination is occupied — skipping %s -> %s", item, new_path)
                    continue
            if item.is_symlink():
                logging.error("Source is now a symbolic link — skipping %s", item)
                continue
            item.rename(new_path)
            logging.info(
                "[RENAME] %s -> %s", item, new_path,
                extra={"rename_source": item, "rename_target": new_path},
            )
        except PermissionError:
            logging.error("Permission denied — could not rename: %s -> %s", item, new_path)
        except OSError as error:
            logging.error("OS error while renaming %s: %s", item, error)
