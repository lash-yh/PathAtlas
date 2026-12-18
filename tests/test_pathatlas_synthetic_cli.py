"""Pruebas de la CLI con nombres sintéticos y operaciones reales en tmp_path."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


_CLI = Path(__file__).resolve().parents[1] / "main.py"


def _run_cli(workspace: Path, source: Path, *, run: bool) -> str:
    result = subprocess.run(
        [sys.executable, str(_CLI), "path", str(source)] + (["--run"] if run else []),
        cwd=workspace, input="s\n" * 100, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    return result.stderr


def _snapshot(root: Path) -> dict[str, tuple[str, str]]:
    snapshot: dict[str, tuple[str, str]] = {}
    for path in root.rglob("*"):
        name = str(path.relative_to(root))
        if path.is_symlink():
            snapshot[name] = ("symlink", str(path.readlink()))
        elif path.is_dir():
            snapshot[name] = ("directory", "")
        else:
            snapshot[name] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
    return snapshot


def _configure(workspace: Path) -> Path:
    (workspace / "config.json").write_text(json.dumps({"ignore": ["Ignorada"]}))
    root = workspace / "Seleccion"
    root.mkdir()
    return root


@pytest.mark.parametrize("relative", [True, False], ids=["relative", "absolute"])
def test_synthetic_unicode_tree_preview_execution_and_second_run(
    tmp_path: Path, relative: bool,
) -> None:
    root = _configure(tmp_path)
    nested = root / "01_Proyecto Ágil" / "02. Datos"
    nested.mkdir(parents=True)
    examples = [
        ("C++ Programación.TXT", "c++-programacion.txt"),
        ("¡Hola, Mundo!.TXT", "¡hola,-mundo!.txt"),
        ("Manual_C#_100%.PDF", "manual-c#-100%.pdf"),
        ("Versión 01.02.003.TAR.GZ", "version-01.02.003.tar.gz"),
        ("r5-·-Cuadro • Aportación.PDF", "r5-cuadro-aportacion.pdf"),
        ("ＡＢＣ１２３.TXT", "abc123.txt"),
        ("ﬃ.TXT", "ffi.txt"),
        ("①②③.TXT", "123.txt"),
        ("東京_中文.TXT", "東京-中文.txt"),
        ("CamelCase2026.TXT", "camelcase2026.txt"),
        ("Archivo(1).TXT", "archivo(1).txt"),
        ("Informe _.TXT", "informe.txt"),
        ("L'été, c'est 100%!.TXT", "l'ete,-c'est-100%!.txt"),
        ("👩\u200d💻.TXT", "👩-💻.txt"),
        ("CON.TXT", "con.txt"),
    ]
    if sys.platform.startswith("linux"):
        examples.append(("Símbolos ?*.TXT", "simbolos-?*.txt"))
    for index, (original, _) in enumerate(examples):
        (nested / original).write_text(f"contenido-{index}-á😀", encoding="utf-8")
    for name in ("a.txt", "A.TXT", "Á.TXT", "A\u0301.TXT"):
        (nested / name).write_text(f"colision:{name}")
    for name in ("A", "Á"):
        directory = root / name
        directory.mkdir()
        (directory / "Mi Archivo.TXT").write_text(f"directorio:{name}")
    protected: dict[Path, dict[str, tuple[str, str]]] = {}
    for name in ("Ignorada", ".Oculta"):
        directory = root / name
        directory.mkdir()
        (directory / "No Cambiar.TXT").write_text(f"protegido:{name}")
        protected[directory] = _snapshot(directory)
    (root / ".ENV").write_text("oculto")
    outside = tmp_path / "Externo"
    outside.mkdir()
    (outside / "No Cambiar.TXT").write_text("externo")
    (root / "Enlace Externo").symlink_to(outside, target_is_directory=True)
    (root / "Enlace Roto").symlink_to(tmp_path / "Inexistente")
    (root / "Ciclo").symlink_to(root, target_is_directory=True)
    source = Path(root.name) if relative else root
    before = _snapshot(root)
    outside_before = _snapshot(outside)

    preview = _run_cli(tmp_path, source, run=False)
    assert "ERROR:" not in preview
    assert " -> " in preview
    assert _snapshot(root) == before

    execution = _run_cli(tmp_path, source, run=True)
    assert "ERROR:" not in execution
    assert [line for line in preview.splitlines() if " -> " in line] == [
        line for line in execution.splitlines() if " -> " in line
    ]
    assert "Recorrido final: 0 archivos y 0 directorios" in execution
    target = root / "01-proyecto-agil" / "02.-datos"
    for index, (_, normalized) in enumerate(examples):
        assert (target / normalized).read_text(encoding="utf-8") == f"contenido-{index}-á😀"
    assert (target / "a.txt").read_text() == "colision:a.txt"
    assert {(target / f"a({number}).txt").read_text() for number in range(1, 4)} == {
        "colision:A.TXT", "colision:Á.TXT", "colision:A\u0301.TXT",
    }
    assert {(root / name / "mi-archivo.txt").read_text() for name in ("a", "a(1)")} == {
        "directorio:A", "directorio:Á",
    }
    assert sorted(value for kind, value in before.values() if kind == "file") == sorted(
        value for kind, value in _snapshot(root).values() if kind == "file"
    )
    for directory, snapshot in protected.items():
        assert _snapshot(directory) == snapshot
    assert (root / ".ENV").read_text() == "oculto"
    assert _snapshot(outside) == outside_before
    for name in ("Enlace Externo", "Enlace Roto", "Ciclo"):
        assert (root / name).is_symlink()
        assert str((root / name).readlink()) == before[name][1]
    after = _snapshot(root)

    second = _run_cli(tmp_path, source, run=True)
    assert "ERROR:" not in second
    assert " -> " not in second
    assert "Recorrido inicial: 0 archivos y 0 directorios" in second
    assert _snapshot(root) == after


@pytest.mark.parametrize("is_directory", [False, True], ids=["file", "directory"])
@pytest.mark.parametrize("room, occupied, fits", [
    (0, -1, True),
    (3, 0, True),
    (4, 9, True),
    (10, 50, True),
    (0, 0, False),
    (3, 9, False),
    (9, 50, False),
], ids=["free", "number-1", "number-10", "token", "reject-1", "reject-10", "reject-token"])
def test_synthetic_names_at_real_filesystem_byte_limits(
    tmp_path: Path, is_directory: bool, room: int, occupied: int, fits: bool,
) -> None:
    root = _configure(tmp_path)
    name_max = os.pathconf(root, "PC_NAME_MAX")
    if not 32 <= name_max <= 4096:
        pytest.skip("El sistema no ofrece un límite finito adecuado para esta prueba")
    suffix = "" if is_directory else ".txt"
    budget = name_max - room - len(suffix)
    # La letra inicial cambia de caja sin alterar el número de bytes.
    stem = "a" + "中" * ((budget - 1) // 3) + "a" * ((budget - 1) % 3)
    source = root / ("A" + stem[1:] + suffix)
    if is_directory:
        source.mkdir()
        (source / "contenido.txt").write_text("original")
    else:
        source.write_text("original")
    for counter in range(occupied + 1):
        label = f"({counter})" if counter else ""
        path = root / f"{stem}{label}{suffix}"
        if is_directory:
            path.mkdir()
            (path / "contenido.txt").write_text(f"ocupante-{counter}")
        else:
            path.write_text(f"ocupante-{counter}")
    (root / "Otro.TXT").write_text("otro")
    before = _snapshot(root)

    preview = _run_cli(tmp_path, Path(root.name), run=False)
    assert _snapshot(root) == before
    assert ("[PV1101]" in preview) == (not fits)
    execution = _run_cli(tmp_path, Path(root.name), run=True)
    assert ("[PV1101]" in execution) == (not fits)
    assert "ENAMETOOLONG" not in execution
    assert (root / "otro.txt").read_text() == "otro"
    assert source.exists() == (not fits)
    if fits:
        if occupied < 0:
            target = root / f"{stem}{suffix}"
        elif occupied < 50:
            target = root / f"{stem}({occupied + 1}){suffix}"
        else:
            matches = [path for path in root.iterdir()
                       if re.fullmatch(re.escape(stem) + r"\([0-9a-f]{8}\)" + re.escape(suffix), path.name)]
            assert len(matches) == 1
            target = matches[0]
        assert len(os.fsencode(target.name)) == name_max
        assert (target / "contenido.txt" if is_directory else target).read_text() == "original"
    assert sorted(value for kind, value in before.values() if kind == "file") == sorted(
        value for kind, value in _snapshot(root).values() if kind == "file"
    )


def test_synthetic_invalid_names_are_preserved_while_valid_names_are_renamed(tmp_path: Path) -> None:
    root = _configure(tmp_path)
    invalid = ["---.TXT", "<<<.TXT", "ﷺ" * 8 + ".TXT"]
    for name in invalid:
        (root / name).write_text(f"conservar:{name}")
    (root / "___").mkdir()
    (root / "___" / "contenido.txt").write_text("directorio")
    (root / "Correcto.TXT").write_text("correcto")
    before = _snapshot(root)

    preview = _run_cli(tmp_path, root, run=False)
    assert "ERROR:" in preview
    assert _snapshot(root) == before
    execution = _run_cli(tmp_path, root, run=True)
    assert execution.count("ERROR:") == 4
    assert "[PV1101]" in execution
    for name in invalid:
        assert (root / name).read_text() == f"conservar:{name}"
    assert (root / "___" / "contenido.txt").read_text() == "directorio"
    assert (root / "correcto.txt").read_text() == "correcto"
    after = _snapshot(root)
    _run_cli(tmp_path, root, run=True)
    assert _snapshot(root) == after


def test_synthetic_deep_path_rejects_suffix_beyond_real_path_limit(tmp_path: Path) -> None:
    root = _configure(tmp_path)
    path_max = os.pathconf(root, "PC_PATH_MAX") - 1
    name_max = os.pathconf(root, "PC_NAME_MAX")
    if not 1024 <= path_max <= 8192 or name_max < 32:
        pytest.skip("Los límites del sistema no son adecuados para una ruta profunda")
    parent = root
    desired_parent_size = path_max - len("/a.txt")
    while len(os.fsencode(parent)) < desired_parent_size:
        remaining = desired_parent_size - len(os.fsencode(parent))
        size = min(200, name_max, remaining - 1)
        if remaining - size - 1 == 1:
            size -= 1
        parent /= "x" * size
        parent.mkdir()
    source = parent / "A.TXT"
    source.write_text("original")
    existing = parent / "a.txt"
    existing.write_text("existente")
    (root / "Otro.TXT").write_text("otro")
    assert len(os.fsencode(existing)) == path_max
    assert len(os.fsencode(existing.with_name("a(1).txt"))) > path_max
    before = _snapshot(root)

    preview = _run_cli(tmp_path, root, run=False)
    assert "[PV1101]" in preview
    assert _snapshot(root) == before
    execution = _run_cli(tmp_path, root, run=True)
    assert "file path is too long" in execution
    assert "[Errno 36]" not in execution
    assert source.read_text() == "original"
    assert existing.read_text() == "existente"
    assert (root / "otro.txt").read_text() == "otro"
