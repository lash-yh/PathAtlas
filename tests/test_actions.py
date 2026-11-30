import pytest
from pathlib import Path
from uuid import UUID
from pytest_mock import MockerFixture

from core.actions import (
    _unique_path,
    resolve_name_path,
    organize_for_depth_and_alphabetical,
    rename_files_and_directories,
)


def test_unique_path_no_collision(mocker: MockerFixture) -> None:
    # Si la ruta no existe, debe retornar la original
    path = Path("/tmp/documento.txt")
    mocker.patch.object(Path, "exists", return_value=False)
    generate = mocker.patch("core.actions.uuid.uuid4")

    assert _unique_path(path) == path
    generate.assert_not_called()

def test_unique_path_with_collision(mocker: MockerFixture, uuid_hex: str) -> None:
    # Simular que documento.txt existe y el destino con UUID está libre.
    path = Path("/tmp/documento.txt")

    def mock_exists(self: Path) -> bool:
        if self.name == "documento.txt":
            return True
        return False

    mocker.patch.object(Path, "exists", autospec=True, side_effect=mock_exists)

    result = _unique_path(path)
    assert result == Path(f"/tmp/documento({uuid_hex}).txt")


@pytest.mark.parametrize("collision", ["file", "directory", "reserved", "symlink"])
@pytest.mark.parametrize("is_directory", [False, True])
def test_unique_path_retries_uuid_collisions(
    tmp_path: Path, mocker: MockerFixture, collision: str, is_directory: bool,
) -> None:
    base = tmp_path / "documento.v1"
    base.touch()
    stem = "documento.v1" if is_directory else "documento"
    suffix = "" if is_directory else ".v1"
    occupied = tmp_path / f"{stem}({UUID(int=1).hex}){suffix}"
    reserved: set[Path] = set()
    if collision == "file":
        occupied.touch()
    elif collision == "directory":
        occupied.mkdir()
    elif collision == "symlink":
        occupied.symlink_to(tmp_path / "missing")
    else:
        reserved.add(occupied)
    generate = mocker.patch(
        "core.actions.uuid.uuid4", side_effect=[UUID(int=1), UUID(int=2)],
    )

    assert _unique_path(base, reserved, is_directory) == (
        tmp_path / f"{stem}({UUID(int=2).hex}){suffix}"
    )
    assert generate.call_count == 2


def test_unique_path_respects_reserved_base(tmp_path: Path, uuid_hex: str) -> None:
    base = tmp_path / "documento.txt"

    assert _unique_path(base, {base}) == tmp_path / f"documento({uuid_hex}).txt"

def test_resolve_name_path_file_no_collision(mocker: MockerFixture) -> None:
    path = Path("/tmp/Documento Importante!.txt")

    mocker.patch.object(Path, "is_file", return_value=True)
    mocker.patch.object(Path, "is_dir", return_value=False)
    mocker.patch.object(Path, "exists", return_value=False)

    result = resolve_name_path(path)
    assert result == Path("/tmp/documento-importante.txt")

def test_resolve_name_path_directory(mocker: MockerFixture) -> None:
    path = Path("/tmp/01. Mi Carpeta")

    mocker.patch.object(Path, "is_file", return_value=False)
    mocker.patch.object(Path, "is_dir", return_value=True)
    mocker.patch.object(Path, "exists", return_value=False)

    result = resolve_name_path(path)
    assert result == Path("/tmp/mi-carpeta")

def test_resolve_name_path_empty_error(mocker: MockerFixture) -> None:
    path = Path("/tmp/---")
    mocker.patch.object(Path, "is_file", return_value=True)
    mocker.patch.object(Path, "is_dir", return_value=False)

    with pytest.raises(ValueError, match="new name is empty"):
        resolve_name_path(path)

def test_organize_for_depth_and_alphabetical() -> None:
    paths = [
        Path("/a/b/c/d.txt"),
        Path("/a/b.txt"),
        Path("/a/b/c.txt"),
        Path("/z/y.txt"),
        Path("/a/c.txt")
    ]

    # Validar que los elementos se ordenen primero por profundidad y luego alfabéticamente
    result = organize_for_depth_and_alphabetical(paths)

    expected = [
        Path("/a/b/c/d.txt"),  # len parts = 5
        Path("/a/b/c.txt"),    # len parts = 4
        Path("/a/b.txt"),      # len parts = 3, 'b' < 'c' < 'z'
        Path("/a/c.txt"),      # len parts = 3, 'b' < 'c' < 'z'
        Path("/z/y.txt")       # len parts = 3, 'b' < 'c' < 'z'
    ]

    assert result == expected



def test_rename_dry_run_keeps_original_file(tmp_path: Path) -> None:
    original = tmp_path / "Mi Archivo.TXT"
    original.write_text("contenido")

    rename_files_and_directories([original], is_dry_run=True)

    assert original.read_text() == "contenido"
    assert not (tmp_path / "mi-archivo.txt").exists()


def test_rename_collision_preserves_existing_file(tmp_path: Path, uuid_hex: str) -> None:
    original = tmp_path / "Mi Archivo.TXT"
    original.write_text("nuevo")
    existing = tmp_path / "mi-archivo.txt"
    existing.write_text("anterior")

    rename_files_and_directories([original], is_dry_run=False)

    assert existing.read_text() == "anterior"
    assert (tmp_path / f"mi-archivo({uuid_hex}).txt").read_text() == "nuevo"
    assert not original.exists()


def test_resolve_name_path_same_file_skips_collision(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    original = tmp_path / "Foto.TXT"
    original.write_text("contenido")
    target = tmp_path / "foto.txt"
    mocker.patch.object(Path, "exists", return_value=True)
    mocker.patch.object(Path, "samefile", return_value=True)

    assert resolve_name_path(original) == target


def test_rename_files_then_deepest_directories(tmp_path: Path) -> None:
    from core.traversal import get_name_directories, get_name_files

    child = tmp_path / "Mi Carpeta" / "Sub Carpeta"
    child.mkdir(parents=True)
    (child / "Mi Archivo.TXT").write_text("contenido")
    files = organize_for_depth_and_alphabetical(
        get_name_files(tmp_path, [])
    )
    directories = organize_for_depth_and_alphabetical(
        get_name_directories(tmp_path, [])
    )

    rename_files_and_directories(files, is_dry_run=False)
    rename_files_and_directories(directories, is_dry_run=False)

    result = tmp_path / "mi-carpeta" / "sub-carpeta" / "mi-archivo.txt"
    assert result.read_text() == "contenido"


def test_distinct_hard_link_uses_collision_suffix(tmp_path: Path, uuid_hex: str) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    target = tmp_path / "mi-archivo.txt"
    source.write_text("contenido")
    target.hardlink_to(source)
    rename_files_and_directories([source], False)
    assert not source.exists()
    assert target.samefile(tmp_path / f"mi-archivo({uuid_hex}).txt")


def test_case_only_hard_link_is_a_collision(tmp_path: Path, uuid_hex: str) -> None:
    source, target = tmp_path / "Foto.TXT", tmp_path / "foto.txt"
    source.touch()
    if target.exists():
        pytest.skip("Requiere un directorio sensible a mayúsculas")
    target.hardlink_to(source)
    assert resolve_name_path(source) == tmp_path / f"foto({uuid_hex}).txt"


def test_plan_keeps_windows_case_only_change(mocker: MockerFixture) -> None:
    from pathlib import PureWindowsPath
    from core.actions import build_rename_plan

    source = PureWindowsPath("Foto.TXT")
    target = PureWindowsPath("foto.txt")
    mocker.patch("core.actions.resolve_name_path", return_value=target)
    mocker.patch("core.actions._confirm_name_loss", return_value=True)
    assert [(old.name, new.name) for old, new in build_rename_plan([source])] == [
        ("Foto.TXT", "foto.txt"),
    ]


def test_skipped_name_does_not_reserve_destination(tmp_path: Path) -> None:
    lossy = tmp_path / "Foto!.TXT"
    safe = tmp_path / "Foto.TXT"
    lossy.touch()
    safe.write_text("contenido")
    rename_files_and_directories([lossy, safe], False)
    assert lossy.exists()
    assert (tmp_path / "foto.txt").read_text() == "contenido"


def test_unsupported_exclusive_rename_keeps_source(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.touch()
    mocker.patch("core.atomic_rename.sys.platform", "unsupported")
    mocker.patch("core.atomic_rename._libc")
    rename_files_and_directories([source], False)
    assert source.exists()
    assert not (tmp_path / "mi-archivo.txt").exists()
    assert "Renombrado exclusivo no disponible" in caplog.text
