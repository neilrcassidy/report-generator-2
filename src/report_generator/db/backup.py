"""Copies of the database taken at startup, before migrations run (the safety net for updates)."""

import sqlite3
from datetime import datetime
from pathlib import Path

BACKUP_DIR = "backups"


def backup_database(db_path: Path, keep: int = 10, now: datetime | None = None) -> Path | None:
    """Copy the database to backups/<name>-YYYYMMDD-HHMMSS.db next to it and keep only the
    newest `keep` copies. Uses SQLite's online backup, so it's consistent even mid-write.
    Returns the new copy, or None when there is no database yet (first start)."""
    if not db_path.exists():
        return None
    folder = db_path.parent / BACKUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = folder / f"{db_path.stem}-{stamp}.db"
    source = sqlite3.connect(db_path)
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    # Timestamped names sort by age.
    for old in sorted(folder.glob(f"{db_path.stem}-*.db"))[:-keep]:
        old.unlink()
    return target
