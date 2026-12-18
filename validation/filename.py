# import itertools
import re
import warnings
from collections.abc import Sequence
from  pathlib import Path, PurePath
from typing import Optional, Final

from ._base import AbstractSanitizer, AbstractValidator, BaseFile, BaseValidator
from ._common import findall_to_str, to_str, truncate_str, validate_pathtype#, is_nt_abspath
from ._const import DEFAULT_MIN_LEN, INVALID_CHAR_ERR_MSG_TMPL #, Platform
from ._const import _resolve_max_len, get_limits_bytes_name
from ._types import PathType#, PlatformType
from .error import ErrorReason, InvalidCharError, ValidationError# , ErrorAttrKey
from .handler import ReservedNameHandler, ValidationErrorHandler


_RE_INVALID_FILENAME: Final = re.compile(
    f"[{re.escape(BaseFile._INVALID_FILENAME_CHARS):s}]", re.UNICODE
)
# _RE_INVALID_WIN_FILENAME: Final = re.compile(
#     f"[{re.escape(BaseFile._INVALID_WIN_FILENAME_CHARS):s}]", re.UNICODE
# )


class FileNameSanitizer(AbstractSanitizer):
    __slots__ = ('_sanitize_regexp',)

    # El estado generado para la base dataclass no incluye los slots de esta clase.
    __getstate__ = object.__getstate__
    __setstate__ = AbstractSanitizer._restore_state

    def __init__(
        self,
        max_len: int = -1,
        fs_encoding: Optional[str] = None,
        # platform: Optional[PlatformType] = None,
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
                # platform=platform,
            )

        super().__init__(
            max_len=max_len,
            fs_encoding=fs_encoding,
            null_value_handler=null_value_handler,
            reserved_name_handler=reserved_name_handler,
            additional_reserved_names=additional_reserved_names,
            # platform=platform,
            validate_after_sanitize=validate_after_sanitize,
            platform_max_len=max_len,
            validator=fname_validator,
        )

        # self._sanitize_regexp = self._get_sanitize_regexp()
        object.__setattr__(self, '_sanitize_regexp', self._get_sanitize_regexp())

    # def sanitize(self, value: PathType, replacement_text: str = "") -> PathType:
        # try:
            # validate_pathtype(value, allow_whitespaces=not self._is_windows(include_universal=True))
        # except ValidationError as e:
            # if e.reason == ErrorReason.NULL_NAME:
                # if isinstance(value, PurePath):
                    # raise
#
                # return self._null_value_handler(e)  # type: ignore
            # raise
#
        # sanitized_filename = self._sanitize_regexp.sub(replacement_text, str(value))
        # sanitized_filename = truncate_str(sanitized_filename, self._fs_encoding, self.max_len)
#
        # try:
            # self._validator.validate(sanitized_filename)
        # except ValidationError as e:
            # if e.reason == ErrorReason.RESERVED_NAME:
                # replacement_word = self._reserved_name_handler(e)
                # if e.reserved_name != replacement_word:
                    # sanitized_filename = re.sub(
                        # re.escape(e.reserved_name), replacement_word, sanitized_filename
                    # )
            # elif e.reason == ErrorReason.INVALID_CHARACTER and self._is_windows(
                # include_universal=True
            # ):
                # # Do not start a file or directory name with a space
                # sanitized_filename = sanitized_filename.lstrip(" ")
#
                # # Do not end a file or directory name with a space or a period
                # sanitized_filename = sanitized_filename.rstrip(" ")
                # if sanitized_filename not in (".", ".."):
                    # sanitized_filename = sanitized_filename.rstrip(" .")
            # elif e.reason == ErrorReason.NULL_NAME:
                # sanitized_filename = self._null_value_handler(e)
#
        # if self._validate_after_sanitize:
            # try:
                # self._validator.validate(sanitized_filename)
            # except ValidationError as e:
                # raise ValidationError(
                    # description=str(e),
                    # reason=ErrorReason.INVALID_AFTER_SANITIZE,
                    # # platform=self.platform,
                # )
#
        # if isinstance(value, PurePath):
            # return Path(sanitized_filename)  # type: ignore
#
        # return sanitized_filename  # type: ignore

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

    # def _get_sanitize_regexp(self) -> Pattern[str]:
    #     if self._is_windows(include_universal=True):
    #         return _RE_INVALID_WIN_FILENAME
    #
    #     return _RE_INVALID_FILENAME


class FileNameValidator(BaseValidator):
    __slots__ = ()

    # _WINDOWS_RESERVED_FILE_NAMES: Final = (
        # ("CON", "PRN", "AUX", "CLOCK$", "NUL")
        # + tuple(f"{name:s}{num:d}" for name, num in itertools.product(("COM", "LPT"), range(0, 10)))
        # + tuple(
            # f"{name:s}{ssd:s}"
            # for name, ssd in itertools.product(
                # ("COM", "LPT"),
                # ("\N{SUPERSCRIPT ONE}", "\N{SUPERSCRIPT TWO}", "\N{SUPERSCRIPT THREE}"),
            # )
        # )
    # )


    # _MACOS_RESERVED_FILE_NAMES: Final = (":",)



    # @property
    # def reserved_keywords(self) -> tuple[str, ...]:
        # common_keywords = super().reserved_keywords
#
        # if self._is_universal():
            # word_set = set(
                # common_keywords
                # + self._WINDOWS_RESERVED_FILE_NAMES
                # + self._MACOS_RESERVED_FILE_NAMES
            # )
        # elif self._is_windows():
            # word_set = set(common_keywords + self._WINDOWS_RESERVED_FILE_NAMES)
        # elif self._is_posix() or self._is_macos():
            # word_set = set(common_keywords + self._MACOS_RESERVED_FILE_NAMES)
        # else:
            # word_set = set(common_keywords)
#
        # return tuple(sorted(word_set))

    @property
    def reserved_keywords(self) -> tuple[str, ...]:
        return tuple(sorted(set(super().reserved_keywords)))

    def __init__(
        self,
        min_len: int = DEFAULT_MIN_LEN,
        max_len: int = -1,
        fs_encoding: Optional[str] = None,
        # platform: Optional[PlatformType] = None,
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
            # platform=platform,
        )

    # def validate(self, value: PathType) -> None:
        # validate_pathtype(value, allow_whitespaces=not self._is_windows(include_universal=True))
#
        # unicode_filename = to_str(value)
        # byte_ct = len(unicode_filename.encode(self._fs_encoding))
#
        # self.validate_abspath(unicode_filename)
#
        # err_kwargs = {
            # ErrorAttrKey.REASON: ErrorReason.INVALID_LENGTH,
            # # ErrorAttrKey.PLATFORM: self.platform,
            # ErrorAttrKey.FS_ENCODING: self._fs_encoding,
            # ErrorAttrKey.BYTE_COUNT: byte_ct,
            # ErrorAttrKey.VALUE: unicode_filename,
        # }
        # if byte_ct > self.max_len:
            # raise ValidationError(
                # [
                    # f"filename is too long: expected<={self.max_len:d} bytes, actual={byte_ct:d} bytes"
                # ],
                # **err_kwargs,
            # )
        # if byte_ct < self.min_len:
            # raise ValidationError(
                # [
                    # f"filename is too short: expected>={self.min_len:d} bytes, actual={byte_ct:d} bytes"
                # ],
                # **err_kwargs,
            # )
#
        # self._validate_reserved_keywords(unicode_filename)
        # self.__validate_universal_filename(unicode_filename)
#
        # if self._is_windows(include_universal=True):
            # self.__validate_win_filename(unicode_filename)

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

    # def validate_abspath(self, value: str) -> None:
        # err = ValidationError(
            # description=f"found an absolute path ({value!r}), expected a filename",
            # platform=self.platform,
            # reason=ErrorReason.FOUND_ABS_PATH,
        # )
#
        # if self._is_windows(include_universal=True):
            # if is_nt_abspath(value):
                # raise err
#
        # if posixpath.isabs(value):
            # raise err

    def validate_abspath(self, value: str) -> None:
        if Path(value).is_absolute():
            raise ValidationError(
                description=f"found an absolute path ({value!r}), expected a filename",
                reason=ErrorReason.FOUND_ABS_PATH,
                value=value,
            )

    # def __validate_universal_filename(self, unicode_filename: str) -> None:
        # match = _RE_INVALID_FILENAME.findall(unicode_filename)
        # if match:
            # raise InvalidCharError(
                # INVALID_CHAR_ERR_MSG_TMPL.format(
                    # invalid=findall_to_str(match),
                # ),
                # # platform=Platform.UNIVERSAL,
                # value=unicode_filename,
            # )
#
    # # def __validate_win_filename(self, unicode_filename: str) -> None:
    # #     match = _RE_INVALID_WIN_FILENAME.findall(unicode_filename)
    # #     if match:
    # #         raise InvalidCharError(
    # #             INVALID_CHAR_ERR_MSG_TMPL.format(
    # #                 invalid=findall_to_str(match),
    # #             ),
    # #             # platform=Platform.WINDOWS,
    # #             value=unicode_filename,
    # #         )
    # #
    # #     if unicode_filename in (".", ".."):
    # #         return
#
        # KB2829981_err_tmpl = "{}. Refer: https://learn.microsoft.com/en-us/troubleshoot/windows-client/shell-experience/file-folder-name-whitespace-characters"  # noqa: E501
        # err_kwargs = {
            # # ErrorAttrKey.PLATFORM: Platform.WINDOWS,
            # ErrorAttrKey.VALUE: unicode_filename,
        # }
#
        # if unicode_filename[-1] in (" ", "."):
            # raise InvalidCharError(
                # INVALID_CHAR_ERR_MSG_TMPL.format(invalid=re.escape(unicode_filename[-1])),
                # description=KB2829981_err_tmpl.format(
                    # "Do not end a file or directory name with a space or a period"
                # ),
                # **err_kwargs,
            # )
#
        # if unicode_filename[0] in (" "):
            # raise InvalidCharError(
                # INVALID_CHAR_ERR_MSG_TMPL.format(invalid=re.escape(unicode_filename[0])),
                # description=KB2829981_err_tmpl.format(
                    # "Do not start a file or directory name with a space"
                # ),
                # **err_kwargs,
            # )

    def __validate_universal_filename(self, unicode_filename: str) -> None:
        match = _RE_INVALID_FILENAME.findall(unicode_filename)
        if match:
            raise InvalidCharError(
                INVALID_CHAR_ERR_MSG_TMPL.format(invalid=findall_to_str(match)),
                value=unicode_filename,
            )


def validate_filename(
    filename: PathType,
    # platform: Optional[PlatformType] = None,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: int = -1,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> None:
    # """Verifying whether the ``filename`` is a valid file name or not.
    #
    # Args:
    #     filename:
    #         Filename to validate.
    #     platform:
    #         Target platform name of the filename.
    #
    #         .. include:: platform.txt
    #     min_len:
    #         Minimum byte length of the ``filename``. The value must be greater or equal to one.
    #         Defaults to ``1``.
    #     max_len:
    #         Maximum byte length of the ``filename``. The value must be lower than:
    #
    #             - ``Linux``: 4096
    #             - ``macOS``: 1024
    #             - ``Windows``: 260
    #             - ``universal``: 260
    #
    #         Defaults to ``255``.
    #     fs_encoding:
    #         Filesystem encoding that is used to calculate the byte length of the filename.
    #         If |None|, get the encoding from the execution environment.
    #     check_reserved:
    #         If |True|, check the reserved names of the ``platform``.
    #     additional_reserved_names:
    #         Additional reserved names to check.
    #         Case insensitive.
    #
    # Raises:
    #     ValidationError (ErrorReason.INVALID_LENGTH):
    #         If the ``filename`` is longer than ``max_len`` characters.
    #     ValidationError (ErrorReason.INVALID_CHARACTER):
    #         If the ``filename`` includes invalid character(s) for a filename:
    #         |invalid_filename_chars|.
    #         The following characters are also invalid for Windows platforms:
    #         |invalid_win_filename_chars|.
    #     ValidationError (ErrorReason.RESERVED_NAME):
    #         If the ``filename`` equals the reserved name by OS.
    #         Windows reserved name is as follows:
    #         ``"CON"``, ``"PRN"``, ``"AUX"``, ``"NUL"``, ``"COM[1-9]"``, ``"LPT[1-9]"``.
    #
    # Example:
    #     :ref:`example-validate-filename`
    #
    # See Also:
    #     `Naming Files, Paths, and Namespaces - Win32 apps | Microsoft Docs
    #     <https://docs.microsoft.com/en-us/windows/win32/fileio/naming-a-file>`__
    # """

    """Valida un nombre Linux, sus caracteres y su longitud en bytes.

    max_len se consulta al sistema de archivos por defecto; additional_reserved_names se conserva para uso futuro
    y actualmente no restringe nombres. No recibe rutas completas."""

    FileNameValidator(
        # platform=platform,
        min_len=min_len,
        directory=directory,
        max_len=max_len,
        fs_encoding=fs_encoding,
        check_reserved=check_reserved,
        additional_reserved_names=additional_reserved_names,
    ).validate(filename)


def is_valid_filename(
    filename: PathType,
    # platform: Optional[PlatformType] = None,
    min_len: int = DEFAULT_MIN_LEN,
    max_len: Optional[int] = None,
    fs_encoding: Optional[str] = None,
    check_reserved: bool = True,
    additional_reserved_names: Optional[Sequence[str]] = None,
    directory: Path | None = None,
) -> bool:
    # """Check whether the ``filename`` is a valid name or not.
    #
    # Args:
    #     filename:
    #         A filename to be checked.
    #     platform:
    #         Target platform name of the filename.
    #
    # Example:
    #     :ref:`example-is-valid-filename`
    #
    # See Also:
    #     :py:func:`.validate_filename()`
    # """

    """Devuelve si un nombre cumple las reglas Linux; las reservas están suspendidas.

    max_len=None consulta el límite de nombres del sistema de archivos."""

    return FileNameValidator(
        # platform=platform,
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
    # platform: Optional[PlatformType] = None,
    max_len: Optional[int] = -1,
    fs_encoding: Optional[str] = None,
    check_reserved: Optional[bool] = None,
    null_value_handler: Optional[ValidationErrorHandler] = None,
    reserved_name_handler: Optional[ValidationErrorHandler] = None,
    additional_reserved_names: Optional[Sequence[str]] = None,
    validate_after_sanitize: bool = False,
    directory: Path | None = None,
) -> PathType:
    # """Make a valid filename from a string.
    #
    # To make a valid filename, the function does the following:
    #
    #     - Replace invalid characters as file names included in the ``filename``
    #       with the ``replacement_text``. Invalid characters are:
    #
    #         - unprintable characters
    #         - |invalid_filename_chars|
    #         - for Windows (or universal) only: |invalid_win_filename_chars|
    #
    #     - Replace a value if a sanitized value is a reserved name by operating systems
    #       with a specified handler by ``reserved_name_handler``.
    #
    # Args:
    #     filename: Filename to sanitize.
    #     replacement_text:
    #         Replacement text for invalid characters. Defaults to ``""``.
    #     platform:
    #         Target platform name of the filename.
    #
    #         .. include:: platform.txt
    #     max_len:
    #         Maximum byte length of the ``filename``.
    #         Truncate the name length if the ``filename`` length exceeds this value.
    #         Defaults to ``255``.
    #     fs_encoding:
    #         Filesystem encoding that is used to calculate the byte length of the filename.
    #         If |None|, get the encoding from the execution environment.
    #     check_reserved:
    #         [Deprecated] Use 'reserved_name_handler' instead.
    #     null_value_handler:
    #         Function called when a value after sanitization is an empty string.
    #         You can specify predefined handlers:
    #
    #             - :py:func:`~.handler.NullValueHandler.return_null_string`
    #             - :py:func:`~.handler.NullValueHandler.return_timestamp`
    #             - :py:func:`~.handler.raise_error`
    #
    #         Defaults to :py:func:`.handler.NullValueHandler.return_null_string` that just return ``""``.
    #     reserved_name_handler:
    #         Function called when a value after sanitization is a reserved name.
    #         You can specify predefined handlers:
    #
    #             - :py:meth:`~.handler.ReservedNameHandler.add_leading_underscore`
    #             - :py:meth:`~.handler.ReservedNameHandler.add_trailing_underscore`
    #             - :py:meth:`~.handler.ReservedNameHandler.as_is`
    #             - :py:func:`~.handler.raise_error`
    #
    #         Defaults to :py:func:`.handler.add_trailing_underscore`.
    #     additional_reserved_names:
    #         Additional reserved names to sanitize.
    #         Case insensitive.
    #     validate_after_sanitize:
    #         Execute validation after sanitization to the file name.
    #
    # Returns:
    #     Same type as the ``filename`` (str or PathLike object):
    #         Sanitized filename.
    #
    # Raises:
    #     ValueError:
    #         If the ``filename`` is an invalid filename.
    #
    # Example:
    #     :ref:`example-sanitize-filename`
    # """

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
        # platform=platform,
        directory=directory,
        max_len=-1 if max_len is None else max_len,
        fs_encoding=fs_encoding,
        null_value_handler=null_value_handler,
        reserved_name_handler=reserved_name_handler,
        additional_reserved_names=additional_reserved_names,
        validate_after_sanitize=validate_after_sanitize,
    ).sanitize(filename, replacement_text)
