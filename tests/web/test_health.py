from fastapi.testclient import TestClient

from report_generator import __version__


def test_healthz_identifies_the_app(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"app": "report-generator", "version": __version__}


def test_footer_shows_the_version(client: TestClient) -> None:
    assert f">v{__version__}</footer>" in client.get("/students").text
