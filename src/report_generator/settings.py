"""Runtime settings (file locations), overridable with REPORT_GENERATOR_* env vars.

From source (uv run), config and data live in the project folder. In the packaged Windows app
(PyInstaller, sys.frozen), config.json is inside the bundle and the database lives in
%LOCALAPPDATA%/Boletines, so replacing the app folder on an update never touches the data.
"""

import os
import sys
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_DIR_NAME = "Boletines"  # data folder name of the packaged app


def is_frozen() -> bool:
    """True in the packaged app built by packaging/boletines.spec."""
    return bool(getattr(sys, "frozen", False))


def _default_config_path() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", "")) / "config" / "config.json"
    return PROJECT_ROOT / "config" / "config.json"


def _default_database_path() -> Path:
    if is_frozen():
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME / "report_generator.db"
    return PROJECT_ROOT / "data" / "report_generator.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REPORT_GENERATOR_")

    config_path: Path = Field(default_factory=_default_config_path)
    database_path: Path = Field(default_factory=_default_database_path)
    host: str = "127.0.0.1"
    port: int = 8000
    # Copy the database to backups/ at each start (before migrating). On in the packaged app.
    backups: bool = Field(default_factory=is_frozen)
    backups_kept: int = 10

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"
