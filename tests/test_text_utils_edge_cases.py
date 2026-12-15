"""Casos límite de las tres funciones activas y su uso en renombrados."""

import errno
import importlib.util
import logging
import os
import random
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from core import traversal
from core.actions import (
    build_rename_plan, organize_for_depth_and_alphabetical, rename_files_and_directories,
)
from core.traversal import get_name_directories, get_name_files
from utils import text_utils
from utils.text_utils import clean_directory_name, clean_file_name, clean_name


def _clean_file(name: str) -> str:
    return clean_file_name(Path(name))


def _clean_directory(name: str) -> str:
    return clean_directory_name(Path(name))


_NORMALIZERS = [
    pytest.param(clean_name, id="name"),
    pytest.param(_clean_file, id="file"),
    pytest.param(_clean_directory, id="directory"),
]


@pytest.mark.parametrize("normalize", _NORMALIZERS)
@pytest.mark.parametrize("original, expected", [
    ("", ""),
    (".", ""),
    ("..", ""),
    ("...---___·", ""),
    ("\u0301\u0308", ""),
    ("\x00\u200b\ud800", ""),
    ("ＡＢＣ１２３", "abc123"),
    ("①②③", "123"),
    ("KÅ", "ka"),
    ("ﬃ", "ffi"),
    ("İstanbul_ẞ", "istanbul-ß"),
    ("Σίσυφος", "σισυφος"),
    ("東京_中文", "東京-中文"),
    ("किताब", "किताब"),
    ("👩\u200d💻", "👩-💻"),
    ("✈\ufe0f", "✈"),
    ("L'été, c'est 100%!", "l'ete,-c'est-100%!"),
    ("CamelCase2026", "camelcase2026"),
    ("2026Informe", "2026informe"),
    ("A\u00a0\u2003\tB", "a-b"),
])
def test_unicode_and_empty_names(
    normalize: Callable[[str], str], original: str, expected: str,
) -> None:
    assert normalize(original) == expected
    assert normalize(expected) == expected


@pytest.mark.parametrize("character", list('<>:"/\\|'))
def test_reserved_characters_separate_words(character: str) -> None:
    assert clean_name(f"Antes{character}Después") == "antes-despues"


@pytest.mark.parametrize("normalize", _NORMALIZERS)
@pytest.mark.parametrize("character", [
    "\x00", "\t", "\n", "\r", "\x1b", "\x7f", "\x85",
    "\u00ad", "\u200b", "\u202e", "\u2066", "\ud800", "\ue000",
])
def test_control_format_and_surrogate_characters_separate_words(
    normalize: Callable[[str], str], character: str,
) -> None:
    assert normalize(f"A{character}B.TXT") == "a-b.txt"


@pytest.mark.parametrize("platform, expected", [
    ("linux", "a?*b.txt"),
    ("win32", "a-b.txt"),
    ("darwin", "a-b.txt"),
])
def test_platform_policy_at_module_load(
    monkeypatch: pytest.MonkeyPatch, platform: str, expected: str,
) -> None:
    # Cargar una copia evita cambiar las funciones importadas por otros módulos.
    spec = importlib.util.spec_from_file_location("text_utils_platform_probe", text_utils.__file__)
    assert spec is not None and spec.loader is not None
    isolated_module = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "platform", platform)
    spec.loader.exec_module(isolated_module)

    assert isolated_module.clean_name("A?*B.TXT") == expected
    assert isolated_module.clean_file_name(Path("A?*B.TXT")) == expected
    assert isolated_module.clean_directory_name(Path("A?*B.TXT")) == expected


@pytest.mark.parametrize("name, expected_file, expected_directory", [
    ("Informe.---.TXT", "informe.txt", "informe.-.txt"),
    ("Archivo.TAR_.GZ", "archivo.tar.gz", "archivo.tar-.gz"),
    (".ENV.LOCAL", ".env.local", ".env.local"),
    (".Config.JSON", ".config.json", ".config.json"),
    ("....CONFIG.JSON", "....config.json", "....config.json"),
    ("---.ENV", "", ".env"),
])
def test_extensions_and_dotfiles_follow_file_and_directory_rules(
    name: str, expected_file: str, expected_directory: str,
) -> None:
    assert clean_file_name(Path(name)) == expected_file
    assert clean_directory_name(Path(name)) == expected_directory


@pytest.mark.parametrize("name, expected", [
    ("Archivo(DEADBEEF).TXT", "archivo(deadbeef).txt"),
    ("archivo.tar(0123abcd).gz", "archivo.tar(0123abcd).gz"),
    (".env(deadbeef)", ".env(deadbeef)"),
    ("01. Carpeta(00000001)", "01.-carpeta(00000001)"),
])
@pytest.mark.parametrize("normalize", _NORMALIZERS)
def test_hex_collision_suffixes_are_stable(
    normalize: Callable[[str], str], name: str, expected: str,
) -> None:
    assert normalize(name) == expected
    assert normalize(expected) == expected


@pytest.mark.parametrize("normalize", _NORMALIZERS)
def test_generated_names_are_stable_and_safe_path_components(
    normalize: Callable[[str], str],
) -> None:
    # Semilla fija: 2 000 cadenas por función, sin dependencias adicionales.
    generator = random.Random(20261215)
    alphabet = "AaİΣẞéñ東京किताब👩💻. _-·<>:\"\\|!?*()\x00\u200b\u202e\u00a0\u0301／"
    for _ in range(2000):
        original = "".join(generator.choices(alphabet, k=generator.randrange(40)))
        cleaned = normalize(original)
        assert normalize(cleaned) == cleaned, repr(original)
        assert not set('<>:"/\\|') & set(cleaned), repr(original)
        assert cleaned not in {".", ".."}, repr(original)
        assert not cleaned.startswith("-") and not cleaned.endswith(("-", "."))
        assert not any(text_utils.udd.category(char).startswith("C") for char in cleaned)


def test_path_normalizers_only_use_basename_without_filesystem_access(
    mocker: MockerFixture,
) -> None:
    path = Path("Padre Sin Normalizar") / "Informe _.TXT"
    for operation in ("stat", "exists", "is_file", "is_dir", "open"):
        mocker.patch.object(Path, operation, side_effect=AssertionError("Consulta al disco"))

    assert clean_file_name(path) == "informe.txt"
    assert clean_directory_name(path) == "informe-.txt"
    assert path.parent == Path("Padre Sin Normalizar")


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "execute"])
@pytest.mark.parametrize("name, file_name, directory_name", [
    ("Informe _.TXT", "informe.txt", "informe-.txt"),
    ("Informe.TAR_.GZ", "informe.tar.gz", "informe.tar-.gz"),
    ("ＡＢＣ_①.TXT", "abc-1.txt", "abc-1.txt"),
])
def test_normalizers_in_real_rename_flow(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
    is_directory: bool, dry_run: bool, name: str, file_name: str, directory_name: str,
) -> None:
    parent = tmp_path / "Padre Sin Normalizar"
    parent.mkdir()
    source = parent / name
    if is_directory:
        source.mkdir()
        (source / "contenido.txt").write_text("conservar")
    else:
        source.write_text("conservar")
    target = parent / (directory_name if is_directory else file_name)

    select = get_name_directories if is_directory else get_name_files
    selected = list(select(parent))
    assert selected == [source]
    assert build_rename_plan(selected) == [(source, target)]
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(selected, dry_run)

    assert parent.is_dir()
    assert [record.rename_target for record in caplog.records if hasattr(record, "rename_target")] == [target]
    actual = source if dry_run else target
    content = actual / "contenido.txt" if is_directory else actual
    assert content.read_text() == "conservar"
    assert source.exists() == dry_run
    assert target.exists() != dry_run
    if not dry_run:
        caplog.clear()
        assert list(select(parent)) == []
        rename_files_and_directories(list(select(parent)), False)
        assert not caplog.records


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
def test_compatibility_normalization_collisions_preserve_all_contents(
    tmp_path: Path, is_directory: bool, reset_collision_tokens: Callable[[], None],
) -> None:
    suffix = "" if is_directory else ".TXT"
    existing = tmp_path / ("1" if is_directory else "1.txt")
    sources = [tmp_path / (title + suffix) for title in ("①", "１", "¹")]
    for index, path in enumerate([existing, *sources]):
        if is_directory:
            path.mkdir()
            (path / "contenido.txt").write_text(str(index))
        else:
            path.write_text(str(index))

    select = get_name_directories if is_directory else get_name_files
    selected = organize_for_depth_and_alphabetical(select(tmp_path))
    assert set(selected) == set(sources)
    rename_files_and_directories(selected, False)

    for index, source in enumerate([existing, *selected]):
        token = f"({index})" if index else ""
        target = tmp_path / (f"1{token}" if is_directory else f"1{token}.txt")
        content = target / "contenido.txt" if is_directory else target
        assert content.read_text() == str([existing, *sources].index(source))
    assert all(not source.exists() for source in sources)


@pytest.mark.parametrize("name", ["..ENV", "...gitignore"])
def test_direct_normalization_of_multiple_leading_dots_returns_empty(name: str) -> None:
    # Caracterización de la función aislada: el recorrido no selecciona estos nombres.
    assert clean_file_name(Path(name)) == ""


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "execute"])
@pytest.mark.parametrize("only_pending", [True, False], ids=["pending", "all"])
def test_traversal_excludes_hidden_entries_before_normalization(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
    dry_run: bool, only_pending: bool,
) -> None:
    hidden = [tmp_path / name for name in ("..ENV", "...gitignore", ".ENV")]
    hidden_directory = tmp_path / "..Carpeta"
    hidden_directory.mkdir()
    hidden.append(hidden_directory / "Archivo Visible.TXT")
    for path in hidden:
        path.write_text("conservar")
    file = tmp_path / "Otro.TXT"
    file.write_text("otro")
    directory = tmp_path / "Mi Carpeta"
    directory.mkdir()
    file_normalizer = mocker.spy(traversal, "clean_file_name")
    directory_normalizer = mocker.spy(traversal, "clean_directory_name")

    files = list(get_name_files(tmp_path, only_pending=only_pending))
    directories = list(get_name_directories(tmp_path, only_pending=only_pending))

    assert files == [file]
    assert directories == [directory]
    if only_pending:
        file_normalizer.assert_called_once_with(file)
        directory_normalizer.assert_called_once_with(directory)
    else:
        file_normalizer.assert_not_called()
        directory_normalizer.assert_not_called()
    rename_files_and_directories([*files, *directories], dry_run)
    assert all(path.read_text() == "conservar" for path in hidden)
    assert hidden_directory.is_dir()
    assert (file if dry_run else tmp_path / "otro.txt").read_text() == "otro"
    assert (directory if dry_run else tmp_path / "mi-carpeta").is_dir()
    assert not any(record.levelno >= logging.ERROR for record in caplog.records)


def test_compatibility_expansion_increases_encoded_name_length() -> None:
    original = "\ufdfa" * 8 + ".TXT"
    expected = "صلى-الله-عليه-وسلم" * 8 + ".txt"

    assert clean_file_name(Path(original)) == expected
    assert len(original.encode("utf-8")) == 28
    assert len(expected.encode("utf-8")) == 268


@pytest.mark.parametrize("dry_run", [True, False], ids=["preview", "execute"])
def test_unicode_expansion_can_exceed_name_limit_without_collision(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, dry_run: bool,
) -> None:
    if not hasattr(os, "pathconf"):
        pytest.skip("El sistema no expone PC_NAME_MAX")
    try:
        limit = os.pathconf(tmp_path, "PC_NAME_MAX")
    except (OSError, ValueError):
        pytest.skip("No se puede consultar PC_NAME_MAX")
    if not 32 <= limit <= 4096:
        pytest.skip("PC_NAME_MAX no es adecuado para esta prueba")
    source = tmp_path / ("\ufdfa" * (limit // 33 + 1) + ".TXT")
    source.write_text("conservar")
    target = source.with_name(clean_file_name(source))
    good = tmp_path / "Otro.TXT"
    good.write_text("otro")

    assert len(os.fsencode(source.name)) <= limit
    assert len(os.fsencode(target.name)) > limit
    selected = list(get_name_files(tmp_path))
    assert set(selected) == {source, good}
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(selected, dry_run)

    assert source.read_text() == "conservar"
    assert (good if dry_run else tmp_path / "otro.txt").read_text() == "otro"
    errors = [record for record in caplog.records if record.levelno == logging.ERROR]
    if errors:
        assert len(errors) == 1
        assert f"[Errno {errno.ENAMETOOLONG}]" in errors[0].getMessage()
        assert str(source) in errors[0].getMessage()
    else:
        assert dry_run
        assert any(getattr(record, "rename_target", None) == target for record in caplog.records)
