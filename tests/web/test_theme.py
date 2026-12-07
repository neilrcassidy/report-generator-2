"""The Claro/Oscuro switch in the header: theme cookie, data-theme, and the no-JS /theme link."""

import pytest
from fastapi.testclient import TestClient


def html_tag(html: str) -> str:
    return html[html.index("<html") : html.index(">", html.index("<html")) + 1]


def test_no_choice_follows_the_system(client: TestClient) -> None:
    assert "data-theme" not in html_tag(client.get("/students").text)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_chosen_theme_is_rendered_on_html(client: TestClient, theme: str) -> None:
    client.cookies.set("theme", theme)
    assert f'data-theme="{theme}"' in html_tag(client.get("/students").text)


def test_unknown_theme_cookie_is_ignored(client: TestClient) -> None:
    client.cookies.set("theme", '"><script>')
    assert "data-theme" not in html_tag(client.get("/students").text)


def test_header_has_the_switch_and_both_logos(client: TestClient) -> None:
    html = client.get("/students?term=2&q=ana").text
    assert 'class="theme-switch"' in html
    assert ">Claro</span>" in html and ">Oscuro</span>" in html
    # Without JS each option comes back to this same page.
    assert 'href="/theme?mode=dark&amp;next=%2Fstudents%3Fterm%3D2%26q%3Dana"' in html
    assert 'src="/assets/logo.png"' in html and 'src="/assets/logo_dark.png"' in html
    assert client.get("/assets/logo_dark.png").status_code == 200


def test_theme_link_sets_the_cookie_and_goes_back(client: TestClient) -> None:
    response = client.get(
        "/theme", params={"mode": "dark", "next": "/settings/comments"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/settings/comments"
    assert client.cookies.get("theme") == "dark"
    client.get("/theme", params={"mode": "light"}, follow_redirects=False)
    assert client.cookies.get("theme") == "light"
    assert 'data-theme="light"' in html_tag(client.get("/students").text)


def test_bad_mode_changes_nothing(client: TestClient) -> None:
    client.get("/theme", params={"mode": "dark"}, follow_redirects=False)
    client.get("/theme", params={"mode": "neon"}, follow_redirects=False)
    assert client.cookies.get("theme") == "dark"


@pytest.mark.parametrize(
    "target", ["//evil.example", "https://evil.example", r"/\evil.example", "students"]
)
def test_only_goes_back_to_pages_of_this_app(client: TestClient, target: str) -> None:
    response = client.get("/theme", params={"mode": "dark", "next": target}, follow_redirects=False)
    assert response.headers["location"] == "/students"
