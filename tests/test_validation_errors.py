import pytest

from validation.error import (
    ErrorReason, InvalidCharError, InvalidReservedNameError, NullNameError,
    ReservedNameError, ValidReservedNameError, ValidationError,
)


@pytest.mark.parametrize("error_type, reason, reusable", [
    (ValidationError, ErrorReason.INVALID_LENGTH, None),
    (NullNameError, ErrorReason.NULL_NAME, None),
    (InvalidCharError, ErrorReason.INVALID_CHARACTER, None),
    (ReservedNameError, ErrorReason.RESERVED_NAME, None),
    (ValidReservedNameError, ErrorReason.RESERVED_NAME, True),
    (InvalidReservedNameError, ErrorReason.RESERVED_NAME, False),
])
@pytest.mark.parametrize("args", [(), ("mensaje",), ("mensaje", 42)])
def test_errors_preserve_arguments_and_metadata(
    error_type: type[ValidationError], reason: ErrorReason,
    reusable: bool | None, args: tuple[object, ...],
) -> None:
    error = error_type(*args, reason=reason, reserved_name="privado", byte_count=0)
    assert error.args == args
    assert error.reason == reason
    assert error.reusable_name is reusable
    assert error.reserved_name == "privado"
    assert error.byte_count == 0
    assert str(error).startswith(str(reason))
    if args:
        assert "mensaje" in str(error)


@pytest.mark.parametrize("byte_count", [None, 0, 12])
def test_structured_error_preserves_available_byte_count(byte_count: int | None) -> None:
    error = ValidationError(reason=ErrorReason.INVALID_LENGTH, byte_count=byte_count)
    if byte_count is None:
        assert "byte_count" not in error.as_slog()
    else:
        assert error.as_slog()["byte_count"] == str(byte_count)
