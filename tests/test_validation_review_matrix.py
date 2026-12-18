"""Casos sintéticos de revisión; los xfails estrictos registran defectos."""
from pathlib import Path

import pytest

from validation._common import truncate_str, validate_unprintable_char
from validation._itsv import sanitize_ltsv_label, validate_ltsv_label
from validation.error import ErrorReason, InvalidCharError, ValidationError
from validation.filename import (
    FileNameSanitizer, FileNameValidator, is_valid_filename,
    sanitize_filename, validate_filename,
)
from validation.filepath import (
    FilePathSanitizer, FilePathValidator, is_valid_filepath,
    sanitize_filepath, validate_filepath,
)


@pytest.mark.parametrize("stem", ["informe", "日本語", "😀", "e\u0301", "é", ".oculto", "CON", "a:b?", " espacio "])
@pytest.mark.parametrize("suffix", ["", ".txt", ".tar.gz"])
def test_synthetic_public_apis_agree(stem: str, suffix: str) -> None:
    name = stem + suffix
    validate_filename(name)
    FileNameValidator().validate(name)
    assert is_valid_filename(name)
    assert sanitize_filename(name) == FileNameSanitizer().sanitize(name) == name
    path = "carpeta/" + name
    validate_filepath(path)
    FilePathValidator().validate(path)
    assert is_valid_filepath(path)
    assert sanitize_filepath(path) == FilePathSanitizer().sanitize(path) == path


@pytest.mark.parametrize("char", ["a", "é", "日", "😀", "e\u0301"])
@pytest.mark.parametrize("budget", [1, 2, 3, 4, 254, 255, 256])
def test_synthetic_byte_boundaries(char: str, budget: int) -> None:
    name = char * 260
    result = sanitize_filename(name, max_len=budget, fs_encoding="utf-8")
    assert len(result.encode("utf-8")) <= budget
    assert name.startswith(result)
    assert sanitize_filename(result, max_len=budget, fs_encoding="utf-8") == result
    if result:
        validate_filename(result, max_len=budget, fs_encoding="utf-8")
    else:
        assert not is_valid_filename(result, max_len=budget)


@pytest.mark.parametrize("code", [*range(0, 9), *range(14, 32), 127])
def test_synthetic_control_characters(code: int) -> None:
    char = chr(code)
    name = f"antes{char}despues.txt"
    with pytest.raises(InvalidCharError):
        validate_unprintable_char(name)
    with pytest.raises(InvalidCharError):
        validate_filename(name)
    assert sanitize_filename(name) == "antesdespues.txt"
    assert sanitize_filepath("datos/" + name) == "datos/antesdespues.txt"


@pytest.mark.parametrize("name", ["a\x00b", "日本語.txt", "😀", ".oculto"])
def test_synthetic_path_objects_preserve_type(name: str) -> None:
    result = sanitize_filename(Path(name))
    assert isinstance(result, Path)
    FileNameValidator().validate(result)
    path_result = sanitize_filepath(Path("datos") / name)
    assert isinstance(path_result, Path)
    FilePathValidator().validate(path_result)


@pytest.mark.parametrize("label", ["campo:valor", "日本語", "a b", "😀", "campo/uno"])
def test_synthetic_labels(label: str) -> None:
    with pytest.raises(InvalidCharError):
        validate_ltsv_label(label)
    result = sanitize_ltsv_label(label)
    if result:
        validate_ltsv_label(result)
    else:
        with pytest.raises(ValidationError):
            validate_ltsv_label(result)


def test_negative_truncation_budget_is_rejected() -> None:
    with pytest.raises(ValueError):
        truncate_str("abcdef", "utf-8", -1)


@pytest.mark.parametrize("budget, expected", [(0, ""), (4, "a"), (5, "a😀"), (6, "a😀b"), (10, "a😀b")])
def test_truncation_respects_utf8_budget(budget: int, expected: str) -> None:
    assert truncate_str("a😀b", "utf-8", budget) == expected


def test_zero_byte_count_is_preserved_in_structured_error() -> None:
    error = ValidationError(reason=ErrorReason.INVALID_LENGTH, byte_count=0)
    assert error.as_slog()["byte_count"] == "0"
