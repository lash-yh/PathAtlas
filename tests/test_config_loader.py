from pathlib import Path

import pytest
import tomlkit
from pytest_mock import MockerFixture

from core.config_loader import load_config
from utils.text_utils import NAMING_CONVENTIONS


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(
        'mount_point_label = "SSD"\nignore = [".git", "Carpeta Ñ"]\n'
        '[naming]\nfiles = "snake_case"\ndirectories = "CamelCase"\n',
        encoding="utf-8",
    )
    return path


def test_load_and_repeated_queries_open_and_parse_once(
    config_path: Path, mocker: MockerFixture,
) -> None:
    opened = mocker.spy(Path, "open")
    parsed = mocker.spy(tomlkit, "load")
    config = load_config(config_path)
    for _ in range(10):
        assert config["mount_point_label"] == "SSD"
        assert config["ignore"] == [".git", "Carpeta Ñ"]
        assert config["naming"] == {"files": "snake_case", "directories": "CamelCase"}
    opened.assert_called_once_with(config_path, 'r', encoding='utf-8')
    parsed.assert_called_once()
    assert parsed.call_args.args[0].closed


def test_loaded_config_survives_file_changes_and_deletion(config_path: Path) -> None:
    config = load_config(config_path)
    config_path.write_text('mount_point_label = "OTHER"\nignore = []', encoding="utf-8")
    assert config["mount_point_label"] == "SSD"
    config_path.unlink()
    assert config["ignore"] == [".git", "Carpeta Ñ"]
    assert config["naming"]["files"] == "snake_case"


def test_explicit_reload_reads_current_file_and_has_no_global_cache(
    config_path: Path, mocker: MockerFixture,
) -> None:
    parsed = mocker.spy(tomlkit, "load")
    first = load_config(config_path)
    config_path.write_text('mount_point_label = "OTHER"\nignore = []', encoding="utf-8")
    second = load_config(config_path)
    assert first["mount_point_label"] == "SSD"
    assert second == {
        "mount_point_label": "OTHER", "ignore": [],
        "naming": {"files": "kebab-case", "directories": "kebab-case"},
    }
    second["ignore"].append("new")
    second["naming"]["files"] = "PascalCase"
    assert first["ignore"] == [".git", "Carpeta Ñ"]
    assert first["naming"]["files"] == "snake_case"
    assert parsed.call_count == 2


@pytest.mark.parametrize("content", ["", "# documentación\nextra = 'ignored'\n"])
def test_optional_keys_and_comments(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    assert load_config(path) == {
        "mount_point_label": None, "ignore": [],
        "naming": {"files": "kebab-case", "directories": "kebab-case"},
    }


@pytest.mark.parametrize("convention", NAMING_CONVENTIONS)
def test_supported_naming_conventions_and_partial_defaults(
    tmp_path: Path, convention: str,
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(f'[naming]\nfiles = "{convention}"\n')
    config = load_config(path)
    assert config["naming"] == {"files": convention, "directories": "kebab-case"}


@pytest.mark.parametrize("content", [
    'ignore = ".git"', 'ignore = [".git", 123]', 'ignore = {}',
    'mount_point_label = 123', 'mount_point_label = ""', 'mount_point_label = "  "',
    'naming = "snake_case"', 'naming = []',
    '[naming]\nfiles = "unknown"', '[naming]\ndirectories = 123',
    '[naming]\nfiles = false', '[naming]\ndirectories = ""',
])
def test_invalid_schema_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


@pytest.mark.parametrize("content", ["[invalid", 'ignore = null', '{"ignore": []}'])
def test_malformed_toml_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(tomlkit.exceptions.ParseError):
        load_config(path)


def test_missing_file_has_consistent_error(tmp_path: Path) -> None:
    for _ in range(2):
        with pytest.raises(FileNotFoundError):
            load_config(tmp_path / "missing.toml")


def test_permission_error_is_propagated(tmp_path: Path, mocker: MockerFixture) -> None:
    opened = mocker.patch.object(Path, "open", side_effect=PermissionError("denied"))
    with pytest.raises(PermissionError):
        load_config(tmp_path / "config.toml")
    opened.assert_called_once()


def test_invalid_utf8_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b"\xff")
    with pytest.raises(UnicodeDecodeError):
        load_config(path)


def test_toml_content_is_read_once_then_queries_do_not_read(mocker: MockerFixture) -> None:
    opened = mocker.mock_open(read_data='mount_point_label = "SSD"\nignore = [".git"]')
    mocker.patch.object(Path, "open", opened)
    config = load_config(Path("config.toml"))
    opened.assert_called_once_with('r', encoding='utf-8')
    handle = opened.return_value
    handle.read.assert_called_once_with()
    for _ in range(10):
        assert config["ignore"] == [".git"]
        assert config["mount_point_label"] == "SSD"
    handle.read.assert_called_once_with()
