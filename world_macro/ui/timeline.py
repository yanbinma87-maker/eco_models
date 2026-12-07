"""Shared timeline: play controls, data-coverage strip and data-source line."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from .views.base import ACCENT, MUTED, TEXT, fmt_time

SPEEDS = [2, 4, 8, 12, 24, 60]


class CoverageStrip(QWidget):
    """One row per dataset; a filled cell for each year that has data. Click to seek."""
    seek = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.coverage: dict[str, list[int]] = {}
        self.start, self.end, self.t = 2000, 2024, 2000.0
        self.setMouseTracking(True)

    def set_coverage(self, coverage, start, end):
        self.coverage, self.start, self.end = coverage, start, end
        self.setFixedHeight(18 + 14 * max(len(coverage), 1))
        self.update()

    def set_time(self, t):
        self.t = t
        self.update()

    def _geom(self):
        label_w = 190
        x0, x1 = label_w, self.width() - 10
        n = self.end - self.start + 1
        return label_w, x0, (x1 - x0) / max(n, 1)

    def mousePressEvent(self, e):
        self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            _, x0, cw = self._geom()
            t = self.start + (e.position().x() - x0) / cw
            self.seek.emit(min(max(t, self.start), self.end + 0.999))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#14161c"))
        label_w, x0, cw = self._geom()
        f = p.font()
        f.setPointSizeF(7.5)
        p.setFont(f)
        for r, (label, years) in enumerate(self.coverage.items()):
            y = 2 + r * 14
            p.setPen(MUTED)
            p.drawText(QRectF(4, y, label_w - 8, 14), Qt.AlignRight | Qt.AlignVCenter, label)
            have = set(years)
            for k, yr in enumerate(range(self.start, self.end + 1)):
                col = QColor("#3d8bfd") if yr in have else QColor("#262a35")
                p.fillRect(QRectF(x0 + k * cw + 1, y + 3, cw - 2, 8), col)
        # year axis
        ya = 4 + len(self.coverage) * 14
        p.setPen(MUTED)
        step = max(1, int(32 / max(cw, 1)) + 1)
        for k, yr in enumerate(range(self.start, self.end + 1)):
            if (yr - self.start) % step == 0:
                p.drawText(QRectF(x0 + k * cw - 20, ya, cw + 40, 12), Qt.AlignHCenter, str(yr))
        # playhead
        x = x0 + (self.t - self.start) * cw
        p.setPen(QPen(ACCENT, 2))
        p.drawLine(int(x), 0, int(x), ya)
        p.end()


class TimelinePanel(QWidget):
    seek = Signal(float)
    play_toggled = Signal(bool)
    speed_changed = Signal(float)
    loop_year_changed = Signal(bool)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.start, self.end = 2000, 2024
        self._updating = False

        self.btn_restart = QPushButton("⏮")
        self.btn_play = QPushButton("▶ Play")
        self.btn_play.setCheckable(True)
        self.speed = QComboBox()
        for s in SPEEDS:
            self.speed.addItem(f"{s} s / year", s)
        cur = float(settings["seconds_per_year"])
        self.speed.setCurrentIndex(min(range(len(SPEEDS)), key=lambda i: abs(SPEEDS[i] - cur)))
        self.loop = QCheckBox("Loop current year")
        self.loop.setChecked(bool(settings["loop_current_year"]))
        self.slider = QSlider(Qt.Horizontal)
        self.date = QLabel()
        self.date.setMinimumWidth(80)
        self.date.setStyleSheet("font-weight: bold; font-size: 13px;")

        row = QHBoxLayout()
        for w in (self.btn_restart, self.btn_play, self.speed, self.loop):
            row.addWidget(w)
        row.addWidget(self.slider, 1)
        row.addWidget(self.date)

        self.strip = CoverageStrip()
        self.sources = QLabel()
        self.sources.setWordWrap(True)
        self.sources.setStyleSheet(f"color: {MUTED.name()}; font-size: 11px;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(3)
        lay.addLayout(row)
        lay.addWidget(self.strip)
        lay.addWidget(self.sources)

        self.btn_restart.clicked.connect(lambda: self.seek.emit(float(self.start)))
        self.btn_play.toggled.connect(self._on_play)
        self.speed.currentIndexChanged.connect(lambda i: self.speed_changed.emit(float(self.speed.itemData(i))))
        self.loop.toggled.connect(self.loop_year_changed)
        self.slider.valueChanged.connect(self._on_slider)
        self.strip.seek.connect(self.seek)

    def _on_play(self, on):
        self.btn_play.setText("⏸ Pause" if on else "▶ Play")
        self.play_toggled.emit(on)

    def _on_slider(self, v):
        if not self._updating:
            self.seek.emit(v / 12.0)

    def set_playing(self, on):
        self.btn_play.setChecked(on)

    def set_data(self, coverage, start, end, manifest):
        self.start, self.end = start, end
        self.slider.setRange(start * 12, end * 12 + 11)
        self.strip.set_coverage(coverage, start, end)
        parts = []
        for src in manifest.get("sources", {}).values():
            parts.append(f"{src['name']} (retrieved {src.get('retrieved', '?')[:10]})")
        txt = "Sources: " + (" · ".join(parts) if parts else "none downloaded yet")
        txt += ("  —  Data are annual; values within a year are interpolated between mid-year points. "
                "Sector links use structural input-output assumptions (Help ▸ Methodology).")
        self.sources.setText(txt)

    def set_time(self, t):
        self._updating = True
        self.slider.setValue(int(t * 12))
        self._updating = False
        self.date.setText(fmt_time(t))
        self.date.setStyleSheet(f"font-weight: bold; font-size: 13px; color: {TEXT.name()};")
        self.strip.set_time(t)
