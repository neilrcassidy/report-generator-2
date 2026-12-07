import pytest

from report_generator.domain.grading import (
    Band,
    band_for,
    band_minimums_problem,
    fill_comment,
    round_half_up,
)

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


# -- Editable ranges (Comentarios page) ------------------------------------------


@pytest.mark.parametrize("mins", [[0, 60, 75, 90], [0, 1, 2, 3], [0, 98, 99, 100]])
def test_valid_band_minimums(mins: list[int]) -> None:
    assert band_minimums_problem(mins) is None


@pytest.mark.parametrize(
    ("mins", "problem"),
    [
        ([5, 60, 75, 90], "first band must start at 0"),
        ([0, 60, 60, 90], "ascending"),  # an empty band
        ([0, 75, 60, 90], "ascending"),
        ([0, 60, 75, 101], "100 or below"),
        ([], "first band must start at 0"),
    ],
)
def test_invalid_band_minimums(mins: list[int], problem: str) -> None:
    assert problem in (band_minimums_problem(mins) or "")


def test_moved_bands_change_the_level() -> None:
    bands = [
        Band(0, "needs_improvement"),
        Band(50, "good"),
        Band(70, "very_good"),
        Band(95, "excellent"),
    ]
    assert band_for(55, bands).level == "good"
    assert band_for(92, bands).level == "very_good"
    assert band_for(94.5, bands).level == "excellent"  # rounds to 95
