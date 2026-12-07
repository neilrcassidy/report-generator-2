"""Server-side validation of submitted forms.

Errors are returned as {field_name: error_code}. Templates turn codes into
(Spanish) messages, so no user-facing text lives in Python.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from report_generator.config import AppConfig

FormErrors = dict[str, str]

NAME_MAX_LENGTH = 100  # each of first name / last name
IMPROVE_FIELD = "improve"  # multi-value checkbox field


def clean_comment(text: str) -> str:
    """Browsers submit line breaks as CRLF; count and store them as one character."""
    return text.replace("\r\n", "\n").strip()


def comment_error(text: str, config: AppConfig) -> str | None:
    return "comment_too_long" if len(text) > config.comment_max_length else None


def rating_field(aspect: str) -> str:
    return f"rating:{aspect}"


def _text(data: Mapping[str, Any], field: str) -> str:
    value = data.get(field)
    return value.strip() if isinstance(value, str) else ""


def _parse_name_field(data: Mapping[str, Any], field: str, errors: FormErrors) -> str:
    value = " ".join(_text(data, field).split())  # collapse inner whitespace
    if not value:
        errors[field] = "required"
    elif len(value) > NAME_MAX_LENGTH:
        errors[field] = "too_long"
    return value


def parse_names(data: Mapping[str, Any], errors: FormErrors) -> tuple[str, str]:
    """(first_name, last_name), both required."""
    return (
        _parse_name_field(data, "first_name", errors),
        _parse_name_field(data, "last_name", errors),
    )


def parse_grade(data: Mapping[str, Any], field: str, errors: FormErrors) -> float:
    raw = _text(data, field).replace(",", ".")  # accept "7,5"-style decimals too
    if not raw:
        errors[field] = "required"
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        errors[field] = "invalid"
        return 0.0
    if not 0 <= value <= 100:
        errors[field] = "out_of_range"
    return value


@dataclass(frozen=True)
class CardForm:
    final_grade: float
    ratings: dict[str, str]
    custom_comment: str | None  # None = use the standard comment
    improvements: frozenset[str]


def parse_card_form(
    data: Mapping[str, Any], config: AppConfig, improvements: Iterable[str] = ()
) -> tuple[CardForm | None, FormErrors]:
    """`improvements` are the ticked values of the multi-value "improve" field."""
    errors: FormErrors = {}
    final_grade = parse_grade(data, "final_grade", errors)

    level_keys = {lvl.key for lvl in config.levels}
    ratings: dict[str, str] = {}
    for aspect in config.aspects:
        level = _text(data, rating_field(aspect.key))
        if level not in level_keys:
            errors[rating_field(aspect.key)] = "choose"
        else:
            ratings[aspect.key] = level

    comment = clean_comment(_text(data, "comment"))
    custom = comment if data.get("comment_mode") == "custom" and comment else None
    if custom is not None and (code := comment_error(custom, config)):
        errors["comment"] = code

    ticked = frozenset(improvements)
    if ticked - {a.key for a in config.improvement_areas}:
        errors[IMPROVE_FIELD] = "invalid"

    if errors:
        return None, errors
    return CardForm(final_grade, ratings, custom, ticked), errors
