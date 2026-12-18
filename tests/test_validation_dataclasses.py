from collections.abc import Callable
from copy import copy, deepcopy
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
import pickle

import pytest

from validation._base import AbstractSanitizer, AbstractValidator, BaseFile, BaseValidator
from validation._common import validate_pathtype
from validation._types import PathType
from validation.error import ErrorReason, ValidationError
from validation.filename import FileNameSanitizer, FileNameValidator
from validation.filepath import FilePathSanitizer, FilePathValidator


class ProbeValidator(BaseValidator):
    __slots__ = ()

    def validate(self, value: PathType) -> None:
        validate_pathtype(value)


class ProbeSanitizer(AbstractSanitizer):
    __slots__ = ()

    def sanitize(self, value: PathType, replacement_text: str = "") -> PathType:
        self._validator.validate(value)
        return value


class DirectValidator(AbstractValidator):
    __slots__ = ()

    @property
    def min_len(self) -> int:
        return 1

    def validate(self, value: PathType) -> None:
        validate_pathtype(value)


FACTORIES: tuple[Callable[[], BaseFile], ...] = (
    lambda: BaseFile(255, None),
    lambda: ProbeValidator(1, 255, None, True),
    lambda: ProbeSanitizer(FileNameValidator(), 255, None, False),
    FilePathValidator,
    FileNameValidator,
    FileNameSanitizer,
    FilePathSanitizer,
)


@pytest.mark.parametrize("factory", FACTORIES)
def test_instances_are_slotted_and_configuration_is_frozen(factory: Callable[[], BaseFile]) -> None:
    instance = factory()
    assert not hasattr(instance, "__dict__")
    with pytest.raises(FrozenInstanceError):
        instance._max_len = 10
    with pytest.raises(FrozenInstanceError):
        del instance._fs_encoding
    assert instance.max_len in (255, 4095)


@pytest.mark.parametrize("factory", FACTORIES)
def test_identity_equality_and_hashing_are_preserved(factory: Callable[[], BaseFile]) -> None:
    first, second = factory(), factory()
    assert first == first
    assert first != second
    assert len({first, second}) == 2


def test_constants_are_class_attributes_and_not_instance_fields() -> None:
    instance = ProbeValidator(1, 255, None, True)
    assert {field.name for field in fields(instance)} == {
        "_max_len", "_fs_encoding", "_additional_reserved_names", "_min_len", "_check_reserved",
    }
    assert "\x00" in instance._INVALID_FILENAME_CHARS
    assert "/" in instance._INVALID_FILENAME_CHARS


@pytest.mark.parametrize(("requested", "limit", "expected"), [
    (-1, None, 4095), (0, None, 4095), (5000, None, 4095),
    (100, None, 100), (100, 80, 80), (-1, 80, 80),
])
def test_post_init_preserves_effective_limits(
    requested: int, limit: int | None, expected: int,
) -> None:
    instance = BaseFile(requested, "latin-1", ["custom"], limit)
    assert instance.max_len == expected
    assert instance._fs_encoding == "latin-1"
    assert instance.reserved_keywords == ("CUSTOM",)


def test_validator_constructor_keeps_bounds_validation() -> None:
    assert ProbeValidator(0, 255, None, True).min_len == 1
    with pytest.raises(ValueError):
        ProbeValidator(4, 3, None, True)
    with pytest.raises(ValueError):
        ProbeValidator(1, 10, None, True, platform_max_len=0)


def test_abstract_contracts_are_preserved() -> None:
    with pytest.raises(TypeError):
        BaseValidator(1, 255, None, True)
    with pytest.raises(TypeError):
        AbstractSanitizer(FileNameValidator(), 255, None, False)


def test_abstract_validator_initializes_its_own_state_for_other_subclasses() -> None:
    validator = DirectValidator(255, None, False)
    assert not hasattr(validator, "__dict__")
    assert not validator._check_reserved
    assert validator.is_valid("name")
    assert not validator.is_valid("")


def test_sanitizer_post_init_keeps_injected_validator_and_handlers() -> None:
    validator = FileNameValidator()

    def fallback(error: ValidationError) -> str:
        return "fallback"

    def replacement(error: ValidationError) -> str:
        return "replacement"

    sanitizer = ProbeSanitizer(
        validator, 20, "utf-8", True, fallback, replacement, ["private"], 30,
    )
    assert sanitizer.max_len == 20
    assert sanitizer._validator is validator
    assert sanitizer._null_value_handler is fallback
    assert sanitizer._reserved_name_handler is replacement
    assert sanitizer._validate_after_sanitize
    assert sanitizer.sanitize(Path("name")) == Path("name")


def test_path_validator_snapshots_reservations_for_its_component_validator() -> None:
    names = ["private"]
    validator = FilePathValidator(1, -1, "utf-8", True, names)
    names.clear()
    assert validator.reserved_keywords == ("PRIVATE",)
    with pytest.raises(ValidationError) as exc:
        validator.validate("/Private/name")
    assert exc.value.reason == ErrorReason.RESERVED_NAME
    FilePathValidator(1, -1, "utf-8", False, ["private"]).validate("/Private/name")


def pickle_roundtrip(instance: BaseFile) -> BaseFile:
    return pickle.loads(pickle.dumps(instance))


@pytest.mark.parametrize("factory", [
    FileNameValidator, FilePathValidator, FileNameSanitizer, FilePathSanitizer,
])
@pytest.mark.parametrize("clone", [copy, deepcopy, pickle_roundtrip])
def test_copies_keep_normalization_and_collaborators(
    factory: Callable[[], BaseFile], clone: Callable[[BaseFile], BaseFile],
) -> None:
    instance = clone(factory())
    assert not hasattr(instance, "__dict__")
    if isinstance(instance, AbstractSanitizer):
        assert instance.sanitize("a\x00b") == "ab"
    else:
        instance.validate("name")
    with pytest.raises(FrozenInstanceError):
        instance._max_len = 10
