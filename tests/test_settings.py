"""Where config and data live: the project folder from source, the bundle and LOCALAPPDATA when
packaged (so replacing the app folder on an update keeps the data)."""

import sys
from pathlib import Path

import pytest

from report_generator.settings import PROJECT_ROOT, Settings


def test_from_source_uses_the_project_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    settings = Settings()
    assert settings.config_path == PROJECT_ROOT / "config" / "config.json"
    assert settings.database_path == PROJECT_ROOT / "data" / "report_generator.db"
    assert settings.backups is False


def test_packaged_app_uses_bundle_config_and_localappdata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    settings = Settings()
    assert settings.config_path == tmp_path / "bundle" / "config" / "config.json"
    assert settings.database_path == tmp_path / "local" / "Boletines" / "report_generator.db"
    assert settings.backups is True


def test_env_vars_still_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("REPORT_GENERATOR_DATABASE_PATH", str(tmp_path / "x.db"))
    assert Settings().database_path == tmp_path / "x.db"
