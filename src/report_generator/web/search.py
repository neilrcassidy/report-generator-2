"""Student list filtering and ordering (accent- and case-insensitive)."""

import unicodedata
from collections.abc import Callable, Iterable

from report_generator.db.models import Student

# Sortable columns. A leading "-" sorts descending: "-grade" puts the highest grade first.
SORT_KEYS = ("last", "first", "grade", "level")
DEFAULT_SORT = "last"  # the class list: surname, then first name


def fold(text: str) -> str:
    """'López' -> 'lopez', so searches and sorting ignore accents and case."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def parse_sort(raw: str) -> tuple[str, bool]:
    """'-grade' -> ('grade', True). Anything unknown sorts by surname, A-Z."""
    key = raw.removeprefix("-")
    if key not in SORT_KEYS:
        return DEFAULT_SORT, False
    return key, raw.startswith("-")


def filter_students(
    students: Iterable[Student],
    query: str = "",
    term: int = 1,
    status: str = "",
    sort: str = DEFAULT_SORT,
    level_rank: Callable[[float], int] | None = None,
) -> list[Student]:
    """Name search plus card status for the term (status "with" / "without" / "" for all),
    in the order `sort` asks for.

    `level_rank` maps a grade to its band's position (higher = better level); without it,
    sorting by level falls back to the grade itself.
    """
    words = fold(query).split()

    def keep(s: Student) -> bool:
        # Every typed word must appear in the name, in any order: "lopez ana" finds Ana López.
        name = fold(s.full_name)
        if not all(w in name for w in words):
            return False
        has_card = s.card_for(term) is not None
        return not (status == "with" and not has_card) and not (status == "without" and has_card)

    key, descending = parse_sort(sort)
    if key == "first":
        by_first = sorted(
            filter(keep, students),
            key=lambda s: (fold(s.first_name), fold(s.last_name), s.id or 0),
        )
        return by_first[::-1] if descending else by_first

    # Class-list order: surname, then first name. Grade and level break ties with it.
    by_name = sorted(
        filter(keep, students),
        key=lambda s: (fold(s.last_name), fold(s.first_name), s.id or 0),
    )
    if key == "last":
        return by_name[::-1] if descending else by_name

    def grade(s: Student) -> float:
        card = s.card_for(term)
        assert card is not None
        return card.final_grade

    with_card = [s for s in by_name if s.card_for(term) is not None]
    without = [s for s in by_name if s.card_for(term) is None]
    # Python's sort is stable, also with reverse=True: equal ranks stay A-Z.
    if key == "level" and level_rank is not None:
        with_card.sort(key=lambda s: level_rank(grade(s)), reverse=descending)
    else:
        with_card.sort(key=grade, reverse=descending)
    # Students without a card this term have nothing to sort by: always last.
    return with_card + without
