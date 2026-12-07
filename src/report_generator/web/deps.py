"""FastAPI dependencies and template rendering helpers."""

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session

from report_generator.config import AppConfig

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)

TERM_COOKIE = "term"
TERMS = (1, 2, 3)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_config(request: Request) -> AppConfig:
    return request.app.state.config


def get_term(request: Request, term: Annotated[int | None, Query()] = None) -> int:
    """The selected term: ?term=N, else the remembered cookie, else the 1st term."""
    if term in TERMS:
        return term
    cookie = request.cookies.get(TERM_COOKIE, "")
    return int(cookie) if cookie.isdigit() and int(cookie) in TERMS else TERMS[0]


SessionDep = Annotated[Session, Depends(get_session)]
ConfigDep = Annotated[AppConfig, Depends(get_config)]
TermDep = Annotated[int, Depends(get_term)]


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(
    request: Request, template: str, context: dict[str, Any], status_code: int = 200
) -> HTMLResponse:
    """Render a template. A "term" in the context is also remembered in a cookie."""
    context = {"config": request.app.state.config, **context}
    context.setdefault("term", get_term(request, None))
    response = templates.TemplateResponse(request, template, context, status_code=status_code)
    response.set_cookie(TERM_COOKIE, str(context["term"]), max_age=60 * 60 * 24 * 365)
    return response
