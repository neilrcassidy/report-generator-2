"""Pure grading rules: rounding, comment bands and comment placeholders.

Rounding happens exactly once, here. The rounded grade is what gets displayed
and also what decides the band, so "60 %" never lands in the band below 60.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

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


def band_minimums_problem(minimums: Sequence[int]) -> str | None:
    """Why these band minimums (lowest band first) can't be used, or None if they can.

    The first band starts at 0, each next one starts higher (so every band holds at least one
    whole percentage), and none starts above 100.
    """
    if not minimums or minimums[0] != 0:
        return "the first band must start at 0"
    if any(a >= b for a, b in pairwise(minimums)):
        return "bands must start in strictly ascending order"
    if minimums[-1] > 100:
        return "bands must start at 100 or below"
    return None


def fill_comment(template: str, first_name: str, last_name: str = "") -> str:
    """Replace {nombre} with the first name and {apellidos} with the last name.

    Plain replace, so other braces are harmless.
    """
    return template.replace(NAME_PLACEHOLDER, first_name.strip()).replace(
        SURNAME_PLACEHOLDER, last_name.strip()
    )
