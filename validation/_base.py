import abc
import re
import sys
# import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import ClassVar
from typing import Optional, Final
from pathlib import Path

from ._common import unprintable_ascii_chars #, normalize_platform
from ._const import _resolve_max_len, get_limit_bytes_path, DEFAULT_MIN_LEN #, Platform
from ._types import PathType #, PlatformType
# from .error import ValidationError #, ReservedNameError
from .error import ReservedNameError, ValidationError
from .handler import NullValueHandler, ReservedNameHandler, ValidationErrorHandler


@dataclass(frozen=True, slots=True, eq=False, repr=False, init=False)
class BaseFile:
    _max_len: int = field(init=False)
    _fs_encoding: str = field(init=False)
    _additional_reserved_names: tuple[str, ...] = field(init=False)

    # _INVALID_PATH_CHARS: Final[str] = "".join(unprintable_ascii_chars)

    _INVALID_PATH_CHARS: ClassVar[str] = "".join(unprintable_ascii_chars)
    # _INVALID_FILENAME_CHARS: Final[str] = _INVALID_PATH_CHARS + "/"

    _INVALID_FILENAME_CHARS: ClassVar[str] = _INVALID_PATH_CHARS + "/"
    # _INVALID_WIN_PATH_CHARS: Final[str] = _INVALID_PATH_CHARS + ':*?"<>|\t\n\r\x0b\x0c'

    # Posiblemente precindible
    # _INVALID_WIN_FILENAME_CHARS: Final[str] = (
    #     _INVALID_FILENAME_CHARS + _INVALID_WIN_PATH_CHARS + "\\"
    # )

    # @property
    # def platform(self) -> Platform:
    #     return self.__platform

    @property
    def reserved_keywords(self) -> tuple[str, ...]:
        return self._additional_reserved_names

    @property
    def max_len(self) -> int:
        return self._max_len

    # def __init__(
            # self,
        # max_len: int,
        # fs_encoding: Optional[str],
        # additional_reserved_names: Optional[Sequence[str]] = None,
        # platform_max_len: Optional[int] = None,
        # # platform: Optional[PlatformType] = None,
    # ) -> None:
#
        # if additional_reserved_names is None:
            # additional_reserved_names = tuple()
        # self._additional_reserved_names = tuple(n.upper() for n in additional_reserved_names)
#
        # # self.__platform = normalize_platform(platform)
#
        # if platform_max_len is None:
            # platform_max_len = self._get_platform_max_len()
        # if max_len <=0:
            # self._max_len = platform_max_len
        # else:
            # self._max_len = max_len
#
        # self._max_len = min(self._max_len, platform_max_len)
#
        # if fs_encoding:
            # self._fs_encoding = fs_encoding
        # else:
            # self._fs_encoding = sys.getfilesystemencoding()

    def __init__(
        self,
        max_len: int,
        fs_encoding: Optional[str],
        additional_reserved_names: Optional[Sequence[str]] = None,
        platform_max_len: Optional[int] = None,
    ) -> None:
        # init=False conserva la API; la preparación se invoca explícitamente.
        BaseFile.__post_init__(
            self, max_len, fs_encoding, additional_reserved_names, platform_max_len
        )

    def __post_init__(
        self,
        max_len: int,
        fs_encoding: Optional[str],
        additional_reserved_names: Optional[Sequence[str]],
        platform_max_len: Optional[int],
    ) -> None:
        names = () if additional_reserved_names is None else additional_reserved_names
        object.__setattr__(self, "_additional_reserved_names", tuple(n.upper() for n in names))
        limit = self._get_platform_max_len() if platform_max_len is None else platform_max_len
        effective_max_len = _resolve_max_len(max_len, limit)
        object.__setattr__(self, "_max_len", effective_max_len)
        object.__setattr__(self, "_fs_encoding", fs_encoding or sys.getfilesystemencoding())


    # def _is_posix(self) -> bool:
    #     return self.platform == Platform.POSIX
    #
    # def _is_universal(self) -> bool:
    #     return self.platform == Platform.UNIVERSAL

    # def _is_linux(self, include_universal: bool = False)-> bool:
    #     if include_universal:
    #          return self.platform in (Platform.UNIVERSAL, Platform.LINUX)
    #     return self.platform == Platform.LINUX

    # def _is_windows(self, include_universal: bool = False) -> bool:
    #     if include_universal:
    #         return self.platform in (Platform.UNIVERSAL, Platform.WINDOWS)
    #
    #     return self.platform == Platform.WINDOWS
    #
    # def _is_macos(self, include_universal: bool = False) -> bool:
    #     if include_universal:
    #         return self.platform in (Platform.UNIVERSAL, Platform.MACOS)
    #
    #     return self.platform == Platform.MACOS

    def _get_platform_max_len(self) -> int | None:
        limit = get_limit_bytes_path(Path.cwd())
        return None if limit is None else limit - 1

class AbstractValidator(BaseFile, metaclass=abc.ABCMeta):
    __slots__ = ("_check_reserved",)

    # def __init__(
        # self,
        # max_len: int,
        # fs_encoding: Optional[str],
        # check_reserved: bool,
        # additional_reserved_names: Optional[Sequence[str]] = None,
        # platform_max_len: Optional[int] = None,
        # # platform: Optional[PlatformType] = None,
    # ) -> None:
        # self._check_reserved = check_reserved
#
        # super().__init__(
            # max_len,
            # fs_encoding,
            # additional_reserved_names=additional_reserved_names,
            # platform_max_len=platform_max_len,
            # #platform=platform,
        # )

    def __init__(
        self,
        max_len: int,
        fs_encoding: Optional[str],
        check_reserved: bool,
        additional_reserved_names: Optional[Sequence[str]] = None,
        platform_max_len: Optional[int] = None,
    ) -> None:
        object.__setattr__(self, "_check_reserved", check_reserved)
        BaseFile.__init__(
            self, max_len, fs_encoding, additional_reserved_names, platform_max_len
        )

    @property
    @abc.abstractmethod
    def min_len(self) -> int:
        pass

    @abc.abstractmethod
    def validate(self, value: PathType) -> None:
        pass

    def is_valid(self, value: PathType) -> bool:
        try:
            self.validate(value)
            return True
        except (ValueError, ValidationError):
            return False
        return True

    # This is Windows
    # def _is_reserved_keyword(self, value: str) -> bool:
    #     return value.upper() in self.reserved_keywords

@dataclass(frozen=True, slots=True, eq=False, repr=False, init=False)
class AbstractSanitizer(BaseFile, metaclass=abc.ABCMeta):
    _validator: AbstractValidator = field(init=False)
    _null_value_handler: ValidationErrorHandler = field(init=False)
    _reserved_name_handler: ValidationErrorHandler = field(init=False)
    _validate_after_sanitize: bool = field(init=False)

    # def __init__(
            # self,
            # validator: AbstractValidator,
            # max_len: int,
            # fs_encoding: Optional[str],
            # validate_after_sanitize: bool,
            # null_value_handler: Optional[ValidationErrorHandler] = None,
            # reserved_name_handler: Optional[ValidationErrorHandler] = None,
            # additional_reserved_names: Optional[Sequence[str]] = None,
            # platform_max_len: Optional[int] = None,
            # # platform: Optional[PlatformType] = None,
    # ) -> None:
        # super().__init__(
            # max_len=max_len,
            # fs_encoding=fs_encoding,
            # additional_reserved_names=additional_reserved_names,
            # platform_max_len=platform_max_len,
            # # platform=platform,
        # )
#
        # if null_value_handler is None:
            # null_value_handler = NullValueHandler.return_null_string
        # self._null_value_handler = null_value_handler
#
        # if reserved_name_handler is None:
            # reserved_name_handler = ReservedNameHandler.add_trailing_underscore
#
        # self._reserved_name_handler = reserved_name_handler
        # self._validate_after_sanitize = validate_after_sanitize
        # self._validator = validator

    def __init__(
        self,
        validator: AbstractValidator,
        max_len: int,
        fs_encoding: Optional[str],
        validate_after_sanitize: bool,
        null_value_handler: Optional[ValidationErrorHandler] = None,
        reserved_name_handler: Optional[ValidationErrorHandler] = None,
        additional_reserved_names: Optional[Sequence[str]] = None,
        platform_max_len: Optional[int] = None,
    ) -> None:
        AbstractSanitizer.__post_init__(
            self, validator, max_len, fs_encoding, validate_after_sanitize,
            null_value_handler, reserved_name_handler, additional_reserved_names,
            platform_max_len,
        )

    def __post_init__(
        self,
        validator: AbstractValidator,
        max_len: int,
        fs_encoding: Optional[str],
        validate_after_sanitize: bool,
        null_value_handler: Optional[ValidationErrorHandler],
        reserved_name_handler: Optional[ValidationErrorHandler],
        additional_reserved_names: Optional[Sequence[str]],
        platform_max_len: Optional[int],
    ) -> None:
        BaseFile.__init__(
            self, max_len, fs_encoding, additional_reserved_names, platform_max_len
        )
        if null_value_handler is None:
            null_value_handler = NullValueHandler.return_null_string
        if reserved_name_handler is None:
            reserved_name_handler = ReservedNameHandler.add_trailing_underscore
        object.__setattr__(self, "_null_value_handler", null_value_handler)
        object.__setattr__(self, "_reserved_name_handler", reserved_name_handler)
        object.__setattr__(self, "_validate_after_sanitize", validate_after_sanitize)
        object.__setattr__(self, "_validator", validator)

    def _restore_state(
        self, state: tuple[dict[str, object] | None, dict[str, object]],
    ) -> None:
        """Restaura también los slots añadidos por sanitizadores no dataclass."""
        instance_state, slot_state = state
        if instance_state is not None:
            vars(self).update(instance_state)
        for name, value in slot_state.items():
            object.__setattr__(self, name, value)

    @abc.abstractmethod
    def sanitize(self, value: PathType, replacement_text: str = "") -> PathType:  # pragma: no cover
        pass

@dataclass(frozen=True, slots=True, eq=False, repr=False, init=False)
class BaseValidator(AbstractValidator):
    _min_len: int = field(init=False)
    _check_reserved: bool = field(init=False)

    # __RE_ROOT_NAME: Final = re.compile(r"([^\.]+)")

    __RE_ROOT_NAME: ClassVar[re.Pattern[str]] = re.compile(r"([^\.]+)")
    # __RE_REPEAD_DOT: Final = re.compile(r"^\.{3,}")

    __RE_REPEAD_DOT: ClassVar[re.Pattern[str]] = re.compile(r"^\.{3,}")

    @property
    def min_len(self) -> int:
        return self._min_len

    # def __init__(
        # self,
        # min_len: int,
        # max_len: int,
        # fs_encoding: Optional[str],
        # check_reserved: bool,
        # additional_reserved_names: Optional[Sequence[str]] = None,
        # platform_max_len: Optional[int] = None,
        # # platform: Optional[PlatformType] = None,
    # )-> None:
        # if min_len <= 0:
            # min_len = DEFAULT_MIN_LEN
        # self._min_len = max(min_len, 1)
#
#
        # super().__init__(
            # max_len=max_len,
            # fs_encoding=fs_encoding,
            # check_reserved=check_reserved,
            # additional_reserved_names=additional_reserved_names,
            # platform_max_len=platform_max_len,
            # # platform=platform,
        # )
#
        # self._validate_max_len()

    def __init__(
        self,
        min_len: int,
        max_len: int,
        fs_encoding: Optional[str],
        check_reserved: bool,
        additional_reserved_names: Optional[Sequence[str]] = None,
        platform_max_len: Optional[int] = None,
    ) -> None:
        BaseValidator.__post_init__(
            self, min_len, max_len, fs_encoding, check_reserved,
            additional_reserved_names, platform_max_len,
        )

    def __post_init__(
        self,
        min_len: int,
        max_len: int,
        fs_encoding: Optional[str],
        check_reserved: bool,
        additional_reserved_names: Optional[Sequence[str]],
        platform_max_len: Optional[int],
    ) -> None:
        effective_min_len = DEFAULT_MIN_LEN if min_len <= 0 else max(min_len, 1)
        object.__setattr__(self, "_min_len", effective_min_len)
        AbstractValidator.__init__(
            self, max_len, fs_encoding, check_reserved,
            additional_reserved_names, platform_max_len,
        )
        self._validate_max_len()

    # Windows reserved keywords
    # def _validate_reserved_keywords(self, name: str) -> None:
    #     if not self._check_reserved:
    #         return
    #
    #     root_name = self.__extract_root_name(name)
    #     base_name = os.path.basename(name)
    #
    #     for name in (root_name, base_name):
    #         if self._is_reserved_keyword(name):
    #             raise ReservedNameError(
    #                 f"'{root_name}' is a reserved name",
    #                 reusable_name=False,
    #                 reserved_name=root_name,
    #                 platform=self.platform,
    #             )

    def _validate_reserved_keywords(self, name: str) -> None:
        """Reservas personalizadas suspendidas; se conserva la API para uso futuro."""
        # if not self._check_reserved:
        #     return
        # for candidate in (self.__extract_root_name(name), Path(name).name):
        #     if candidate.upper() in self.reserved_keywords:
        #         raise ReservedNameError(
        #             f"'{candidate}' is a reserved name",
        #             reusable_name=False,
        #             reserved_name=candidate,
        #             value=name,
        #         )
        return

    def _validate_max_len(self) -> None:
        if self.max_len < 1:
            raise ValueError("max_len must be greater or equal to one")
        if self.min_len > self.max_len:
            raise ValueError("min_len must be less or equal to max_len")


    @classmethod
    def __extract_root_name(cls, path: str) -> str:
        if path in (".", ".."):
            return path

        if cls.__RE_REPEAD_DOT.search(path):
            return path

        match = cls.__RE_ROOT_NAME.match(path)
        if match is None:
            return ""

        return match.group(1)
