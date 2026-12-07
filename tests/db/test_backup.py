"""Startup backups: the safety net before migrations on an update."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from report_generator.db.backup import backup_database
from report_generator.settings import Settings
from report_generator.web.app import create_app


def make_db(path: Path) -> None:
    with sqlite3.connect(path) as db:
        db.execute("create table t (x)")
        db.execute("insert into t values (42)")
    # sqlite3's context manager commits but doesn't close
    sqlite3.connect(path).close()


def test_no_database_no_backup(tmp_path: Path) -> None:
    assert backup_database(tmp_path / "missing.db") is None
    assert not (tmp_path / "backups").exists()


def test_backup_is_a_readable_copy(tmp_path: Path) -> None:
    db = tmp_path / "report_generator.db"
    make_db(db)
    copy = backup_database(db, now=datetime(2026, 12, 7, 9, 30, 0))
    assert copy is not None
    assert copy == tmp_path / "backups" / "report_generator-20261207-093000.db"
    con = sqlite3.connect(copy)
    try:
        assert con.execute("select x from t").fetchone() == (42,)
    finally:
        con.close()


def test_only_the_newest_are_kept(tmp_path: Path) -> None:
    db = tmp_path / "report_generator.db"
    make_db(db)
    start = datetime(2026, 12, 7, 9, 0, 0)
    for i in range(13):
        backup_database(db, keep=10, now=start + timedelta(minutes=i))
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert len(kept) == 10
    assert kept[0] == "report_generator-20261207-090300.db"  # the 3 oldest went
    assert kept[-1] == "report_generator-20261207-091200.db"


def test_app_backs_up_before_migrating_when_enabled(tmp_path: Path) -> None:
    db = tmp_path / "report_generator.db"
    create_app(Settings(database_path=db, backups=False)).state.engine.dispose()
    assert not (tmp_path / "backups").exists()  # dev/tests: off
    create_app(Settings(database_path=db, backups=True)).state.engine.dispose()
    assert len(list((tmp_path / "backups").glob("*.db"))) == 1
