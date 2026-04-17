from pathlib import Path

import pytest

from config import load_env, detect_language, sanitize_folder_name


def test_loads_basic_env(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "SOURCE_ROOT=D:/src\n"
        "TARGET_ROOT=D:/dst\n"
        "SCANS=TuMangaOnline (ES);LectorManga (ES)\n"
        "MTIME_TOLERANCE=2\n",
        encoding="utf-8",
    )
    cfg = load_env(env)
    assert cfg["SOURCE_ROOT"] == "D:/src"
    assert cfg["TARGET_ROOT"] == "D:/dst"
    assert cfg["SCANS"] == ["TuMangaOnline (ES)", "LectorManga (ES)"]
    assert cfg["MTIME_TOLERANCE"] == 2


def test_ignores_comments_and_blank_lines(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n"
        "\n"
        "SOURCE_ROOT=D:/src\n"
        "# another comment\n"
        "TARGET_ROOT=D:/dst\n"
        "SCANS=A\n"
        "MTIME_TOLERANCE=2\n",
        encoding="utf-8",
    )
    cfg = load_env(env)
    assert cfg["SOURCE_ROOT"] == "D:/src"


def test_detects_language_from_scan_name():
    assert detect_language("TuMangaOnline (ES)") == "es"
    assert detect_language("1st Kiss (EN)") == "en"
    assert detect_language("NHentai (ALL)") == "all"
    assert detect_language("RandomScan") == "unk"
    assert detect_language("Weird (XX)") == "unk"


def test_sanitizes_windows_reserved_chars():
    assert sanitize_folder_name('Manga:Name<>"|?*') == "MangaName"
    assert sanitize_folder_name("Normal Title") == "Normal Title"
    assert sanitize_folder_name("Has/Slash\\Back") == "HasSlashBack"


def test_missing_env_file_raises_systemexit(tmp_path: Path):
    with pytest.raises(SystemExit) as exc_info:
        load_env(tmp_path / "nonexistent.env")
    assert "Config file not found" in str(exc_info.value)


def test_missing_required_keys_raises_systemexit(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("SCANS=A\n", encoding="utf-8")  # missing SOURCE_ROOT and TARGET_ROOT
    with pytest.raises(SystemExit) as exc_info:
        load_env(env)
    assert "Missing required keys" in str(exc_info.value)
    assert "SOURCE_ROOT" in str(exc_info.value)
    assert "TARGET_ROOT" in str(exc_info.value)
