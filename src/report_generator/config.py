"""Loading and validation of config/config.json."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from report_generator.domain.grading import Band, band_minimums_problem

HexColor = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
NonEmpty = Annotated[str, Field(min_length=1)]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Colors(_Model):
    green_dark: HexColor  # brand
    green_light: HexColor
    green_deep: HexColor
    lime: HexColor
    yellow: HexColor
    red: HexColor
    black: HexColor


class Term(_Model):
    name: NonEmpty  # fills {term} in the heading: "primer"
    label: NonEmpty  # shown in the app: "1.º trimestre"
    file_label: NonEmpty  # plain text for download file names: "primer trimestre"


class Level(_Model):
    key: NonEmpty
    label: NonEmpty
    color: str  # a key of `colors`


class Aspect(_Model):
    key: NonEmpty
    label: NonEmpty


class ImprovementArea(_Model):
    key: NonEmpty
    label: NonEmpty


class CommentBand(_Model):
    level: str
    min_grade: Annotated[int, Field(ge=0, le=100)]
    default_comment: str


class Labels(_Model):
    student: str
    global_assessment: str
    final_grade: str
    improvement_areas: str
    comment: str


class Texts(_Model):
    title: str
    heading: str  # "Evaluación del {term} trimestre"
    doubt_text: str = ""
    labels: Labels
    # Packaged app's console window (__main__.py): {url} is the app's address.
    console_running: str
    console_error_wait: str


class Phone(_Model):
    landline: str | None = None
    mobile: str | None = None


class Contacts(_Model):
    phone: Phone
    email: str
    website: str


def _unique(keys: list[str], what: str) -> None:
    duplicates = sorted({k for k in keys if keys.count(k) > 1})
    if duplicates:
        raise ValueError(f"duplicate {what}: {', '.join(duplicates)}")


class AppConfig(_Model):
    colors: Colors
    terms: Annotated[list[Term], Field(min_length=3, max_length=3)]
    levels: Annotated[list[Level], Field(min_length=1)]  # best first
    aspects: Annotated[list[Aspect], Field(min_length=1)]
    improvement_areas: Annotated[list[ImprovementArea], Field(min_length=1)]
    comment_bands: Annotated[list[CommentBand], Field(min_length=1)]
    # Longest comment (custom or standard) the forms accept, so the report stays on one page.
    comment_max_length: Annotated[int, Field(gt=0)]
    texts: Texts
    contacts: Contacts

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        level_keys = [lvl.key for lvl in self.levels]
        _unique(level_keys, "level keys")
        _unique([a.key for a in self.aspects], "aspect keys")
        _unique([a.key for a in self.improvement_areas], "improvement area keys")
        for level in self.levels:
            if level.color not in Colors.model_fields:
                raise ValueError(f"level {level.key!r} uses unknown colour {level.color!r}")

        band_levels = [b.level for b in self.comment_bands]
        _unique(band_levels, "comment band levels")
        unknown = sorted(set(band_levels) - set(level_keys))
        if unknown:
            raise ValueError(f"comment bands use unknown levels: {', '.join(unknown)}")
        problem = band_minimums_problem([b.min_grade for b in self.comment_bands])
        if problem:
            raise ValueError(f"comment_bands min_grade: {problem}")
        too_long = [
            b.level for b in self.comment_bands if len(b.default_comment) > self.comment_max_length
        ]
        if too_long:
            raise ValueError(
                f"default comments longer than comment_max_length: {', '.join(too_long)}"
            )
        return self

    # -- lookups ---------------------------------------------------------------

    def with_band_minimums(self, minimums: Mapping[str, int]) -> Self:
        """This config with some bands starting elsewhere (ranges edited on the Comentarios page).
        Callers validate first, with domain.grading.band_minimums_problem."""
        if not minimums:
            return self
        bands = [
            b.model_copy(update={"min_grade": minimums[b.level]}) if b.level in minimums else b
            for b in self.comment_bands
        ]
        return self.model_copy(update={"comment_bands": bands})

    @property
    def bands(self) -> list[Band]:
        return [Band(b.min_grade, b.level) for b in self.comment_bands]

    @property
    def level_keys(self) -> set[str]:
        return {lvl.key for lvl in self.levels}

    def level(self, key: str) -> Level:
        return next(lvl for lvl in self.levels if lvl.key == key)

    def level_color(self, key: str) -> str:
        return getattr(self.colors, self.level(key).color)

    def band(self, level_key: str) -> CommentBand:
        return next(b for b in self.comment_bands if b.level == level_key)

    def band_range(self, level_key: str) -> tuple[int, int]:
        """Inclusive whole-number range of a band, e.g. (60, 74)."""
        mins = [b.min_grade for b in self.comment_bands]
        i = next(i for i, b in enumerate(self.comment_bands) if b.level == level_key)
        return mins[i], (mins[i + 1] - 1 if i + 1 < len(mins) else 100)

    def term(self, number: int) -> Term:
        return self.terms[number - 1]

    def heading(self, term_number: int) -> str:
        return self.texts.heading.replace("{term}", self.term(term_number).name)


class ConfigError(Exception):
    """config.json is missing or invalid. str() is a short message, ready to print
    (terminal output for whoever edits the file, so in English like the code)."""

    def __init__(self, path: Path, problems: list[str]) -> None:
        self.path = path
        self.problems = problems
        lines = [f"Error in {path}:", *(f"  - {p}" for p in problems)]
        super().__init__("\n".join(lines))


def _location(loc: tuple[int | str, ...]) -> str:
    """('comment_bands', 2, 'min_grade') -> 'comment_bands[2].min_grade'."""
    text = ""
    for part in loc:
        text += f"[{part}]" if isinstance(part, int) else f".{part}" if text else str(part)
    return text


def _problems(error: ValidationError) -> list[str]:
    problems = []
    for e in error.errors():
        message = e["msg"].removeprefix("Value error, ")
        where = _location(e["loc"])
        problems.append(f"{where}: {message}" if where else message)
    return problems


def load_config(path: Path) -> AppConfig:
    """Raises ConfigError with a readable message when the file is missing or invalid."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ConfigError(path, ["file not found"]) from e
    except json.JSONDecodeError as e:
        raise ConfigError(
            path, [f"invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}"]
        ) from e
    try:
        return AppConfig.model_validate(raw)
    except ValidationError as e:
        raise ConfigError(path, _problems(e)) from e
