"""Students list: selection downloads per term, bulk delete, search/filter and notices."""

import io
import re
import zipfile

from cards import HTMX, create_student, save_card
from fastapi.testclient import TestClient


def row_ids(html: str) -> list[int]:
    return [int(i) for i in re.findall(r'name="ids" value="(\d+)"', html)]


def test_download_one_selected_gives_pdf(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    response = client.get("/reports/download", params={"term": 1, "ids": [ana]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert (
        "Ana%20L%C3%B3pez%20-%20primer%20trimestre.pdf" in response.headers["content-disposition"]
    )


def test_download_several_gives_zip_skipping_students_without_card(client: TestClient) -> None:
    ana = create_student(client, "Ana", term=2)
    luis = create_student(client, "Luis", term=2)
    eva = create_student(client, "Eva", term=1)  # no card in term 2
    response = client.get("/reports/download", params={"term": 2, "ids": [ana, luis, eva, 999]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "informes%20-%20segundo%20trimestre%20-%20" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        assert sorted(zf.namelist()) == [
            "Ana Prueba - segundo trimestre.pdf",
            "Luis Prueba - segundo trimestre.pdf",
        ]


def test_download_uses_the_requested_term(client: TestClient) -> None:
    ana = create_student(client, "Ana", term=1)
    assert client.get("/reports/download", params={"term": 1, "ids": [ana]}).status_code == 200
    assert client.get("/reports/download", params={"term": 3, "ids": [ana]}).status_code == 409


def test_download_nothing_reportable_is_409(client: TestClient) -> None:
    create_student(client, "Eva")
    assert client.get("/reports/download").status_code == 409


def test_bulk_delete_removes_only_selected(client: TestClient) -> None:
    ana, luis, eva = (create_student(client, n) for n in ("Ana", "Luis", "Eva"))
    response = client.post("/students/delete", data={"ids": [ana, eva]}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/students?notice=students_deleted&n=2"
    assert client.get(f"/students/{ana}").status_code == 404
    assert client.get(f"/students/{eva}").status_code == 404
    assert client.get(f"/students/{luis}").status_code == 200


def test_bulk_delete_with_nothing_selected_deletes_nothing(client: TestClient) -> None:
    ana = create_student(client, "Ana")
    response = client.post("/students/delete", follow_redirects=False)
    assert response.headers["location"] == "/students?notice=students_deleted&n=0"
    assert client.get(f"/students/{ana}").status_code == 200


def test_list_renders_selection_controls(client: TestClient) -> None:
    create_student(client, "Ana", term=1)
    create_student(client, "Eva", term=2)
    html = client.get("/students?term=1").text
    assert "data-select-all" in html
    assert html.count('name="ids"') == 2
    assert 'data-has-result="true"' in html
    assert 'data-has-result="false"' in html
    assert '<input type="hidden" name="term" value="1">' in html
    assert 'formaction="/reports/download"' in html
    assert 'formaction="/students/delete"' in html
    assert 'data-label-many="Descargar {n} boletines (ZIP)"' in html
    assert 'src="/assets/logo.png"' in html


def test_search_ignores_accents_and_case(client: TestClient) -> None:
    create_student(client, "Ana López")
    create_student(client, "Luis Martín")
    html = client.get("/students", params={"q": "LOPEZ"}).text
    assert "Ana López" in html
    assert "Luis Martín" not in html


def test_status_filter(client: TestClient) -> None:
    ana = create_student(client, "Ana", term=1)
    bea = create_student(client, "Bea", term=1)
    save_card(client, bea, 2, name="Bea")
    with_card = client.get("/students", params={"term": 2, "status": "with"}).text
    without_card = client.get("/students", params={"term": 2, "status": "without"}).text
    assert row_ids(with_card) == [bea]
    assert row_ids(without_card) == [ana]


def test_htmx_search_returns_rows_partial_and_no_match_state(client: TestClient) -> None:
    create_student(client, "Ana")
    partial = client.get("/students", params={"q": "zzz"}, headers=HTMX).text
    assert "<html" not in partial
    assert "Sin resultados" in partial


def test_list_is_sorted_by_surname_ignoring_accents(client: TestClient) -> None:
    for name in ("Ana Zapata", "Zoe Álvarez", "Luis bermúdez"):
        create_student(client, name)
    html = client.get("/students").text
    assert html.index("Zoe Álvarez") < html.index("Luis bermúdez") < html.index("Ana Zapata")


def test_search_matches_first_and_last_name_in_any_order(client: TestClient) -> None:
    ana = create_student(client, "Ana López García")
    create_student(client, "Luis Martín")
    for query in ("ana lopez", "LÓPEZ ANA", "garcia", "Ana"):
        assert row_ids(client.get("/students", params={"q": query}).text) == [ana], query


def test_notice_texts_live_in_template(client: TestClient) -> None:
    html = client.get("/students").text
    for code in (
        "student_created",
        "students_deleted",
        "card_saved",
        "card_deleted",
        "comments_saved",
    ):
        assert f'data-code="{code}"' in html


def test_static_assets_served(client: TestClient) -> None:
    for path in (
        "/assets/logo.png",
        "/static/icons.svg",
        "/static/js/selection.js",
        "/static/js/confirm.js",
        "/static/js/toast.js",
    ):
        assert client.get(path).status_code == 200, path
