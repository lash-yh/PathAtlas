import json
import logging
from pathlib import Path
from unittest.mock import mock_open

import pytest
from pytest_mock import MockerFixture

from core.structure_storage import save_structure_directories


def test_save_structure_directories(mocker: MockerFixture) -> None:
    config_path = Path("/mock/structure.json")
    mocker.patch.object(Path, "exists", return_value=True)

    old_data = '{"old_folder": {"file.txt": null}}'
    mocked_open = mock_open(read_data=old_data)
    mocker.patch("builtins.open", mocked_open)

    new_structure = {"new_folder": {"doc.txt": None}}

    save_structure_directories(config_path, new_structure)

    # Verificar que se intentó escribir la combinación
    expected_data = {
        "old_folder": {"file.txt": None},
        "new_folder": {"doc.txt": None}
    }

    # Capturar la data que se intentó escribir
    handle = mocked_open()
    written = "".join(call.args[0] for call in handle.write.call_args_list)

    # Verificar formato (indent=4)
    assert json.loads(written) == expected_data
    assert "    " in written # Verifica la indentación


@pytest.mark.parametrize("error, message", [
    (FileNotFoundError("missing parent"), "El archivo {path} no existe"),
    (PermissionError("denied"), "Error al guardar la estructura de directorios en {path}"),
    (OSError("disk unavailable"), "Error al guardar la estructura de directorios en {path}"),
    (RuntimeError("unexpected failure"), "Error inesperado al guardar la estructura de directorios: {error}"),
])
def test_save_logs_open_errors_without_propagating(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
    error: Exception, message: str,
) -> None:
    path = tmp_path / "structure.json"
    opened = mocker.patch("builtins.open", side_effect=error)
    dump = mocker.patch("core.structure_storage.json.dump")

    with caplog.at_level(logging.ERROR):
        save_structure_directories(path, {"folder": {"file.txt": None}})

    opened.assert_called_once_with(path, 'x', encoding='utf-8')
    dump.assert_not_called()
    assert caplog.record_tuples == [
        ("root", logging.ERROR, message.format(path=path, error=error)),
    ]
    assert not path.exists()


@pytest.mark.parametrize("error, message", [
    (OSError("disk full"), "Error al guardar la estructura de directorios en {path}"),
    (TypeError("not serializable"), "Error inesperado al guardar la estructura de directorios: {error}"),
])
def test_save_logs_write_errors_and_closes_file(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
    error: Exception, message: str,
) -> None:
    path = tmp_path / "structure.json"
    dump = mocker.patch("core.structure_storage.json.dump", side_effect=error)

    with caplog.at_level(logging.ERROR):
        save_structure_directories(path, {"folder": {}})

    dump.assert_called_once()
    assert dump.call_args.args[1].closed
    assert caplog.record_tuples == [
        ("root", logging.ERROR, message.format(path=path, error=error)),
    ]


def test_save_missing_parent_logs_file_not_found(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "missing" / "structure.json"

    with caplog.at_level(logging.ERROR):
        save_structure_directories(path, {"folder": {}})

    assert caplog.record_tuples == [
        ("root", logging.ERROR, f"El archivo {path} no existe"),
    ]
    assert not path.exists()


def test_save_existing_file_logs_os_error_and_preserves_contents(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "structure.json"
    original = '{"old_folder": {"file.txt": null}}'
    path.write_text(original, encoding="utf-8")

    with caplog.at_level(logging.ERROR):
        save_structure_directories(path, {"new_folder": {}})

    assert path.read_text(encoding="utf-8") == original
    assert caplog.record_tuples == [
        ("root", logging.ERROR, f"Error al guardar la estructura de directorios en {path}"),
    ]


def test_save_new_file_writes_structure_without_errors(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "structure.json"
    structure = {"Carpeta Ñ": {"archivo.txt": None}}

    with caplog.at_level(logging.ERROR):
        save_structure_directories(path, structure)

    written = path.read_text(encoding="utf-8")
    assert json.loads(written) == structure
    assert "Carpeta Ñ" in written
    assert not caplog.records
