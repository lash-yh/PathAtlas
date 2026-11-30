import logging
from pathlib import Path
from uuid import UUID

import pytest
from pytest_mock import MockerFixture

from core.actions import (
    build_rename_plan, organize_for_depth_and_alphabetical,
    rename_files_and_directories,
)
from core.atomic_rename import rename_without_overwrite
from core.traversal import get_name_directories, get_name_files
from utils.text_utils import NamingConvention, clean_directory_name, clean_file_name, clean_name


@pytest.mark.parametrize("name, expected", [
    ("Programación en C++ y C#", "programacion-en-c++-y-c#"),
    ("C++ & C# (Nivel 2) [50%] @Casa!", "c++-&-c#-(nivel-2)-[50%]-@casa"),
    ("A!.TXT", "a.txt"),
    ("A?.TXT", "a.txt"),
    ("A*.TXT", "a.txt"),
    ("a(1).txt", "a(1).txt"),
    (".env", "env"),
    ("archivo.tar.gz", "archivo-tar.gz"),
    ("COPY_OF Reporte", "copy-of-reporte"),
    ("nombre<con>caracteres:invalidos", "nombre-con-caracteres-invalidos"),
])
def test_normalization_preserves_details_and_is_stable(name: str, expected: str) -> None:
    cleaned = clean_file_name(Path(name))
    assert cleaned == expected
    assert clean_file_name(Path(cleaned)) == cleaned


def test_control_characters_are_removed() -> None:
    assert clean_name("Hola\x00Mundo\nFinal") == "hola-mundo-final"


def test_directory_numeric_prefixes_are_removed_in_one_pass() -> None:
    cleaned = clean_directory_name(Path("01. 02. C++ y C#"))
    assert cleaned == "c++-y-c#"
    assert clean_directory_name(Path(cleaned)) == cleaned


def test_preview_and_execution_have_identical_collision_destinations(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, mocker: MockerFixture,
) -> None:
    # Cada planificación recibe la misma secuencia para comparar las tres etapas.
    values = [UUID(int=index) for index in range(1, 5)]
    generate = mocker.patch("core.actions.uuid.uuid4", side_effect=values)
    sources = [tmp_path / name for name in ("Á.TXT", "A.TXT", "Â.TXT", "Ã.TXT", "á.TXT")]
    for index, source in enumerate(sources):
        source.write_text(str(index))
    plan = build_rename_plan(sources)
    assert len({target for _, target in plan}) == len(plan)
    expected_names = ["a.txt", *(f"a({value.hex}).txt" for value in values)]
    assert [target.name for _, target in plan] == expected_names
    generate.side_effect = values
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(sources, True)
    preview = [record.getMessage().split(" -> ")[1] for record in caplog.records]
    assert preview == [str(target) for _, target in plan]
    assert all(source.exists() for source in sources)
    caplog.clear()
    generate.side_effect = values
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(sources, False)
    actual = [record.getMessage().split(" -> ")[1] for record in caplog.records]
    assert actual == preview
    for index, (_, target) in enumerate(plan):
        assert target.read_text() == str(index)
    assert list(get_name_files(tmp_path, [])) == []


@pytest.mark.parametrize("dry_run", [True, False])
def test_invalid_names_are_logged_before_any_rename_and_batch_continues(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, mocker: MockerFixture,
    dry_run: bool,
) -> None:
    good = tmp_path / "Mi Archivo.TXT"
    empty_file = tmp_path / "---"
    empty_stem = tmp_path / "<<<.TXT"
    empty_directory = tmp_path / "01."
    for source in (good, empty_file, empty_stem):
        source.write_text("content")
    empty_directory.mkdir()
    def checked_rename(source: Path, target: Path) -> None:
        assert len([record for record in caplog.records if record.levelno == logging.ERROR]) == 3
        rename_without_overwrite(source, target)
    mocker.patch("core.actions.rename_without_overwrite", side_effect=checked_rename)
    with caplog.at_level(logging.INFO):
        rename_files_and_directories([good, empty_file, empty_stem, empty_directory], dry_run)
    assert len([record for record in caplog.records if record.levelno == logging.ERROR]) == 3
    assert empty_file.exists() and empty_stem.exists() and empty_directory.exists()
    if dry_run:
        assert good.read_text() == "content"
    else:
        assert (tmp_path / "mi-archivo.txt").read_text() == "content"


def test_nested_directory_collisions_are_stable_after_second_run(
    tmp_path: Path, uuid_hex: str,
) -> None:
    for parent_name in ("Á", "A"):
        parent = tmp_path / parent_name
        parent.mkdir()
        for child_name in ("Mi Carpeta.v1", "Mí Carpeta.v1"):
            child = parent / child_name
            child.mkdir()
            (child / "Programación en C++.TXT").write_text(parent_name + child_name)
    files = organize_for_depth_and_alphabetical(get_name_files(tmp_path, []))
    directories = organize_for_depth_and_alphabetical(get_name_directories(tmp_path, []))
    rename_files_and_directories([*files, *directories], False)
    before = {str(path.relative_to(tmp_path)): path.read_text() for path in tmp_path.rglob("*") if path.is_file()}
    assert len(before) == 4
    assert {path.name for path in tmp_path.iterdir()} == {"a", f"a({uuid_hex})"}
    assert {path.name for path in (tmp_path / "a").iterdir()} == {"mi-carpeta-v1", f"mi-carpeta-v1({uuid_hex})"}
    files = list(get_name_files(tmp_path, []))
    directories = list(get_name_directories(tmp_path, []))
    assert files == [] and directories == []
    rename_files_and_directories([*files, *directories], False)
    after = {str(path.relative_to(tmp_path)): path.read_text() for path in tmp_path.rglob("*") if path.is_file()}
    assert after == before


def test_files_and_directories_share_destination_reservations(
    tmp_path: Path, uuid_hex: str,
) -> None:
    file = tmp_path / "Carpeta"
    file.write_text("content")
    directory = tmp_path / "Cárpeta"
    directory.mkdir()
    plan = build_rename_plan([file, directory])
    assert plan == [(file, tmp_path / "carpeta"), (directory, tmp_path / f"carpeta({uuid_hex})")]
    rename_files_and_directories([file, directory], False)
    assert (tmp_path / "carpeta").read_text() == "content"
    assert (tmp_path / f"carpeta({uuid_hex})").is_dir()


def test_newly_occupied_destination_is_skipped_without_overwrite(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.write_text("original")
    target = tmp_path / "mi-archivo.txt"
    planner = build_rename_plan
    def concurrent_plan(
        items: list[Path], **kwargs: NamingConvention,
    ) -> list[tuple[Path, Path]]:
        plan = planner(items, **kwargs)
        target.write_text("new occupant")
        return plan
    mocker.patch("core.actions.build_rename_plan", side_effect=concurrent_plan)
    rename_files_and_directories([source], False)
    assert source.read_text() == "original"
    assert target.read_text() == "new occupant"
    assert "Destination is occupied" in caplog.text


def test_question_mark_and_asterisk_are_filtered_outside_linux(mocker: MockerFixture) -> None:
    mocker.patch("utils.text_utils._INVALID_CHARACTERS", frozenset('<>:"/\\|?*'))
    assert clean_file_name(Path("C++? C#*.TXT")) == "c++-c#.txt"


@pytest.mark.parametrize("name, normalized", [
    ("Aportación.PDF", "aportacion.pdf"),
    ("Aportacio\u0301n.PDF", "aportacion.pdf"),
    ("r5-·-Cuadro de Aportación.PDF", "r5-cuadro-de-aportacion.pdf"),
])
@pytest.mark.parametrize("dry_run", [True, False])
def test_reported_names_have_normalized_destinations_with_collisions(
    tmp_path: Path, caplog: pytest.LogCaptureFixture,
    name: str, normalized: str, dry_run: bool, uuid_hex: str,
) -> None:
    source = tmp_path / name
    source.write_text("original")
    existing = tmp_path / normalized
    existing.write_text("existente")
    expected = existing.with_name(f"{existing.stem}({uuid_hex}){existing.suffix}")
    candidates = list(get_name_files(tmp_path))

    assert candidates == [source]
    loses_characters = len(normalized) < len(name)
    assert build_rename_plan(candidates) == ([] if loses_characters else [(source, expected)])
    caplog.clear()
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(candidates, dry_run)

    assert existing.read_text() == "existente"
    if loses_characters:
        assert source.read_text() == "original" and not expected.exists()
        assert "Se omite" in caplog.text
        assert not any(hasattr(record, "rename_target") for record in caplog.records)
        return
    assert [
        record.rename_target for record in caplog.records
        if hasattr(record, "rename_target")
    ] == [expected]
    if dry_run:
        assert source.read_text() == "original"
        assert not expected.exists()
    else:
        assert expected.read_text() == "original"
        assert not source.exists()
        assert list(get_name_files(tmp_path)) == []


def test_destination_created_at_rename_is_preserved(
    tmp_path: Path, mocker: MockerFixture, caplog: pytest.LogCaptureFixture,
) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.write_text("original")
    target = tmp_path / "mi-archivo.txt"

    def occupy_then_rename(old: Path, new: Path) -> None:
        new.write_text("ocupado")
        rename_without_overwrite(old, new)

    mocker.patch("core.actions.rename_without_overwrite", side_effect=occupy_then_rename)
    rename_files_and_directories([source], False)
    assert source.read_text() == "original"
    assert target.read_text() == "ocupado"
    assert "Destination is occupied" in caplog.text
