from pathlib import Path

import pytest

from validation.error import ErrorReason, ValidationError
from validation.filepath import (
    FilePathSanitizer,
    FilePathValidator,
    is_valid_filepath,
    sanitize_filepath,
    validate_filepath,
)
from validation.handler import ReservedNameHandler, raise_error


@pytest.mark.parametrize("path", [
    "/", "//", "/datos/file.txt", "relative/file.txt", "../file", "./file",
    "   ", " / name. ", r"C:\datos\archivo", r"dir\name/file?*.txt",
    "/CON/NUL.txt/$Mft/:", "/á/😀.txt",
])
def test_linux_paths_accept_native_names_and_navigation(path: str) -> None:
    # El contrato que exigirá rutas absolutas está pendiente del cambio en traversal.
    validate_filepath(path)
    assert is_valid_filepath(path)
    assert sanitize_filepath(path, normalize=False, validate_after_sanitize=True) == path


@pytest.mark.parametrize(("path", "reason"), [
    ("", ErrorReason.NULL_NAME),
    (None, ErrorReason.NULL_NAME),
    ("a/\x00b", ErrorReason.INVALID_CHARACTER),
])
def test_invalid_paths_report_validation_reason(path: str | None, reason: ErrorReason) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_filepath(path)
    assert exc.value.reason == reason
    assert not is_valid_filepath(path)


@pytest.mark.parametrize(("path", "expected"), [
    ("/", "/"),
    ("//", "//"),
    ("/a/\x00b", "/a/b"),
    ("a//b/./c/../d", "a/b/d"),
    ("\x00/a", "a"),
    (r"a\b/c", r"a\b/c"),
])
def test_path_sanitization_preserves_root_and_relative_paths(path: str, expected: str) -> None:
    assert sanitize_filepath(path, validate_after_sanitize=True) == expected


def test_normalization_is_optional() -> None:
    path = "a//b/./c/../d/"
    assert sanitize_filepath(path, normalize=False) == path
    assert sanitize_filepath(path) == "a/b/d"


def test_path_and_component_lengths_are_checked_separately() -> None:
    validate_filepath("a/bbbb", min_len=6, max_len=6)
    with pytest.raises(ValidationError) as exc:
        validate_filepath("é/é", fs_encoding="utf-8", max_len=4)
    assert exc.value.reason == ErrorReason.INVALID_LENGTH
    assert exc.value.byte_count == 5
    validate_filepath("a" * 255)
    with pytest.raises(ValidationError) as exc:
        validate_filepath("a" * 256)
    assert exc.value.reason == ErrorReason.INVALID_LENGTH
    assert exc.value.byte_count == 256


def test_component_truncation_keeps_multibyte_characters_complete() -> None:
    result = sanitize_filepath("/" + "é" * 128 + "/file", fs_encoding="utf-8")
    assert result == "/" + "é" * 127 + "/file"
    validate_filepath(result, fs_encoding="utf-8")


def test_sanitizer_does_not_silently_truncate_a_complete_path() -> None:
    with pytest.raises(ValidationError) as exc:
        sanitize_filepath("abc/defghij", max_len=10)
    assert exc.value.reason == ErrorReason.INVALID_LENGTH
    assert exc.value.byte_count == 11


def test_paths_keep_their_type_without_turning_empty_paths_into_dot() -> None:
    validate_filepath(Path("/a/b"))
    assert sanitize_filepath(Path("/a/\x00b")) == Path("/a/b")
    with pytest.raises(ValidationError) as exc:
        sanitize_filepath(Path("\x00"))
    assert exc.value.reason == ErrorReason.NULL_NAME


def test_path_null_handlers_are_respected_and_checked() -> None:
    assert sanitize_filepath("") == ""
    assert sanitize_filepath(None) == ""
    assert sanitize_filepath("\x00") == ""
    assert sanitize_filepath("", null_value_handler=lambda e: "fallback") == "fallback"
    with pytest.raises(ValidationError) as exc:
        sanitize_filepath("", null_value_handler=raise_error)
    assert exc.value.reason == ErrorReason.NULL_NAME
    with pytest.raises(ValidationError) as exc:
        sanitize_filepath("", max_len=2, null_value_handler=lambda e: "fallback")
    assert exc.value.reason == ErrorReason.INVALID_LENGTH
    with pytest.raises(ValidationError):
        sanitize_filepath("", validate_after_sanitize=True)


def test_suspended_reservations_leave_path_components_unchanged() -> None:
    options = {"additional_reserved_names": ["private", "private_"]}
    path = "/Private/private_.txt"
    validate_filepath(path, **options)
    assert sanitize_filepath(path, validate_after_sanitize=True, **options) == path


@pytest.mark.skip(reason="Reservas personalizadas suspendidas temporalmente")
def test_custom_reservations_apply_to_each_component() -> None:
    options = {"additional_reserved_names": ["private"]}
    with pytest.raises(ValidationError) as exc:
        validate_filepath("/Private/file.txt", **options)
    assert exc.value.reason == ErrorReason.RESERVED_NAME
    validate_filepath("/Private/file.txt", check_reserved=False, **options)
    assert sanitize_filepath("/Private/file.txt", validate_after_sanitize=True, **options) == "/Private_/file.txt"
    assert sanitize_filepath(
        "/Private/file.txt", reserved_name_handler=ReservedNameHandler.add_leading_underscore,
        **options,
    ) == "/_Private/file.txt"
    with pytest.warns(DeprecationWarning):
        assert sanitize_filepath("/Private/file.txt", check_reserved=False, **options) == "/Private/file.txt"


def test_root_does_not_call_the_null_handler_for_empty_separator_components() -> None:
    assert sanitize_filepath("/", null_value_handler=raise_error, validate_after_sanitize=True) == "/"


def test_validator_instances_work_with_path_inputs() -> None:
    assert FilePathValidator().is_valid(Path("/a/b"))
    assert FilePathSanitizer().sanitize(Path("/a/\x00b")) == Path("/a/b")
