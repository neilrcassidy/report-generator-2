import pytest

from report_generator.domain.grading import Band, band_for, fill_comment, round_half_up

BANDS = [
    Band(0, "needs_improvement"),
    Band(60, "good"),
    Band(75, "very_good"),
    Band(90, "excellent"),
]


@pytest.mark.parametrize(
    ("value", "expected"),
    [(79.4, 79), (79.5, 80), (80.5, 81), (0, 0), (100, 100), (64.49, 64)],
)
def test_round_half_up_always_rounds_point_five_up(value: float, expected: int) -> None:
    # Python's round(80.5) == 80 (banker's rounding); we never want that.
    assert round_half_up(value) == expected


@pytest.mark.parametrize(
    ("grade", "level"),
    [
        (0, "needs_improvement"),
        (59.4, "needs_improvement"),
        (59.5, "good"),  # rounds to 60: the displayed value decides the band
        (60, "good"),
        (74, "good"),
        (74.5, "very_good"),
        (75, "very_good"),
        (89, "very_good"),
        (89.5, "excellent"),
        (90, "excellent"),
        (100, "excellent"),
    ],
)
def test_band_boundaries_use_the_rounded_grade(grade: float, level: str) -> None:
    assert band_for(grade, BANDS).level == level


def test_fill_comment_replaces_every_placeholder() -> None:
    template = "{nombre} ha trabajado bien. ¡Bien hecho, {nombre}!"
    assert fill_comment(template, " Ana ", "López") == "Ana ha trabajado bien. ¡Bien hecho, Ana!"


def test_fill_comment_surname_placeholder() -> None:
    template = "{nombre} {apellidos} ha mejorado."
    assert fill_comment(template, "Ana", " López García ") == "Ana López García ha mejorado."


def test_fill_comment_ignores_other_braces() -> None:
    assert fill_comment("Nota {final} {nombre}", "Luis") == "Nota {final} Luis"
