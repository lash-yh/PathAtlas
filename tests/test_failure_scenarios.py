"""Reproducciones aisladas de fallos pendientes, sin corregir producción.

Los xfail estrictos expresan la garantía deseada. Usar --runxfail para ver
las aserciones que falla la implementación actual.
"""

import errno
import logging
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core.actions import organize_for_depth_and_alphabetical, rename_files_and_directories
from core.traversal import get_name_directories, get_name_files


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="La comprobación del destino no es atómica con rename")
def test_destination_created_at_rename_is_not_overwritten(
    tmp_path: Path, mocker: MockerFixture,
) -> None:
    source = tmp_path / "Informe.TXT"
    source.write_text("original")
    target = tmp_path / "informe.txt"
    original_rename = Path.rename

    def concurrent_rename(path: Path, destination: Path) -> Path:
        # Intercalar otro escritor después de exists(), justo antes del syscall.
        destination.write_text("otro proceso")
        return original_rename(path, destination)

    mocker.patch.object(Path, "rename", autospec=True, side_effect=concurrent_rename)
    rename_files_and_directories([source], False)

    assert target.read_text() == "otro proceso"
    assert source.read_text() == "original"


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="Un ancestro puede sustituirse por un symlink tras validar")
def test_parent_replaced_by_symlink_cannot_rename_outside_selection(
    tmp_path: Path, mocker: MockerFixture,
) -> None:
    selected = tmp_path / "selected"
    parent = selected / "child"
    parent.mkdir(parents=True)
    source = parent / "Informe.TXT"
    source.write_text("dentro")
    outside = tmp_path / "outside"
    outside.mkdir()
    external = outside / source.name
    external.write_text("fuera")
    original_rename = Path.rename

    def concurrent_rename(path: Path, destination: Path) -> Path:
        original_rename(parent, selected / "parked")
        parent.symlink_to(outside, target_is_directory=True)
        return original_rename(path, destination)

    mocker.patch.object(Path, "rename", autospec=True, side_effect=concurrent_rename)
    rename_files_and_directories([source], False)

    assert external.exists(), "Se renombró un archivo fuera del árbol seleccionado"
    assert external.read_text() == "fuera"
    assert not (outside / "informe.txt").exists()


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="rename entre dos enlaces duros al mismo inode no hace nada")
def test_hardlink_collision_does_not_report_a_noop_as_rename(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "Informe.TXT"
    source.write_text("conservar")
    target = tmp_path / "informe.txt"
    target.hardlink_to(source)

    with caplog.at_level(logging.INFO):
        rename_files_and_directories([source], False)

    assert target.read_text() == "conservar"
    assert not source.exists(), "Se informa RENAME pero el origen sigue pendiente"


@pytest.mark.parametrize("name, ignore", [
    ("---.Secret", []),
    ("Build", ["build"]),
], ids=["becomes-hidden", "becomes-ignored"])
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="El destino vuelve invisible un subárbol para el escáner")
def test_renamed_directory_remains_visible_to_the_final_scan(
    tmp_path: Path, name: str, ignore: list[str],
) -> None:
    directory = tmp_path / name
    directory.mkdir()
    (directory / "contenido.txt").write_text("conservar")
    before_files = list(get_name_files(tmp_path, ignore, only_pending=False))
    directories = organize_for_depth_and_alphabetical(get_name_directories(tmp_path, ignore))

    rename_files_and_directories(directories, False)

    physical_files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert len(physical_files) == 1
    assert physical_files[0].read_text() == "conservar"
    assert len(list(get_name_files(tmp_path, ignore, only_pending=False))) == len(before_files)


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="La vista previa y --run generan tokens independientes")
def test_preview_matches_execution_after_fifty_numbered_collisions(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "Informe.TXT"
    source.write_text("original")
    for number in range(51):
        suffix = f"({number})" if number else ""
        (tmp_path / f"informe{suffix}.txt").write_text(f"ocupante-{number}")
    mocker.patch("core.actions.secrets.token_hex", side_effect=["deadbeef", "cafebabe"])

    with caplog.at_level(logging.INFO):
        rename_files_and_directories([source], True)
        rename_files_and_directories([source], False)

    targets = [record.rename_target for record in caplog.records if hasattr(record, "rename_target")]
    assert len(targets) == 2
    assert targets[1].read_text() == "original"
    assert all((tmp_path / f"informe{f'({n})' if n else ''}.txt").read_text() == f"ocupante-{n}"
               for n in range(51))
    assert targets[0] == targets[1]


@pytest.mark.parametrize("select", [get_name_files, get_name_directories])
@pytest.mark.xfail(strict=True, raises=FileNotFoundError, reason="El recorrido solo captura PermissionError")
def test_disappearing_directory_does_not_abort_traversal(
    tmp_path: Path, mocker: MockerFixture, select: Callable[[Path], Iterator[Path]],
) -> None:
    original_iterdir = Path.iterdir
    vanished = tmp_path / "vanished"
    vanished.mkdir()

    def unstable_iterdir(path: Path) -> Iterator[Path]:
        if path == vanished:
            raise FileNotFoundError(errno.ENOENT, "Desapareció durante el escaneo", str(path))
        return original_iterdir(path)

    mocker.patch.object(Path, "iterdir", autospec=True, side_effect=unstable_iterdir)
    list(select(tmp_path))


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="La CLI devuelve 0 aunque omita un nombre inválido")
def test_cli_returns_failure_when_a_requested_rename_is_invalid(tmp_path: Path) -> None:
    (tmp_path / "config.json").write_text('{"ignore": []}')
    root = tmp_path / "selected"
    root.mkdir()
    source = root / "---"
    source.write_text("conservar")
    script = Path(__file__).resolve().parents[1] / "main.py"

    result = subprocess.run(
        [sys.executable, str(script), "path", str(root), "--run"],
        cwd=tmp_path, input="", capture_output=True, text=True, timeout=10,
    )

    assert "Invalid name" in result.stderr
    assert source.read_text() == "conservar"
    assert result.returncode != 0, result.stderr


# La dependencia ya se retiró; conservar activa la comprobación de importación.
# @pytest.mark.xfail(strict=True, raises=AssertionError, reason="pathvalidate se importa en producción pero solo es dependencia dev")
def test_runtime_import_works_with_only_declared_runtime_dependencies() -> None:
    root = Path(__file__).resolve().parents[1]
    # -S excluye site-packages: actualmente no hay dependencias de ejecución.
    result = subprocess.run(
        [sys.executable, "-S", "-c", "import utils.text_utils"],
        cwd=root, capture_output=True, text=True, timeout=10,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("dry_run", [True, False])
def test_nested_collision_control_preserves_contents_and_ignored_files(
    tmp_path: Path, dry_run: bool,
) -> None:
    parent = tmp_path / "Mi Carpeta"
    parent.mkdir()
    (parent / "Á.TXT").write_text("nuevo")
    (parent / "a.txt").write_text("existente")
    ignored = tmp_path / "ignored"
    ignored.mkdir()
    (ignored / "No Tocar.TXT").write_text("protegido")
    files = organize_for_depth_and_alphabetical(get_name_files(tmp_path, ["ignored"]))
    directories = organize_for_depth_and_alphabetical(get_name_directories(tmp_path, ["ignored"]))

    rename_files_and_directories([*files, *directories], dry_run)

    actual = parent if dry_run else tmp_path / "mi-carpeta"
    assert (actual / ("Á.TXT" if dry_run else "a(1).txt")).read_text() == "nuevo"
    assert (actual / "a.txt").read_text() == "existente"
    assert (ignored / "No Tocar.TXT").read_text() == "protegido"
