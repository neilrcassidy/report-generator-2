"""The term report card PDF (header and footer ported from the prototype)."""

import io
import re
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.colors import Color
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Indenter, Paragraph, SimpleDocTemplate, Spacer, Table
from reportlab.platypus.doctemplate import BaseDocTemplate

from report_generator.config import AppConfig, Level
from report_generator.pdf.flowables import (
    HAIRLINE,
    MUTED_TEXT,
    CheckItem,
    LevelBar,
    RingGauge,
    SectionTitle,
)

ASSETS_DIR = Path(__file__).parent / "assets"
PAGE_WIDTH, PAGE_HEIGHT = A4
SIDE_MARGIN = 40
CONTENT_WIDTH = 515  # between the margins; every section spans it, like the header rule
SECTION_GAP = 16
FRAME_PADDING = 6  # ReportLab's default Frame padding
COMMENT_SIZE = 11  # comment font size (pt); the form check requires the report fits at this size
# Safety net: a report must stay on one page. If it still overflows (e.g. a standard comment
# edited after a card was saved, plus a long name), the comment is set smaller, down to:
MIN_COMMENT_SIZE = 8.5
COMMENT_SIZE_STEP = 0.5


@dataclass(frozen=True)
class ReportInput:
    """Everything one report card shows. Grades are already rounded, levels already chosen."""

    student_name: str
    term: int  # 1-3
    final_grade: int
    final_level: str  # level key of the final grade's band (colours the ring)
    ratings: Mapping[str, str]  # aspect key -> level key
    comment: str  # final text, placeholders already filled
    improvements: frozenset[str] = frozenset()  # ticked "aspectos a seguir mejorando" keys


class _Palette:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self.brand = colors.HexColor(config.colors.green_dark)

    def for_level(self, level_key: str) -> Color:
        return colors.HexColor(self._config.level_color(level_key))


# -- Page decorations ---------------------------------------------------------


def _draw_header(canv: Canvas, heading: str, palette: _Palette) -> None:
    canv.saveState()
    canv.drawImage(
        str(ASSETS_DIR / "logo.png"),
        SIDE_MARGIN,
        PAGE_HEIGHT - 85,
        width=140,
        height=50,
        preserveAspectRatio=True,
        mask="auto",
    )
    canv.setFont("Helvetica", 14)
    canv.setFillColor(colors.black)
    canv.drawRightString(PAGE_WIDTH - SIDE_MARGIN, PAGE_HEIGHT - 80, heading)
    canv.setStrokeColor(palette.brand)
    canv.setLineWidth(2)
    canv.line(SIDE_MARGIN, PAGE_HEIGHT - 85, PAGE_WIDTH - SIDE_MARGIN, PAGE_HEIGHT - 85)
    canv.restoreState()


def _link_for(kind: str, text: str) -> str:
    if kind == "tel":
        return "tel:" + re.sub(r"[^\d+]", "", text)
    if kind == "mailto":
        return "mailto:" + text
    return text if text.startswith("http") else f"https://{text}"


def _draw_footer(canv: Canvas, config: AppConfig, palette: _Palette) -> None:
    footer_height, margin, icon_size, gap, line_height, font_size = 60, 50, 20, 5, 12, 10
    contacts = config.contacts
    phones = [p for p in (contacts.phone.landline, contacts.phone.mobile) if p]
    blocks = [
        ("phone.png", phones, "tel"),
        ("email.png", [contacts.email], "mailto"),
        ("web.png", [contacts.website], "url"),
    ]

    canv.saveState()
    canv.setFillColor(palette.brand)
    canv.rect(0, 0, PAGE_WIDTH, footer_height, fill=1, stroke=0)
    center_y = footer_height / 2
    canv.setFont("Helvetica", font_size)

    for i, (icon, lines, kind) in enumerate(blocks):
        if not lines:
            continue
        text_width = max(canv.stringWidth(line, "Helvetica", font_size) for line in lines)
        block_width = icon_size + gap + text_width
        # Left-aligned, centred, right-aligned.
        x = (margin, PAGE_WIDTH / 2 - block_width / 2, PAGE_WIDTH - margin - block_width)[i]
        canv.drawImage(
            str(ASSETS_DIR / icon),
            x,
            center_y - icon_size / 2,
            width=icon_size,
            height=icon_size,
            preserveAspectRatio=True,
            mask="auto",
        )
        canv.setFillColor(colors.white)
        text_x = x + icon_size + gap
        first_y = center_y + line_height * len(lines) / 2 - line_height + 2
        for j, line in enumerate(lines):
            y = first_y - j * line_height
            canv.drawString(text_x, y, line)
            width = canv.stringWidth(line, "Helvetica", font_size)
            canv.linkURL(_link_for(kind, line), (text_x, y, text_x + width, y + line_height))
    canv.restoreState()


# -- Body ---------------------------------------------------------------------


def _doubt_text(config: AppConfig) -> str:
    mobile = config.contacts.phone.mobile
    if not (config.texts.doubt_text and mobile):
        return ""
    return config.texts.doubt_text.format(
        mobile_clean=re.sub(r"[^\d+]", "", mobile), mobile_display=mobile
    )


def _comment_markup(comment: str) -> str:
    """Teacher-written text: escape ReportLab markup, keep line breaks."""
    return escape(comment.strip()).replace("\r\n", "\n").replace("\n", "<br/>")


def _body(
    report: ReportInput, config: AppConfig, palette: _Palette, comment_size: float
) -> list[Flowable]:
    styles = getSampleStyleSheet()
    label_style = ParagraphStyle("InfoLabel", parent=styles["Normal"], fontSize=12, leading=13)
    name_style = ParagraphStyle(
        "InfoData", parent=styles["Heading3"], fontSize=16, leading=19, spaceAfter=5
    )
    labels = config.texts.labels

    student = Table(
        [
            [Paragraph(f"<b>{escape(labels.student)}</b>", label_style)],
            [Paragraph(escape(report.student_name), name_style)],
        ],
        colWidths=[515],
        style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 12),
            ("LINEBELOW", (0, 1), (-1, 1), 1.2, colors.grey),
        ],
    )

    return [
        Spacer(1, 6),
        student,
        Spacer(1, 16),
        # The page frame pads its content by FRAME_PADDING; undo it so sections (and plain
        # paragraphs) start exactly on the header rule, like the full-width tables above.
        Indenter(-FRAME_PADDING, -FRAME_PADDING),
        *_grades_section(report, config, palette),
        Spacer(1, SECTION_GAP),
        *_ratings_section(report, config, palette),
        Spacer(1, SECTION_GAP),
        *_improvements_section(report, config, palette),
        Spacer(1, SECTION_GAP),
        *_comment_section(report, config, palette, comment_size),
        Indenter(FRAME_PADDING, FRAME_PADDING),
    ]


def _section(title: str, content: Flowable | list[Flowable], palette: _Palette) -> list[Flowable]:
    """Quiet title, then the content. Plain flowables (not one table), so a long comment
    can still flow; the title is kept on the same page as what follows it."""
    heading = SectionTitle(title, palette.brand, width=CONTENT_WIDTH)
    heading.keepWithNext = True
    gap = Spacer(1, 8)
    gap.keepWithNext = True
    return [heading, gap, *(content if isinstance(content, list) else [content])]


def _plain_table(
    rows: list[list[Any]],
    col_widths: list[float],
    extra: Sequence[Any] = (),  # more TableStyle commands
) -> Table:
    """A table with no side padding and vertically centred cells."""
    return Table(
        rows,
        colWidths=col_widths,
        style=[
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            *extra,
        ],
    )


def _grades_section(report: ReportInput, config: AppConfig, palette: _Palette) -> list[Flowable]:
    """Calificación final: one large ring, centred on the page."""
    level = config.level(report.final_level)
    ring = RingGauge(
        report.final_grade,
        palette.for_level(report.final_level),
        level.label,
        width=CONTENT_WIDTH,
        radius=70,
        thickness=14,
        number_size=34,
        label_size=11,
    )
    return _section(config.texts.labels.final_grade, ring, palette)


def filled_segments(level_key: str, levels: list[Level]) -> int:
    """How many bar sections a level fills: worst level 1, ..., best level len(levels).

    `levels` is the config order, best first.
    """
    keys = [lvl.key for lvl in levels]
    return len(keys) - keys.index(level_key) if level_key in keys else 0


def _ratings_section(report: ReportInput, config: AppConfig, palette: _Palette) -> list[Flowable]:
    """Valoración global: one sectioned bar per aspect."""
    aspect_style = ParagraphStyle("Aspect", fontName="Helvetica", fontSize=11, leading=13)
    level_style = ParagraphStyle(
        "LevelName", fontName="Helvetica-Bold", fontSize=10, leading=12, textColor=MUTED_TEXT
    )
    sections = len(config.levels)
    rows: list[list[Any]] = []
    for aspect in config.aspects:
        level_key = report.ratings.get(aspect.key)
        filled = filled_segments(level_key, config.levels) if level_key else 0
        color = palette.for_level(level_key) if level_key else palette.brand
        name = config.level(level_key).label if level_key else "—"
        rows.append(
            [
                Paragraph(escape(aspect.label), aspect_style),
                LevelBar(filled, sections, color, width=230),
                Paragraph(escape(name), level_style),
            ]
        )
    table = _plain_table(
        rows,
        [175, 230, CONTENT_WIDTH - 175 - 230],
        [
            ("LEFTPADDING", (2, 0), (2, -1), 14),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, HAIRLINE),
        ],
    )
    return _section(config.texts.labels.global_assessment, table, palette)


def _improvements_section(
    report: ReportInput, config: AppConfig, palette: _Palette
) -> list[Flowable]:
    """Aspectos a seguir mejorando: every area with its box, ticked ones filled, 3 per row."""
    per_row = 3
    column = CONTENT_WIDTH / per_row
    items: list[Flowable | str] = [
        CheckItem(a.label, a.key in report.improvements, palette.brand, width=column - 8)
        for a in config.improvement_areas
    ]
    grid = [items[i : i + per_row] for i in range(0, len(items), per_row)]
    grid[-1] += [""] * (per_row - len(grid[-1]))
    table = _plain_table(
        list(grid),
        [column] * per_row,
        [("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)],
    )
    return _section(config.texts.labels.improvement_areas, table, palette)


def _comment_section(
    report: ReportInput, config: AppConfig, palette: _Palette, size: float
) -> list[Flowable]:
    justified = ParagraphStyle(
        "Justified",
        fontName="Helvetica",
        alignment=TA_JUSTIFY,
        fontSize=size,
        leading=size * 14 / COMMENT_SIZE,
    )
    # The contact sentence is boilerplate: smaller and quieter than the teacher's comment.
    small = ParagraphStyle(
        "Small", parent=justified, fontSize=9.5, leading=12, textColor=MUTED_TEXT
    )
    content: list[Flowable] = []
    if report.comment.strip():
        content += [Paragraph(_comment_markup(report.comment), justified), Spacer(1, 8)]
    doubt = _doubt_text(config)
    if doubt:
        content.append(Paragraph(doubt.removeprefix("<br/>"), small))
    return _section(config.texts.labels.comment, content or [Spacer(1, 1)], palette)


def _render(report: ReportInput, config: AppConfig, comment_size: float) -> tuple[bytes, int]:
    """The PDF and its number of pages."""
    palette = _Palette(config)
    heading = config.heading(report.term)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=SIDE_MARGIN,
        rightMargin=SIDE_MARGIN,
        topMargin=100,
        bottomMargin=70,
        title=f"{heading} - {report.student_name}",
        author=config.texts.title,
    )

    def decorate(canv: Canvas, _doc: BaseDocTemplate) -> None:
        _draw_header(canv, heading, palette)
        _draw_footer(canv, config, palette)

    doc.build(
        _body(report, config, palette, comment_size), onFirstPage=decorate, onLaterPages=decorate
    )
    return buffer.getvalue(), doc.page


def fits_on_one_page(report: ReportInput, config: AppConfig) -> bool:
    """Whether the report fits on one page with the comment at its normal size."""
    return _render(report, config, COMMENT_SIZE)[1] == 1


def render_report(report: ReportInput, config: AppConfig) -> bytes:
    """Always one page: if the comment does not fit at its normal size, it is set smaller."""
    size = COMMENT_SIZE
    data, pages = _render(report, config, size)
    while pages > 1 and size > MIN_COMMENT_SIZE:
        size -= COMMENT_SIZE_STEP
        data, pages = _render(report, config, size)
    return data


# -- File naming / bundling ---------------------------------------------------


def _clean(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", text).strip(" .")


def report_filename(student_name: str, term_text: str) -> str:
    """'Ana López - primer trimestre.pdf' (term_text is the term's config file_label)."""
    return f"{_clean(student_name) or 'informe'} - {_clean(term_text)}.pdf"


def render_zip(reports: Iterable[ReportInput], config: AppConfig) -> bytes:
    buffer = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for report in reports:
            name = report_filename(report.student_name, config.term(report.term).file_label)
            stem, n = name[:-4], 2
            while name.lower() in used:  # two students with the same name
                name, n = f"{stem} ({n}).pdf", n + 1
            used.add(name.lower())
            zf.writestr(name, render_report(report, config))
    return buffer.getvalue()
