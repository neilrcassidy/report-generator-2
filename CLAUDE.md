# report-generator-2 conventions

A local web app (one PC, no auth) for filling in each student's term report card ("Evaluación del primer/segundo/tercer trimestre") and generating it as a Spanish PDF. This is the rewrite of `../report-generator/` (a Tkinter + Excel prototype).

## Stack
Python 3.12, managed with `uv`. FastAPI + Jinja2 templates + HTMX (vendored in `static/`, no CDN, because the app must work offline). SQLite through SQLModel, with migrations in Alembic. ReportLab for PDFs. Pydantic for config. pytest, ruff, pyright.

## Commands (run from this folder)
- Install: `uv sync`
- Run the app (opens the browser): `uv run report-generator`
- Dev server with reload: `uv run uvicorn report_generator.web.app:create_app --factory --reload`
- Tests: `uv run pytest` · single test: `uv run pytest tests/domain/test_grading.py::test_name`
- Lint/format: `uv run ruff check --fix . && uv run ruff format .`
- Type check: `uv run pyright`
- Migrations: `uv run alembic revision --autogenerate -m "msg"` · `uv run alembic upgrade head`

## Layout
```
src/report_generator/
  config.py      # loads and validates config.json (Pydantic) at startup
  domain/        # pure logic: rounding, comment bands, {nombre} filling. No FastAPI/SQL/ReportLab imports.
  db/            # SQLModel tables, session, repository functions
  pdf/           # ReportLab rendering + custom flowables; assets/ holds the icons
  web/           # FastAPI app, routers, templates/, static/
config/config.json   # colours, terms, levels, aspects, comment bands + default comments, every text and label
tests/               # mirrors src/ (domain/, db/, pdf/, web/)
```

## Rules
- **Layering:** `web` → `db`/`pdf` → `domain`. `domain` stays pure and is unit-tested without I/O. Routes stay thin.
- **Data model:** `Student` (`first_name`, `last_name`; `full_name` for display; lists sort by surname, then first name) → at most one `ReportCard` per term (1–3; unique `student_id, term`) with `final_grade` (0–100, typed freely by the teacher), `comment` (None = use the band's standard comment) and `comment_level` (band a custom comment was written for, to warn when the grade moves) → many `AspectRating` (aspect, level) and `ImprovementMark` (area; one row per ticked box under "Aspectos a seguir mejorando", areas from config `improvement_areas`). `CommentTemplate` (level, text) overrides a band's default comment from config; no row = default. Creating a student always creates that term's card. Never store derived values.
- **Terms:** the selected term is `?term=N`, remembered in the `term` cookie (`web/deps.py`). The heading is `config.heading(term)`.
- **Levels and aspects** (Excelente / Muy bien / Bien / Necesita mejorar; Comportamiento, Participación, Esfuerzo, Uso de inglés en clase) come from config. Ratings are not percentages and do not feed any grade.
- **Rounding and bands:** round once with `Decimal` ROUND_HALF_UP (not `round()`, which is banker's rounding). The rounded final grade is both what's displayed and what picks the comment band (`comment_bands` min_grade in config: <60, 60–74, 75–89, ≥90). This logic lives only in `domain`. Startup fails on bad bands (not starting at 0, not ascending, unknown level).
- **Text:** every user-facing string (UI and PDF, Spanish) comes from config or templates, never from Python literals. Code, identifiers and commits are in English.
- **PDFs** are returned as HTTP downloads: `/students/{id}/terms/{term}/report.pdf` (`?inline=true` for the preview), or `/reports/download?term=N&ids=…` (one card gives a PDF, several give a ZIP, and students without a card that term are skipped). Nothing is written to disk. **A report is always one page:** comments (custom and standard) are capped at config `comment_max_length` (live counter via `counter.js`; CRLF counts as one character), saving a card also checks the real layout with `pdf.report.fits_on_one_page` (error `page_overflow`), and as a last resort `render_report` sets the comment smaller until it fits.
- **Comments:** standard texts are edited at `/settings/comments` (`{nombre}` is replaced with the student's first name, `{apellidos}` with the last name). Card forms preview the comment live via `GET /comment-preview` (HTMX, `hx-include` of the form).
- **Students table (the only student page):** cards are created and edited in rows that expand inside `/students`. At most one row is open, named by `?open=<id>|new` (with `term`, `q`, `status`, `sort`, ticked `ids`); `_list_page` in `web/routes/students.py` renders it and `students/_rows.html` (one `<tbody>` per student) shows it. Opening, closing, saving ("Guardar y siguiente" opens the next student in the filtered list, `then=next`; "Guardar y añadir otro", `then=new`) and deleting all re-render the rows (HTMX) or redirect back to the list (no JS). The old `/students/new` and `/students/{id}` redirect there. Nombre and Apellidos are separate columns. Column headers sort the table (`?sort=first|last|grade|level`, `-` prefix = descending, default surname A–Z; `web/search.py`): students without a card that term always go last, ties go A–Z, and "Guardar y siguiente" follows the order shown. Row checkboxes belong to the selection form via `form="selection"`, so an open row can hold its own form.
- **HTMX:** routes return full pages for normal requests and partials when `HX-Request` is set. Forms are validated server-side with Pydantic, and errors are re-rendered inline (422; `base.html` sets `htmx-config` so 422 responses are swapped).
- **Front-end:** no build step. Small vanilla scripts in `web/static/js/` (`selection.js` for checkbox state and button labels, `confirm.js` for the `<dialog>` used by `data-confirm` and `hx-confirm`, `toast.js` for notices, `counter.js` for comment character counts, `rows.js` for clicking anywhere on a row, the "discard unsaved changes?" prompt and the open/close slide; it needs htmx's `attributesToSettle` to leave `class` alone, set in `base.html`). Pages must still work without JS; the server re-validates everything.
- **JS never contains UI text:** labels come from `data-label-*` / `data-confirm-*` attributes (`{n}` is replaced with a count). Toasts: Python sends only a notice code (`?notice=code&n=N` on redirects, `HX-Trigger: {"notice": {"code": ...}}` on HTMX responses), and the text is in `<template id="notice-texts">` in `base.html`.
- **Icons:** use the `icon(name)` macro (`_macros.html`). It reads from the vendored Lucide sprite `web/static/icons.svg`; add new icons to that sprite, never from a CDN. The logo is served from `pdf/assets` at `/assets` (one copy, shared with the PDF).
- **CSS:** `web/static/app.css` is built on design tokens (`--space-*`, `--radius-*`, surfaces). Brand and status colours come from config through inline vars in `base.html`; level colours (pills, rating segments) through an inline `--level` var. Dark mode is a `prefers-color-scheme` override of the tokens only.
- **Tests:** every rounding/band rule gets a unit test, including boundaries (e.g. 59.5 → 60 → Bien). PDF tests check the output renders and includes the expected text, not pixel output. Web tests use FastAPI `TestClient` with a temporary SQLite database.
- Porting from the prototype: port the behaviour, not the code (see the root CLAUDE.md).
