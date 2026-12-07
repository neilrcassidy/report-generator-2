"""Standard comments settings page and the live comment preview used by card forms."""

from collections.abc import Mapping

from fastapi import APIRouter, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from report_generator.config import AppConfig
from report_generator.db import repository as repo
from report_generator.domain.grading import NAME_PLACEHOLDER, SURNAME_PLACEHOLDER
from report_generator.web.deps import ConfigDep, SessionDep, render
from report_generator.web.forms import FormErrors, clean_comment, comment_error
from report_generator.web.results import comment_block

router = APIRouter()


def _comments_page(
    request: Request,
    config: AppConfig,
    texts: Mapping[str, str],
    overrides: Mapping[str, str],
    errors: FormErrors | None = None,
) -> HTMLResponse:
    errors = errors or {}
    bands = [
        {
            "level": config.level(b.level),
            "range": config.band_range(b.level),
            "text": texts[b.level],
            "is_default": b.level not in overrides,
            "error": errors.get(b.level),
        }
        # Best band first, like the levels everywhere else.
        for b in reversed(config.comment_bands)
    ]
    context = {
        "bands": bands,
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


@router.post("/settings/comments", response_model=None)
async def save_comments(request: Request, session: SessionDep, config: ConfigDep) -> Response:
    """Save every band's text. A text equal to the default (or empty) clears the override;
    the per-band "Restablecer" button submits reset=<level> to clear just that one.
    Nothing is saved while a text is over the length limit."""
    form = await request.form()
    reset = form.get("reset")
    submitted = {
        b.level: clean_comment(str(form.get(f"text:{b.level}", ""))) for b in config.comment_bands
    }
    errors: FormErrors = {}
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
        return _comments_page(request, config, submitted, repo.comment_overrides(session), errors)
    repo.save_comment_templates(session, texts)
    notice = "comment_reset" if reset else "comments_saved"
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
