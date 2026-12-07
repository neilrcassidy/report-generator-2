"""The card comment: standard per band, live preview, custom override and the settings page."""

import html as html_lib
import io

from cards import HTMX, FormValue, card_form, create_student, save_card
from fastapi.testclient import TestClient
from pypdf import PdfReader


def pdf_text(client: TestClient, student_id: int, term: int = 1) -> str:
    response = client.get(f"/students/{student_id}/terms/{term}/report.pdf")
    assert response.status_code == 200
    reader = PdfReader(io.BytesIO(response.content))
    return " ".join(" ".join(p.extract_text() for p in reader.pages).split())


def preview(client: TestClient, **params: str) -> str:
    response = client.get("/comment-preview", params=params, headers=HTMX)
    assert response.status_code == 200
    assert "<html" not in response.text
    return html_lib.unescape(response.text)


def test_preview_picks_the_band_of_the_rounded_grade(client: TestClient) -> None:
    assert "Necesita mejorar" in preview(client, final_grade="59.4", first_name="Ana")
    good = preview(client, final_grade="59.5", first_name="Ana")
    assert ">Bien<" in good
    assert "Ana" in good and "{nombre}" not in good
    assert "Excelente" in preview(client, final_grade="90", first_name="Ana")


def test_preview_without_a_grade_asks_for_it(client: TestClient) -> None:
    assert "Introduce la calificación final" in preview(client, final_grade="")
    assert "Introduce la calificación final" in preview(client, final_grade="abc")


def test_preview_custom_mode_starts_from_standard_text(client: TestClient) -> None:
    standard = preview(client, final_grade="95", first_name="Ana")
    custom = preview(client, final_grade="95", first_name="Ana", set_mode="custom", comment="old")
    assert '<textarea id="comment" name="comment"' in custom
    assert 'name="comment_mode" value="custom"' in custom
    start = standard.index('<blockquote class="comment-preview">') + len(
        '<blockquote class="comment-preview">'
    )
    text = standard[start : standard.index("</blockquote>")]
    assert text in custom
    back = preview(
        client, final_grade="95", first_name="Ana", comment_mode="custom", set_mode="standard"
    )
    assert 'name="comment_mode" value="standard"' in back


def test_standard_comment_goes_into_the_pdf(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="95")
    assert "Ana" in pdf_text(client, ana)
    page = html_lib.unescape(client.get("/settings/comments").text)
    excellent = page.split('name="text:excellent"')[1].split(">", 1)[1].split("</textarea>")[0]
    first_sentence = excellent.replace("{nombre}", "Ana").split(".")[0]
    assert first_sentence in pdf_text(client, ana)


def test_custom_comment_overrides_standard(client: TestClient) -> None:
    ana = create_student(
        client, "Ana", final="95", comment_mode="custom", comment="Comentario propio para Ana."
    )
    assert "Comentario propio para Ana." in pdf_text(client, ana)
    page = html_lib.unescape(client.get(f"/students/{ana}?term=1").text)
    assert "Comentario propio para Ana." in page
    assert 'name="comment_mode" value="custom"' in page


def test_empty_custom_comment_falls_back_to_standard(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="95", comment_mode="custom", comment="   ")
    page = client.get(f"/students/{ana}?term=1").text
    assert 'name="comment_mode" value="standard"' in page


def test_returning_to_standard_clears_the_custom_comment(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="95", comment_mode="custom", comment="Propio.")
    save_card(client, ana, 1, name="Ana", final="95", comment_mode="standard", comment="Propio.")
    assert "Propio." not in pdf_text(client, ana)


def test_stale_warning_when_grade_moves_to_another_band(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="95", comment_mode="custom", comment="Propio.")
    # Grade moves from Excelente to Bien; the custom text is kept unchanged.
    save_card(client, ana, 1, name="Ana", final="65", comment_mode="custom", comment="Propio.")
    page = html_lib.unescape(client.get(f"/students/{ana}?term=1").text)
    assert "se escribió para la franja «Excelente»" in page
    assert "ahora corresponde a «Bien»" in page
    # Editing the text re-anchors it to the current band.
    save_card(client, ana, 1, name="Ana", final="65", comment_mode="custom", comment="Nuevo.")
    assert "se escribió para la franja" not in client.get(f"/students/{ana}?term=1").text


def test_settings_page_lists_bands_with_ranges(client: TestClient) -> None:
    page = client.get("/settings/comments").text
    for label, low, high in [("Excelente", 90, 100), ("Bien", 60, 74), ("Necesita mejorar", 0, 59)]:
        assert label in page
        assert f"{low}–{high} %" in page  # noqa: RUF001 (the page uses an en dash)
    assert page.count("Texto por defecto") == 4


def test_settings_save_changes_cards_without_custom_comment(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="95")
    bea = create_student(client, "Bea", final="95", comment_mode="custom", comment="Solo Bea.")
    response = client.post(
        "/settings/comments",
        data={"text:excellent": "¡Enhorabuena, {nombre}!"},
        follow_redirects=False,
    )
    assert response.headers["location"] == "/settings/comments?notice=comments_saved"
    assert "¡Enhorabuena, Ana!" in pdf_text(client, ana)
    assert "Solo Bea." in pdf_text(client, bea)
    assert client.get("/settings/comments").text.count("Texto por defecto") == 3


def test_settings_reset_restores_default(client: TestClient) -> None:
    client.post("/settings/comments", data={"text:good": "Texto editado {nombre}."})
    response = client.post(
        "/settings/comments",
        data={"text:good": "Texto editado {nombre}.", "reset": "good"},
        follow_redirects=False,
    )
    assert response.headers["location"] == "/settings/comments?notice=comment_reset"
    page = client.get("/settings/comments").text
    assert "Texto editado" not in page
    assert page.count("Texto por defecto") == 4


def test_new_student_form_includes_comment_block(client: TestClient) -> None:
    page = client.get("/students/new").text
    assert 'id="comment-block"' in page
    assert 'hx-get="/comment-preview"' in page
    data = card_form()
    assert "comment_mode" not in data  # posting without the block still works (no JS)
    assert client.post("/students", data=data, follow_redirects=False).status_code == 303


def test_standard_comment_uses_first_name_only(client: TestClient) -> None:
    ana = create_student(client, "Ana López García", final="95")
    text = pdf_text(client, ana)
    assert "Ana López García" in text  # ALUMNO/A line
    assert "Ana ha realizado un excelente trabajo" in text
    assert "Ana López García ha realizado" not in text
    page = html_lib.unescape(client.get(f"/students/{ana}?term=1").text)
    assert "Ana ha realizado un excelente trabajo" in page


def test_name_placeholder_mid_sentence(client: TestClient) -> None:
    """The 'Necesita mejorar' comment starts with 'A {nombre} ...'."""
    luis = create_student(client, "Luis Martín", final="40")
    assert "A Luis le está costando adaptarse" in pdf_text(client, luis)


def test_surname_placeholder(client: TestClient) -> None:
    client.post("/settings/comments", data={"text:excellent": "Bravo, {nombre} {apellidos}."})
    ana = create_student(client, "Ana López García", final="95")
    assert "Bravo, Ana López García." in pdf_text(client, ana)
    preview_html = preview(client, final_grade="95", first_name="Luis", last_name="Martín")
    assert "Bravo, Luis Martín." in preview_html
    assert "{apellidos}" in client.get("/settings/comments").text


LIMIT = 800  # config comment_max_length


def custom(text: str) -> dict[str, FormValue]:
    return card_form(comment_mode="custom", comment=text)


def test_custom_comment_over_the_limit_is_rejected(client: TestClient) -> None:
    response = client.post("/students", data=custom("a" * (LIMIT + 1)))
    assert response.status_code == 422
    assert f"no puede superar los {LIMIT} caracteres" in html_lib.unescape(response.text)
    assert "Todavía no hay alumnos" in client.get("/students").text


def test_line_breaks_count_as_one_character(client: TestClient) -> None:
    """Browsers send CRLF line breaks; each counts as one character, like the live counter."""
    paragraph = ("Muy buen trabajo este trimestre, con mucho esfuerzo y constancia. " * 2)[:88]
    text = "\r\n".join([paragraph] * 9)  # 800 characters, 808 as sent with CRLF
    assert len(text.replace("\r\n", "\n")) <= LIMIT < len(text)
    response = client.post("/students", data=custom(text), follow_redirects=False)
    assert response.status_code == 303


def test_comment_that_overflows_the_page_is_rejected(client: TestClient) -> None:
    """Within the character limit, but so many line breaks that the report needs 2 pages."""
    response = client.post("/students", data=custom("\n".join(["Bien."] * 40)))
    assert response.status_code == 422
    assert "no cabe en una página" in html_lib.unescape(response.text)
    assert "Todavía no hay alumnos" in client.get("/students").text


def test_comment_textarea_has_limit_and_counter(client: TestClient) -> None:
    block = preview(client, final_grade="80", first_name="Ana", set_mode="custom")
    assert f'maxlength="{LIMIT}"' in block
    assert 'data-counter-for="comment"' in block
    assert f"Máximo {LIMIT} caracteres." in block  # no-JS text
    page = html_lib.unescape(client.get("/settings/comments").text)
    assert page.count(f'maxlength="{LIMIT}"') == 4


def test_settings_reject_overlong_comment_and_keep_the_texts(client: TestClient) -> None:
    response = client.post(
        "/settings/comments",
        data={"text:excellent": "x" * (LIMIT + 1), "text:good": "Bien, {nombre}."},
    )
    assert response.status_code == 422
    page = html_lib.unescape(response.text)
    assert f"no puede superar los {LIMIT} caracteres" in page
    assert "Bien, {nombre}." in page  # what was typed is kept
    saved = html_lib.unescape(client.get("/settings/comments").text)
    assert "Bien, {nombre}." not in saved  # nothing was saved
