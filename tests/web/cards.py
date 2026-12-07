"""Helpers for building report card form posts in web tests."""

from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

HTMX = {"HX-Request": "true"}
ASPECTS = ("behaviour", "participation", "effort", "english_use")
DEFAULT_SURNAME = "Prueba"

FormValue = str | list[str]


def split_name(name: str) -> tuple[str, str]:
    """'Ana López García' -> ('Ana', 'López García'); one word gets DEFAULT_SURNAME."""
    first, _, last = name.strip().partition(" ")
    return first, last or DEFAULT_SURNAME


def card_form(
    name: str = "Ana López",
    final: str = "82",
    level: str = "very_good",
    term: int = 1,
    improve: list[str] | None = None,
    **extra: str,
) -> dict[str, FormValue]:
    first, last = split_name(name)
    data: dict[str, FormValue] = {
        "first_name": first,
        "last_name": last,
        "term": str(term),
        "final_grade": final,
        **{f"rating:{a}": level for a in ASPECTS},
    }
    if improve:
        data["improve"] = improve
    data.update(extra)
    return data


def create_student(
    client: TestClient,
    name: str = "Ana López",
    term: int = 1,
    improve: list[str] | None = None,
    **kw: str,
) -> int:
    data = card_form(name, term=term, improve=improve, **kw)
    response = client.post("/students", data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    return saved_id(response.headers["location"])


def saved_id(location: str) -> int:
    """The student id in a post-save redirect: /students?...&saved=<id>."""
    return int(parse_qs(urlsplit(location).query)["saved"][0])


def save_card(
    client: TestClient, student_id: int, term: int, improve: list[str] | None = None, **kw: str
):
    data = card_form(term=term, improve=improve, **kw)
    return client.post(f"/students/{student_id}/terms/{term}", data=data, follow_redirects=False)
