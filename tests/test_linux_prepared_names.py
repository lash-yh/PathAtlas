import ctypes
import errno
from pathlib import Path
from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from core.actions import rename_files_and_directories
from core.atomic_rename import rename_without_overwrite
from core.traversal import scan_entries
from main import main


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_cli_rejects_other_platforms(platform: str, mocker: MockerFixture) -> None:
    mocker.patch("main.sys.platform", platform)
    load = mocker.patch("main.load_config")
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    load.assert_not_called()


@pytest.mark.parametrize("error_number", [errno.ENOSYS, errno.EOPNOTSUPP, errno.EEXIST])
def test_native_error_never_falls_back(
    tmp_path: Path, mocker: MockerFixture, error_number: int,
) -> None:
    source, target = tmp_path / "Source", tmp_path / "target"
    source.write_text("source")
    target.write_text("target")

    def fail(*args: object) -> int:
        ctypes.set_errno(error_number)
        return -1

    mocker.patch("core.atomic_rename._libc", return_value=SimpleNamespace(renameat2=fail))
    with pytest.raises(OSError) as error:
        rename_without_overwrite(source, target)
    assert error.value.errno == error_number
    assert source.read_text() == "source"
    assert target.read_text() == "target"


def test_missing_native_symbol_keeps_source(tmp_path: Path, mocker: MockerFixture) -> None:
    source = tmp_path / "Source"
    source.touch()
    mocker.patch("core.atomic_rename._libc", return_value=SimpleNamespace())
    with pytest.raises(OSError) as error:
        rename_without_overwrite(source, tmp_path / "target")
    assert error.value.errno == errno.ENOTSUP
    assert source.exists()


def test_scan_names_reused_through_loss_check(tmp_path: Path, mocker: MockerFixture) -> None:
    source = tmp_path / "Informe!.TXT"
    source.touch()
    scan = scan_entries(tmp_path)
    clean = mocker.patch("core.actions.clean_file_name", side_effect=AssertionError("recomputed"))
    assert rename_files_and_directories(
        scan.pending_files, True, prepared_names=scan.prepared_names,
    ) == [source]
    clean.assert_not_called()


def test_prepared_name_invalidated_on_type_change(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "01. Informe"
    source.mkdir()
    scan = scan_entries(tmp_path)
    source.rmdir()
    source.write_text("new file")
    discarded = rename_files_and_directories(
        scan.pending_directories, False, prepared_names=scan.prepared_names,
    )
    # File rules lose one character; directory rules would lose four.
    assert discarded == [source]
    assert "Pérdida: 1 caracteres" in caplog.text
    assert source.read_text() == "new file"


def test_prepared_name_invalidated_on_convention_change(tmp_path: Path) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.write_text("content")
    scan = scan_entries(tmp_path)
    assert rename_files_and_directories(
        scan.pending_files, False, prepared_names=scan.prepared_names,
        file_convention="snake_case",
    ) == []
    assert (tmp_path / "mi_archivo.txt").read_text() == "content"
