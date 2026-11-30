import logging
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core.actions import rename_files_and_directories
from main import main
from utils.text_utils import (
    NAMING_CONVENTIONS, NamingConvention, clean_directory_name, clean_file_name,
    clean_name,
)


@pytest.mark.parametrize("separator", ["_", "•"])
@pytest.mark.parametrize("convention, expected", [
    ("kebab-case", "http-server-arbol-2"),
    ("snake_case", "http_server_arbol_2"),
    ("camelCase", "httpServerArbol2"),
    ("CamelCase", "HttpServerArbol2"),
    ("PascalCase", "HttpServerArbol2"),
    ("SCREAMING_SNAKE_CASE", "HTTP_SERVER_ARBOL_2"),
])
def test_conventions_handle_case_boundaries_accents_and_acronyms(
    convention: NamingConvention, expected: str, separator: str,
) -> None:
    name = f"HTTPServer{separator}Árbol 2"
    assert clean_name(name, convention) == expected
    assert clean_file_name(Path(f"{name}.PDF"), convention) == f"{expected}.pdf"
    assert clean_directory_name(Path(f"01{separator}{name}"), convention) == expected
    assert clean_name(expected, convention) == expected


@pytest.mark.parametrize("convention", NAMING_CONVENTIONS)
@pytest.mark.parametrize("name", ["Mi C++ Proyecto", "a # b", "Mi (Archivo) Nuevo"])
def test_symbol_names_are_stable(name: str, convention: NamingConvention) -> None:
    result = clean_name(name, convention)
    assert clean_name(result, convention) == result


def test_parenthesized_uuid_can_be_a_complete_name() -> None:
    name = "(123456781234456789ab123456789abc)"
    assert clean_name(name) == name


@pytest.mark.parametrize("convention", NAMING_CONVENTIONS)
def test_collision_uuid_is_preserved_on_subsequent_normalization(
    tmp_path: Path, convention: NamingConvention, uuid_hex: str,
) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.write_text("nuevo")
    name = clean_file_name(source, convention)
    existing = tmp_path / name
    existing.write_text("anterior")

    rename_files_and_directories([source], False, file_convention=convention)

    renamed = existing.with_stem(f"{existing.stem}({uuid_hex})")
    assert existing.read_text() == "anterior"
    assert renamed.read_text() == "nuevo"
    assert clean_file_name(renamed, convention) == renamed.name
    rename_files_and_directories([renamed], False, file_convention=convention)
    assert renamed.read_text() == "nuevo"


@pytest.mark.parametrize("run", [False, True])
def test_toml_conventions_apply_recursively_and_preserve_exclusions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture, run: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.toml").write_text(
        'ignore = ["No Tocar"]\n[naming]\nfiles = "snake_case"\n'
        'directories = "CamelCase"\n', encoding="utf-8",
    )
    root = tmp_path / "selected"
    child = root / "Mi Carpeta" / "Otra Carpeta"
    child.mkdir(parents=True)
    original = child / "MiArchivo.TXT"
    original.write_text("contenido")
    ignored = root / "No Tocar"
    ignored.mkdir()
    protected = ignored / "Archivo Sin Cambiar.TXT"
    protected.write_text("protegido")
    walked = mocker.spy(Path, "iterdir")
    mocker.patch("sys.argv", ["main.py", "path", str(root)] + (["--run"] if run else []))
    mount = mocker.patch("main.find_ssd_mount_point")

    with caplog.at_level(logging.INFO):
        main()

    mount.assert_not_called()
    assert walked.call_count == 6  # Tres directorios, un recorrido antes y otro después.
    assert all(call.args[0] != ignored for call in walked.call_args_list)
    assert protected.read_text() == "protegido"
    result = root / "MiCarpeta" / "OtraCarpeta" / "mi_archivo.txt"
    if run:
        assert result.read_text() == "contenido"
        assert not original.exists()
        assert "Recorrido final: 0 archivos y 0 directorios" in caplog.text
        caplog.clear()
        with caplog.at_level(logging.INFO):
            main()
        assert not any(hasattr(record, "rename_source") for record in caplog.records)
    else:
        assert original.read_text() == "contenido"
        assert not result.exists()
        assert "Recorrido final: 1 archivos y 2 directorios" in caplog.text


def test_json_configuration_is_no_longer_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture,
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.json").write_text('{"mount_point_label": "SSD"}')
    mocker.patch("sys.argv", ["main.py"])
    mount = mocker.patch("main.find_ssd_mount_point")

    with pytest.raises(SystemExit) as error:
        main()

    assert error.value.code == 2
    mount.assert_not_called()
