"""Comentarios page (grade ranges and standard comments) and the live comment preview used by
card forms."""

from collections.abc import Mapping

from fastapi import APIRouter, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from report_generator.config import AppConfig
from report_generator.db import repository as repo
from report_generator.domain.grading import (
    NAME_PLACEHOLDER,
    SURNAME_PLACEHOLDER,
    band_minimums_problem,
)
from report_generator.web.deps import ConfigDep, SessionDep, render
from report_generator.web.forms import FormErrors, clean_comment, comment_error
from report_generator.web.results import comment_block

router = APIRouter()


RANGES_ERROR = "ranges"  # FormErrors key for the range editor


def _ranges(minimums: list[int]) -> list[tuple[int, int]]:
    """Inclusive whole-number range of each band, lowest first: [0, 60, 75, 90] -> (0, 59)..."""
    ends = [m - 1 for m in minimums[1:]] + [100]
    return list(zip(minimums, ends, strict=True))


def _comments_page(
    request: Request,
    config: AppConfig,
    texts: Mapping[str, str],
    overrides: Mapping[str, str],
    errors: FormErrors | None = None,
    minimums: list[int] | None = None,
) -> HTMLResponse:
    """`minimums` (lowest band first) are what the range editor shows: the saved ones, or the
    ones just posted when they need fixing."""
    errors = errors or {}
    defaults: AppConfig = request.app.state.config
    minimums = minimums or [b.min_grade for b in config.comment_bands]
    ranges = dict(zip((b.level for b in config.comment_bands), _ranges(minimums), strict=True))
    # The range editor: worst band left, like the 0-100 bar.
    editor = [
        {
            "level": config.level(b.level),
            "range": ranges[b.level],
            "handle": i > 0,
            "default": default.min_grade,
        }
        for i, (b, default) in enumerate(
            zip(config.comment_bands, defaults.comment_bands, strict=True)
        )
    ]
    bands = [
        {
            "level": config.level(b.level),
            "range": ranges[b.level],
            "text": texts[b.level],
            "default_text": b.default_comment.strip(),
            # The box shows the default text (its "Restablecer" has nothing to do).
            "text_is_default": clean_comment(texts[b.level]) == b.default_comment.strip(),
            "is_default": b.level not in overrides,  # nothing saved for this band
            "error": errors.get(b.level),
        }
        # Best band first, like the levels everywhere else.
        for b in reversed(config.comment_bands)
    ]
    context = {
        "bands": bands,
        "editor": editor,
        "ranges_default": minimums == [b.min_grade for b in defaults.comment_bands],
        "range_error": errors.get(RANGES_ERROR),
        "has_errors": bool(errors),
        "placeholder": NAME_PLACEHOLDER,
        "surname_placeholder": SURNAME_PLACEHOLDER,
    }
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    return render(request, "settings/comments.html", context, status_code=code)


@router.get("/settings/comments", response_class=HTMLResponse)
def comments_page(request: Request, session: SessionDep, config: ConfigDep) -> HTMLResponse:
    overrides = repo.comment_overrides(session)
    texts = {b.level: overrides.get(b.level, b.default_comment) for b in config.comment_bands}
    return _comments_page(request, config, texts, overrides)


def _posted_minimums(
    form: Mapping[str, object], config: AppConfig, errors: FormErrors
) -> list[int]:
    """Range starts from the editor's handles (min:<level>, every band but the first, which
    always starts at 0). A missing handle keeps the current start; an unreadable one keeps it
    too, but sets an error."""
    minimums = [0]
    for band in config.comment_bands[1:]:
        field = f"min:{band.level}"
        raw = str(form.get(field, "")).strip()
        if field not in form:
            minimums.append(band.min_grade)
        elif raw.isdigit():
            minimums.append(int(raw))
        else:
            minimums.append(band.min_grade)
            errors[RANGES_ERROR] = "range_invalid"
    if RANGES_ERROR not in errors and band_minimums_problem(minimums):
        errors[RANGES_ERROR] = "range_order"
    return minimums


@router.post("/settings/comments", response_model=None)
async def save_comments(request: Request, session: SessionDep, config: ConfigDep) -> Response:
    """Save the grade ranges and every band's text, together.

    A text equal to the default (or empty) clears the override; the per-band "Restablecer"
    button submits reset=<level> to clear just that one, and "Restablecer rangos" submits
    reset=ranges. Nothing is saved while a range or a text needs fixing.
    """
    form = await request.form()
    reset = form.get("reset")
    defaults: AppConfig = request.app.state.config
    submitted = {
        b.level: clean_comment(str(form.get(f"text:{b.level}", ""))) for b in config.comment_bands
    }
    errors: FormErrors = {}
    if reset == "ranges":
        minimums = [b.min_grade for b in defaults.comment_bands]
    else:
        minimums = _posted_minimums(form, config, errors)
    texts: dict[str, str | None] = {}
    for band in config.comment_bands:
        text = submitted[band.level]
        if reset == band.level or not text or text == band.default_comment.strip():
            texts[band.level] = None
        elif code := comment_error(text, config):
            errors[band.level] = code
        else:
            texts[band.level] = text
    if errors:
        overrides = repo.comment_overrides(session)
        return _comments_page(request, config, submitted, overrides, errors, minimums)
    # A start equal to config.json's is stored as "no override".
    repo.save_band_minimums(
        session,
        {
            b.level: None if start == b.min_grade else start
            for b, start in zip(defaults.comment_bands, minimums, strict=True)
        },
        commit=False,
    )
    repo.save_comment_templates(session, texts)  # commits both
    notice = {"ranges": "ranges_reset", None: "comments_saved"}.get(
        str(reset) if reset else None, "comment_reset"
    )
    return RedirectResponse(
        f"/settings/comments?notice={notice}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/comment-preview", response_class=HTMLResponse)
def comment_preview(request: Request, session: SessionDep, config: ConfigDep) -> HTMLResponse:
    """Re-render a card form's comment block from its current values (HTMX).

    `set_mode` switches between the standard comment and a custom one.
    """
    values = dict(request.query_params)
    if values.get("set_mode") in ("standard", "custom"):
        values["comment_mode"] = values["set_mode"]
        if values["set_mode"] == "custom":
            values["comment"] = ""  # start the custom text from the standard one
            values["comment_level"] = ""
    block = comment_block(values, config, repo.comment_overrides(session))
    return render(request, "students/_comment.html", {"comment": block, "errors": {}})
