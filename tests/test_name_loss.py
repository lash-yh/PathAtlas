import logging
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core.actions import rename_files_and_directories


@pytest.mark.parametrize("dry_run", [True, False])
@pytest.mark.parametrize("directory", [True, False])
def test_loss_skips_rename_and_logs_count_before_collision_suffix(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
    directory: bool, dry_run: bool, uuid_hex: str,
) -> None:
    source = tmp_path / ("01. Informe" if directory else "Informe!.TXT")
    target = tmp_path / ("informe" if directory else "informe.txt")
    if directory:
        source.mkdir()
        target.mkdir()
    else:
        source.touch()
        target.touch()
    safe = tmp_path / "Otro.TXT"
    safe.write_text("otro")
    prompt = mocker.patch("builtins.input")
    with caplog.at_level(logging.INFO):
        discarded = rename_files_and_directories([source, safe], dry_run)

    assert discarded == [source]

    prompt.assert_not_called()
    assert source.exists() and target.exists()
    assert uuid_hex in caplog.text
    assert len(list(tmp_path.iterdir())) == 3
    assert f"Pérdida: {4 if directory else 1} caracteres" in caplog.text
    assert [r.rename_source for r in caplog.records if hasattr(r, "rename_source")] == [safe]
    assert (safe if dry_run else tmp_path / "otro.txt").read_text() == "otro"


@pytest.mark.parametrize("dry_run", [True, False])
def test_no_discarded_paths_for_empty_or_safe_batch(tmp_path: Path, dry_run: bool) -> None:
    assert rename_files_and_directories([], dry_run) == []
    source = tmp_path / "Informe.TXT"
    source.touch()
    assert rename_files_and_directories([source], dry_run) == []


def test_loss_check_returns_original_path(tmp_path: Path) -> None:
    from core.actions import _confirm_name_loss

    source = tmp_path / "Informe!.TXT"
    source.touch()
    assert _confirm_name_loss(source, tmp_path / "informe.txt") == [source]
