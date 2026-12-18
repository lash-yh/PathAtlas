import os.path
import re
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from re import Pattern
from typing import Final, Optional

from ._base import AbstractSanitizer, AbstractValidator, BaseFile, BaseValidator
from ._common import findall_to_str, to_str, validate_pathtype
from ._const import (
    DEFAULT_MIN_LEN,
    INVALID_CHAR_ERR_MSG_TMPL,
)
from .filename import FileNameSanitizer, FileNameValidator
from ._const import _resolve_max_len, get_limit_bytes_path
from ._types import PathType
from .error import ErrorAttrKey, ErrorReason, InvalidCharError, ReservedNameError, ValidationError
from .handler import ReservedNameHandler, ValidationErrorHandler


_RE_INVALID_PATH: Final = re.compile(f"[{re.escape(BaseFile._INVALID_PATH_CHARS):s}]", re.UNICODE)


class FilePathSanitizer(AbstractSanitizer):
    __slots__ = ('_sanitize_regexp', '__fname_sanitizer', '__normalize')

    # Incluir los colaboradores propios al copiar o serializar una instancia.
    __getstate__ = object.__getstate__
    __setstate__ = AbstractSanitizer._restore_state

    def __init__(
        self,
        max_len: int = -1,
        fs_encoding: Optional[str] = None,
        null_value_handler: Optional[ValidationErrorHandler] = None,
        reserved_name_handler: Optional[ValidationErrorHandler] = None,
        additional_reserved_names: Optional[Sequence[str]] = None,
        normalize: bool = True,
        validate_after_sanitize: bool = False,
        validator: Optional[AbstractValidator] = None,
        directory: Path | None = None,
    ) -> None:
        directory = Path.cwd() if directory is None else directory
        limit = get_limit_bytes_path(directory)
        limit = None if limit is None else limit - 1
        max_len = _resolve_max_len(max_len, limit)

        if validator:
            fpath_validator = validator
        else:
            fpath_validator = FilePathValidator(
                directory=directory,
                min_len=DEFAULT_MIN_LEN,
                max_len=max_len,
                fs_encoding=fs_encoding,
                check_reserved=True,
                additional_reserved_names=additional_reserved_names,
            )
        super().__init__(
            max_len=max_len,
            fs_encoding=fs_encoding,
            platform_max_len=max_len,
            validator=fpath_validator,
            null_value_handler=null_value_handler,
            reserved_name_handler=reserved_name_handler,
            additional_reserved_names=additional_reserved_names,
            validate_after_sanitize=validate_after_sanitize,
        )

        object.__setattr__(self, '_sanitize_regexp', self._get_sanitize_regexp())
        object.__setattr__(self, '_FilePathSanitizer__fname_sanitizer', FileNameSanitizer(directory=directory, fs_encoding=fs_encoding, null_value_handler=null_value_handler, reserved_name_handler=reserved_name_handler, additional_reserved_names=additional_reserved_names, validate_after_sanitize=validate_after_sanitize))
        object.__setattr__(self, '_FilePathSanitizer__normalize', normalize)

    def sanitize(self, value: PathType, replacement_text: str = "") -> PathType:
        try:
            validate_pathtype(value, allow_whitespaces=True)
        except ValidationError as e:
            if e.reason == ErrorReason.NULL_NAME:
                if isinstance(value, PurePath):
                    raise
                return self._finalize(value, self._null_value_handler(e))
            raise

        original_path = to_str(value)
        sanitized_path = self._sanitize_regexp.sub(replacement_text, original_path)
        # Un primer componente vacío tras limpiar no debe convertir una ruta relativa en absoluta.
        if not original_path.startswith("/"):
            sanitized_path = sanitized_path.lstrip("/")
        if self.__normalize and sanitized_path:
            sanitized_path = os.path.normpath(sanitized_path)

        entries: list[str] = []
        for entry in sanitized_path.split("/"):
            if entry in ("", ".", ".."):
                # Conservar raíz, separadores y componentes de navegación.
                entries.append(entry)
                continue
            sanitized_entry = str(self.__fname_sanitizer.sanitize(entry, replacement_text))
            if sanitized_entry:
                entries.append(sanitized_entry)
        sanitized_path = self.__get_path_separator().join(entries)

        try:
            self._validator.validate(sanitized_path)
        except ValidationError as e:
            if e.reason == ErrorReason.NULL_NAME:
                sanitized_path = self._null_value_handler(e)
            elif e.reason == ErrorReason.INVALID_LENGTH or self._validate_after_sanitize:
                raise

        return self._finalize(value, sanitized_path)

    def _finalize(self, value: PathType, sanitized_path: str) -> PathType:
        # No recortar la ruta completa: podría cambiar el destino o perder componentes.
        byte_ct = len(sanitized_path.encode(self._fs_encoding))
        if byte_ct > self.max_len:
            raise ValidationError(
                reason=ErrorReason.INVALID_LENGTH,
                fs_encoding=self._fs_encoding,
                byte_count=byte_ct,
                value=sanitized_path,
            )
        if self._validate_after_sanitize:
            self._validator.validate(sanitized_path)
        if isinstance(value, PurePath):
            if not sanitized_path:
                raise ValidationError(reason=ErrorReason.NULL_NAME)
            return Path(sanitized_path)
        return sanitized_path

    def _get_sanitize_regexp(self) -> Pattern[str]:
        return _RE_INVALID_PATH

    def __get_path_separator(self) -> str:
        return "/"


@dataclass(frozen=True, slots=True, eq=False, repr=False, init=False)
class FilePathValidator(BaseValidator):
    __fname_validator: FileNameValidator = field(init=False)

    @property
    def reserved_keywords(self) -> tuple[str, ...]:
        return self._additional_reserved_names

    def __init__(
        self,
        min_len: int = DEFAULT_MIN_LEN,
        max_len: int = -1,
        fs_encoding: Optional[str] = None,
        check_reserved: bool = True,
        additional_reserved_names: Optional[Sequence[str]] = None,
        directory: Path | None = None,
    ) -> None:
        directory = Path.cwd() if directory is None else directory
        limit = get_limit_bytes_path(directory)
        limit = None if limit is None else limit - 1
        max_len = _resolve_max_len(max_len, limit)

        FilePathValidator.__post_init__(
            self, min_len, max_len, fs_encoding, check_reserved, additional_reserved_names, directory
        )

    def __post_init__(
        self,
        min_len: int,
        max_len: int,
        fs_encoding: Optional[str],
        check_reserved: bool,
        additional_reserved_names: Optional[Sequence[str]],
        directory: Path | None = None,
    ) -> None:
        BaseValidator.__init__(
            self, min_len, max_len, fs_encoding, check_reserved, additional_reserved_names,
            platform_max_len=max_len,
        )
        object.__setattr__(self, "_FilePathValidator__fname_validator", FileNameValidator(
            directory=directory,
            fs_encoding=self._fs_encoding,
            check_reserved=check_reserved,
            additional_reserved_names=self._additional_reserved_names,
        ))

    def validate(self, value: PathType) -> None:
        validate_pathtype(value, allow_whitespaces=True)
        # TODO: activar validate_abspath cuando traversal entregue siempre rutas absolutas.
        unicode_filepath = to_str(value)
        byte_ct = len(unicode_filepath.encode(self._fs_encoding))
        if not self.min_len <= byte_ct <= self.max_len:
            raise ValidationError(
                description=(
                    f"file path length must be between {self.min_len} and {self.max_len} bytes"
                ),
                reason=ErrorReason.INVALID_LENGTH,
                fs_encoding=self._fs_encoding,
                byte_count=byte_ct,
                value=unicode_filepath,
            )

        self.__validate_unix_filepath(unicode_filepath)
        for entry in unicode_filepath.split("/"):
            if not entry or entry in (".", ".."):
                continue
            self.__fname_validator.validate(entry)

    # TODO: pendiente del contrato de rutas absolutas de core/traversal.py.

    def __validate_unix_filepath(self, unicode_filepath: str) -> None:
        match = _RE_INVALID_PATH.findall(unicode_filepath)
        if match:
            raise InvalidCharError(
                INVALID_CHAR_ERR_MSG_TMPL.format(invalid=findall_to_str(match)),
                value=unicode_filepath,
            )


def validate_filepath(
    file_path: PathType,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: Optional[int] = None,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> None:

    """Valida caracteres y longitudes de una ruta y de sus componentes.

    La ruta admite hasta 4096 bytes por defecto y cada nombre hasta 255.
    min_len se aplica a la ruta completa. Las barras invertidas son parte del
    nombre. La exigencia de rutas absolutas está pendiente del cambio en traversal."""

    FilePathValidator(
        min_len=min_len,
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        check_reserved=check_reserved,
        additional_reserved_names=additional_reserved_names,
    ).validate(file_path)


def is_valid_filepath(
    file_path: PathType,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: Optional[int] = None,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> bool:

    """Comprueba una ruta con las reglas de validate_filepath.

    Todavía admite rutas relativas: el contrato de rutas absolutas está pendiente."""

    return FilePathValidator(
        min_len=min_len,
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        check_reserved=check_reserved,
        additional_reserved_names=additional_reserved_names,
    ).is_valid(file_path)


def sanitize_filepath(
    file_path: PathType,
    replacement_text: str = "",
    max_len: Optional[int] = None,
    fs_encoding: Optional[str] = None,
    check_reserved: Optional[bool] = None,
    null_value_handler: Optional[ValidationErrorHandler] = None,
    reserved_name_handler: Optional[ValidationErrorHandler] = None,
    additional_reserved_names: Optional[Sequence[str]] = None,
    normalize: bool = True,
    validate_after_sanitize: bool = False,
    directory: Path | None = None,
) -> PathType:

    """Limpia componentes de una ruta Linux conservando su raíz y barras invertidas.

    normalize aplica os.path.normpath; los nombres se recortan a 255 bytes.
    max_len limita la ruta completa (consultado al sistema por defecto): si se supera, genera
    ValidationError sin recortar la ruta completa. Los handlers resuelven
    valores vacíos y reservas personalizadas. validate_after_sanitize comprueba
    el resultado. Una entrada Path que quede vacía genera ValidationError."""

    if check_reserved is not None:
        warnings.warn(
            "'check_reserved' is deprecated. Use 'reserved_name_handler' instead.",
            DeprecationWarning,
        )

        if check_reserved is False:
            reserved_name_handler = ReservedNameHandler.as_is

    return FilePathSanitizer(
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        normalize=normalize,
        null_value_handler=null_value_handler,
        reserved_name_handler=reserved_name_handler,
        additional_reserved_names=additional_reserved_names,
        validate_after_sanitize=validate_after_sanitize,
    ).sanitize(file_path, replacement_text)
