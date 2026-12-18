import builtins
import json
import logging
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

import core.scanner as scanner
from core.actions import (
    _unique_path,
    build_rename_plan,
    organize_for_depth_and_alphabetical,
    rename_files_and_directories,
    resolve_name_path,
)
from core.config_loader import load_config
from core.scanner import scanner_structure_directories
from core.structure_storage import save_structure_directories


@pytest.mark.parametrize("dry_run", [True, False])
def test_relative_rename_inputs_use_absolute_plans_and_preserve_collisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, dry_run: bool,
) -> None:
    source = tmp_path / "Mi Archivo.TXT"
    source.write_text("original")
    existing = tmp_path / "mi-archivo.txt"
    existing.write_text("existente")
    clean = tmp_path / "limpio.txt"
    clean.write_text("limpio")
    target = tmp_path / "mi-archivo(1).txt"
    monkeypatch.chdir(tmp_path)
    inputs = [Path(source.name), Path(clean.name)]

    assert resolve_name_path(Path(source.name)) == target
    assert build_rename_plan(inputs) == [(source, target)]
    with caplog.at_level(logging.INFO):
        rename_files_and_directories(inputs, dry_run)

    assert [(record.rename_source, record.rename_target) for record in caplog.records
            if hasattr(record, "rename_source")] == [(source, target)]
    assert existing.read_text() == "existente"
    assert clean.read_text() == "limpio"
    if dry_run:
        assert source.read_text() == "original"
        assert not target.exists()
    else:
        assert target.read_text() == "original"
        assert not source.exists()


@pytest.mark.parametrize("relative_target", [True, False])
def test_unique_paths_share_relative_and_absolute_reservations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative_target: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    target = Path("archivo.txt") if relative_target else tmp_path / "archivo.txt"
    reserved = {tmp_path / "archivo.txt"} if relative_target else {Path("archivo.txt")}

    assert _unique_path(target, reserved) == tmp_path / "archivo(1).txt"


def test_name_resolution_respects_relative_destination_reservations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "Archivo.TXT"
    source.touch()
    monkeypatch.chdir(tmp_path)

    assert resolve_name_path(source, {Path("archivo.txt")}) == tmp_path / "archivo(1).txt"


def test_mixed_path_inputs_are_sorted_before_renaming_children_and_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = tmp_path / "Mi Carpeta"
    child = parent / "Sub Carpeta"
    child.mkdir(parents=True)
    file = child / "Mi Archivo.TXT"
    file.write_text("contenido")
    monkeypatch.chdir(tmp_path)
    inputs = [parent, Path("Mi Carpeta/Sub Carpeta/Mi Archivo.TXT"), child]

    ordered = organize_for_depth_and_alphabetical(inputs)

    assert ordered == [file, child, parent]
    rename_files_and_directories(ordered, False)
    assert (tmp_path / "mi-carpeta/sub-carpeta/mi-archivo.txt").read_text() == "contenido"


@pytest.mark.parametrize("kind", ["file", "directory", "broken"])
def test_relative_source_symlinks_are_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
) -> None:
    target = tmp_path / "Destino"
    if kind == "file":
        target.write_text("contenido")
    elif kind == "directory":
        target.mkdir()
    link = tmp_path / "Mi Enlace"
    link.symlink_to(target, target_is_directory=kind == "directory")
    monkeypatch.chdir(tmp_path)
    relative_link = Path(link.name)

    assert organize_for_depth_and_alphabetical([relative_link]) == [link]
    assert resolve_name_path(relative_link) is None
    assert build_rename_plan([relative_link]) == []
    rename_files_and_directories([relative_link], False)
    assert link.is_symlink()
    assert link.readlink() == target
    if kind == "file":
        assert target.read_text() == "contenido"
    elif kind == "directory":
        assert target.is_dir()


@pytest.mark.parametrize("broken", [True, False])
def test_relative_collision_symlinks_keep_their_own_destination_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: bool,
) -> None:
    source = tmp_path / "Archivo.TXT"
    source.write_text("original")
    external = tmp_path / "Externo.TXT"
    if not broken:
        external.write_text("externo")
    link = tmp_path / "archivo.txt"
    link.symlink_to(external)
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "archivo(1).txt"

    assert _unique_path(Path(link.name)) == target
    assert build_rename_plan([Path(source.name)]) == [(source, target)]
    rename_files_and_directories([Path(source.name)], False)
    assert target.read_text() == "original"
    assert link.is_symlink()
    assert link.readlink() == external
    assert external.exists() == (not broken)
    if not broken:
        assert external.read_text() == "externo"


def test_scanner_uses_absolute_source_and_snapshot_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture,
) -> None:
    project = tmp_path / "Mi Proyecto"
    project.mkdir()
    (project / "archivo.txt").touch()
    ignored = project / "Ignorada"
    ignored.mkdir()
    (ignored / "excluido.txt").touch()
    monkeypatch.chdir(project)
    build = mocker.spy(scanner, "build_directory_tree")
    save = mocker.spy(scanner, "save_structure_directories")

    scanner_structure_directories(Path("."), {"Ignorada"}, Path("snapshot.json"))

    expected = {"mi-proyecto": {"archivo.txt": None}}
    build.assert_called_once_with(project, {"Ignorada"})
    save.assert_called_once_with(project / "snapshot.json", expected)
    assert json.loads((project / "snapshot.json").read_text()) == expected


def test_snapshot_reads_and_writes_with_an_absolute_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture,
) -> None:
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text('{"old": null}')
    monkeypatch.chdir(tmp_path)
    opened = mocker.spy(builtins, "open")

    save_structure_directories(Path(snapshot.name), {"new": {}})

    assert [call.args[0] for call in opened.call_args_list] == [snapshot, snapshot]
    assert json.loads(snapshot.read_text()) == {"old": None, "new": {}}


def test_legacy_config_loader_opens_relative_input_as_an_absolute_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture,
) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text('{"ignore": ["Ignorada"]}')
    monkeypatch.chdir(tmp_path)
    opened = mocker.spy(Path, "open")

    assert load_config(Path(config_path.name)) == {"ignore": ["Ignorada"]}
    opened.assert_called_once_with(config_path, "r", encoding="utf-8")
