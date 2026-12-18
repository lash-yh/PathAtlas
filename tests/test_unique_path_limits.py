"""Colisiones y límites en bytes de nombres y rutas del sistema de archivos."""

import errno
import logging
import os
from collections.abc import Iterator
from itertools import count
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core.actions import (
    _MAX_UNIQUE_PATH_ATTEMPTS,
    _unique_path, rename_files_and_directories,
)
from validation.error import ErrorReason, ValidationError


@pytest.fixture
def name_max(tmp_path: Path) -> int:
    """Consulta el límite real del directorio temporal de cada prueba."""
    if not hasattr(os, "pathconf"):
        pytest.skip("El sistema no expone PC_NAME_MAX")
    try:
        limit = os.pathconf(tmp_path, "PC_NAME_MAX")
    except (OSError, ValueError):
        pytest.skip("No se puede consultar PC_NAME_MAX")
    if not 32 <= limit <= 4096:
        pytest.skip("PC_NAME_MAX no es un límite finito adecuado para esta prueba")
    return limit


def _occupy_paths(base: Path, last_counter: int, is_directory: bool) -> list[Path]:
    """Crea la base y una secuencia de sufijos numéricos ocupados."""
    stem = base.name if is_directory else base.stem
    suffix = "" if is_directory else base.suffix
    occupied = [base] + [
        base.with_name(f"{stem}({counter}){suffix}")
        for counter in range(1, last_counter + 1)
    ]
    for path in occupied:
        if is_directory:
            path.mkdir()
            (path / "contenido.txt").write_text("conservar")
        else:
            path.write_text("conservar")
    return occupied


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_many_real_collisions_fall_back_to_one_token(
    tmp_path: Path, is_directory: bool, mocker: MockerFixture,
) -> None:
    base = tmp_path / ("carpeta.v1" if is_directory else "archivo.txt")
    occupied = _occupy_paths(base, 1000, is_directory)
    token = mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")

    result = _unique_path(base, is_directory=is_directory)

    assert result.name == ("carpeta.v1(deadbeef)" if is_directory else "archivo(deadbeef).txt")
    token.assert_called_once_with(4)
    assert not result.exists()
    for path in occupied:
        content = path / "contenido.txt" if is_directory else path
        assert content.read_text() == "conservar"


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
@pytest.mark.parametrize("last_occupied", [0, 48, 49, 50])
def test_numbered_candidates_precede_token_fallback(
    tmp_path: Path, mocker: MockerFixture, is_directory: bool, last_occupied: int,
) -> None:
    base = tmp_path / ("carpeta.v1" if is_directory else "archivo.txt")
    occupied = _occupy_paths(base, last_occupied, is_directory)
    tokens = mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")
    checked = mocker.spy(Path, "is_symlink")
    stem = base.name if is_directory else base.stem
    suffix = "" if is_directory else base.suffix
    label = str(last_occupied + 1) if last_occupied < 50 else "deadbeef"
    expected = base.with_name(f"{stem}({label}){suffix}")

    assert _unique_path(base, is_directory=is_directory) == expected

    assert checked.call_args_list == [mocker.call(path) for path in [*occupied, expected]]
    if last_occupied < 50:
        tokens.assert_not_called()
    else:
        tokens.assert_called_once_with(4)
        assert base.with_name(f"{stem}(51){suffix}") not in occupied


def test_fallback_after_fifty_mixed_occupied_numbered_candidates(
    tmp_path: Path, mocker: MockerFixture,
) -> None:
    base = tmp_path / "archivo.txt"
    base.write_text("base")
    reserved: set[Path] = set()
    checked_paths = [base]
    for number in range(1, 51):
        path = tmp_path / f"archivo({number}).txt"
        if number % 4 == 0:
            reserved.add(path)
            continue
        if number % 4 == 1:
            path.write_text("conservar")
        elif number % 4 == 2:
            path.mkdir()
        else:
            path.symlink_to(tmp_path / "missing")
        checked_paths.append(path)
    checked = mocker.spy(Path, "is_symlink")

    def generate_token(nbytes: int) -> str:
        assert nbytes == 4
        # Ningún token se solicita hasta haber probado los 50 números.
        assert checked.call_args_list == [mocker.call(path) for path in checked_paths]
        return "deadbeef"

    tokens = mocker.patch("core.actions.secrets.token_hex", side_effect=generate_token)

    result = _unique_path(base, reserved)

    assert result == tmp_path / "archivo(deadbeef).txt"
    tokens.assert_called_once_with(4)
    assert len(reserved) == 12
    assert checked.call_args_list == [mocker.call(path) for path in [*checked_paths, result]]


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
@pytest.mark.parametrize("room_for_suffix, last_counter, label", [
    (0, 0, "1"),
    (3, 9, "10"),
    (9, 50, "deadbeef"),
])
def test_collision_suffix_exceeds_filesystem_name_limit(
    tmp_path: Path, name_max: int, is_directory: bool, room_for_suffix: int,
    last_counter: int, label: str, mocker: MockerFixture,
) -> None:
    # (1) necesita tres bytes; (10), cuatro; el fallback hexadecimal, diez.
    mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")
    suffix = "" if is_directory else ".txt"
    base = tmp_path / ("a" * (name_max - room_for_suffix - len(suffix)) + suffix)
    occupied = _occupy_paths(base, last_counter, is_directory)
    stem = base.name if is_directory else base.stem
    invalid = base.with_name(f"{stem}({label}){suffix}")

    assert all(len(os.fsencode(path.name)) <= name_max for path in occupied)
    assert len(os.fsencode(invalid.name)) > name_max
    checked = mocker.spy(Path, "is_symlink")
    with pytest.raises(ValidationError) as caught:
        _unique_path(base, is_directory=is_directory)
    assert caught.value.reason == ErrorReason.INVALID_LENGTH
    assert caught.value.byte_count == len(os.fsencode(invalid.name))
    assert all(call.args[0] != invalid for call in checked.call_args_list)
    assert all(path.exists() for path in occupied)


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_multibyte_name_exceeds_limit_despite_fitting_character_count(
    tmp_path: Path, name_max: int, is_directory: bool, mocker: MockerFixture,
) -> None:
    mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")
    suffix = "" if is_directory else ".txt"
    stem_bytes = name_max - len(suffix)
    stem = "ñ" * (stem_bytes // 2) + "a" * (stem_bytes % 2)
    base = tmp_path / (stem + suffix)
    _occupy_paths(base, 0, is_directory)
    invalid = base.with_name(f"{stem}(1){suffix}")

    assert len(invalid.name) <= name_max
    assert len(os.fsencode(invalid.name)) > name_max
    with pytest.raises(ValidationError) as caught:
        _unique_path(base, is_directory=is_directory)
    assert caught.value.reason == ErrorReason.INVALID_LENGTH
    assert caught.value.byte_count == len(os.fsencode(invalid.name))


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "execute"])
@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_overlong_collision_skips_source_and_continues_batch(
    tmp_path: Path, name_max: int, caplog: pytest.LogCaptureFixture,
    dry_run: bool, is_directory: bool,
    mocker: MockerFixture,
) -> None:
    mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")
    suffix = "" if is_directory else ".txt"
    stem = "a" * (name_max - 3 - len(suffix))
    source = tmp_path / (stem.upper() + suffix)
    occupied = _occupy_paths(tmp_path / (stem + suffix), 9, is_directory)
    if is_directory:
        source.mkdir()
        (source / "contenido.txt").write_text("original")
    else:
        source.write_text("original")
    good_source = tmp_path / "Otro Archivo.TXT"
    good_source.write_text("otro")
    good_target = tmp_path / "otro-archivo.txt"

    with caplog.at_level(logging.INFO):
        rename_files_and_directories([source, good_source], is_dry_run=dry_run)

    # El candidato se rechaza al construir el plan, también durante la vista previa.
    assert source.exists()
    content = source / "contenido.txt" if is_directory else source
    assert content.read_text() == "original"
    assert all(path.exists() for path in occupied)
    if not dry_run:
        assert good_target.read_text() == "otro"
        assert not good_source.exists()
    else:
        assert good_source.read_text() == "otro"
        assert not good_target.exists()
    invalid = source.with_name(f"{stem}(10){suffix}")
    error_records = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert len(error_records) == 1
    assert str(source) in error_records[0].getMessage()
    assert ErrorReason.INVALID_LENGTH.code in error_records[0].getMessage()
    assert not any(getattr(record, "rename_target", None) == invalid for record in caplog.records)


def test_persistent_collisions_stop_without_overwriting(
    tmp_path: Path, mocker: MockerFixture,
) -> None:
    base = tmp_path / "archivo.txt"
    numbered = _occupy_paths(base, 50, False)
    base.write_text("base")
    occupied = tmp_path / "archivo(deadbeef).txt"
    occupied.write_text("conservar")
    tokens = mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")

    with pytest.raises(FileExistsError) as caught:
        _unique_path(base)
    assert caught.value.errno == errno.EEXIST
    assert tokens.call_count == _MAX_UNIQUE_PATH_ATTEMPTS
    assert base.read_text() == "base"
    assert occupied.read_text() == "conservar"
    assert all(path.read_text() == "conservar" for path in numbered[1:])


def test_reserved_collision_batch_uses_numbers_then_tokens(
    mocker: MockerFixture,
) -> None:
    base = Path("/simulado/archivo.txt")
    reserved = {base}
    batch_size = 200
    tokens = mocker.patch(
        "core.actions.secrets.token_hex",
        side_effect=(f"{number:08x}" for number in range(1, batch_size + 1)),
    )
    numbered_attempts = 0

    def counted_numbers(start: int) -> Iterator[int]:
        nonlocal numbered_attempts
        for number in count(start):
            numbered_attempts += 1
            yield number

    mocker.patch.object(Path, "is_symlink", return_value=False)
    mocker.patch.object(Path, "exists", return_value=False)
    mocker.patch(
        "validation._const.os.pathconf",
        side_effect=lambda directory, key: {"PC_NAME_MAX": 255, "PC_PATH_MAX": 4096}[key],
    )
    numbered = mocker.patch("core.actions.count", side_effect=counted_numbers)

    for counter in range(1, batch_size + 1):
        result = _unique_path(base, reserved)
        label = str(counter) if counter <= 50 else f"{counter - 50:08x}"
        assert result.name == f"archivo({label}).txt"
        reserved.add(result)

    assert tokens.call_count == batch_size - 50
    assert numbered.call_count == batch_size
    # 1 + ... + 50, más 50 candidatos para cada uno de los 150 destinos restantes.
    assert numbered_attempts == 8775
    assert len(reserved) == batch_size + 1


@pytest.mark.parametrize("kind", ["file", "directory", "broken_link", "reserved"])
def test_repeated_token_retries_occupied_candidates(
    tmp_path: Path, mocker: MockerFixture, kind: str,
) -> None:
    base = tmp_path / "archivo.txt"
    _occupy_paths(base, 50, False)
    base.write_text("base")
    occupied = tmp_path / "archivo(deadbeef).txt"
    reserved: set[Path] = set()
    if kind == "file":
        occupied.write_text("conservar")
    elif kind == "directory":
        occupied.mkdir()
    elif kind == "broken_link":
        occupied.symlink_to(tmp_path / "missing")
    else:
        reserved.add(occupied)
    tokens = mocker.patch(
        "core.actions.secrets.token_hex", side_effect=["deadbeef", "deadbeef", "cafebabe"],
    )

    assert _unique_path(base, reserved) == tmp_path / "archivo(cafebabe).txt"
    assert tokens.call_args_list == [mocker.call(4)] * 3
    assert base.read_text() == "base"
    if kind == "file":
        assert occupied.read_text() == "conservar"
    elif kind == "directory":
        assert occupied.is_dir()
    elif kind == "broken_link":
        assert occupied.is_symlink()
    else:
        assert reserved == {occupied}


@pytest.mark.parametrize("dry_run", [True, False])
def test_exhausted_tokens_skip_source_and_continue_batch(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
    dry_run: bool,
) -> None:
    source = tmp_path / "Archivo.TXT"
    source.write_text("original")
    _occupy_paths(tmp_path / "archivo.txt", 50, False)
    (tmp_path / "archivo.txt").write_text("base")
    occupied = tmp_path / "archivo(deadbeef).txt"
    occupied.write_text("conservar")
    good = tmp_path / "Otro.TXT"
    good.write_text("otro")
    mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")

    rename_files_and_directories([source, good], dry_run)

    assert source.read_text() == "original"
    assert occupied.read_text() == "conservar"
    assert (good if dry_run else tmp_path / "otro.txt").read_text() == "otro"
    assert "50 numbered and 100 token attempts" in caplog.text


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_hex_suffix_fits_exactly_at_filesystem_limit(
    tmp_path: Path, name_max: int, mocker: MockerFixture, is_directory: bool,
) -> None:
    mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")
    suffix = "" if is_directory else ".txt"
    base = tmp_path / ("a" * (name_max - 10 - len(suffix)) + suffix)
    _occupy_paths(base, 50, is_directory)

    result = _unique_path(base, is_directory=is_directory)

    assert len(os.fsencode(result.name)) == name_max
    if is_directory:
        result.mkdir()
        assert result.is_dir()
    else:
        result.write_text("nuevo")
        assert result.read_text() == "nuevo"


def test_real_token_has_eight_lowercase_hex_characters(tmp_path: Path) -> None:
    base = tmp_path / "archivo.tar.gz"
    _occupy_paths(base, 50, False)

    result = _unique_path(base)

    assert result.name.startswith("archivo.tar(")
    assert result.name.endswith(").gz")
    token = result.name[len("archivo.tar("):-len(").gz")]
    assert len(token) == 8
    assert all(character in "0123456789abcdef" for character in token)
    assert not result.exists()


def test_free_base_does_not_generate_token(tmp_path: Path, mocker: MockerFixture) -> None:
    base = tmp_path / "archivo.txt"
    tokens = mocker.patch("core.actions.secrets.token_hex")
    numbered = mocker.patch("core.actions.count")

    assert _unique_path(base) == base
    tokens.assert_not_called()
    numbered.assert_not_called()


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_overlong_free_base_is_rejected_before_filesystem_probes(
    tmp_path: Path, name_max: int, mocker: MockerFixture, is_directory: bool,
) -> None:
    suffix = "" if is_directory else ".txt"
    base = tmp_path / ("a" * (name_max + 1 - len(suffix)) + suffix)
    checked = mocker.spy(Path, "is_symlink")
    exists = mocker.spy(Path, "exists")

    with pytest.raises(ValidationError) as caught:
        _unique_path(base, is_directory=is_directory)

    assert caught.value.reason == ErrorReason.INVALID_LENGTH
    assert caught.value.byte_count == name_max + 1
    checked.assert_not_called()
    exists.assert_not_called()


@pytest.mark.parametrize("collision", [True, False])
@pytest.mark.parametrize("fits", [True, False])
def test_full_path_limit_counts_bytes_and_null_terminator(
    tmp_path: Path, mocker: MockerFixture, collision: bool, fits: bool,
) -> None:
    parent = tmp_path / "中文"
    parent.mkdir()
    base = parent / "archivo.txt"
    if collision:
        base.write_text("conservar")
    candidate = parent / ("archivo(1).txt" if collision else base.name)
    byte_count = len(os.fsencode(candidate))
    allowed_bytes = byte_count if fits else byte_count - 1

    def pathconf(directory: Path, key: str) -> int:
        assert directory == parent
        return {"PC_NAME_MAX": 255, "PC_PATH_MAX": allowed_bytes + 1}[key]

    query = mocker.patch("validation._const.os.pathconf", side_effect=pathconf)
    checked = mocker.spy(Path, "is_symlink")
    if fits:
        assert _unique_path(base) == candidate
    else:
        with pytest.raises(ValidationError) as caught:
            _unique_path(base)
        assert caught.value.reason == ErrorReason.INVALID_LENGTH
        assert caught.value.byte_count == byte_count
        assert "file path is too long" in str(caught.value)
        assert all(call.args[0] != candidate for call in checked.call_args_list)
    assert query.call_args_list == [
        mocker.call(parent, "PC_NAME_MAX"), mocker.call(parent, "PC_PATH_MAX"),
    ]
    if collision:
        assert base.read_text() == "conservar"


@pytest.mark.parametrize("unavailable", ["PC_NAME_MAX", "PC_PATH_MAX"])
def test_unavailable_filesystem_limit_rejects_candidate_without_guessing(
    tmp_path: Path, mocker: MockerFixture, unavailable: str,
) -> None:
    def pathconf(directory: Path, key: str) -> int:
        return -1 if key == unavailable else {"PC_NAME_MAX": 255, "PC_PATH_MAX": 4096}[key]

    mocker.patch("validation._const.os.pathconf", side_effect=pathconf)
    checked = mocker.spy(Path, "is_symlink")
    with pytest.raises(ValueError, match="filesystem limit unavailable"):
        _unique_path(tmp_path / "archivo.txt")
    checked.assert_not_called()


def test_late_collision_keeps_planned_token_without_retrying(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    from core.actions import build_rename_plan

    source = tmp_path / "Archivo.TXT"
    source.write_text("original")
    _occupy_paths(tmp_path / "archivo.txt", 50, False)
    (tmp_path / "archivo.txt").write_text("base")
    target = tmp_path / "archivo(deadbeef).txt"
    tokens = mocker.patch("core.actions.secrets.token_hex", return_value="deadbeef")

    def plan_then_occupy(items: list[Path]) -> list[tuple[Path, Path]]:
        plan = build_rename_plan(items)
        assert plan == [(source, target)]
        target.write_text("ocupante tardío")
        return plan

    mocker.patch("core.actions.build_rename_plan", side_effect=plan_then_occupy)

    rename_files_and_directories([source], False)

    tokens.assert_called_once_with(4)
    assert source.read_text() == "original"
    assert target.read_text() == "ocupante tardío"
    assert "Destination is occupied" in caplog.text
