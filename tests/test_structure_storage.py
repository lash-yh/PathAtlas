import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core.structure_storage import save_structure_directories


def test_snapshot_creates_merges_and_replaces_roots(tmp_path: Path) -> None:
    path = tmp_path / "structure.json"
    save_structure_directories(path, {"Uno": {"viejo": None}, "Dos": {}})
    save_structure_directories(path, {"Uno": {"nuevo": None}, "Ñ": {}})
    written = path.read_text(encoding="utf-8")
    assert json.loads(written) == {"Uno": {"nuevo": None}, "Dos": {}, "Ñ": {}}
    assert '    "Ñ"' in written


@pytest.mark.parametrize("original", ["[", "[]", "null", '"texto"'])
def test_invalid_snapshot_is_preserved(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, original: str,
) -> None:
    path = tmp_path / "structure.json"
    path.write_text(original)
    save_structure_directories(path, {"Nuevo": {}})
    assert path.read_text() == original
    assert str(path) in caplog.text


@pytest.mark.parametrize("operation", ["json.dump", "Path.replace"])
def test_failed_update_preserves_previous_snapshot(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture, operation: str,
) -> None:
    path = tmp_path / "structure.json"
    path.write_text('{"viejo": {}}')
    mocker.patch("core.structure_storage." + operation, side_effect=OSError("disk error"))
    save_structure_directories(path, {"Nuevo": {}})
    assert "disk error" in caplog.text
    assert path.read_text() == '{"viejo": {}}'
    expected = {path, tmp_path / ".structure.json.lock"} if os.name == "nt" else {path}
    assert set(tmp_path.iterdir()) == expected


def test_missing_parent_logs_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "missing" / "structure.json"
    save_structure_directories(path, {})
    assert str(path) in caplog.text
    assert not path.exists()


def test_concurrent_snapshot_updates_preserve_all_roots(tmp_path: Path) -> None:
    path = tmp_path / "structure.json"

    def add_root(index: int) -> None:
        save_structure_directories(path, {str(index): {}})

    with ThreadPoolExecutor(max_workers=4) as writers:
        list(writers.map(add_root, range(12)))
    assert json.loads(path.read_text()) == {str(index): {} for index in range(12)}
