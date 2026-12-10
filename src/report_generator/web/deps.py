"""FastAPI dependencies and template rendering helpers."""

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session

from report_generator import __version__
from report_generator.config import AppConfig
from report_generator.db import repository as repo

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def static_url(path: str) -> str:
    """/static/<path>?v=<stamp>: the stamp changes whenever the file does, so browsers never
    run an old script or stylesheet against a new page (StaticFiles sends no Cache-Control, so
    unversioned URLs get reused from the cache). Unchanged files stay cached."""
    try:
        stat = (STATIC_DIR / path).stat()
    except OSError:
        return f"/static/{path}"
    return f"/static/{path}?v={stat.st_mtime_ns:x}{stat.st_size:x}"


templates.env.globals["static_url"] = static_url

TERM_COOKIE = "term"
TERMS = (1, 2, 3)
THEME_COOKIE = "theme"
THEMES = ("light", "dark")
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_config(request: Request, session: Annotated[Session, Depends(get_session)]) -> AppConfig:
    """config.json with the grade ranges saved on the Comentarios page applied: the one config
    every route, template and PDF of this request uses. Kept on request.state for render()."""
    config = request.app.state.config.with_band_minimums(repo.band_minimums(session))
    request.state.config = config
    return config


def get_term(request: Request, term: Annotated[int | None, Query()] = None) -> int:
    """The selected term: ?term=N, else the remembered cookie, else the 1st term."""
    if term in TERMS:
        return term
    cookie = request.cookies.get(TERM_COOKIE, "")
    return int(cookie) if cookie.isdigit() and int(cookie) in TERMS else TERMS[0]


def get_theme(request: Request) -> str | None:
    """The theme chosen with the header switch; None = follow the system."""
    theme = request.cookies.get(THEME_COOKIE)
    return theme if theme in THEMES else None


SessionDep = Annotated[Session, Depends(get_session)]
ConfigDep = Annotated[AppConfig, Depends(get_config)]
TermDep = Annotated[int, Depends(get_term)]


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(
    request: Request, template: str, context: dict[str, Any], status_code: int = 200
) -> HTMLResponse:
    """Render a template. A "term" in the context is also remembered in a cookie."""
    config = getattr(request.state, "config", None) or request.app.state.config
    context = {"config": config, "theme": get_theme(request), "version": __version__, **context}
    context.setdefault("term", get_term(request, None))
    response = templates.TemplateResponse(request, template, context, status_code=status_code)
    response.set_cookie(TERM_COOKIE, str(context["term"]), max_age=COOKIE_MAX_AGE)
    return response
