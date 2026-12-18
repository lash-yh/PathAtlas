from collections.abc import Callable
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from validation._const import _get_limits_bytes, get_limits_bytes_name, get_limit_bytes_path


@pytest.mark.parametrize("query", [get_limits_bytes_name, get_limit_bytes_path])
@pytest.mark.parametrize(
    "error", [FileNotFoundError(), PermissionError(), ValueError(), OSError()]
)
def test_unavailable_limits_return_none(
    query: Callable[[Path], int | None], error: Exception, tmp_path: Path
) -> None:
    with patch("validation._const.os.pathconf", side_effect=error):
        assert query(tmp_path) is None


@pytest.mark.parametrize("query", [get_limits_bytes_name, get_limit_bytes_path])
def test_indeterminate_limit_returns_none(
    query: Callable[[Path], int | None], tmp_path: Path
) -> None:
    with patch("validation._const.os.pathconf", return_value=-1):
        assert query(tmp_path) is None


def test_pathconf_unavailable_returns_none(tmp_path: Path) -> None:
    with patch("validation._const.os", SimpleNamespace()):
        assert get_limits_bytes_name(tmp_path) is None


def test_invalid_arguments_raise() -> None:
    with pytest.raises(ValueError, match="directory cannot be None"):
        _get_limits_bytes(None, "PC_NAME_MAX")
    with pytest.raises(ValueError, match="unsupported limit"):
        _get_limits_bytes(Path("."), "PC_INVALID")


def test_real_filesystem_limits(tmp_path: Path) -> None:
    assert get_limits_bytes_name(tmp_path) > 0
    assert get_limit_bytes_path(tmp_path) > 0
    missing = tmp_path / "missing"
    assert get_limits_bytes_name(missing) is None
    assert get_limit_bytes_path(missing) == os.pathconf(missing, "PC_PATH_MAX")
