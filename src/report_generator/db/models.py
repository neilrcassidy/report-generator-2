"""SQLModel tables. Only entered data is stored; bands and colours are always derived.

(No `from __future__ import annotations` here: SQLModel relationships need real types.)
"""

from datetime import UTC, datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


def _now() -> datetime:
    return datetime.now(UTC)


class Student(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    first_name: str = Field(index=True)
    last_name: str = Field(index=True)
    created_at: datetime = Field(default_factory=_now)

    cards: list["ReportCard"] = Relationship(back_populates="student", cascade_delete=True)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def card_for(self, term: int) -> "ReportCard | None":
        return next((c for c in self.cards if c.term == term), None)


class ReportCard(SQLModel, table=True):
    """One student's report card for one term (1-3)."""

    __table_args__ = (UniqueConstraint("student_id", "term"),)

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="student.id", ondelete="CASCADE", index=True)
    term: int = Field(ge=1, le=3)
    final_grade: float = Field(ge=0, le=100)
    # None = use the standard comment for the final grade's band (live from settings).
    comment: str | None = None
    # The band a custom comment was written for, to warn if the grade later moves band.
    comment_level: str | None = None
    updated_at: datetime = Field(default_factory=_now)

    student: Student = Relationship(back_populates="cards")
    ratings: list["AspectRating"] = Relationship(back_populates="card", cascade_delete=True)
    improvements: list["ImprovementMark"] = Relationship(back_populates="card", cascade_delete=True)

    def rating_map(self) -> dict[str, str]:
        return {r.aspect: r.level for r in self.ratings}

    def improvement_keys(self) -> set[str]:
        return {m.area for m in self.improvements}


class AspectRating(SQLModel, table=True):
    """Valoración global: one level (e.g. "very_good") per aspect (e.g. "effort")."""

    __table_args__ = (UniqueConstraint("card_id", "aspect"),)

    id: int | None = Field(default=None, primary_key=True)
    # Optional only so ratings can be built before the card has an id; the column is NOT NULL.
    card_id: int | None = Field(
        default=None, foreign_key="reportcard.id", ondelete="CASCADE", index=True, nullable=False
    )
    aspect: str
    level: str

    card: ReportCard = Relationship(back_populates="ratings")


class ImprovementMark(SQLModel, table=True):
    """A ticked box under "Aspectos a seguir mejorando" (e.g. area "grammar")."""

    __table_args__ = (UniqueConstraint("card_id", "area"),)

    id: int | None = Field(default=None, primary_key=True)
    card_id: int | None = Field(
        default=None, foreign_key="reportcard.id", ondelete="CASCADE", index=True, nullable=False
    )
    area: str

    card: ReportCard = Relationship(back_populates="improvements")


class BandMinimum(SQLModel, table=True):
    """Edited start of a level's grade range (Comentarios page). No row = the config's min_grade."""

    level: str = Field(primary_key=True)
    min_grade: int = Field(ge=0, le=100)
    updated_at: datetime = Field(default_factory=_now)


class CommentTemplate(SQLModel, table=True):
    """Edited standard comment for a band. No row = the config's default_comment."""

    level: str = Field(primary_key=True)
    text: str
    updated_at: datetime = Field(default_factory=_now)
