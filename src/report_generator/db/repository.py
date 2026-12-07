"""Database access functions used by the web layer."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy.orm import QueryableAttribute, selectinload
from sqlmodel import Session, col, select

from report_generator.db.models import (
    AspectRating,
    BandMinimum,
    CommentTemplate,
    ImprovementMark,
    ReportCard,
    Student,
)

# Class lists are sorted by surname, then first name.
_BY_NAME = (col(Student.last_name), col(Student.first_name), col(Student.id))


def _rel(attr: object) -> QueryableAttribute[Any]:
    """SQLModel types relationships as plain lists; SQLAlchemy loaders need the attribute."""
    return cast(QueryableAttribute[Any], attr)


def _students_query():
    cards = selectinload(_rel(Student.cards))
    return select(Student).options(
        cards.selectinload(_rel(ReportCard.ratings)),
        cards.selectinload(_rel(ReportCard.improvements)),
    )


# -- Students -----------------------------------------------------------------


def list_students(session: Session) -> Sequence[Student]:
    return session.exec(_students_query().order_by(*_BY_NAME)).all()


def get_students(session: Session, ids: Iterable[int]) -> Sequence[Student]:
    """Students with the given ids (unknown ids are ignored), ordered by surname."""
    stmt = _students_query().where(col(Student.id).in_(set(ids))).order_by(*_BY_NAME)
    return session.exec(stmt).all()


def get_student(session: Session, student_id: int) -> Student | None:
    return session.exec(_students_query().where(Student.id == student_id)).first()


def create_student(session: Session, first_name: str, last_name: str) -> Student:
    student = Student(first_name=first_name, last_name=last_name)
    session.add(student)
    session.flush()
    return student


def rename_student(session: Session, student: Student, first_name: str, last_name: str) -> None:
    student.first_name = first_name
    student.last_name = last_name
    session.add(student)


def delete_student(session: Session, student: Student) -> None:
    session.delete(student)
    session.commit()


def delete_students(session: Session, ids: Iterable[int]) -> int:
    students = get_students(session, ids)
    for student in students:
        session.delete(student)
    session.commit()
    return len(students)


# -- Report cards -------------------------------------------------------------


@dataclass(frozen=True)
class CardData:
    final_grade: float
    ratings: Mapping[str, str]  # aspect key -> level key
    comment: str | None  # None = standard comment
    comment_level: str | None
    improvements: frozenset[str] = frozenset()  # ticked "aspectos a seguir mejorando"


def save_card(session: Session, student: Student, term: int, data: CardData) -> ReportCard:
    """Create or update the student's card for a term (the caller commits)."""
    assert student.id is not None
    card = student.card_for(term)
    if card is None:
        card = ReportCard(
            student_id=student.id,
            term=term,
            final_grade=data.final_grade,
        )
        student.cards.append(card)
    card.final_grade = data.final_grade
    card.comment = data.comment
    card.comment_level = data.comment_level
    card.updated_at = datetime.now(UTC)
    existing = {r.aspect: r for r in card.ratings}
    for aspect, level in data.ratings.items():
        if aspect in existing:
            existing[aspect].level = level
        else:
            card.ratings.append(AspectRating(aspect=aspect, level=level))
    for aspect, rating in existing.items():
        if aspect not in data.ratings:
            card.ratings.remove(rating)
            session.delete(rating)
    ticked = {m.area: m for m in card.improvements}
    for area in data.improvements - ticked.keys():
        card.improvements.append(ImprovementMark(area=area))
    for area, mark in ticked.items():
        if area not in data.improvements:
            card.improvements.remove(mark)
            session.delete(mark)
    session.add(card)
    return card


def delete_card(session: Session, student: Student, term: int) -> bool:
    card = student.card_for(term)
    if card is None:
        return False
    student.cards.remove(card)
    session.delete(card)
    session.commit()
    return True


# -- Standard comments --------------------------------------------------------


def comment_overrides(session: Session) -> dict[str, str]:
    """Edited standard comments by level key (levels missing here use config defaults)."""
    return {t.level: t.text for t in session.exec(select(CommentTemplate)).all()}


def save_comment_templates(
    session: Session, texts: Mapping[str, str | None], *, commit: bool = True
) -> None:
    """Store each level's text; None removes the override (back to the config default)."""
    for level, text in texts.items():
        row = session.get(CommentTemplate, level)
        if text is None:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(CommentTemplate(level=level, text=text))
        else:
            row.text = text
            row.updated_at = datetime.now(UTC)
            session.add(row)
    if commit:
        session.commit()


# -- Grade ranges -------------------------------------------------------------


def band_minimums(session: Session) -> dict[str, int]:
    """Edited range starts by level key (levels missing here use config defaults)."""
    return {b.level: b.min_grade for b in session.exec(select(BandMinimum)).all()}


def save_band_minimums(
    session: Session, minimums: Mapping[str, int | None], *, commit: bool = True
) -> None:
    """Store each level's range start; None removes the override (back to the config default)."""
    for level, min_grade in minimums.items():
        row = session.get(BandMinimum, level)
        if min_grade is None:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(BandMinimum(level=level, min_grade=min_grade))
        else:
            row.min_grade = min_grade
            row.updated_at = datetime.now(UTC)
            session.add(row)
    if commit:
        session.commit()
