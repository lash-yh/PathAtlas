from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from core.traversal import (
    build_directory_tree,
    get_name_directories,
    get_name_files,
    scan_entries,
)


def test_scan_entries_counts_clean_names_and_preserves_exclusions(tmp_path: Path) -> None:
    clean_directory = tmp_path / "carpeta-limpia"
    clean_directory.mkdir()
    dirty_directory = clean_directory / "Mi Carpeta"
    dirty_directory.mkdir()
    clean_file = dirty_directory / "limpio.txt"
    clean_file.touch()
    dirty_file = tmp_path / "Mi Archivo.TXT"
    dirty_file.touch()
    invalid_file = tmp_path / "---"
    invalid_file.touch()
    # La lista de exclusiones solo se aplica a directorios.
    named_like_ignore = tmp_path / "archivo.txt"
    named_like_ignore.touch()
    (tmp_path / ".Oculto.TXT").touch()
    for name in (".Carpeta Oculta", "Ignorada"):
        excluded = tmp_path / name
        excluded.mkdir()
        (excluded / "Archivo Excluido.TXT").touch()
    (tmp_path / "Enlace Archivo.TXT").symlink_to(clean_file)
    (tmp_path / "Enlace Carpeta").symlink_to(clean_directory, target_is_directory=True)
    (tmp_path / "Enlace Roto").symlink_to(tmp_path / "missing")
    (dirty_directory / "Ciclo").symlink_to(tmp_path, target_is_directory=True)

    result = scan_entries(tmp_path, {"Ignorada", "archivo.txt"})

    assert result.total_files == 4
    assert result.total_directories == 2
    assert set(result.pending_files) == {dirty_file, invalid_file}
    assert result.pending_directories == [dirty_directory]


def test_scan_entries_respects_independent_conventions(tmp_path: Path) -> None:
    directory = tmp_path / "MiCarpeta"
    directory.mkdir()
    clean_file = directory / "mi_archivo.txt"
    clean_file.touch()
    dirty_file = directory / "OtroArchivo.TXT"
    dirty_file.touch()
    dirty_directory = tmp_path / "Otra Carpeta"
    dirty_directory.mkdir()

    result = scan_entries(
        tmp_path, file_convention="snake_case", directory_convention="CamelCase",
    )

    assert result.total_files == 2
    assert result.total_directories == 2
    assert result.pending_files == [dirty_file]
    assert result.pending_directories == [dirty_directory]


def test_scan_entries_continues_after_inaccessible_subdirectory(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    blocked = tmp_path / "Sin Acceso"
    blocked.mkdir()
    visible = tmp_path / "Archivo Visible.TXT"
    visible.touch()
    original_iterdir = Path.iterdir

    def guarded_iterdir(directory: Path) -> Iterator[Path]:
        if directory == blocked:
            raise PermissionError("Access denied")
        if directory == tmp_path:
            return iter([blocked, visible])
        return original_iterdir(directory)

    mocker.patch.object(Path, "iterdir", side_effect=guarded_iterdir, autospec=True)

    result = scan_entries(tmp_path)

    assert result.total_files == 1
    assert result.total_directories == 1
    assert result.pending_files == [visible]
    assert result.pending_directories == [blocked]
    assert f"Permission denied — cannot read directory contents: {blocked}" in caplog.text


@pytest.mark.parametrize("relative_parent", [".", "contenedor"])
def test_get_name_files_skips_hidden_entries(
    tmp_path: Path, relative_parent: str
) -> None:
    parent = tmp_path / relative_parent
    parent.mkdir(exist_ok=True)
    (parent / ".Archivo Oculto.TXT").touch()
    (parent / ".env").touch()
    hidden_directory = parent / ".Carpeta Oculta"
    hidden_directory.mkdir()
    (hidden_directory / "Archivo Interior.TXT").touch()
    visible_file = parent / "Archivo Visible.TXT"
    visible_file.touch()
    visible_directory = parent / "carpeta-visible"
    visible_directory.mkdir()
    (visible_directory / ".Otro Archivo Oculto.TXT").touch()
    nested_file = visible_directory / "Archivo Anidado.TXT"
    nested_file.touch()

    assert set(get_name_files(tmp_path)) == {visible_file, nested_file}


@pytest.mark.parametrize("relative_parent", [".", "contenedor"])
def test_get_name_directories_skips_hidden_subtrees(
    tmp_path: Path, relative_parent: str
) -> None:
    parent = tmp_path / relative_parent
    parent.mkdir(exist_ok=True)
    hidden_directory = parent / ".Carpeta Oculta"
    hidden_directory.mkdir()
    (hidden_directory / "Subcarpeta Visible").mkdir()
    (parent / ".Archivo Oculto.TXT").touch()
    visible_directory = parent / "Carpeta Visible"
    visible_directory.mkdir()
    nested_hidden_directory = visible_directory / ".Otra Carpeta Oculta"
    nested_hidden_directory.mkdir()
    (nested_hidden_directory / "Otra Subcarpeta Visible").mkdir()
    nested_directory = visible_directory / "Subcarpeta Visible"
    nested_directory.mkdir()

    assert set(get_name_directories(tmp_path)) == {
        visible_directory,
        nested_directory,
    }


def test_get_name_files(mocker: MockerFixture) -> None:
    source_path = MagicMock(spec=Path)
    source_path.is_symlink.return_value = False

    # Configurar mock de iterdir para retornar una estructura mixta
    file1 = MagicMock(spec=Path)
    file1.is_symlink.return_value = False
    file1.is_dir.return_value = False
    file1.is_file.return_value = True
    file1.name = "Archivo Uno.TXT"
    file1.stem = "Archivo Uno"
    file1.suffix = ".TXT"

    dir1 = MagicMock(spec=Path)
    dir1.is_symlink.return_value = False
    dir1.is_dir.return_value = True
    dir1.is_file.return_value = False
    dir1.name = ".git"

    dir2 = MagicMock(spec=Path)
    dir2.is_symlink.return_value = False
    dir2.is_dir.return_value = True
    dir2.is_file.return_value = False
    dir2.name = "src"

    file2 = MagicMock(spec=Path)
    file2.is_symlink.return_value = False
    file2.is_dir.return_value = False
    file2.is_file.return_value = True
    file2.name = "Archivo Dos.TXT"
    file2.stem = "Archivo Dos"
    file2.suffix = ".TXT"

    # iterdir for dir2
    dir2.iterdir.return_value = [file2]

    # iterdir for source_path
    source_path.iterdir.return_value = [file1, dir1, dir2]

    # Mocking config para ignorar ".git"

    result = list(get_name_files(source_path, [".git"]))

    assert file1 in result
    assert file2 in result
    assert len(result) == 2

def test_get_name_directories(mocker: MockerFixture) -> None:
    source_path = MagicMock(spec=Path)
    source_path.is_symlink.return_value = False

    dir1 = MagicMock(spec=Path)
    dir1.is_symlink.return_value = False
    dir1.is_dir.return_value = True
    dir1.name = "node_modules"

    dir2 = MagicMock(spec=Path)
    dir2.is_symlink.return_value = False
    dir2.is_dir.return_value = True
    dir2.name = "01. Src"

    dir3 = MagicMock(spec=Path)
    dir3.is_symlink.return_value = False
    dir3.is_dir.return_value = True
    dir3.name = "Mis Componentes"
    dir3.iterdir.return_value = []

    dir2.iterdir.return_value = [dir3]
    source_path.iterdir.return_value = [dir1, dir2]


    result = list(get_name_directories(source_path, ["node_modules"]))

    assert dir2 in result
    assert dir3 in result
    assert dir1 not in result
    assert len(result) == 2

def test_build_directory_tree(mocker: MockerFixture) -> None:
    base_path = MagicMock(spec=Path)
    base_path.is_symlink.return_value = False

    # Ignorar dir1
    dir1 = MagicMock(spec=Path)
    dir1.is_symlink.return_value = False
    dir1.name = "node_modules"

    # Procesar dir2 y un archivo
    dir2 = MagicMock(spec=Path)
    dir2.is_symlink.return_value = False
    dir2.name = "src"
    dir2.is_dir.return_value = True
    dir2.is_file.return_value = False

    file1 = MagicMock(spec=Path)
    file1.is_symlink.return_value = False
    file1.name = "main.py"
    file1.is_dir.return_value = False
    file1.is_file.return_value = True

    dir2.iterdir.return_value = [file1]

    # Archivo en base_path
    file2 = MagicMock(spec=Path)
    file2.is_symlink.return_value = False
    file2.name = "README.md"
    file2.is_dir.return_value = False
    file2.is_file.return_value = True

    base_path.iterdir.return_value = [dir1, dir2, file2]

    ignore_list = ["node_modules"]

    tree = build_directory_tree(base_path, ignore_list)

    expected = {
        "src": {"main.py": None},
        "README.md": None
    }

    assert tree == expected

def test_build_directory_tree_permission_error(mocker: MockerFixture) -> None:
    base_path = MagicMock(spec=Path)
    base_path.is_symlink.return_value = False

    dir1 = MagicMock(spec=Path)
    dir1.is_symlink.return_value = False
    dir1.name = "restricted_folder"
    dir1.is_dir.side_effect = PermissionError("Access denied")

    base_path.iterdir.return_value = [dir1]

    tree = build_directory_tree(base_path, [])

    # El recorrido omite el directorio que no puede consultar.
    assert tree == {}



def test_traversal_skips_clean_names_and_ignored_subtrees(tmp_path: Path) -> None:
    ignored = tmp_path / "Ignorada"
    ignored.mkdir()
    (ignored / "Archivo Ignorado.TXT").touch()
    (tmp_path / "limpio.txt").touch()
    (tmp_path / "Mi Archivo.TXT").touch()
    clean_directory = tmp_path / "carpeta-limpia"
    clean_directory.mkdir()
    dirty_directory = clean_directory / "Mi Carpeta"
    dirty_directory.mkdir()
    nested_file = dirty_directory / "Otro Archivo.TXT"
    nested_file.touch()

    files = set(get_name_files(tmp_path, ["Ignorada"]))
    directories = set(get_name_directories(tmp_path, ["Ignorada"]))

    assert files == {tmp_path / "Mi Archivo.TXT", nested_file}
    assert directories == {dirty_directory}


def test_traversal_uses_loaded_exclusions_without_file_reads(tmp_path: Path, mocker: MockerFixture) -> None:
    from core.config_loader import load_config
    path = tmp_path / "config.toml"
    path.write_text('ignore = ["Ignorada"]')
    selected = tmp_path / "selected"
    selected.mkdir()
    (selected / "Mi Archivo.TXT").touch()
    ignored = selected / "Ignorada"
    ignored.mkdir()
    (ignored / "No Cambiar.TXT").touch()
    config = load_config(path)
    path.unlink()
    opened = mocker.patch.object(Path, "open", side_effect=AssertionError("Unexpected file read"))
    assert list(get_name_files(selected, config["ignore"])) == [selected / "Mi Archivo.TXT"]
    assert list(get_name_directories(selected, config["ignore"])) == []
    assert build_directory_tree(selected, config["ignore"]) == {"Mi Archivo.TXT": None}
    opened.assert_not_called()


def test_total_selection_includes_clean_names_and_preserves_exclusions(tmp_path: Path) -> None:
    clean_directory = tmp_path / "carpeta-limpia"
    clean_directory.mkdir()
    dirty_directory = clean_directory / "Mi Carpeta"
    dirty_directory.mkdir()
    clean_file = dirty_directory / "limpio.txt"
    clean_file.touch()
    dirty_file = tmp_path / "Mi Archivo.TXT"
    dirty_file.touch()
    (tmp_path / ".Oculto.TXT").touch()
    for name in (".Carpeta Oculta", "Ignorada"):
        excluded = tmp_path / name
        excluded.mkdir()
        (excluded / "Archivo Excluido.TXT").touch()
        (excluded / "Subcarpeta Excluida").mkdir()

    assert set(get_name_files(tmp_path, {"Ignorada"}, only_pending=False)) == {
        clean_file, dirty_file,
    }
    assert set(get_name_directories(tmp_path, {"Ignorada"}, only_pending=False)) == {
        clean_directory, dirty_directory,
    }
    assert list(get_name_files(tmp_path, {"Ignorada"})) == [dirty_file]
    assert list(get_name_directories(tmp_path, {"Ignorada"})) == [dirty_directory]
