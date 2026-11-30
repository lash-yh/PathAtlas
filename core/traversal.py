"""Recorridos del sistema de archivos y selección de nombres por limpiar."""

import logging

from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from utils.text_utils import NamingConvention, clean_directory_name, clean_file_name


type DirectoryTree = dict[str, DirectoryTree | None]


@dataclass
class ScanResult:
    total_files: int = 0
    total_directories: int = 0
    pending_files: list[Path] = field(default_factory=list)
    pending_directories: list[Path] = field(default_factory=list)


def scan_entries(
    source_path: Path, ignore_list: Collection[str] = (), *,
    file_convention: NamingConvention = "kebab-case",
    directory_convention: NamingConvention = "kebab-case",
) -> ScanResult:
    """Cuenta entradas y recoge solo las rutas pendientes en un único recorrido."""
    result = ScanResult()
    ignored = frozenset(ignore_list)
    def _visit(
            directory: Path
    ) -> None:
        try:
            for item in directory.iterdir():
                if item.name.startswith(".") or item.is_symlink():
                    continue
                if item.is_dir():
                    if item.name in ignored:
                        continue
                    result.total_directories += 1
                    if clean_directory_name(item, directory_convention) != item.name:
                        result.pending_directories.append(item)
                    _visit(item)
                elif item.is_file():
                    result.total_files += 1
                    if clean_file_name(item, file_convention) != item.name:
                        result.pending_files.append(item)
        except PermissionError:
            logging.error(
                "Permission denied — cannot read directory contents: %s", directory,
            )

    _visit(source_path)
    return result


def get_name_files(
        source_path: Path, ignore_list: Collection[str] = (), *, only_pending: bool = True,
        convention: NamingConvention = "kebab-case",
) -> Iterator[Path]:
    """Selecciona archivos; only_pending=False incluye los ya normalizados."""
    try:
        for item in source_path.iterdir():
            if str(item.name).startswith("."):
                continue
            if item.is_symlink():
                continue

            if item.is_dir():
                if item.name in ignore_list:
                    continue

                yield from get_name_files(
                    item, ignore_list, only_pending=only_pending, convention=convention,
                )

            elif item.is_file():
                if not only_pending or clean_file_name(item, convention) != item.name:
                    yield item
    except PermissionError:
        logging.error("Permission denied — cannot read directory contents: %s", source_path)


def get_name_directories(
    source_path: Path, ignore_list: Collection[str] = (), *, only_pending: bool = True,
    convention: NamingConvention = "kebab-case",
) -> Iterator[Path]:
    """Selecciona directorios; only_pending=False incluye los ya normalizados."""
    try:
        for item in source_path.iterdir():
            if str(item.name).startswith("."):
                continue
            if item.is_symlink():
                continue

            if item.is_dir():
                if item.name in ignore_list:
                    continue

                if not only_pending or clean_directory_name(item, convention) != item.name:
                    yield item

                yield from get_name_directories(
                    item, ignore_list, only_pending=only_pending, convention=convention,
                )
    except PermissionError:
        logging.error("Permission denied — cannot read directory contents: %s", source_path)



def build_directory_tree(base_path: Path, ignore_list: Collection[str]) -> DirectoryTree:
    tree: DirectoryTree = {}
    try:
        for item in base_path.iterdir():
            if item.is_symlink():
                continue
            if item.name in ignore_list:
                continue

            if item.is_dir():
                tree[item.name] = build_directory_tree(item, ignore_list)

            elif item.is_file():
                tree[item.name] = None

    except PermissionError:
        logging.error("Permission denied — skipping directory tree at: %s", base_path)

    return tree
