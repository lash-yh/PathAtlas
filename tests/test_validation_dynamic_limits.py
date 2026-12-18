from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from validation.error import ValidationError
from validation.filename import (
    FileNameSanitizer, FileNameValidator, is_valid_filename,
    sanitize_filename, validate_filename,
)
from validation.filepath import (
    FilePathSanitizer, FilePathValidator, is_valid_filepath,
    sanitize_filepath, validate_filepath,
)


def test_name_apis_use_selected_filesystem(tmp_path: Path) -> None:
    with patch("validation._const.os.pathconf", return_value=6) as query:
        assert FileNameValidator(directory=tmp_path).max_len == 6
        assert FileNameSanitizer(directory=tmp_path).max_len == 6
        validate_filename("ééé", directory=tmp_path)
        assert not is_valid_filename("éééa", directory=tmp_path)
        assert sanitize_filename("éééa", directory=tmp_path) == "ééé"
        assert all(call.args == (tmp_path, "PC_NAME_MAX") for call in query.call_args_list)


@pytest.mark.parametrize("requested, expected", [(-1, 6), (0, 6), (4, 4), (100, 6)])
def test_requested_name_limit_is_capped(requested: int, expected: int) -> None:
    with patch("validation._const.os.pathconf", return_value=6):
        assert FileNameValidator(max_len=requested).max_len == expected
        assert FileNameSanitizer(max_len=requested).max_len == expected


def test_path_apis_use_both_limits_and_reserve_null_byte(tmp_path: Path) -> None:
    def pathconf(directory: Path, key: str) -> int:
        assert directory == tmp_path
        return {"PC_NAME_MAX": 4, "PC_PATH_MAX": 10}[key]

    with patch("validation._const.os.pathconf", side_effect=pathconf):
        assert FilePathValidator(directory=tmp_path).max_len == 9
        assert FilePathSanitizer(directory=tmp_path).max_len == 9
        validate_filepath("abcd/efgh", directory=tmp_path)
        assert not is_valid_filepath("abcde/f", directory=tmp_path)
        assert not is_valid_filepath("abcd/ef/gh", directory=tmp_path)
        assert sanitize_filepath("abcde/fghij", directory=tmp_path) == "abcd/fghi"
        with pytest.raises(ValidationError):
            sanitize_filepath("abcd/ef/gh", directory=tmp_path)


@pytest.mark.parametrize("factory", [FileNameValidator, FileNameSanitizer, FilePathValidator, FilePathSanitizer])
def test_unavailable_automatic_limit_raises(factory: Callable[..., object]) -> None:
    with patch("validation._const.os.pathconf", return_value=-1):
        with pytest.raises(ValueError, match="provide an explicit max_len"):
            factory()


def test_explicit_limits_work_when_name_query_is_unavailable() -> None:
    with patch("validation._const.os.pathconf", side_effect=OSError):
        assert FileNameValidator(max_len=12).max_len == 12
        assert FileNameSanitizer(max_len=12).sanitize("a" * 20) == "a" * 12


def test_cwd_is_the_default_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with patch("validation._const.os.pathconf", return_value=8) as query:
        assert FileNameValidator().max_len == 8
        query.assert_called_once_with(tmp_path, "PC_NAME_MAX")
