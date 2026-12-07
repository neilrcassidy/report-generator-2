"""Pure grading rules: rounding, comment bands and comment placeholders.

Rounding happens exactly once, here. The rounded grade is what gets displayed
and also what decides the band, so "60 %" never lands in the band below 60.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

NAME_PLACEHOLDER = "{nombre}"  # first name
SURNAME_PLACEHOLDER = "{apellidos}"  # last name(s)


@dataclass(frozen=True)
class Band:
    min_grade: int  # inclusive lower bound, on the rounded grade
    level: str  # level key, e.g. "very_good"


def round_half_up(value: float | Decimal) -> int:
    """Round to a whole percentage, .5 always up (Python's round() is banker's rounding)."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def band_for(grade: float, bands: Sequence[Band]) -> Band:
    """The band a grade falls in, judged on the rounded grade.

    `bands` must be in ascending min_grade order, the first starting at 0.
    """
    rounded = round_half_up(grade)
    chosen = bands[0]
    for band in bands:
        if rounded >= band.min_grade:
            chosen = band
    return chosen


def fill_comment(template: str, first_name: str, last_name: str = "") -> str:
    """Replace {nombre} with the first name and {apellidos} with the last name.

    Plain replace, so other braces are harmless.
    """
    return template.replace(NAME_PLACEHOLDER, first_name.strip()).replace(
        SURNAME_PLACEHOLDER, last_name.strip()
    )
