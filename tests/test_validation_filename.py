from pathlib import Path

import pytest

from validation.error import ErrorReason, ValidationError
from validation.filename import (
    FileNameSanitizer,
    FileNameValidator,
    is_valid_filename,
    sanitize_filename,
    validate_filename,
)
from validation.handler import ReservedNameHandler, raise_error


@pytest.mark.parametrize("name", [
    "file.txt", "CON", "NUL.txt", ":", "$Mft", r"C:\datos\archivo",
    " name. ", "   ", "a?*b", "á😀", ".hidden", ".", "..",
])
def test_linux_names_preserve_allowed_characters(name: str) -> None:
    validate_filename(name)
    assert is_valid_filename(name)
    assert sanitize_filename(name, validate_after_sanitize=True) == name


@pytest.mark.parametrize(("name", "reason"), [
    ("", ErrorReason.NULL_NAME),
    (None, ErrorReason.NULL_NAME),
    ("a/b", ErrorReason.INVALID_CHARACTER),
    ("a\x00b", ErrorReason.INVALID_CHARACTER),
    ("/tmp/file", ErrorReason.FOUND_ABS_PATH),
])
def test_invalid_names_report_validation_reason(name: str | None, reason: ErrorReason) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_filename(name)
    assert exc.value.reason == reason
    assert not is_valid_filename(name)
    assert str(exc.value)
    assert exc.value.as_slog()["code"] == reason.code


@pytest.mark.parametrize("name", [123, ["name"]])
def test_unsupported_name_types_raise_type_error(name: object) -> None:
    with pytest.raises(TypeError):
        validate_filename(name)
    with pytest.raises(TypeError):
        sanitize_filename(name)


def test_name_length_is_measured_in_encoded_bytes() -> None:
    validate_filename("éé", max_len=4, fs_encoding="utf-8")
    with pytest.raises(ValidationError) as exc:
        validate_filename("éé", max_len=3, fs_encoding="utf-8")
    assert exc.value.reason == ErrorReason.INVALID_LENGTH
    assert exc.value.byte_count == 4
    validate_filename("éé", max_len=2, fs_encoding="latin-1")
    assert sanitize_filename("é😀", max_len=4, fs_encoding="utf-8") == "é"


def test_name_minimum_length_is_checked() -> None:
    assert not is_valid_filename("a", min_len=2)
    assert is_valid_filename("ab", min_len=2)
    with pytest.raises(ValueError):
        FileNameValidator(min_len=4, max_len=3)


def test_filename_sanitization_uses_the_common_character_pattern() -> None:
    assert sanitize_filename("a/\x00b", replacement_text="_") == "a__b"
    assert FileNameSanitizer().sanitize("a/\x00b") == "ab"


def test_empty_names_use_the_selected_handler() -> None:
    assert sanitize_filename("") == ""
    assert sanitize_filename(None) == ""
    assert sanitize_filename("/\x00") == ""
    assert sanitize_filename("", null_value_handler=lambda e: "fallback") == "fallback"
    assert sanitize_filename("", max_len=3, null_value_handler=lambda e: "fallback") == "fal"
    with pytest.raises(ValidationError) as exc:
        sanitize_filename("", null_value_handler=raise_error)
    assert exc.value.reason == ErrorReason.NULL_NAME


def test_validation_after_sanitize_includes_null_handler_output() -> None:
    with pytest.raises(ValidationError) as exc:
        sanitize_filename("", null_value_handler=lambda e: "bad/name", validate_after_sanitize=True)
    assert exc.value.reason == ErrorReason.INVALID_AFTER_SANITIZE


def test_paths_keep_their_type_without_turning_empty_names_into_dot() -> None:
    validate_filename(Path("name"))
    assert sanitize_filename(Path("a\x00b")) == Path("ab")
    with pytest.raises(ValidationError) as exc:
        sanitize_filename(Path("\x00"))
    assert exc.value.reason == ErrorReason.NULL_NAME


@pytest.mark.parametrize("name", ["secret", "SeCrEt.txt", ".hidden"])
def test_suspended_reservations_leave_names_unchanged(name: str) -> None:
    def unexpected_handler(error: ValidationError) -> str:
        pytest.fail("El handler de reservas no debe ejecutarse mientras estén suspendidas")

    options = {"additional_reserved_names": ["secret", ".HIDDEN", "secret_"]}
    validate_filename(name, **options)
    assert is_valid_filename(name, **options)
    assert sanitize_filename(
        name, reserved_name_handler=unexpected_handler,
        validate_after_sanitize=True, **options,
    ) == name


@pytest.mark.parametrize("name", ["secret", "SeCrEt.txt", ".hidden"])
@pytest.mark.skip(reason="Reservas personalizadas suspendidas temporalmente")
def test_custom_reservations_are_case_insensitive(name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_filename(name, additional_reserved_names=["secret", ".HIDDEN"])
    assert exc.value.reason == ErrorReason.RESERVED_NAME
    validate_filename(name, additional_reserved_names=["secret", ".HIDDEN"], check_reserved=False)


@pytest.mark.parametrize(("name", "limit", "expected"), [
    ("foo", 3, "fo_"),
    ("foo.txt", 7, "fo_.txt"),
    ("éé.txt", 8, "é_.txt"),
])
@pytest.mark.skip(reason="Reservas personalizadas suspendidas temporalmente")
def test_reserved_suffix_fits_the_byte_limit(name: str, limit: int, expected: str) -> None:
    result = sanitize_filename(
        name, max_len=limit, fs_encoding="utf-8",
        additional_reserved_names=[name.split(".")[0]], validate_after_sanitize=True,
    )
    assert result == expected
    assert len(result.encode("utf-8")) <= limit


@pytest.mark.skip(reason="Reservas personalizadas suspendidas temporalmente")
def test_reserved_replacement_preserves_the_extension_and_supports_custom_handlers() -> None:
    options = {"additional_reserved_names": ["foo"]}
    assert sanitize_filename("foo.foo", **options) == "foo_.foo"
    assert sanitize_filename(
        "foo", max_len=3, reserved_name_handler=ReservedNameHandler.add_leading_underscore,
        validate_after_sanitize=True, **options,
    ) == "_fo"
    assert sanitize_filename("foo", reserved_name_handler=lambda e: "custom", **options) == "custom"
    with pytest.warns(DeprecationWarning):
        assert sanitize_filename("foo", check_reserved=False, **options) == "foo"


def test_validation_after_sanitize_rejects_invalid_replacement() -> None:
    with pytest.raises(ValidationError) as exc:
        sanitize_filename("a\x00b", replacement_text="/", validate_after_sanitize=True)
    assert exc.value.reason == ErrorReason.INVALID_AFTER_SANITIZE
