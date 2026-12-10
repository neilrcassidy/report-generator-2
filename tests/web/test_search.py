"""Filtering and sorting the students table (web/search.py)."""

import pytest

from report_generator.db.models import ReportCard, Student
from report_generator.web.search import filter_students, parse_sort


def student(name: str, grade: float | None = None) -> Student:
    first, last = name.split(" ", 1)
    s = Student(first_name=first, last_name=last)
    if grade is not None:
        s.cards = [ReportCard(student_id=0, term=1, final_grade=grade)]  # in memory only
    return s


def rank(grade: float) -> int:
    """Example bands for sorting (independent of config.json): <60, 60-74, 75-89, >=90."""
    return sum(grade >= m for m in (60, 75, 90))


CLASS = [
    student("Eva Sanz", 92),
    student("Luis Martín", 80),
    student("Marta Núñez"),  # no card this term
    student("Ana López", 95),
    student("Carla Ruiz", 60),
]


def names(sort: str) -> list[str]:
    return [s.first_name for s in filter_students(CLASS, sort=sort, level_rank=rank)]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("last", ["Ana", "Luis", "Marta", "Carla", "Eva"]),  # López, Martín, Núñez, Ruiz, Sanz
        ("-last", ["Eva", "Carla", "Marta", "Luis", "Ana"]),
        ("first", ["Ana", "Carla", "Eva", "Luis", "Marta"]),
        ("-first", ["Marta", "Luis", "Eva", "Carla", "Ana"]),
        ("-grade", ["Ana", "Eva", "Luis", "Carla", "Marta"]),
        ("grade", ["Carla", "Luis", "Eva", "Ana", "Marta"]),
        # Same level: A-Z by surname, in both directions.
        ("-level", ["Ana", "Eva", "Luis", "Carla", "Marta"]),
        ("level", ["Carla", "Luis", "Ana", "Eva", "Marta"]),
    ],
)
def test_sorts(sort: str, expected: list[str]) -> None:
    assert names(sort) == expected


def test_students_without_a_card_go_last_in_both_directions() -> None:
    assert names("grade")[-1] == names("-grade")[-1] == "Marta"
    assert names("level")[-1] == names("-level")[-1] == "Marta"


def test_equal_grades_stay_alphabetical() -> None:
    tied = [student("Zoe Ortiz", 70), student("Ana Ortiz", 70), student("Bea Abad", 70)]
    assert [s.first_name for s in filter_students(tied, sort="-grade")] == ["Bea", "Ana", "Zoe"]
    assert [s.first_name for s in filter_students(tied, sort="grade")] == ["Bea", "Ana", "Zoe"]


@pytest.mark.parametrize("bad", ["", "age", "--grade", "-", "name", "-name"])
def test_unknown_sort_is_surname_a_to_z(bad: str) -> None:
    """Includes the old "name" sort, from before the name was split into two columns."""
    assert names(bad) == names("last")
    assert parse_sort(bad) == ("last", False)


def test_first_name_ties_go_by_surname_and_accents_are_ignored() -> None:
    group = [
        student("Ana Ortiz"),
        student("Álvaro Zamora"),
        student("ana Abad"),
        student("Beto Al"),
    ]
    order = [s.full_name for s in filter_students(group, sort="first")]
    assert order == ["Álvaro Zamora", "ana Abad", "Ana Ortiz", "Beto Al"]
    surname = [s.full_name for s in filter_students(group, sort="last")]
    assert surname == ["ana Abad", "Beto Al", "Ana Ortiz", "Álvaro Zamora"]


def test_sorting_applies_after_search_and_filter() -> None:
    found = filter_students(CLASS, query="a", status="with", sort="-grade", level_rank=rank)
    assert [s.first_name for s in found] == ["Ana", "Eva", "Luis", "Carla"]
