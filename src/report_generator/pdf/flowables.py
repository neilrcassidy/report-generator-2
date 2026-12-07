"""Custom ReportLab flowables. They only draw: values arrive already rounded and
colours already chosen by level, so nothing here decides a result."""

from reportlab.lib import colors
from reportlab.lib.colors import Color
from reportlab.platypus import Flowable

# Neutral greys for the quiet parts of the page (outlines, hairlines, secondary text).
OUTLINE = colors.HexColor("#B9BDB9")
HAIRLINE = colors.HexColor("#D9DCD9")
MUTED_TEXT = colors.HexColor("#4A4F4B")


def _clamp_percent(value: int) -> int:
    return max(0, min(100, value))


def _readable_text_color(fill: Color) -> Color:
    """Black on light fills (e.g. yellow), white on dark ones."""
    luminance = 0.299 * fill.red + 0.587 * fill.green + 0.114 * fill.blue
    return colors.black if luminance > 0.6 else colors.white


class SectionTitle(Flowable):
    """A quiet section title: small spaced capitals followed by a hairline to the right edge."""

    FONT, SIZE, CHAR_SPACE = "Helvetica-Bold", 10, 0.6

    def __init__(self, text: str, color: Color, width: float = 515, height: float = 16) -> None:
        super().__init__()
        self.text = text
        self.color = color
        self.width = width
        self.height = height

    def draw(self) -> None:
        canv = self.canv
        baseline = 4
        canv.saveState()
        text = canv.beginText(0, baseline)
        text.setFont(self.FONT, self.SIZE)
        text.setCharSpace(self.CHAR_SPACE)
        text.setFillColor(self.color)
        text.textOut(self.text)
        canv.drawText(text)
        text_width = canv.stringWidth(self.text, self.FONT, self.SIZE) + self.CHAR_SPACE * len(
            self.text
        )
        canv.setStrokeColor(HAIRLINE)
        canv.setLineWidth(0.6)
        line_y = baseline + self.SIZE * 0.35
        canv.line(text_width + 8, line_y, self.width, line_y)
        canv.restoreState()


class RingGauge(Flowable):
    """An almost-complete ring (gap at the bottom) filling clockwise from the bottom-left.

    The unfilled part is only outlined; the percentage sits in the centre with the
    level name underneath.
    """

    # Degrees counter-clockwise from 3 o'clock; the ring is drawn clockwise from START.
    # 300 degrees means 3 degrees per percent, so every value is a whole angle.
    START, SWEEP = 240, 300

    def __init__(
        self,
        value: int,
        color: Color,
        level_label: str,
        width: float = 200,
        radius: float = 54,
        thickness: float = 12,
        number_size: float = 26,
        label_size: float = 9.5,
    ) -> None:
        super().__init__()
        self.value = _clamp_percent(value)
        self.color = color
        self.level_label = level_label
        self.width = width
        self.radius = radius
        self.thickness = thickness
        self.number_size = number_size
        self.label_size = label_size
        self.height = 2 * radius + 4

    def _band(self, cx: float, cy: float, sweep: int):
        """Closed path of the ring band from START, `sweep` degrees clockwise."""
        outer, inner = self.radius, self.radius - self.thickness
        path = self.canv.beginPath()
        path.arc(cx - outer, cy - outer, cx + outer, cy + outer, self.START, -sweep)
        path.arcTo(cx - inner, cy - inner, cx + inner, cy + inner, self.START - sweep, sweep)
        path.close()
        return path

    def draw(self) -> None:
        canv = self.canv
        cx, cy = self.width / 2, self.radius + 2
        canv.saveState()
        sweep = self.SWEEP * self.value // 100
        if sweep > 0:
            canv.setFillColor(self.color)
            canv.drawPath(self._band(cx, cy, sweep), stroke=0, fill=1)
        # Outline of the whole track, drawn last so the filled part keeps a crisp edge.
        canv.setStrokeColor(OUTLINE)
        canv.setLineWidth(0.8)
        canv.setLineJoin(1)
        canv.drawPath(self._band(cx, cy, self.SWEEP), stroke=1, fill=0)

        inner = self.radius - self.thickness
        number = f"{self.value} %"
        number_size = self._fit(number, "Helvetica-Bold", self.number_size, 2 * inner - 14)
        canv.setFillColor(colors.black)
        canv.setFont("Helvetica-Bold", number_size)
        # Cap height of Helvetica is ~0.72 em: this puts the digits' visual centre on cy.
        number_baseline = cy - number_size * 0.36
        canv.drawCentredString(cx, number_baseline, number)

        # Level name under the number, as wide as the inner circle allows at that height.
        label_baseline = number_baseline - self.label_size * 1.5
        half_chord = max(0.0, inner**2 - (cy - label_baseline) ** 2) ** 0.5
        label_size = self._fit(self.level_label, "Helvetica", self.label_size, 2 * half_chord - 8)
        canv.setFillColor(MUTED_TEXT)
        canv.setFont("Helvetica", label_size)
        canv.drawCentredString(cx, label_baseline, self.level_label)
        canv.restoreState()

    def _fit(self, text: str, font: str, size: float, max_width: float) -> float:
        """Largest size (down to 60 % of `size`) at which `text` fits in `max_width`."""
        width = self.canv.stringWidth(text, font, size)
        return size if width <= max_width else max(size * 0.6, size * max_width / width)


class LevelBar(Flowable):
    """A bar split into equal sections (worst to best, left to right); the first
    `filled` sections take the level's colour, the rest are only outlined."""

    def __init__(
        self,
        filled: int,
        sections: int,
        color: Color,
        width: float = 230,
        height: float = 11,
        gap: float = 3,
    ) -> None:
        super().__init__()
        self.filled = max(0, min(sections, filled))
        self.sections = sections
        self.color = color
        self.width = width
        self.height = height
        self.gap = gap

    def draw(self) -> None:
        canv = self.canv
        section_width = (self.width - self.gap * (self.sections - 1)) / self.sections
        radius = min(3.0, self.height / 2)
        canv.saveState()
        canv.setLineWidth(0.8)
        canv.setStrokeColor(OUTLINE)
        canv.setFillColor(self.color)
        for i in range(self.sections):
            x = i * (section_width + self.gap)
            if i < self.filled:
                canv.roundRect(x, 0, section_width, self.height, radius, fill=1, stroke=0)
            else:
                # Inset by half the stroke so outlined and filled sections line up exactly.
                canv.roundRect(
                    x + 0.4, 0.4, section_width - 0.8, self.height - 0.8, radius, fill=0, stroke=1
                )
        canv.restoreState()


class CheckItem(Flowable):
    """A checkbox with a label, e.g. "[x] Grammar"; ticked boxes are filled with `color`."""

    BOX = 12

    def __init__(
        self, label: str, checked: bool, color: Color, width: float = 165, font_size: float = 10.5
    ) -> None:
        super().__init__()
        self.label = label
        self.checked = checked
        self.color = color
        self.width = width
        self.height = self.BOX + 4
        self.font_size = font_size

    def draw(self) -> None:
        canv = self.canv
        box, y = self.BOX, 2
        canv.saveState()
        canv.setLineWidth(1.2)
        if self.checked:
            canv.setFillColor(self.color)
            canv.setStrokeColor(self.color)
            canv.roundRect(0, y, box, box, 2.5, fill=1, stroke=1)
            # Tick mark, drawn as two strokes so it needs no special font glyph.
            canv.setStrokeColor(_readable_text_color(self.color))
            canv.setLineWidth(1.8)
            canv.setLineCap(1)
            canv.setLineJoin(1)
            path = canv.beginPath()
            path.moveTo(box * 0.22, y + box * 0.52)
            path.lineTo(box * 0.43, y + box * 0.3)
            path.lineTo(box * 0.8, y + box * 0.74)
            canv.drawPath(path, stroke=1, fill=0)
        else:
            canv.setStrokeColor(colors.grey)
            canv.roundRect(0, y, box, box, 2.5, fill=0, stroke=1)
        canv.setFillColor(colors.black)
        canv.setFont("Helvetica-Bold" if self.checked else "Helvetica", self.font_size)
        canv.drawString(box + 7, y + 2.2, self.label)
        canv.restoreState()
