"""The students table: rows that open to create, edit and delete report cards."""

import json
import re
from urllib.parse import parse_qs, urlsplit

from cards import ASPECTS, HTMX, card_form, create_student, save_card, saved_id
from fastapi.testclient import TestClient


def checked_ratings(html: str) -> dict[str, str]:
    pattern = r'name="rating:(\w+)" value="(\w+)" required\s+checked'
    return dict(re.findall(pattern, html))


def checked_improvements(html: str) -> set[str]:
    return set(re.findall(r'name="improve" value="(\w+)" checked', html))


def open_row(client: TestClient, student_id: int | str, term: int = 1, **params: str) -> str:
    return client.get("/students", params={"term": term, "open": student_id, **params}).text


def query(location: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


def open_rows(html: str) -> list[str]:
    """ids of the open <tbody> rows ('new' for the blank row)."""
    return re.findall(r'class="student is-open[^"]*" id="student-(\w+)"', html)


# -- The list -------------------------------------------------------------------


def test_index_redirects_to_student_list(client: TestClient) -> None:
    assert client.get("/", follow_redirects=False).headers["location"] == "/students"


def test_empty_list(client: TestClient) -> None:
    html = client.get("/students").text
    assert "Todavía no hay alumnos" in html
    assert 'aria-current="true">1.º trimestre' in html  # the header's term switch
    assert "Evaluación del" not in html  # the heading is only on the PDF
    assert 'href="/students?term=1&amp;open=new"' in html


def test_term_is_remembered_in_a_cookie(client: TestClient) -> None:
    client.get("/students?term=3")
    assert 'aria-current="true">3.º trimestre' in client.get("/students").text
    assert "Boletines · 3.º trimestre" in client.get("/students").text


def test_list_shows_card_status_for_the_selected_term(client: TestClient) -> None:
    student_id = create_student(client, final="91")
    term1 = client.get("/students?term=1").text
    term2 = client.get("/students?term=2").text
    assert "91 %" in term1 and "Excelente" in term1
    assert "Sin boletín este trimestre" in term2
    # The row's chevron opens it for the selected term.
    assert f'href="/students?term=2&amp;open={student_id}"' in term2
    assert 'id="card-form"' not in term2  # every row closed


# -- Opening rows ---------------------------------------------------------------


def test_open_row_shows_the_saved_card(client: TestClient) -> None:
    student_id = create_student(client, "Ana López García", improve=["grammar"])
    html = open_row(client, student_id)
    assert open_rows(html) == [str(student_id)]
    assert html.count('id="card-form"') == 1
    assert f'action="/students/{student_id}/terms/1"' in html
    assert 'name="first_name" value="Ana"' in html
    assert 'name="last_name" value="López García"' in html
    assert 'name="final_grade" value="82"' in html
    assert checked_ratings(html) == {a: "very_good" for a in ASPECTS}
    assert checked_improvements(html) == {"grammar"}
    assert 'class="avatar' not in html  # just the name, no initials
    # The open row's chevron closes it.
    assert 'href="/students?term=1" hx-get="/students?term=1"' in html


def test_open_new_row_is_a_blank_form_on_top(client: TestClient) -> None:
    create_student(client)
    html = open_row(client, "new", term=3)
    assert open_rows(html) == ["new"]
    assert 'action="/students"' in html
    assert 'name="term" value="3"' in html
    for field in ("first_name", "last_name", "final_grade", "rating:behaviour", "improve"):
        assert f'name="{field}"' in html
    assert 'name="first_name" value=""' in html
    assert html.index('id="student-new"') < html.index("Ana López")
    assert "Guardar y añadir otro" in html


def test_new_row_works_with_no_students_yet(client: TestClient) -> None:
    html = open_row(client, "new")
    assert open_rows(html) == ["new"]
    assert "Todavía no hay alumnos" not in html
    assert "Sin resultados" not in html


def test_student_without_card_this_term_opens_an_empty_form(client: TestClient) -> None:
    student_id = create_student(client)
    html = open_row(client, student_id, term=2)
    assert 'name="first_name" value="Ana"' in html
    assert 'name="final_grade" value=""' in html
    assert "Crear boletín" in html
    assert "Eliminar boletín" not in html


def test_unknown_or_hidden_open_row_is_ignored(client: TestClient) -> None:
    student_id = create_student(client)
    assert open_rows(open_row(client, 999)) == []
    assert open_rows(open_row(client, "nonsense")) == []
    # Hidden by the status filter: nothing to open.
    assert open_rows(open_row(client, student_id, status="without")) == []


def test_htmx_open_returns_rows_and_keeps_ticked_boxes(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    luis = create_student(client, "Luis Martín")
    response = client.get(
        "/students", params={"term": 1, "open": luis, "ids": [str(ana)]}, headers=HTMX
    )
    html = response.text
    assert "<html" not in html
    assert open_rows(html) == [str(luis)]
    assert re.search(rf'name="ids" value="{ana}"[^>]*\bchecked', html)
    assert not re.search(rf'name="ids" value="{luis}"[^>]*\bchecked', html)


def test_old_page_urls_open_the_row(client: TestClient) -> None:
    student_id = create_student(client)
    response = client.get(f"/students/{student_id}?term=2", follow_redirects=False)
    assert query(response.headers["location"]) == {"term": "2", "open": str(student_id)}
    response = client.get("/students/new?term=3", follow_redirects=False)
    assert query(response.headers["location"]) == {"term": "3", "open": "new"}
    assert client.get("/students/999").status_code == 404


# -- Creating and saving --------------------------------------------------------


def test_create_student_creates_card_for_the_term(client: TestClient) -> None:
    response = client.post("/students", data=card_form(term=2), follow_redirects=False)
    assert response.status_code == 303
    params = query(response.headers["location"])
    assert params == {"notice": "student_created", "term": "2", "saved": params["saved"]}
    page = client.get(response.headers["location"]).text
    assert "Ana López" in page and "82 %" in page
    assert open_rows(page) == []
    assert f'class="student  is-saved" id="student-{params["saved"]}"' in page
    assert 'aria-current="true">2.º trimestre' in page


def test_save_and_add_another_opens_a_new_row(client: TestClient) -> None:
    data = card_form(then="new")
    response = client.post("/students", data=data, follow_redirects=False)
    assert query(response.headers["location"])["open"] == "new"


def test_validation_errors(client: TestClient) -> None:
    bad = card_form(final="101", first_name="  ", last_name="")
    del bad["rating:effort"]
    response = client.post("/students", data=bad)
    assert response.status_code == 422
    html = response.text
    assert open_rows(html) == ["new"]
    assert html.count("Este campo es obligatorio.") == 2  # first and last name
    assert "Introduce un valor entre 0 y 100." in html
    assert "Elige una valoración." in html
    assert "Todavía no hay alumnos" in client.get("/students").text


def test_htmx_errors_return_the_rows_with_the_row_still_open(client: TestClient) -> None:
    student_id = create_student(client)
    data = card_form(final="abc", q="ana")
    response = client.post(f"/students/{student_id}/terms/1", data=data, headers=HTMX)
    assert response.status_code == 422
    assert "<html" not in response.text
    assert open_rows(response.text) == [str(student_id)]
    assert "Valor no válido." in response.text
    assert 'name="q" value="ana"' in response.text  # the list state survives


def test_final_grade_must_be_a_number(client: TestClient) -> None:
    response = client.post("/students", data=card_form(final="abc"))
    assert response.status_code == 422
    assert "Valor no válido." in response.text


def test_rating_must_be_a_known_level(client: TestClient) -> None:
    data = card_form()
    data["rating:effort"] = "superb"
    response = client.post("/students", data=data)
    assert response.status_code == 422
    assert "Elige una valoración." in response.text


def test_decimal_comma_is_accepted(client: TestClient) -> None:
    student_id = create_student(client, final="74,5")
    html = open_row(client, student_id)
    assert 'value="74.5"' in html
    assert "75 %" in html  # rounded half up


def test_terms_are_independent(client: TestClient) -> None:
    student_id = create_student(client, final="82")
    assert save_card(client, student_id, 2, final="55").status_code == 303
    assert 'name="final_grade" value="82"' in open_row(client, student_id, term=1)
    assert 'name="final_grade" value="55"' in open_row(client, student_id, term=2)
    assert 'name="final_grade" value=""' in open_row(client, student_id, term=3)


def test_saving_again_updates_the_same_card(client: TestClient) -> None:
    student_id = create_student(client, final="82")
    response = save_card(client, student_id, 1, name="Ana María López", final="91", level="good")
    assert query(response.headers["location"]) == {
        "notice": "card_saved",
        "term": "1",
        "saved": str(student_id),
    }
    html = open_row(client, student_id)
    assert "Ana María López" in html
    assert 'name="final_grade" value="91"' in html
    assert checked_ratings(html) == {a: "good" for a in ASPECTS}


def test_htmx_save_returns_rows_closed_with_a_notice(client: TestClient) -> None:
    student_id = create_student(client)
    data = card_form(final="95", q="ana", status="with")
    response = client.post(f"/students/{student_id}/terms/1", data=data, headers=HTMX)
    assert response.status_code == 200
    assert "<html" not in response.text
    assert open_rows(response.text) == []
    assert f'is-saved" id="student-{student_id}"' in response.text
    assert "95 %" in response.text
    assert json.loads(response.headers["HX-Trigger"]) == {"notice": {"code": "card_saved"}}
    assert response.headers["HX-Push-Url"] == "/students?term=1&q=ana&status=with"


def test_save_and_next_opens_the_next_student_in_the_list(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    luis = create_student(client, "Luis Martín")
    eva = create_student(client, "Eva Sanz")
    response = save_card(client, ana, 1, then="next")
    assert query(response.headers["location"])["open"] == str(luis)
    response = save_card(client, luis, 1, then="next")
    assert query(response.headers["location"])["open"] == str(eva)
    response = save_card(client, eva, 1, then="next")  # the last one: just close
    assert "open" not in query(response.headers["location"])


def test_save_and_next_follows_the_filter(client: TestClient) -> None:
    """With "Sin boletín", 'next' walks through the students still missing this term's card."""
    ana = create_student(client, "Ana López")
    luis = create_student(client, "Luis Martín")
    marta = create_student(client, "Marta Núñez")
    eva = create_student(client, "Eva Sanz")
    assert saved_id(save_card(client, marta, 2).headers["location"]) == marta  # has term 2
    response = save_card(client, ana, 2, then="next", status="without")
    assert query(response.headers["location"])["open"] == str(luis)  # Marta (has one) skipped
    response = save_card(client, luis, 2, then="next", status="without")
    assert query(response.headers["location"])["open"] == str(eva)


def test_save_and_next_follows_the_search(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    create_student(client, "Luis Martín")
    ana_b = create_student(client, "Ana Sanz")
    response = save_card(client, ana, 1, then="next", q="ana")
    assert query(response.headers["location"])["open"] == str(ana_b)


# -- Sorting --------------------------------------------------------------------


def row_order(html: str) -> list[str]:
    """Full names in row order, from the Nombre and Apellidos cells."""
    cells = re.findall(
        r'<span class="student-name">([^<]+)</span></td>\s*<td class="col-last">([^<]+)</td>', html
    )
    return [f"{first} {last}" for first, last in cells]


def sort_link(html: str, label: str) -> str:
    """The href of a column header's sort link."""
    match = re.search(r'<a class="sort-link[^"]*" href="([^"]+)"[^>]*>\s*<span>' + label, html)
    assert match, label
    return match.group(1).replace("&amp;", "&")


def test_sort_by_grade_and_back(client: TestClient) -> None:
    create_student(client, "Ana López", final="70")
    create_student(client, "Luis Martín", final="95")
    create_student(client, "Eva Sanz", final="82")
    html = client.get("/students", params={"term": 1}).text
    assert row_order(html) == ["Ana López", "Luis Martín", "Eva Sanz"]
    assert 'aria-sort="ascending"' in html  # name, A-Z by default

    # First click on a grade column: highest first. Second click: reversed.
    url = sort_link(html, "Calificación final")
    assert query(url)["sort"] == "-grade"
    html = client.get(url).text
    assert row_order(html) == ["Luis Martín", "Eva Sanz", "Ana López"]
    assert re.search(
        r'aria-sort="descending">\s*<a class="sort-link is-active"[^>]*>\s*<span>Calificación', html
    )
    html = client.get(sort_link(html, "Calificación final")).text
    assert row_order(html) == ["Ana López", "Eva Sanz", "Luis Martín"]

    # Apellidos again: back to the default (no sort param).
    assert "sort" not in query(sort_link(html, "Apellidos"))


def test_sort_by_first_name_or_surname(client: TestClient) -> None:
    create_student(client, "Luis Abad")
    create_student(client, "Ana Zamora")
    create_student(client, "Carla Martín")
    html = client.get("/students", params={"term": 1}).text
    # Default: surname A-Z, marked on the Apellidos header.
    assert row_order(html) == ["Luis Abad", "Carla Martín", "Ana Zamora"]
    assert re.search(
        r'aria-sort="ascending">\s*<a class="sort-link is-active"[^>]*>\s*<span>Apellidos', html
    )

    url = sort_link(html, "Nombre")
    assert query(url)["sort"] == "first"
    html = client.get(url).text
    assert row_order(html) == ["Ana Zamora", "Carla Martín", "Luis Abad"]
    html = client.get(sort_link(html, "Nombre")).text  # again: Z-A
    assert row_order(html) == ["Luis Abad", "Carla Martín", "Ana Zamora"]
    assert "sort" not in query(sort_link(html, "Apellidos"))  # surname A-Z is the default

    html = client.get("/students", params={"term": 1, "sort": "-last"}).text
    assert row_order(html) == ["Ana Zamora", "Carla Martín", "Luis Abad"]


def test_sort_by_level_groups_then_alphabetical(client: TestClient) -> None:
    create_student(client, "Eva Sanz", final="92")
    create_student(client, "Luis Martín", final="70")  # Muy bien; the others are Excelente
    create_student(client, "Ana López", final="99")
    html = client.get("/students", params={"term": 1, "sort": "-level"}).text
    assert row_order(html) == ["Ana López", "Eva Sanz", "Luis Martín"]


def test_sort_links_keep_the_open_row_and_filters(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    html = open_row(client, ana, q="ana", status="with")
    params = query(sort_link(html, "Valoración"))
    assert params == {"term": "1", "q": "ana", "status": "with", "sort": "-level", "open": str(ana)}


def test_sort_survives_saving(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    assert query(save_card(client, ana, 1, sort="-grade").headers["location"])["sort"] == "-grade"
    response = client.post(f"/students/{ana}/terms/1", data=card_form(sort="-grade"), headers=HTMX)
    assert query(response.headers["HX-Push-Url"])["sort"] == "-grade"
    assert 'name="sort" value="-grade"' in open_row(client, ana, sort="-grade")


def test_save_and_next_follows_the_sort(client: TestClient) -> None:
    ana = create_student(client, "Ana López", final="70")
    luis = create_student(client, "Luis Martín", final="95")
    eva = create_student(client, "Eva Sanz", final="82")
    # Highest first: Luis 95, Eva 82, Ana 70.
    response = save_card(client, luis, 1, then="next", final="95", sort="-grade")
    assert query(response.headers["location"])["open"] == str(eva)
    response = save_card(client, eva, 1, then="next", final="82", sort="-grade")
    assert query(response.headers["location"])["open"] == str(ana)


# -- Deleting -------------------------------------------------------------------


def test_delete_card_keeps_student(client: TestClient) -> None:
    student_id = create_student(client)
    response = client.post(f"/students/{student_id}/terms/1/delete", follow_redirects=False)
    assert query(response.headers["location"]) == {"notice": "card_deleted", "term": "1"}
    assert "Sin boletín este trimestre" in client.get("/students?term=1").text
    assert client.post(f"/students/{student_id}/terms/1/delete").status_code == 404


def test_delete_student(client: TestClient) -> None:
    student_id = create_student(client)
    response = client.post(f"/students/{student_id}/delete?term=2", follow_redirects=False)
    assert query(response.headers["location"]) == {"notice": "student_deleted", "term": "2"}
    assert client.get(f"/students/{student_id}").status_code == 404


def test_htmx_delete_returns_rows_with_a_notice(client: TestClient) -> None:
    ana = create_student(client, "Ana López")
    create_student(client, "Luis Martín")
    response = client.post(f"/students/{ana}/delete?term=1", data={"q": ""}, headers=HTMX)
    assert response.status_code == 200
    assert "Ana López" not in response.text and "Luis Martín" in response.text
    assert json.loads(response.headers["HX-Trigger"]) == {"notice": {"code": "student_deleted"}}


def test_open_row_has_delete_buttons(client: TestClient) -> None:
    student_id = create_student(client)
    html = open_row(client, student_id)
    assert f'hx-post="/students/{student_id}/delete?term=1"' in html
    assert f'hx-post="/students/{student_id}/terms/1/delete"' in html
    assert f'href="/students/{student_id}/terms/1/report.pdf?inline=true"' in html


def test_unknown_student_or_term_is_404(client: TestClient) -> None:
    assert client.get("/students/999").status_code == 404
    student_id = create_student(client)
    assert save_card(client, student_id, 4).status_code == 404


# -- PDFs -----------------------------------------------------------------------


def test_download_single_card(client: TestClient) -> None:
    student_id = create_student(client)
    response = client.get(f"/students/{student_id}/terms/1/report.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "Ana%20L%C3%B3pez%20-%20primer%20trimestre.pdf" in disposition
    assert 'filename="Ana L_pez - primer trimestre.pdf"' in disposition  # ASCII fallback
    assert client.get(f"/students/{student_id}/terms/2/report.pdf").status_code == 409


def test_inline_preview(client: TestClient) -> None:
    student_id = create_student(client)
    response = client.get(f"/students/{student_id}/terms/1/report.pdf?inline=true")
    assert response.headers["content-disposition"].startswith("inline;")


# -- Names and improvements -----------------------------------------------------


def test_names_are_trimmed_and_too_long_rejected(client: TestClient) -> None:
    student_id = create_student(client, first_name="  Ana   María ", last_name=" Ruiz ")
    html = open_row(client, student_id)
    assert 'name="first_name" value="Ana María"' in html
    assert 'name="last_name" value="Ruiz"' in html
    response = client.post("/students", data=card_form(last_name="x" * 101))
    assert response.status_code == 422
    assert "El texto es demasiado largo." in response.text


def test_improvements_are_saved_per_term(client: TestClient) -> None:
    student_id = create_student(client, improve=["grammar", "home_review"])
    assert checked_improvements(open_row(client, student_id)) == {"grammar", "home_review"}
    assert checked_improvements(open_row(client, student_id, term=2)) == set()
    # Unticking removes it; ticking another adds it.
    save_card(client, student_id, 1, improve=["speaking"])
    assert checked_improvements(open_row(client, student_id)) == {"speaking"}
    save_card(client, student_id, 1)
    assert checked_improvements(open_row(client, student_id)) == set()


def test_unknown_improvement_is_rejected(client: TestClient) -> None:
    response = client.post("/students", data=card_form(improve=["grammar", "cooking"]))
    assert response.status_code == 422
    assert "Valor no válido." in response.text
    # The valid tick survives the re-render.
    assert checked_improvements(response.text) == {"grammar"}
