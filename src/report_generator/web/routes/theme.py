"""The Claro/Oscuro switch without JS: remember the choice and go back to the page."""

from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import RedirectResponse

from report_generator.web.deps import COOKIE_MAX_AGE, THEME_COOKIE, THEMES

router = APIRouter()


def _local(path: str) -> str:
    """Only go back to a page of this app ("/..."), never to another site ("//host", "https:")."""
    return (
        path
        if path.startswith("/") and not path.startswith("//") and "\\" not in path
        else "/students"
    )


@router.get("/theme")
def set_theme(
    mode: str = "", next_url: Annotated[str, Query(alias="next")] = "/students"
) -> RedirectResponse:
    response = RedirectResponse(_local(next_url), status_code=status.HTTP_303_SEE_OTHER)
    if mode in THEMES:
        response.set_cookie(THEME_COOKIE, mode, max_age=COOKIE_MAX_AGE, samesite="lax")
    return response
