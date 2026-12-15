import pytest
from pathlib import Path
from utils.text_utils import clean_name, clean_file_name, clean_directory_name

def test_clean_name_critical_case() -> None:
    # Caso crítico especificado por el usuario
    assert clean_name("C++ Programación") == "c++-programacion"

def test_clean_name_accents_and_special() -> None:
    assert clean_name("¡Hola, Mundo!") == "¡hola,-mundo!"
    assert clean_name("Árbol de decisión") == "arbol-de-decision"
    assert clean_name("pingüino") == "pinguino"
    assert clean_name("100% real no fake") == "100%-real-no-fake"

def test_clean_name_multiple_spaces_and_underscores() -> None:
    assert clean_name("  nombre   con   espacios  ") == "nombre-con-espacios"
    assert clean_name("nombre_con_guion_bajo") == "nombre-con-guion-bajo"
    assert clean_name("nombre--con_-_varios") == "nombre-con-varios"

def test_clean_file_name_preserves_extension() -> None:
    # Verificar que se preserve la extensión del archivo en minúsculas
    path = Path("Mis Documentos/Reporte Anual 2023.PDF")
    assert clean_file_name(path) == "reporte-anual-2023.pdf"

    path_no_ext = Path("ArchivoSinExtension")
    assert clean_file_name(path_no_ext) == "archivosinextension"

    path_complex = Path("Video_Tutorial_C++.mp4")
    assert clean_file_name(path_complex) == "video-tutorial-c++.mp4"


@pytest.mark.parametrize("name, expected", [
    ("Copy of Informe.TXT", "copy-of-informe.txt"),
    ("Photocopy Office.PDF", "photocopy-office.pdf"),
    ("Copy Office.TXT", "copy-office.txt"),
    ("COPY_OF Reporte", "copy-of-reporte"),
    ("Copy·of Aportación", "copy-of-aportacion"),
    ("Copy-of-02. Datos", "copy-of-02.-datos"),
    ("01. Mi Carpeta", "01.-mi-carpeta"),
    ("01_Informe", "01-informe"),
    ("01. 02_Recetas", "01.-02-recetas"),
    ("0001. Informe", "0001.-informe"),
    ("01.02.03", "01.02.03"),
    ("01.", "01"),
    ("123 - Otra Carpeta", "123-otra-carpeta"),
    ("Carpeta 01", "carpeta-01"),
    ("01· Aportación", "01-aportacion"),
    ("01. 02· Aportacio\u0301n", "01.-02-aportacion"),
    ("01·02· Aportación", "01-02-aportacion"),
    ("Programación C++ 2026.PDF", "programacion-c++-2026.pdf"),
    ("Archivo(1).TXT", "archivo(1).txt"),
    ("Versión 01.02.003.TAR.GZ", "version-01.02.003.tar.gz"),
    ("Aportación", "aportacion"),
    ("Aportacio\u0301n", "aportacion"),
    ("APORTACIÓN", "aportacion"),
    ("r5-·-Cuadro de Aportación", "r5-cuadro-de-aportacion"),
    ("r5·Cuadro", "r5-cuadro"),
    (" · Aportación · ", "aportacion"),
    ("a.-.", "a"),
    ("a -.", "a"),
    ("01__· -- A...---.", "01-a"),
])
def test_normalization_is_idempotent(name: str, expected: str) -> None:
    assert clean_name(name) == expected
    assert clean_name(expected) == expected
    for normalize in (clean_file_name, clean_directory_name):
        cleaned = normalize(Path(name))
        assert cleaned == expected
        assert normalize(Path(cleaned)) == cleaned


@pytest.mark.parametrize("name, expected", [
    ("Informe _.TXT", "informe.txt"),
    ("Informe . .TXT", "informe.txt"),
    ("A-..B", "a.b"),
    ("A-.TXT.", "a.txt"),
    (".ENV", ".env"),
    ("---.TXT", ""),
    ("<<<.TXT", ""),
])
def test_file_extension_and_empty_stem(name: str, expected: str) -> None:
    cleaned = clean_file_name(Path(name))
    assert cleaned == expected
    assert clean_file_name(Path(cleaned)) == cleaned
