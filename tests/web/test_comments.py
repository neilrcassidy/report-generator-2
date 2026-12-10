"""The card comment: standard per band, live preview, custom override and the settings page."""

import html as html_lib
import io
import re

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
    # Default ranges: Necesita mejorar 0-45, Bien 46-59, Muy bien 60-79, Excelente 80-100.
    assert "Necesita mejorar" in preview(client, final_grade="45.4", first_name="Ana")
    good = preview(client, final_grade="45.5", first_name="Ana")  # rounds to 46
    assert ">Bien<" in good
    assert "Ana" in good and "{nombre}" not in good
    assert ">Bien<" in preview(client, final_grade="59.4", first_name="Ana")
    assert "Muy bien" in preview(client, final_grade="59.5", first_name="Ana")
    assert "Muy bien" in preview(client, final_grade="79.4", first_name="Ana")
    assert "Excelente" in preview(client, final_grade="79.5", first_name="Ana")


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
    save_card(client, ana, 1, name="Ana", final="50", comment_mode="custom", comment="Propio.")
    page = html_lib.unescape(client.get(f"/students/{ana}?term=1").text)
    assert "se escribió para la franja «Excelente»" in page
    assert "ahora corresponde a «Bien»" in page
    # Editing the text re-anchors it to the current band.
    save_card(client, ana, 1, name="Ana", final="50", comment_mode="custom", comment="Nuevo.")
    assert "se escribió para la franja" not in client.get(f"/students/{ana}?term=1").text


LEVELS = ("excellent", "very_good", "good", "needs_improvement")


def button_state(tag: str) -> str:
    return "disabled" if re.search(r"\sdisabled[\s>]", tag) else "enabled"


def text_reset_buttons(html: str) -> dict[str, str]:
    """Each comment card's "Restablecer" button: level -> 'enabled' / 'disabled'."""
    return {
        level: button_state(tag)
        for tag, level in re.findall(r'(<button[^>]*data-text-reset="(\w+)"[^>]*>)', html)
    }


def page_text(html: str) -> str:
    """Visible text: tags removed, whitespace collapsed."""
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", html)).split())


def range_text(low: int, high: int) -> str:
    return f"{low} – {high} %"  # noqa: RUF001 (en dash; spans around the numbers become spaces)


def test_settings_page_lists_bands_with_ranges(client: TestClient) -> None:
    page = client.get("/settings/comments").text
    text = page_text(page)
    for label, low, high in [
        ("Excelente", 80, 100),
        ("Muy bien", 60, 79),
        ("Bien", 46, 59),
        ("Necesita mejorar", 0, 45),
    ]:
        assert label in page
        assert f"Calificación final {range_text(low, high)}" in text
    assert text_reset_buttons(page) == dict.fromkeys(LEVELS, "disabled")  # all defaults
    assert "por defecto</span>" not in page  # no badges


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
    buttons = text_reset_buttons(client.get("/settings/comments").text)
    assert buttons == {**dict.fromkeys(LEVELS, "disabled"), "excellent": "enabled"}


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
    assert text_reset_buttons(page) == dict.fromkeys(LEVELS, "disabled")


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


# -- Grade ranges ----------------------------------------------------------------------


def reset_ranges_button(html: str) -> str:
    """'enabled' / 'disabled' for the "Restablecer rangos" button, 'missing' if absent."""
    match = re.search(r"<button[^>]*data-range-reset[^>]*>", html)
    if not match:
        return "missing"
    return "disabled" if re.search(r"\sdisabled[\s>]", match.group(0)) else "enabled"


# Where Bien, Muy bien and Excelente start by default (config.json comment_bands).
DEFAULT_HANDLES = {"good": "46", "very_good": "60", "excellent": "80"}


def handles(html: str) -> dict[str, str]:
    return dict(re.findall(r'name="min:(\w+)" min="0" max="100" step="1"\s+value="(\d+)"', html))


def save_ranges(
    client: TestClient, good: object, very_good: object, excellent: object, **extra: str
):
    data = {"min:good": str(good), "min:very_good": str(very_good), "min:excellent": str(excellent)}
    return client.post("/settings/comments", data={**data, **extra}, follow_redirects=False)


def test_range_editor_shows_three_handles_and_the_save_button(client: TestClient) -> None:
    page = client.get("/settings/comments").text
    assert handles(page) == DEFAULT_HANDLES
    assert reset_ranges_button(page) == "disabled"  # always there, off at the defaults
    assert "Rangos por defecto" not in page
    assert "Guardar cambios" in page and "Guardar comentarios" not in page


def test_saved_ranges_apply_to_every_card(client: TestClient) -> None:
    ana = create_student(client, "Ana López", final="55")  # Bien, stays Bien (50-69)
    luis = create_student(client, "Luis Martín", final="92")  # Excelente -> Muy bien (70-94)
    eva = create_student(client, "Eva Sanz", final="96")  # Excelente stays
    response = save_ranges(client, 50, 70, 95)
    assert response.headers["location"] == "/settings/comments?notice=comments_saved"

    page = client.get("/settings/comments").text
    assert handles(page) == {"good": "50", "very_good": "70", "excellent": "95"}
    text = page_text(page)
    for low, high in [(95, 100), (70, 94), (50, 69), (0, 49)]:
        assert f"Calificación final {range_text(low, high)}" in text
    assert reset_ranges_button(page) == "enabled"

    # The list, the open-row preview and the PDFs all follow the new ranges.
    rows = page_text(client.get("/students", params={"term": 1, "sort": "-level"}).text)
    assert rows.index("Eva") < rows.index("Luis") < rows.index("Ana")
    assert re.search(r"Ana López 55 % Bien", rows) and re.search(r"Luis Martín 92 % Muy bien", rows)
    assert "Bien" in preview(client, final_grade="55", first_name="Ana")
    assert "Ana ha realizado un buen trabajo durante este trimestre, aunque" in pdf_text(
        client, ana
    )
    assert "Luis ha realizado un buen trabajo durante este trimestre, mostrando" in pdf_text(
        client, luis
    )
    assert "Eva ha realizado un excelente trabajo" in pdf_text(client, eva)


def test_invalid_ranges_are_rejected_and_nothing_is_saved(client: TestClient) -> None:
    for good, very_good, excellent, message in [
        (60, 46, 80, "debe empezar por encima de la anterior"),
        (46, 46, 80, "debe empezar por encima de la anterior"),  # an empty band
        (46, 60, 101, "debe empezar por encima de la anterior"),
        (0, 60, 80, "debe empezar por encima de la anterior"),  # Necesita mejorar empty
        ("", 60, 80, "números enteros"),
        ("cuarenta", 60, 80, "números enteros"),
    ]:
        response = save_ranges(
            client, good, very_good, excellent, **{"text:good": "Nuevo {nombre}."}
        )
        assert response.status_code == 422, (good, very_good, excellent)
        assert message in html_lib.unescape(response.text)
    page = client.get("/settings/comments").text
    assert handles(page) == DEFAULT_HANDLES
    assert "Nuevo {nombre}." not in html_lib.unescape(page)  # texts weren't saved either


def test_reset_ranges_restores_the_defaults(client: TestClient) -> None:
    save_ranges(client, 50, 70, 95)
    response = save_ranges(client, 50, 70, 95, reset="ranges")
    assert response.headers["location"] == "/settings/comments?notice=ranges_reset"
    page = client.get("/settings/comments").text
    assert handles(page) == DEFAULT_HANDLES
    assert reset_ranges_button(page) == "disabled"


def test_moving_ranges_flags_custom_comments_written_for_another_band(client: TestClient) -> None:
    ana = create_student(client, "Ana", final="92", comment_mode="custom", comment="Propio.")
    save_ranges(client, 46, 60, 95)  # 92 is now Muy bien
    page = html_lib.unescape(open_page(client, ana))
    assert "se escribió para la franja «Excelente»" in page
    assert "ahora corresponde a «Muy bien»" in page
    assert "Propio." in pdf_text(client, ana)  # the text itself is kept


def open_page(client: TestClient, student_id: int) -> str:
    return client.get("/students", params={"term": 1, "open": student_id}).text


def test_comments_form_warns_before_leaving_unsaved_changes(client: TestClient) -> None:
    page = client.get("/settings/comments").text
    assert "data-warn-unsaved" in page and "data-dirty" not in page
    # Shown again with errors: the values on screen aren't saved, so it starts dirty.
    rejected = save_ranges(client, 75, 60, 90)
    assert rejected.status_code == 422
    assert 'data-warn-unsaved data-dirty="true"' in rejected.text


def test_comments_page_has_no_term_tabs(client: TestClient) -> None:
    # Texts and ranges are shared by all terms, so the term tabs would do nothing here.
    page = client.get("/settings/comments").text
    assert "term-switch" not in page and "?term=" not in page
    students = client.get("/students?term=2").text
    assert "term-switch" in students
    assert 'aria-current="true">2.º trimestre' in students


def test_reset_buttons_change_the_page_only(client: TestClient) -> None:
    """With JS the reset buttons only put defaults back on screen ("Guardar cambios" stores):
    no confirm dialogs, and each card carries its default text for the script."""
    page = html_lib.unescape(client.get("/settings/comments").text)
    assert reset_ranges_button(page) == "disabled"
    assert "data-confirm" not in re.search(r"<button[^>]*data-range-reset[^>]*>", page).group(0)  # type: ignore[union-attr]
    for tag in re.findall(r"<button[^>]*data-text-reset[^>]*>", page):
        assert "data-confirm" not in tag
    default = re.search(r'<template data-default-text="good">(.*?)</template>', page, re.S)
    assert default and default.group(1).startswith("{nombre} ha realizado un buen trabajo")
    assert 'src="/static/js/defaults.js?v=' in page


def test_saved_changes_turn_the_reset_buttons_on(client: TestClient) -> None:
    save_ranges(client, 46, 60, 85, **{"text:good": "Bien, {nombre}."})
    page = client.get("/settings/comments").text
    assert reset_ranges_button(page) == "enabled"
    assert text_reset_buttons(page) == {**dict.fromkeys(LEVELS, "disabled"), "good": "enabled"}
