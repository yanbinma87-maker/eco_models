"""Common base for every animated model cell in the grid."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

BG = QColor("#14161c")
PANEL = QColor("#1b1e26")
TEXT = QColor("#d8dce6")
MUTED = QColor("#7d8496")
ACCENT = QColor("#ff6b6b")

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_usd(v: float) -> str:
    a = abs(v)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"${v / div:.{1 if a / div < 100 else 0}f}{suf}"
    return f"${v:.0f}"


def fmt_time(t: float) -> str:
    y = math.floor(t)
    m = min(int((t - y) * 12), 11)
    return f"{MONTHS[m]} {y}"


def nice_number(x: float) -> float:
    if x <= 0:
        return 1.0
    e = math.floor(math.log10(x))
    f = x / 10 ** e
    n = 1 if f < 1.5 else 2 if f < 3.5 else 5 if f < 7.5 else 10
    return n * 10 ** e


def quad_point(p0: QPointF, c: QPointF, p1: QPointF, u: float) -> QPointF:
    a = (1 - u) * (1 - u)
    b = 2 * (1 - u) * u
    d = u * u
    return QPointF(a * p0.x() + b * c.x() + d * p1.x(), a * p0.y() + b * c.y() + d * p1.y())


def curve_control(p0: QPointF, p1: QPointF, bend: float = 0.18) -> QPointF:
    """Control point offset to the right of the travel direction, so A->B and B->A separate."""
    dx, dy = p1.x() - p0.x(), p1.y() - p0.y()
    mid = QPointF((p0.x() + p1.x()) / 2, (p0.y() + p1.y()) / 2)
    return QPointF(mid.x() - dy * bend, mid.y() + dx * bend)


class ModelView(QWidget):
    """Subclasses implement `paint_model(painter, rect)` and optionally `on_hover(pos)`."""

    key = "base"
    title = "Model"
    subtitle = ""
    maximize_requested = Signal(object)

    def __init__(self, store, settings, parent=None):
        super().__init__(parent)
        self.store = store
        self.settings = settings
        self.t = 2000.0
        self.clock = 0.0  # wall-clock-like seconds derived from t; drives particles
        self.hover: QPointF | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(320, 240)

    # called by the main window every frame
    def set_time(self, t: float, clock: float):
        self.t, self.clock = t, clock
        self.update()

    def data_changed(self):
        """Called after a data refresh."""
        self.update()

    # ---------------------------------------------------------------- events
    def mouseMoveEvent(self, e):
        self.hover = e.position()
        self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        self.maximize_requested.emit(self)

    # ----------------------------------------------------------------- paint
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.fillRect(r, BG)
        p.setPen(QPen(QColor("#2a2e3a"), 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)

        p.setPen(TEXT)
        f = QFont(self.font())
        f.setPointSizeF(10.5)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(12, 6, r.width() - 24, 20), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(MUTED)
        p.drawText(QRectF(12, 24, r.width() - 24, 16), Qt.AlignLeft | Qt.AlignVCenter, self.subtitle)
        p.drawText(QRectF(12, 6, r.width() - 24, 20), Qt.AlignRight | Qt.AlignVCenter, fmt_time(self.t))

        body = r.adjusted(8, 44, -8, -8)
        if not self.store.has_data:
            p.setPen(MUTED)
            p.drawText(body, Qt.AlignCenter, "No data yet.\nSettings ▸ Download / refresh data")
        else:
            p.save()
            self.paint_model(p, body)
            p.restore()
        p.end()

    def paint_model(self, p: QPainter, rect: QRectF):
        raise NotImplementedError

    # ---------------------------------------------------------------- helpers
    def small_font(self, size=8.0, bold=False) -> QFont:
        f = QFont(self.font())
        f.setPointSizeF(size)
        f.setBold(bold)
        return f

    def draw_tooltip(self, p: QPainter, rect: QRectF, lines: list[tuple[str, QColor | None]]):
        if not lines:
            return
        p.setFont(self.small_font(8.0))
        fm = p.fontMetrics()
        w = max(fm.horizontalAdvance(t) for t, _ in lines) + 16
        h = fm.height() * len(lines) + 10
        box = QRectF(rect.right() - w - 4, rect.top() + 4, w, h)
        p.setPen(QPen(QColor("#3a3f4f"), 1))
        p.setBrush(QColor(20, 22, 28, 235))
        p.drawRoundedRect(box, 5, 5)
        y = box.top() + 5
        for i, (text, col) in enumerate(lines):
            p.setFont(self.small_font(8.0, bold=(i == 0)))
            p.setPen(col or TEXT)
            p.drawText(QRectF(box.left() + 8, y, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, text)
            y += fm.height()
