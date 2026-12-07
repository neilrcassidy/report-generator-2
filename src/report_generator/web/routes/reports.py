"""PDF downloads: one student's term report card, or those of a selection of students."""

from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response

from report_generator.db import repository as repo
from report_generator.pdf.report import render_report, render_zip, report_filename
from report_generator.web.deps import TERMS, ConfigDep, SessionDep, TermDep
from report_generator.web.results import report_input_for

router = APIRouter()


def _file_response(
    content: bytes, media_type: str, filename: str, inline: bool = False
) -> Response:
    # filename= is an ASCII fallback; filename*= carries the real (UTF-8) name, e.g. "López".
    ascii_name = filename.encode("ascii", "replace").decode().replace("?", "_").replace('"', "")
    kind = "inline" if inline else "attachment"
    disposition = f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})


@router.get("/students/{student_id}/terms/{term}/report.pdf")
def student_report(
    student_id: int, term: int, session: SessionDep, config: ConfigDep, inline: bool = False
) -> Response:
    """One report card. ?inline=1 shows it in the browser (the "Vista previa" button)."""
    student = repo.get_student(session, student_id)
    if student is None or term not in TERMS:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    report = report_input_for(student, term, config, repo.comment_overrides(session))
    if report is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No report card for this term yet")
    pdf = render_report(report, config)
    filename = report_filename(student.full_name, config.term(term).file_label)
    return _file_response(pdf, "application/pdf", filename, inline=inline)


@router.get("/reports/download")
def download_reports(
    session: SessionDep,
    config: ConfigDep,
    term: TermDep,
    ids: Annotated[list[int] | None, Query()] = None,
) -> Response:
    """The selected students' cards for a term: one PDF for a single card, otherwise a ZIP.
    Students without a card that term (and unknown ids) are skipped."""
    overrides = repo.comment_overrides(session)
    students = repo.get_students(session, ids or [])
    reports = [r for s in students if (r := report_input_for(s, term, config, overrides))]
    if not reports:
        raise HTTPException(status.HTTP_409_CONFLICT, "None of the selected students has a card")
    term_text = config.term(term).file_label
    if len(reports) == 1:
        report = reports[0]
        pdf = render_report(report, config)
        return _file_response(
            pdf, "application/pdf", report_filename(report.student_name, term_text)
        )
    archive = render_zip(reports, config)
    zip_name = f"informes - {term_text} - {date.today().isoformat()}.zip"
    return _file_response(archive, "application/zip", zip_name)
