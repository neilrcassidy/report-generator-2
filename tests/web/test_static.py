"""Static files get versioned URLs, so a browser never runs an old script against a new page."""

import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from report_generator.web import deps


def static_refs(html: str) -> list[str]:
    return re.findall(r'(?:src|href)="(/static/[^"#]+)', html)


def test_page_assets_carry_a_version_stamp(client: TestClient) -> None:
    refs = static_refs(client.get("/settings/comments").text)
    paths = {ref.split("?")[0] for ref in refs}
    assert {"/static/app.css", "/static/js/ranges.js", "/static/icons.svg"} <= paths
    assert all(re.search(r"\?v=[0-9a-f]+$", ref) for ref in refs), refs
    for ref in set(refs):
        assert client.get(ref).status_code == 200, ref


def test_stamp_changes_when_the_file_changes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(deps, "STATIC_DIR", tmp_path)
    script = tmp_path / "js" / "a.js"
    script.parent.mkdir()
    script.write_text("one", encoding="utf-8")
    os.utime(script, ns=(1_000_000_000, 1_000_000_000))
    first = deps.static_url("js/a.js")
    assert deps.static_url("js/a.js") == first  # unchanged file: same URL, stays cached
    script.write_text("two!", encoding="utf-8")
    os.utime(script, ns=(2_000_000_000, 2_000_000_000))
    assert deps.static_url("js/a.js") != first
    assert first.startswith("/static/js/a.js?v=")


def test_missing_file_falls_back_to_the_plain_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(deps, "STATIC_DIR", tmp_path)
    assert deps.static_url("nope.js") == "/static/nope.js"
