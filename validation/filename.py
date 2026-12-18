import re
import warnings
from collections.abc import Sequence
from  pathlib import Path, PurePath
from typing import Optional, Final

from ._base import AbstractSanitizer, AbstractValidator, BaseFile, BaseValidator
from ._common import findall_to_str, to_str, truncate_str, validate_pathtype
from ._const import DEFAULT_MIN_LEN, INVALID_CHAR_ERR_MSG_TMPL
from ._const import _resolve_max_len, get_limits_bytes_name
from ._types import PathType
from .error import ErrorReason, InvalidCharError, ValidationError
from .handler import ReservedNameHandler, ValidationErrorHandler


_RE_INVALID_FILENAME: Final = re.compile(
    f"[{re.escape(BaseFile._INVALID_FILENAME_CHARS):s}]", re.UNICODE
)


class FileNameSanitizer(AbstractSanitizer):
    __slots__ = ('_sanitize_regexp',)

    # El estado generado para la base dataclass no incluye los slots de esta clase.
    __getstate__ = object.__getstate__
    __setstate__ = AbstractSanitizer._restore_state

    def __init__(
        self,
        max_len: int = -1,
        fs_encoding: Optional[str] = None,
        null_value_handler: Optional[ValidationErrorHandler] = None,
        reserved_name_handler: Optional[ValidationErrorHandler] = None,
        additional_reserved_names: Optional[Sequence[str]] = None,
        validate_after_sanitize: bool = False,
        validator: Optional[AbstractValidator] = None,
        directory: Path | None = None,
    ) -> None:
        directory = Path.cwd() if directory is None else directory
        limit = get_limits_bytes_name(directory)
        max_len = _resolve_max_len(max_len, limit)

        if validator:
            fname_validator = validator
        else:
            fname_validator = FileNameValidator(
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
            null_value_handler=null_value_handler,
            reserved_name_handler=reserved_name_handler,
            additional_reserved_names=additional_reserved_names,
            validate_after_sanitize=validate_after_sanitize,
            platform_max_len=max_len,
            validator=fname_validator,
        )

        object.__setattr__(self, '_sanitize_regexp', self._get_sanitize_regexp())

    def sanitize(self, value: PathType, replacement_text: str = "") -> PathType:
        try:
            validate_pathtype(value, allow_whitespaces=True)
        except ValidationError as e:
            if e.reason == ErrorReason.NULL_NAME:
                if isinstance(value, PurePath):
                    raise
                return self._finalize(value, self._null_value_handler(e))
            raise

        sanitized_filename = self._sanitize_regexp.sub(replacement_text, str(value))
        sanitized_filename = truncate_str(sanitized_filename, self._fs_encoding, self.max_len)
        try:
            self._validator.validate(sanitized_filename)
        except ValidationError as e:
            # Reservas personalizadas suspendidas; conservar para su futura reactivación.
            # if e.reason == ErrorReason.RESERVED_NAME:
            #     replacement_word = self._reserved_name_handler(e)
            #     if replacement_word != e.reserved_name:
            #         tail = sanitized_filename[len(e.reserved_name):]
            #         budget = self.max_len - len(tail.encode(self._fs_encoding))
            #         if replacement_word == e.reserved_name + "_":
            #             # Reservar el byte del sufijo para no recrear el nombre reservado.
            #             replacement_word = truncate_str(
            #                 e.reserved_name, self._fs_encoding, max(budget - 1, 0)
            #             ) + "_"
            #         else:
            #             replacement_word = truncate_str(
            #                 replacement_word, self._fs_encoding, budget
            #             )
            #         sanitized_filename = replacement_word + tail
            if e.reason == ErrorReason.NULL_NAME:
                sanitized_filename = self._null_value_handler(e)

        return self._finalize(value, sanitized_filename)

    def _finalize(self, value: PathType, sanitized_filename: str) -> PathType:
        sanitized_filename = truncate_str(sanitized_filename, self._fs_encoding, self.max_len)
        if self._validate_after_sanitize:
            try:
                self._validator.validate(sanitized_filename)
            except ValidationError as e:
                raise ValidationError(
                    description=str(e), reason=ErrorReason.INVALID_AFTER_SANITIZE
                ) from e

        if isinstance(value, PurePath):
            if not sanitized_filename:
                raise ValidationError(reason=ErrorReason.NULL_NAME)
            return Path(sanitized_filename)
        return sanitized_filename

    def _get_sanitize_regexp(self) -> re.Pattern[str]:
        return _RE_INVALID_FILENAME


class FileNameValidator(BaseValidator):
    __slots__ = ()

    @property
    def reserved_keywords(self) -> tuple[str, ...]:
        return tuple(sorted(set(super().reserved_keywords)))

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
        limit = get_limits_bytes_name(directory)
        max_len = _resolve_max_len(max_len, limit)

        super().__init__(
            platform_max_len=max_len,
            min_len=min_len,
            max_len=max_len,
            fs_encoding=fs_encoding,
            check_reserved=check_reserved,
            additional_reserved_names=additional_reserved_names,
        )

    def validate(self, value: PathType) -> None:
        validate_pathtype(value, allow_whitespaces=True)
        unicode_filename = to_str(value)
        byte_ct = len(unicode_filename.encode(self._fs_encoding))
        self.validate_abspath(unicode_filename)

        if not self.min_len <= byte_ct <= self.max_len:
            raise ValidationError(
                description=(
                    f"filename length must be between {self.min_len} and {self.max_len} bytes"
                ),
                reason=ErrorReason.INVALID_LENGTH,
                fs_encoding=self._fs_encoding,
                byte_count=byte_ct,
                value=unicode_filename,
            )

        # Reservas personalizadas suspendidas.
        # self._validate_reserved_keywords(unicode_filename)
        self.__validate_universal_filename(unicode_filename)

    def validate_abspath(self, value: str) -> None:
        if Path(value).is_absolute():
            raise ValidationError(
                description=f"found an absolute path ({value!r}), expected a filename",
                reason=ErrorReason.FOUND_ABS_PATH,
                value=value,
            )

    def __validate_universal_filename(self, unicode_filename: str) -> None:
        match = _RE_INVALID_FILENAME.findall(unicode_filename)
        if match:
            raise InvalidCharError(
                INVALID_CHAR_ERR_MSG_TMPL.format(invalid=findall_to_str(match)),
                value=unicode_filename,
            )


def validate_filename(
    filename: PathType,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: int = -1,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> None:

    """Valida un nombre Linux, sus caracteres y su longitud en bytes.

    max_len se consulta al sistema de archivos por defecto; additional_reserved_names se conserva para uso futuro
    y actualmente no restringe nombres. No recibe rutas completas."""

    FileNameValidator(
        min_len=min_len,
        directory=directory,
        max_len=max_len,
        fs_encoding=fs_encoding,
        check_reserved=check_reserved,
        additional_reserved_names=additional_reserved_names,
    ).validate(filename)


def is_valid_filename(
    filename: PathType,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: Optional[int] = None,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> bool:

    """Devuelve si un nombre cumple las reglas Linux; las reservas están suspendidas.

    max_len=None consulta el límite de nombres del sistema de archivos."""

    return FileNameValidator(
        min_len=min_len,
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        check_reserved=check_reserved,
        additional_reserved_names=additional_reserved_names,
    ).is_valid(filename)


def sanitize_filename(
    filename: PathType,
    replacement_text: str = "",
    max_len: Optional[int] = -1,
    fs_encoding: Optional[str] = None,
    check_reserved: Optional[bool] = None,
    null_value_handler: Optional[ValidationErrorHandler] = None,
    reserved_name_handler: Optional[ValidationErrorHandler] = None,
    additional_reserved_names: Optional[Sequence[str]] = None,
    validate_after_sanitize: bool = False,
    directory: Path | None = None,
) -> PathType:

    """Limpia y recorta un nombre por bytes conservando espacios y signos Linux.

    max_len se consulta al sistema de archivos por defecto. Los handlers resuelven valores vacíos y
    reservas están suspendidas; validate_after_sanitize comprueba el resultado.
    Una entrada Path que quede vacía genera ValidationError."""

    if check_reserved is not None:
        warnings.warn(
            "'check_reserved' is deprecated. Use 'reserved_name_handler' instead.",
            DeprecationWarning,
        )

        if check_reserved is False:
            reserved_name_handler = ReservedNameHandler.as_is

    return FileNameSanitizer(
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        null_value_handler=null_value_handler,
        reserved_name_handler=reserved_name_handler,
        additional_reserved_names=additional_reserved_names,
        validate_after_sanitize=validate_after_sanitize,
    ).sanitize(filename, replacement_text)