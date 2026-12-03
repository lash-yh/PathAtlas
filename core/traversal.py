"""Recorridos del sistema de archivos y selección de nombres por limpiar."""

import logging

from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from utils.text_utils import NamingConvention, clean_directory_name, clean_file_name


type PreparedNames = dict[tuple[Path, bool, NamingConvention], str]

type DirectoryTree = dict[str, DirectoryTree | None]


@dataclass
class ScanResult:
    prepared_names: PreparedNames = field(default_factory=dict)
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
    for item, is_directory in _walk_entries(source_path, frozenset(ignore_list)):
        convention = directory_convention if is_directory else file_convention
        cleaner = clean_directory_name if is_directory else clean_file_name
        cleaned = cleaner(item, convention)
        if is_directory:
            result.total_directories += 1
            pending = result.pending_directories
        else:
            result.total_files += 1
            pending = result.pending_files
        if cleaned != item.name:
            pending.append(item)
            result.prepared_names[item, is_directory, convention] = cleaned
    return result


def _walk_entries(
    source_path: Path, ignored: frozenset[str],
) -> Iterator[tuple[Path, bool]]:
    """Recorrido compartido; omite ocultos, enlaces y directorios excluidos."""
    try:
        for item in source_path.iterdir():
            if item.name.startswith(".") or item.is_symlink():
                continue
            if item.is_dir():
                if item.name in ignored:
                    continue
                yield item, True
                yield from _walk_entries(item, ignored)
            elif item.is_file():
                yield item, False
    except PermissionError:
        logging.error("Permission denied — cannot read directory contents: %s", source_path)


def get_name_files(
    source_path: Path, ignore_list: Collection[str] = (), *, only_pending: bool = True,
    convention: NamingConvention = "kebab-case",
) -> Iterator[Path]:
    """Selecciona archivos; only_pending=False incluye los ya normalizados."""
    for item, is_directory in _walk_entries(source_path, frozenset(ignore_list)):
        if not is_directory and (not only_pending or clean_file_name(item, convention) != item.name):
            yield item


def get_name_directories(
    source_path: Path, ignore_list: Collection[str] = (), *, only_pending: bool = True,
    convention: NamingConvention = "kebab-case",
) -> Iterator[Path]:
    """Selecciona directorios; only_pending=False incluye los ya normalizados."""
    for item, is_directory in _walk_entries(source_path, frozenset(ignore_list)):
        if is_directory and (not only_pending or clean_directory_name(item, convention) != item.name):
            yield item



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
