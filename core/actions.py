"""Resolución de colisiones, orden y ejecución segura de renombrados."""

import logging
import uuid
from collections.abc import Iterable
from pathlib import Path

from core.traversal import PreparedNames
from core.atomic_rename import rename_without_overwrite
from utils.text_utils import NamingConvention, clean_directory_name, clean_file_name



def _prepared_name(
    path: Path, is_directory: bool, convention: NamingConvention,
    names: PreparedNames | None,
) -> str:
    # El tipo se comprueba de nuevo en disco; no se reutiliza si ha cambiado.
    key = (path, is_directory, convention)
    if names is not None and key in names:
        return names[key]
    cleaner = clean_directory_name if is_directory else clean_file_name
    cleaned = cleaner(path, convention)
    if names is not None:
        names[key] = cleaned
    return cleaned


def _unique_path(
    base_path: Path, reserved_paths: set[Path] | None = None,
    is_directory: bool = False,
) -> Path:
    """Busca un destino libre usando UUID si hay colisiones en disco o en el plan."""
    reserved = reserved_paths if reserved_paths is not None else set()
    if base_path not in reserved and not (base_path.is_symlink() or base_path.exists()):
        return base_path
    stem = base_path.name if is_directory else base_path.stem
    suffix = "" if is_directory else base_path.suffix
    while True:
        candidate = base_path.parent / f"{stem}({uuid.uuid4().hex}){suffix}"
        if candidate not in reserved and not (candidate.is_symlink() or candidate.exists()):
            return candidate


def resolve_name_path(
    base_path: Path, reserved_paths: set[Path] | None = None,
    *, file_convention: NamingConvention = "kebab-case",
    directory_convention: NamingConvention = "kebab-case",
    prepared_names: PreparedNames | None = None,
) -> Path | None:
    """Limpia el nombre y resuelve colisiones con disco y destinos reservados.

    Omite enlaces simbólicos como origen. Un nombre vacío o inválido genera
    ValueError para que el plan lo registre y continúe con el resto del lote.
    """
    if base_path.is_symlink():
        return None

    new_name = ""

    is_directory = base_path.is_dir()
    if is_directory:
        new_name = _prepared_name(base_path, True, directory_convention, prepared_names)
    elif base_path.is_file():
        new_name = _prepared_name(base_path, False, file_convention, prepared_names)

    if not new_name or new_name in {".", ".."}:
        raise ValueError(f"new name is empty: {base_path}")

    final_name: Path = base_path.parent / new_name

    if final_name.name == base_path.name:
        return final_name

    if (
        final_name.name.casefold() == base_path.name.casefold()
        and (reserved_paths is None or final_name not in reserved_paths)
        and not final_name.is_symlink()
        and final_name.exists()
        and final_name.samefile(base_path)
        # Un enlace duro tiene su propia entrada con el nombre de destino.
        and all(entry.name != new_name for entry in base_path.parent.iterdir())
    ):
        return final_name

    return _unique_path(final_name, reserved_paths, is_directory)


def organize_for_depth_and_alphabetical(list_items: Iterable[Path]) -> list[Path]:
    return sorted(list_items, key=lambda part: (-len(part.parts), part))


def build_rename_plan(
    list_items: Iterable[Path], *, file_convention: NamingConvention = "kebab-case",
    directory_convention: NamingConvention = "kebab-case",
    prepared_names: PreparedNames | None = None,
    discarded_paths: list[Path] | None = None,
) -> list[tuple[Path, Path]]:
    """Valida el lote antes de modificarlo y reserva los destinos válidos."""
    names = dict(prepared_names) if prepared_names is not None else {}
    plan: list[tuple[Path, Path]] = []
    reserved_paths: set[Path] = set()
    for item in list_items:
        try:
            new_path = resolve_name_path(
                item, reserved_paths, file_convention=file_convention,
                directory_convention=directory_convention, prepared_names=names,
            )
            if new_path is None or new_path.name == item.name:
                continue
            discarded = _confirm_name_loss(
                item, new_path, file_convention=file_convention,
                directory_convention=directory_convention, prepared_names=names,
            )
            if discarded:
                if discarded_paths is not None:
                    discarded_paths.extend(discarded)
                continue
            reserved_paths.add(new_path)
            plan.append((item, new_path))
        except ValueError as error:
            logging.error("Invalid name — skipping %s: %s", item, error)
        except PermissionError:
            logging.error("Permission denied — cannot access item: %s", item)
        except OSError as error:
            logging.error("OS error while validating %s: %s", item, error)
    return plan


def _confirm_name_loss(
    item: Path, new_path: Path, *,
    file_convention: NamingConvention = "kebab-case",
    directory_convention: NamingConvention = "kebab-case",
    prepared_names: PreparedNames | None = None,
) -> list[Path]:
    """Devuelve el origen descartado (o una lista vacía), sin contar UUID.

    Incluye archivos y directorios; las rutas reflejan el momento del plan.
    """
    cleaned_name = (
        _prepared_name(item, True, directory_convention, prepared_names) if item.is_dir()
        else _prepared_name(item, False, file_convention, prepared_names)
    )
    lost_characters = len(item.name) - len(cleaned_name)
    if lost_characters <= 0:
        return []

    logging.warning(
        "Se omite %s por pérdida de caracteres: original=%r (%d caracteres), "
        "nuevo=%r; nombre limpio=%r (%d caracteres). "
        "Pérdida: %d caracteres (%.1f%%), antes de sufijos de colisión.",
        item, item.name, len(item.name), new_path.name, cleaned_name,
        len(cleaned_name), lost_characters, lost_characters / len(item.name) * 100,
    )
    return [item]


def rename_files_and_directories(
    list_items: Iterable[Path], is_dry_run: bool, *,
    file_convention: NamingConvention = "kebab-case",
    directory_convention: NamingConvention = "kebab-case",
    prepared_names: PreparedNames | None = None,
) -> list[Path]:
    """Devuelve las rutas originales descartadas por pérdida de caracteres."""
    discarded_paths: list[Path] = []
    plan = build_rename_plan(
        list_items, discarded_paths=discarded_paths, file_convention=file_convention,
        directory_convention=directory_convention, prepared_names=prepared_names,
    )
    for item, new_path in plan:
        try:
            if is_dry_run:
                logging.info(
                    "[DRY RUN] Would rename: %s -> %s", item, new_path,
                    extra={"rename_source": item, "rename_target": new_path},
                )
                continue
            if item.is_symlink():
                logging.error("Source is now a symbolic link — skipping %s", item)
                continue
            rename_without_overwrite(item, new_path)
            logging.info(
                "[RENAME] %s -> %s", item, new_path,
                extra={"rename_source": item, "rename_target": new_path},
            )
        except FileExistsError:
            logging.error("Destination is occupied — skipping %s -> %s", item, new_path)
        except PermissionError:
            logging.error("Permission denied — could not rename: %s -> %s", item, new_path)
        except OSError as error:
            logging.error("OS error while renaming %s: %s", item, error)
    return discarded_paths
