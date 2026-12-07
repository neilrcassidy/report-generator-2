import io
import zipfile
from dataclasses import replace

import pytest
from pypdf import PdfReader
from reportlab.lib import colors

from report_generator.config import AppConfig, load_config
from report_generator.pdf.flowables import (  # pyright: ignore[reportPrivateUsage]
    _readable_text_color,
)
from report_generator.pdf.report import (
    ReportInput,
    filled_segments,
    fits_on_one_page,
    render_report,
    render_zip,
    report_filename,
)
from report_generator.settings import PROJECT_ROOT


@pytest.fixture(scope="module")
def config() -> AppConfig:
    return load_config(PROJECT_ROOT / "config" / "config.json")


def make_report(name: str = "Ana López & Co", term: int = 1, comment: str = "") -> ReportInput:
    return ReportInput(
        student_name=name,
        term=term,
        final_grade=82,
        final_level="very_good",
        ratings={
            "behaviour": "excellent",
            "participation": "very_good",
            "effort": "good",
            "english_use": "needs_improvement",
        },
        comment=comment or "Ana ha tenido un muy buen trimestre.\nSigue así <3",
        improvements=frozenset({"grammar", "home_review"}),
    )


def pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages)


def flat(text: str) -> str:
    return " ".join(text.split())


def test_renders_single_page_with_card_data(config: AppConfig) -> None:
    data = render_report(make_report(), config)
    assert data.startswith(b"%PDF")
    assert len(PdfReader(io.BytesIO(data)).pages) == 1
    text = flat(pdf_text(data))
    # Name with "&" and comment with "<" must be escaped for ReportLab markup.
    assert "Ana López & Co" in text
    assert "Sigue así <3" in text
    for expected in ["82 %", "Ana ha tenido un muy buen trimestre."]:
        assert expected in text


def test_aspects_levels_and_labels_from_config(config: AppConfig) -> None:
    text = flat(pdf_text(render_report(make_report(), config)))
    for aspect in config.aspects:
        assert aspect.label in text
    for level in config.levels:
        assert level.label in text
    labels = config.texts.labels
    for label in [labels.student, labels.global_assessment, labels.final_grade]:
        assert label in text
    assert labels.comment in text


@pytest.mark.parametrize(
    ("term", "heading"),
    [
        (1, "Evaluación del primer trimestre"),
        (2, "Evaluación del segundo trimestre"),
        (3, "Evaluación del tercer trimestre"),
    ],
)
def test_heading_names_the_term(config: AppConfig, term: int, heading: str) -> None:
    assert heading in pdf_text(render_report(make_report(term=term), config))


def test_contacts_in_footer_and_doubt_text(config: AppConfig) -> None:
    text = pdf_text(render_report(make_report(), config))
    assert config.contacts.email in text
    assert config.contacts.website in text
    assert "+34 639 209 234" in text


def test_report_filename_has_term_and_strips_unsafe_characters() -> None:
    assert (
        report_filename('Ana: "López"/B1?', "primer trimestre")
        == "Ana LópezB1 - primer trimestre.pdf"
    )
    assert report_filename("..", "segundo trimestre") == "informe - segundo trimestre.pdf"


def test_zip_contains_one_pdf_per_card_with_unique_names(config: AppConfig) -> None:
    reports = [make_report(name="Ana"), make_report(name="Ana"), make_report(name="Luis")]
    with zipfile.ZipFile(io.BytesIO(render_zip(reports, config))) as zf:
        names = zf.namelist()
        assert names == [
            "Ana - primer trimestre.pdf",
            "Ana - primer trimestre (2).pdf",
            "Luis - primer trimestre.pdf",
        ]
        assert all(zf.read(n).startswith(b"%PDF") for n in names)


def test_improvement_areas_section_lists_every_area(config: AppConfig) -> None:
    text = flat(pdf_text(render_report(make_report(), config)))
    assert config.texts.labels.improvement_areas in text
    for area in config.improvement_areas:
        assert area.label in text


def test_renders_with_no_and_all_improvements_ticked(config: AppConfig) -> None:
    for ticked in (frozenset(), frozenset(a.key for a in config.improvement_areas)):
        report = replace(make_report(), improvements=ticked)
        assert len(PdfReader(io.BytesIO(render_report(report, config))).pages) == 1


def test_light_level_colours_get_black_text(config: AppConfig) -> None:
    for key in ("very_good", "good"):  # lime, yellow
        assert _readable_text_color(colors.HexColor(config.level_color(key))) == colors.black
    for key in ("excellent", "needs_improvement"):  # deep green, red
        assert _readable_text_color(colors.HexColor(config.level_color(key))) == colors.white


def test_sections_in_order(config: AppConfig) -> None:
    text = flat(pdf_text(render_report(make_report(), config)))
    labels = config.texts.labels
    order = [
        labels.student,
        labels.final_grade,
        labels.global_assessment,
        labels.improvement_areas,
        labels.comment,
    ]
    positions = [text.index(label) for label in order]
    assert positions == sorted(positions)


@pytest.mark.parametrize(
    ("level", "filled"),
    [("excellent", 4), ("very_good", 3), ("good", 2), ("needs_improvement", 1), ("nope", 0)],
)
def test_filled_segments(config: AppConfig, level: str, filled: int) -> None:
    assert filled_segments(level, config.levels) == filled


@pytest.mark.parametrize("final", [0, 60, 100])
def test_ring_extremes_render_on_one_page(config: AppConfig, final: int) -> None:
    report = replace(make_report(), final_grade=final)
    data = render_report(report, config)
    assert len(PdfReader(io.BytesIO(data)).pages) == 1
    assert f"{final} %" in flat(pdf_text(data))


def comment_of_length(config: AppConfig, length: int) -> str:
    """Real comment text (the standard ones, repeated), cut to `length` characters."""
    text = " ".join(b.default_comment.replace("{nombre}", "Ana") for b in config.comment_bands)
    return (text * 4)[:length].strip()


def test_comment_at_the_length_limit_fits_one_page(config: AppConfig) -> None:
    """The form's character limit is chosen so a comment that long fits, with a long name
    and the contact sentence. If the layout grows, lower comment_max_length."""
    comment = comment_of_length(config, config.comment_max_length)
    name = "Maximiliano Alejandro Fernández de la Torre Rodríguez"
    report = replace(make_report(name=name), comment=comment)
    assert fits_on_one_page(report, config)
    text = pdf_text(render_report(report, config))
    assert "+34 639 209 234" in text  # the contact sentence after the comment


def test_many_line_breaks_do_not_fit(config: AppConfig) -> None:
    report = replace(make_report(), comment="\n".join(["Bien."] * 40))
    assert not fits_on_one_page(report, config)


@pytest.mark.parametrize("length", [1000, 1200])
def test_overlong_comment_is_set_smaller_to_stay_on_one_page(
    config: AppConfig, length: int
) -> None:
    """Safety net for comments that slipped past the form check (e.g. a standard comment
    edited later): the report never spills onto a second page."""
    report = replace(make_report(), comment=comment_of_length(config, length))
    assert not fits_on_one_page(report, config)
    data = render_report(report, config)
    assert len(PdfReader(io.BytesIO(data)).pages) == 1
    assert "+34 639 209 234" in pdf_text(data)
