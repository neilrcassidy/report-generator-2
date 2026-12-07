"""Glue between stored report cards, config, standard comments and the PDF input."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from report_generator.config import AppConfig, Level
from report_generator.db.models import ReportCard, Student
from report_generator.domain.grading import band_for, fill_comment, round_half_up
from report_generator.pdf.report import ReportInput
from report_generator.web.forms import CardForm, FormErrors, parse_grade


def standard_comment_template(
    level_key: str, config: AppConfig, overrides: Mapping[str, str]
) -> str:
    """The band's standard comment, with {nombre}/{apellidos} still in it."""
    return overrides.get(level_key, config.band(level_key).default_comment)


def level_for_grade(grade: float, config: AppConfig) -> Level:
    return config.level(band_for(grade, config.bands).level)


def level_rank(grade: float, config: AppConfig) -> int:
    """Position of the grade's band (0 = lowest), for sorting by level."""
    return list(config.bands).index(band_for(grade, config.bands))


@dataclass(frozen=True)
class CardView:
    """A saved card as the templates and the PDF show it."""

    card: ReportCard
    final_grade: int
    final_level: Level
    comment: str  # final text, placeholders filled
    is_custom: bool
    stale_custom: bool  # custom comment written for another band than the current one
    custom_level: Level | None


def card_view(
    student: Student, card: ReportCard, config: AppConfig, overrides: Mapping[str, str]
) -> CardView:
    final_level = level_for_grade(card.final_grade, config)
    is_custom = card.comment is not None
    if card.comment is not None:
        comment = card.comment
    else:
        comment = fill_comment(
            standard_comment_template(final_level.key, config, overrides),
            student.first_name,
            student.last_name,
        )
    custom_level = (
        config.level(card.comment_level)
        if is_custom and card.comment_level in config.level_keys
        else None
    )
    return CardView(
        card=card,
        final_grade=round_half_up(card.final_grade),
        final_level=final_level,
        comment=comment,
        is_custom=is_custom,
        stale_custom=is_custom and card.comment_level not in (None, final_level.key),
        custom_level=custom_level,
    )


def report_input_for(
    student: Student, term: int, config: AppConfig, overrides: Mapping[str, str]
) -> ReportInput | None:
    card = student.card_for(term)
    if card is None:
        return None
    view = card_view(student, card, config, overrides)
    return ReportInput(
        student_name=student.full_name,
        term=term,
        final_grade=view.final_grade,
        final_level=view.final_level.key,
        ratings=card.rating_map(),
        comment=view.comment,
        improvements=frozenset(card.improvement_keys()),
    )


def report_input_for_form(
    names: tuple[str, str],
    term: int,
    form: CardForm,
    config: AppConfig,
    overrides: Mapping[str, str],
) -> ReportInput:
    """The report a submitted (valid) card form would produce, before it is saved."""
    level = level_for_grade(form.final_grade, config)
    comment = form.custom_comment
    if comment is None:
        comment = fill_comment(standard_comment_template(level.key, config, overrides), *names)
    return ReportInput(
        student_name=" ".join(names),
        term=term,
        final_grade=round_half_up(form.final_grade),
        final_level=level.key,
        ratings=form.ratings,
        comment=comment,
        improvements=form.improvements,
    )


@dataclass(frozen=True)
class CommentBlock:
    """What the comment block of a card form shows for the current form values."""

    level: Level | None  # band of the typed final grade (None while it is blank/invalid)
    standard: str  # the band's standard comment, filled in ("" without a valid grade)
    mode: str  # "standard" or "custom"
    custom_text: str  # textarea content in custom mode (pre-filled with the standard text)
    written_for: Level | None  # band a saved custom comment was written for
    stale: bool  # custom comment written for another band than the current grade's


def comment_block(
    values: Mapping[str, Any], config: AppConfig, overrides: Mapping[str, str]
) -> CommentBlock:
    grade_errors: FormErrors = {}
    grade = parse_grade(values, "final_grade", grade_errors)
    level = None if grade_errors else level_for_grade(grade, config)
    first_name = str(values.get("first_name") or "")
    last_name = str(values.get("last_name") or "")
    standard = (
        fill_comment(standard_comment_template(level.key, config, overrides), first_name, last_name)
        if level
        else ""
    )
    mode = "custom" if values.get("comment_mode") == "custom" else "standard"
    custom_text = str(values.get("comment") or "")
    written_key = str(values.get("comment_level") or "")
    written_for = config.level(written_key) if written_key in config.level_keys else None
    return CommentBlock(
        level=level,
        standard=standard,
        mode=mode,
        custom_text=custom_text if custom_text.strip() else standard,
        written_for=written_for,
        stale=(
            mode == "custom"
            and level is not None
            and written_for is not None
            and written_for.key != level.key
        ),
    )
