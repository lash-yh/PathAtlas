from pathlib import Path
import argparse
import logging
from core.actions import (
    organize_for_depth_and_alphabetical,
    rename_files_and_directories,
)
from core.config_loader import load_config
from core.mounts import find_ssd_mount_point
from core.traversal import scan_entries


class _RenameLogFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(levelname)s: %(message)s")
        self._last_directory: Path | None = None

    def format(self, record: logging.LogRecord) -> str:
        source = getattr(record, "rename_source", None)
        target = getattr(record, "rename_target", None)
        if source is None or target is None:
            self._last_directory = None
            return super().format(record)

        rename = f"{source.name} -> {target.name}"
        if source.parent == self._last_directory:
            return rename
        self._last_directory = source.parent
        return f"{source.parent}\n{rename}"


def _configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_RenameLogFormatter())
    handler.addFilter(
        lambda record: record.levelno >= logging.WARNING
        or hasattr(record, "rename_source")
        or getattr(record, "scan_summary", False)
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def _directory_path(value: str) -> Path:
    try:
        path = Path(value).expanduser().resolve()
        if path.is_dir():
            return path
    except (OSError, RuntimeError) as error:
        raise argparse.ArgumentTypeError(f"Cannot access directory: {value}") from error
    raise argparse.ArgumentTypeError(f"Path does not exist or is not a directory: {value}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Rename your files and directories")
    parser.add_argument('--run', action='store_true', help='Apply renames')
    subcommands = parser.add_subparsers(dest='command')
    path_parser = subcommands.add_parser('path', help='Work on a directory supplied explicitly')
    path_parser.add_argument('directory', type=_directory_path, help='Directory to scan recursively')
    path_parser.add_argument(
        '--run', action='store_true', default=argparse.SUPPRESS, help='Apply renames'
    )
    return parser


def main() -> None:
    _configure_logging()

    parser = _build_parser()
    args = parser.parse_args()

    dry_run = not args.run

    config_path = Path.cwd() / "config.toml"
    try:
        config = load_config(config_path)
    except (OSError, ValueError) as error:
        logging.error("Cannot load config from %s: %s", config_path, error)
        parser.exit(2)
    ignore_list = frozenset(config["ignore"])
    file_convention = config["naming"]["files"]
    directory_convention = config["naming"]["directories"]

    if args.command == 'path':
        source_path = args.directory
    else:
        mount_label = config["mount_point_label"]
        if not mount_label:
            logging.error("Config 'mount_point_label' is required for drive detection")
            parser.exit(2)
        source_path = find_ssd_mount_point(mount_label)
        if not source_path:
            logging.error("Drive with label '%s' not found in disk partitions", mount_label)
            return

    before = scan_entries(
        source_path, ignore_list, file_convention=file_convention,
        directory_convention=directory_convention,
    )
    before_files, before_directories = before.total_files, before.total_directories
    logging.info(
        "Antes de la normalización: %d archivos y %d directorios",
        before_files, before_directories, extra={"scan_summary": True},
    )

    files = organize_for_depth_and_alphabetical(before.pending_files)

    directories = organize_for_depth_and_alphabetical(before.pending_directories)

    logging.info(
        "Recorrido inicial: %d archivos y %d directorios pendientes de renombrar",
        len(files), len(directories), extra={"scan_summary": True},
    )

    rename_files_and_directories(
        [*files, *directories], dry_run, file_convention=file_convention,
        directory_convention=directory_convention,
    )

    after = scan_entries(
        source_path, ignore_list, file_convention=file_convention,
        directory_convention=directory_convention,
    )
    after_files, after_directories = after.total_files, after.total_directories
    logging.info(
        "Después de la normalización: %d archivos y %d directorios",
        after_files, after_directories, extra={"scan_summary": True},
    )
    if (before_files, before_directories) == (after_files, after_directories):
        logging.info(
            "Verificación de conteos: coinciden los totales de archivos y directorios",
            extra={"scan_summary": True},
        )
    else:
        logging.warning(
            "Verificación de conteos: los totales han cambiado "
            "(archivos: %d -> %d; directorios: %d -> %d)",
            before_files, after_files, before_directories, after_directories,
            extra={"scan_summary": True},
        )

    logging.info(
        "Recorrido final: %d archivos y %d directorios pendientes de renombrar",
        len(after.pending_files), len(after.pending_directories),
        extra={"scan_summary": True},
    )

if __name__ == "__main__":
    main()
