"""Synthetic review cases; strict xfails document unresolved logic defects."""
from pathlib import Path

import pytest

from validation._common import (
    ascii_symbols, unprintable_ascii_chars, replace_ansi_escape,
    replace_unprintable_char, truncate_str,
)
from validation._itsv import sanitize_ltsv_label, validate_ltsv_label
from validation._symbols import replace_symbol
from validation.error import ErrorReason, ValidationError, ReservedNameError
from validation.filename import FileNameValidator, FileNameSanitizer, is_valid_filename
from validation.filepath import FilePathValidator, FilePathSanitizer
from validation.handler import NullValueHandler, ReservedNameHandler, raise_error


@pytest.mark.parametrize('name', ['informe.txt', '日本語.txt', '😀.txt', 'a\\b', 'CON', 'a:b?', ' espacio '])
def test_synthetic_linux_names(name: str) -> None:
    FileNameValidator().validate(name)
    assert FileNameSanitizer().sanitize(name) == name
    FilePathValidator().validate('datos/' + name)


@pytest.mark.parametrize('name', ['a/b', 'a\x00b', 'a\x01b', 'a' * 256, 'é' * 128])
def test_synthetic_invalid_names(name: str) -> None:
    assert not FileNameValidator().is_valid(name)
    result = FileNameSanitizer().sanitize(name)
    FileNameValidator().validate(result)


@pytest.mark.parametrize('value', ['datos/a\x00b.txt', '/datos/é.txt', 'datos/' + '😀' * 100])
def test_synthetic_path_sanitization(value: str) -> None:
    result = FilePathSanitizer(validate_after_sanitize=True).sanitize(Path(value))
    assert isinstance(result, Path)
    FilePathValidator().validate(result)


def test_helpers_and_handlers() -> None:
    assert truncate_str('a😀b', 'utf-8', 4) == 'a'
    assert replace_unprintable_char('a\x00b') == 'ab'
    assert replace_ansi_escape('\x1b[31mrojo\x1b[0m') == 'rojo'
    assert sanitize_ltsv_label('campo: español') == 'campoespaol'
    validate_ltsv_label('campo_1.test-a')
    error = ReservedNameError(reserved_name='privado', reusable_name=False)
    assert ReservedNameHandler.add_trailing_underscore(error) == 'privado_'
    assert ReservedNameHandler.add_leading_underscore(error) == '_privado'
    assert ReservedNameHandler.as_is(error) == 'privado'
    assert NullValueHandler.return_null_string(error) == ''
    assert float(NullValueHandler.return_timestamp(error)) > 0
    with pytest.raises(ReservedNameError):
        raise_error(error)


@pytest.mark.xfail(strict=True, reason='Boolean wrapper defaults to 4096 bytes, validator to 255')
def test_boolean_and_class_agree_on_default_limit() -> None:
    name = 'a' * 256
    assert is_valid_filename(name) == FileNameValidator().is_valid(name)


@pytest.mark.xfail(strict=True, reason='Empty exclusion remainder builds invalid [] regex')
def test_excluding_all_symbols_is_identity() -> None:
    assert replace_symbol('a! b', exclude_symbols=ascii_symbols + unprintable_ascii_chars) == 'a! b'


@pytest.mark.xfail(strict=True, reason='Regex quantifies last character instead of complete replacement')
def test_multichar_replacement_collapses_as_unit() -> None:
    assert replace_symbol('a!!b', 'XY', is_replace_consecutive_chars=True) == 'aXYb'


@pytest.mark.xfail(strict=True, reason='str.strip removes individual characters from valid original text')
def test_multichar_strip_preserves_original_letters() -> None:
    assert replace_symbol('XarchivoY', 'XY', is_strip=True) == 'XarchivoY'


@pytest.mark.xfail(strict=True, reason='Base exception unpacks a string into separate characters')
def test_validation_error_preserves_message() -> None:
    error = ValidationError('mensaje', reason=ErrorReason.INVALID_LENGTH)
    assert error.args == ('mensaje',)


@pytest.mark.xfail(strict=True, reason='Appending underscore can produce another reserved name')
def test_chained_reserved_names_produce_valid_result() -> None:
    names = ['privado', 'privado_']
    result = FileNameSanitizer(additional_reserved_names=names).sanitize('privado.txt')
    FileNameValidator(additional_reserved_names=names).validate(result)
