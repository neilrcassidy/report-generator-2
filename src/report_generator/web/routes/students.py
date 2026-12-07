"""Students and their term report cards: one table whose rows open to edit the card.

At most one row is open (a student's card for the selected term, or a blank "new student"
row). Opening, closing and saving all re-render the rows (`students/_rows.html`) with the
open row in the `open` query parameter, so it also works as plain links and forms without JS.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from report_generator.config import AppConfig
from report_generator.db import repository as repo
from report_generator.db.models import ReportCard, Student
from report_generator.domain.grading import band_for
from report_generator.pdf.report import fits_on_one_page
from report_generator.web.deps import TERMS, ConfigDep, SessionDep, TermDep, is_htmx, render
from report_generator.web.forms import (
    IMPROVE_FIELD,
    CardForm,
    FormErrors,
    parse_card_form,
    parse_names,
)
from report_generator.web.results import (
    card_view,
    comment_block,
    level_rank,
    report_input_for_form,
)
from report_generator.web.search import filter_students

router = APIRouter(prefix="/students")

NEW = "new"  # the `open` value of the blank new-student row
OpenRow = int | Literal["new"] | None


@dataclass(frozen=True)
class ListState:
    """What the list shows besides the data: term, search, status filter, ticked boxes."""

    term: int
    q: str = ""
    status: str = ""
    selected: frozenset[int] = field(default_factory=frozenset)
    sort: str = ""  # search.SORT_KEYS, "-" prefix = descending; "" = surname A-Z

    def with_sort(self, sort: str) -> "ListState":
        return replace(self, sort=sort)

    def url(self, open_row: OpenRow = None, notice: str | None = None, **extra: object) -> str:
        params: dict[str, object] = {"notice": notice} if notice else {}
        params["term"] = self.term
        if self.q:
            params["q"] = self.q
        if self.status:
            params["status"] = self.status
        if self.sort:
            params["sort"] = self.sort
        if open_row is not None:
            params["open"] = open_row
        params |= {k: v for k, v in extra.items() if v is not None}
        return "/students?" + urlencode(params)


def parse_open(raw: str) -> OpenRow:
    if raw == NEW:
        return NEW
    return int(raw) if raw.isdigit() else None


def _ids(raw: list[str]) -> frozenset[int]:
    return frozenset(int(v) for v in raw if v.isdigit())


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


def _load(session: Session, student_id: int) -> Student:
    student = repo.get_student(session, student_id)
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return student


def _check_term(term: int) -> None:
    if term not in TERMS:
        raise HTTPException(status.HTTP_404_NOT_FOUND)


def _form_values(student: Student | None, term: int) -> dict[str, Any]:
    """Initial form values: the saved card for the term, or empty."""
    values: dict[str, Any] = {
        "first_name": student.first_name if student else "",
        "last_name": student.last_name if student else "",
        IMPROVE_FIELD: [],
    }
    card = student.card_for(term) if student else None
    if card is not None:
        values |= {
            "final_grade": f"{card.final_grade:g}",
            "comment_mode": "custom" if card.comment is not None else "standard",
            "comment": card.comment or "",
            "comment_level": card.comment_level or "",
            IMPROVE_FIELD: sorted(card.improvement_keys()),
            **{f"rating:{aspect}": level for aspect, level in card.rating_map().items()},
        }
    return values


def _list_page(
    request: Request,
    session: Session,
    config: AppConfig,
    state: ListState,
    open_row: OpenRow = None,
    values: dict[str, Any] | None = None,
    errors: FormErrors | None = None,
    saved: int | None = None,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    """The list (full page, or just the rows for HTMX) with at most one row open."""
    all_students = repo.list_students(session)
    overrides = repo.comment_overrides(session)
    term = state.term
    rows = []
    for student in _filtered(all_students, state, config):
        card = student.card_for(term)
        rows.append((student, card_view(student, card, config, overrides) if card else None))

    open_student = None
    if isinstance(open_row, int):
        open_student = next((s for s, _ in rows if s.id == open_row), None)
        if open_student is None:
            open_row = None  # not in the list (deleted, or hidden by the filter)

    context: dict[str, Any] = {
        "rows": rows,
        "has_students": bool(all_students),
        "q": state.q,
        "status": state.status,
        "term": term,
        "state": state,
        "open": open_row,
        "saved": saved,
    }
    if open_row is not None:
        values = values if values is not None else _form_values(open_student, term)
        card = open_student.card_for(term) if open_student else None
        context |= {
            "open_student": open_student,
            "values": values,
            "errors": errors or {},
            "comment": comment_block(values, config, overrides),
            "card": card_view(open_student, card, config, overrides)
            if open_student and card
            else None,
            "action": f"/students/{open_student.id}/terms/{term}" if open_student else "/students",
        }
    template = "students/_rows.html" if is_htmx(request) else "students/list.html"
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    response = render(request, template, context, status_code=code)
    for name, value in (headers or {}).items():
        response.headers[name] = value
    return response


def _done(
    request: Request,
    session: Session,
    config: AppConfig,
    state: ListState,
    notice: str,
    open_row: OpenRow = None,
    saved: int | None = None,
    n: int | None = None,
) -> Response:
    """After a change: HTMX gets the new rows + a toast; plain forms are redirected."""
    if not is_htmx(request):
        return _redirect(state.url(open_row, notice=notice, n=n, saved=saved))
    trigger: dict[str, object] = {"code": notice}
    if n is not None:
        trigger["n"] = n
    headers = {
        "HX-Trigger": json.dumps({"notice": trigger}),
        "HX-Push-Url": state.url(open_row),
    }
    return _list_page(request, session, config, state, open_row, saved=saved, headers=headers)


def _card_data(form: CardForm, config: AppConfig, previous: ReportCard | None) -> repo.CardData:
    """A custom comment remembers the band it was written for. Re-saving it unchanged keeps
    that band, so the 'written for another band' warning survives until the text is edited."""
    comment_level = None
    if form.custom_comment is not None:
        unchanged = (
            previous is not None
            and previous.comment == form.custom_comment
            and previous.comment_level is not None
        )
        comment_level = (
            previous.comment_level
            if unchanged and previous is not None
            else band_for(form.final_grade, config.bands).level
        )
    return repo.CardData(
        final_grade=form.final_grade,
        ratings=form.ratings,
        comment=form.custom_comment,
        comment_level=comment_level,
        improvements=form.improvements,
    )


@dataclass(frozen=True)
class Submitted:
    """A posted card form: values to re-render on errors, the parsed card (None on errors),
    the list state it was sent from and the button pressed (`then`: "next" / "new")."""

    values: dict[str, Any]
    errors: FormErrors
    names: tuple[str, str]
    form: CardForm | None
    state: ListState
    then: str


async def _read_card_form(
    request: Request, session: Session, config: AppConfig, term: int
) -> Submitted:
    """A valid card must also fit its report on one page (comment, line breaks and name)."""
    form_data = await request.form()
    ticked = [str(v) for v in form_data.getlist(IMPROVE_FIELD)]
    values: dict[str, Any] = {**dict(form_data), IMPROVE_FIELD: ticked}
    state = _state_from(form_data, term)
    errors: FormErrors = {}
    names = parse_names(values, errors)
    form, card_errors = parse_card_form(values, config, ticked)
    errors |= card_errors
    if form is not None and not errors:
        report = report_input_for_form(names, term, form, config, repo.comment_overrides(session))
        if not fits_on_one_page(report, config):
            errors["comment"] = "page_overflow"
    return Submitted(
        values, errors, names, None if errors else form, state, str(values.get("then", ""))
    )


def _state_from(form_data: Any, term: int) -> ListState:
    """The list state a form was posted from (hidden q/status, ticked boxes)."""
    return ListState(
        term=term,
        q=str(form_data.get("q") or ""),
        status=str(form_data.get("status") or ""),
        selected=_ids([str(v) for v in form_data.getlist("ids")]),
        sort=str(form_data.get("sort") or ""),
    )


def _filtered(students: Iterable[Student], state: ListState, config: AppConfig) -> list[Student]:
    """The rows as shown: search, status filter and sort applied."""
    return filter_students(
        students,
        state.q,
        state.term,
        state.status,
        state.sort,
        level_rank=lambda grade: level_rank(grade, config),
    )


def _next_after(
    session: Session, config: AppConfig, state: ListState, student_id: int
) -> int | None:
    """The student after this one in the list as shown (search and filter applied)."""
    order = [s.id for s in _filtered(repo.list_students(session), state, config)]
    if student_id not in order:
        return None
    index = order.index(student_id)
    return order[index + 1] if index + 1 < len(order) else None


# -- The list -----------------------------------------------------------------


@router.get("", response_class=HTMLResponse)
def list_students(
    request: Request,
    session: SessionDep,
    config: ConfigDep,
    term: TermDep,
    q: str = "",
    status: str = "",
    sort: str = "",
    open_raw: Annotated[str, Query(alias="open")] = "",
    ids: Annotated[list[str] | None, Query()] = None,
    saved: int | None = None,
) -> HTMLResponse:
    """`saved` highlights the row just saved (set by the redirect after a plain form post)."""
    state = ListState(term, q, status, _ids(ids or []), sort)
    return _list_page(request, session, config, state, parse_open(open_raw), saved=saved)


@router.post("/delete")
def delete_students(
    session: SessionDep, ids: Annotated[list[int] | None, Form()] = None
) -> RedirectResponse:
    deleted = repo.delete_students(session, ids or [])
    return _redirect("/students?" + urlencode({"notice": "students_deleted", "n": deleted}))


# -- Creating and saving cards ------------------------------------------------


@router.post("", response_model=None)
async def create_student(
    request: Request,
    session: SessionDep,
    config: ConfigDep,
    term: Annotated[int, Form()],
) -> Response:
    _check_term(term)
    sub = await _read_card_form(request, session, config, term)
    if sub.form is None:
        return _list_page(request, session, config, sub.state, NEW, sub.values, sub.errors)
    student = repo.create_student(session, *sub.names)
    repo.save_card(session, student, term, _card_data(sub.form, config, None))
    session.commit()
    open_row: OpenRow = NEW if sub.then == NEW else None
    return _done(request, session, config, sub.state, "student_created", open_row, student.id)


@router.post("/{student_id}/terms/{term}", response_model=None)
async def save_card(
    request: Request, student_id: int, term: int, session: SessionDep, config: ConfigDep
) -> Response:
    _check_term(term)
    student = _load(session, student_id)
    sub = await _read_card_form(request, session, config, term)
    if sub.form is None:
        return _list_page(request, session, config, sub.state, student_id, sub.values, sub.errors)
    # "Guardar y siguiente": the next student as the list was shown before saving (with the
    # "Sin boletín" filter, the saved student then leaves the list and the next one stays).
    next_id = _next_after(session, config, sub.state, student_id) if sub.then == "next" else None
    repo.rename_student(session, student, *sub.names)
    repo.save_card(session, student, term, _card_data(sub.form, config, student.card_for(term)))
    session.commit()
    return _done(request, session, config, sub.state, "card_saved", next_id, student_id)


# -- Deleting from an open row ------------------------------------------------


@router.post("/{student_id}/delete", response_model=None)
async def delete_student(
    request: Request, student_id: int, session: SessionDep, config: ConfigDep, term: TermDep
) -> Response:
    state = _state_from(await request.form(), term)
    repo.delete_student(session, _load(session, student_id))
    return _done(request, session, config, state, "student_deleted")


@router.post("/{student_id}/terms/{term}/delete", response_model=None)
async def delete_card(
    request: Request, student_id: int, term: int, session: SessionDep, config: ConfigDep
) -> Response:
    _check_term(term)
    state = _state_from(await request.form(), term)
    if not repo.delete_card(session, _load(session, student_id), term):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return _done(request, session, config, state, "card_deleted")


# -- Old page URLs (bookmarks): open the row in the list instead ---------------


@router.get("/new")
def new_student(term: TermDep) -> RedirectResponse:
    return _redirect(ListState(term).url(NEW))


@router.get("/{student_id}")
def show_student(student_id: int, session: SessionDep, term: TermDep) -> RedirectResponse:
    _load(session, student_id)
    return _redirect(ListState(term).url(student_id))
