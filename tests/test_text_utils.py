from pathlib import Path

import pytest

from utils.text_utils import clean_directory_name, clean_file_name, clean_name


@pytest.mark.parametrize("name, expected", [
    ("C++ Programación", "c++-programacion"),
    ("¡Hola, Mundo!", "hola-mundo"),
    ("Árbol de decisión", "arbol-de-decision"),
    ("pingüino", "pinguino"),
    ("Aportacio\u0301n", "aportacion"),
    ("APORTACIÓN", "aportacion"),
    ("oﬁcina", "oficina"),
    ("100% real no fake", "100%-real-no-fake"),
    ("C++ & C# (Nivel 2) [50%] @Casa!", "c++-&-c#-(nivel-2)-[50%]-@casa"),
    ("  nombre   con   espacios  ", "nombre-con-espacios"),
    ("nombre_con_guion_bajo", "nombre-con-guion-bajo"),
    ("nombre--con_-_varios", "nombre-con-varios"),
    ("r5-·-Cuadro de Aportación", "r5-cuadro-de-aportacion"),
    ("r5·Cuadro", "r5-cuadro"),
    (" · Aportación · ", "aportacion"),
    ("Copy·of Aportación", "copy-of-aportacion"),
    ("COPY_OF Reporte", "copy-of-reporte"),
    ("¿Mi*archivo?! ¡Final!", "mi-archivo-final"),
    ("...Uno,,'\"*?!¡¿__··--Dos...", "uno-dos"),
])
def test_clean_name_normalizes_names(name: str, expected: str) -> None:
    assert clean_name(name) == expected
    assert clean_name(expected) == expected


@pytest.mark.parametrize("separator", [
    " ", "\t", "\n", "\u00a0", "_", "·", "•", "-", '"', "'", ".", ",",
    "*", "?", "!", "¡", "¿",
])
def test_clean_name_treats_punctuation_and_whitespace_as_separators(
    separator: str,
) -> None:
    assert clean_name(f"{separator}Uno{separator}{separator}Dos{separator}") == "uno-dos"


@pytest.mark.parametrize("character", [
    "<", ">", ":", "/", "\\", "|", "\x00", "\x1f", "\x7f", "\u200b",
])
def test_clean_name_replaces_reserved_and_control_characters(character: str) -> None:
    assert clean_name(f"Uno{character}Dos") == "uno-dos"


@pytest.mark.parametrize("name", [
    "", " ", ".", "..", "...", "---", "\"'", "*?!¡¿", "_,·", "•", "\x00\n",
])
def test_clean_name_returns_empty_for_names_without_valid_characters(name: str) -> None:
    assert clean_name(name) == ""


@pytest.mark.parametrize("name, expected", [
    ("Mis Documentos/Reporte Anual 2023.PDF", "reporte-anual-2023.pdf"),
    ("ArchivoSinExtension", "archivo-sin-extension"),
    ("Video_Tutorial_C++.mp4", "video-tutorial-c++.mp4"),
    ("Mi.Reporte, Final.PDF", "mi-reporte-final.pdf"),
    ("¿Mi*archivo?! ¡Final!.PDF", "mi-archivo-final.pdf"),
    ("'Informe'.TXT", "informe.txt"),
    ("\"Informe\".TXT", "informe.txt"),
    ("archivo.tar.gz", "archivo-tar.gz"),
    (".env", "env"),
    (".config.JSON", "config.json"),
    ("Reporte.ÉXT", "reporte.ext"),
    ("Reporte.T?X!T", "reporte.t-x-t"),
    ("Reporte.?!*", "reporte"),
    ("Reporte.", "reporte"),
    ("a(1).txt", "a(1).txt"),
    ("•Mi••Informe•.PDF", "mi-informe.pdf"),
])
def test_clean_file_name_normalizes_stem_and_preserves_extension_separator(
    name: str, expected: str,
) -> None:
    assert clean_file_name(Path(name)) == expected
    assert clean_file_name(Path(expected)) == expected


@pytest.mark.parametrize("name", ["---.TXT", "!!!.PDF", "'\".PDF", "...", "*?!¡¿", "•••.PDF"])
def test_clean_file_name_rejects_empty_stem_even_with_extension(name: str) -> None:
    assert clean_file_name(Path(name)) == ""


@pytest.mark.parametrize("name, expected", [
    ("01. Carpeta", "carpeta"),
    ("123 - Otra Carpeta", "otra-carpeta"),
    ("05. Directorio", "directorio"),
    ("01· Aportación", "aportacion"),
    ("01. 02· Aportacio\u0301n", "aportacion"),
    ("01·02· Aportación", "aportacion"),
    ("01•02• Aportación", "aportacion"),
    ("Carpeta 01", "carpeta-01"),
    ("2024Fotos", "2024fotos"),
    ("01. ¿Mi*Carpeta?! ¡Final!", "mi-carpeta-final"),
    ("01. Mi.Carpeta, V1", "mi-carpeta-v1"),
    ("01_Mi Carpeta", "mi-carpeta"),
    ("01. Copy of Aportación", "copy-of-aportacion"),
])
def test_clean_directory_name_removes_only_leading_numeric_prefixes(
    name: str, expected: str,
) -> None:
    assert clean_directory_name(Path(name)) == expected
    assert clean_directory_name(Path(expected)) == expected


@pytest.mark.parametrize("name", ["01.", "01. 02.", "---", "¡¿?!", "01•"])
def test_clean_directory_name_returns_empty_without_valid_title(name: str) -> None:
    assert clean_directory_name(Path(name)) == ""


@pytest.mark.parametrize("name, expected", [
    ("01!Fotos", "fotos"), (" 01 - Fotos", "fotos"),
    ("01?!02•2024Fotos", "2024fotos"), ("０１：Fotos", "fotos"),
])
def test_directory_prefix_is_stable_after_normalization(name: str, expected: str) -> None:
    assert clean_directory_name(Path(name)) == expected
    assert clean_directory_name(Path(expected)) == expected


def test_uuid_remains_a_valid_directory_title_after_numeric_prefix() -> None:
    title = "(123456781234456789ab123456789abc)"
    assert clean_directory_name(Path(f"01. {title}")) == title
