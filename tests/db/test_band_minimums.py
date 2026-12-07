"""Edited grade ranges are stored as overrides of config.json: no row = the default."""

from fastapi.testclient import TestClient
from sqlmodel import Session

from report_generator.db import repository as repo


def test_save_read_and_clear_band_minimums(client: TestClient) -> None:
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with Session(engine) as session:
        assert repo.band_minimums(session) == {}
        repo.save_band_minimums(session, {"good": 50, "very_good": None, "excellent": 95})
        assert repo.band_minimums(session) == {"good": 50, "excellent": 95}
        repo.save_band_minimums(session, {"good": 55, "excellent": None})
        assert repo.band_minimums(session) == {"good": 55}


def test_saving_the_default_ranges_leaves_no_rows(client: TestClient) -> None:
    data = {"min:good": "50", "min:very_good": "70", "min:excellent": "95"}
    client.post("/settings/comments", data=data)
    client.post(
        "/settings/comments", data={"min:good": "60", "min:very_good": "75", "min:excellent": "90"}
    )
    with Session(client.app.state.engine) as session:  # type: ignore[attr-defined]
        assert repo.band_minimums(session) == {}
