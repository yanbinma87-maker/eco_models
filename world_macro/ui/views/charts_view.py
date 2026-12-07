"""Bar-chart style models: GDP race and government spending priorities."""
from __future__ import annotations

import colorsys
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont

from ... import config
from .base import MUTED, TEXT, ModelView, fmt_usd


def iso_color(iso: str) -> QColor:
    h = (sum(ord(c) * (i + 3) for i, c in enumerate(iso)) * 0.0617) % 1
    r, g, b = colorsys.hsv_to_rgb(h, 0.5, 0.92)
    return QColor(int(r * 255), int(g * 255), int(b * 255))


class GdpRaceView(ModelView):
    key = "gdp_race"
    title = "Who produces the money: GDP race"
    subtitle = "Top economies by nominal GDP (current US$, World Bank)"
    TOP = 15

    def __init__(self, store, settings, parent=None):
        super().__init__(store, settings, parent)
        self._ypos: dict[str, float] = {}
        self._last = time.monotonic()
        self._last_t = None

    def paint_model(self, p, rect):
        gdp = self.store.gdp_all_t(self.t)
        if not gdp:
            p.setPen(MUTED)
            p.drawText(rect, Qt.AlignCenter, "No GDP data")
            return
        ranked = sorted(gdp.items(), key=lambda kv: -kv[1])
        top = ranked[: self.TOP]
        vmax = top[0][1]
        world = self.store.value_t("NY.GDP.MKTP.CD", config.WORLD, self.t) or sum(gdp.values())

        # ease rank positions so overtakes slide smoothly
        now = time.monotonic()
        k = min(1.0, (now - self._last) * 8)
        if self._last_t is None or abs(self.t - self._last_t) > 0.25:  # seek: snap
            k = 1.0
        self._last, self._last_t = now, self.t
        targets = {iso: i for i, (iso, _) in enumerate(ranked[: self.TOP + 2])}
        for iso, tgt in targets.items():
            cur = self._ypos.get(iso, float(self.TOP + 1))
            self._ypos[iso] = cur + (tgt - cur) * k
        for iso in list(self._ypos):
            if iso not in targets:
                del self._ypos[iso]

        # watermark year
        f = QFont(self.font())
        f.setPointSizeF(min(rect.height() * 0.18, 64))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 18))
        p.drawText(rect.adjusted(0, 0, -10, -10), Qt.AlignRight | Qt.AlignBottom, str(int(self.t)))

        label_w = min(130, rect.width() * 0.28)
        row_h = (rect.height() - 20) / self.TOP
        bar_w = rect.width() - label_w - 70
        p.setFont(self.small_font(8.0))
        for iso, v in top:
            y = rect.top() + self._ypos.get(iso, 0) * row_h
            w = max(2.0, bar_w * v / vmax)
            col = iso_color(iso)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rect.left() + label_w, y + row_h * 0.12, w, row_h * 0.76), 3, 3)
            p.setPen(TEXT)
            p.drawText(QRectF(rect.left(), y, label_w - 6, row_h), Qt.AlignRight | Qt.AlignVCenter,
                       self.store.country_name(iso))
            p.setPen(MUTED)
            p.drawText(QRectF(rect.left() + label_w + w + 4, y, 70, row_h), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{fmt_usd(v)}")
        p.setPen(MUTED)
        share = sum(v for _, v in top) / world * 100 if world else 0
        p.drawText(QRectF(rect.left(), rect.bottom() - 16, rect.width(), 16), Qt.AlignLeft,
                   f"World GDP {fmt_usd(world)} · top {self.TOP} = {share:.0f}% of world")


class GovPrioritiesView(ModelView):
    key = "gov_priorities"
    title = "Where governments put money: military vs health vs education"
    subtitle = "Share of GDP (World Bank / SIPRI / WHO / UNESCO) · economies ordered by GDP"
    PARTS = [
        ("MS.MIL.XPND.GD.ZS", "Military", QColor("#8d99ae")),
        ("SH.XPD.GHED.GD.ZS", "Health (public)", QColor("#56cfe1")),
        ("SE.XPD.TOTL.GD.ZS", "Education (public)", QColor("#4895ef")),
    ]

    def paint_model(self, p, rect):
        isos = [config.WORLD] + sorted(
            config.ECONOMY_ISO, key=lambda i: -(self.store.value_t("NY.GDP.MKTP.CD", i, self.t, 0) or 0))
        rows = []
        for iso in isos:
            vals = []
            for code, _, _ in self.PARTS:
                if iso == config.WORLD and code == "MS.MIL.XPND.GD.ZS":
                    mil = self.store.value_t("MS.MIL.XPND.CD", iso, self.t)
                    g = self.store.value_t("NY.GDP.MKTP.CD", iso, self.t)
                    vals.append(mil / g * 100 if mil and g else None)
                else:
                    vals.append(self.store.value_t(code, iso, self.t))
            rows.append((iso, vals))
        vmax = max([sum(v or 0 for v in vals) for _, vals in rows] + [1])
        vmax = max(vmax, 10)

        label_w = min(120, rect.width() * 0.26)
        legend_h = 18
        row_h = (rect.height() - legend_h - 4) / len(rows)
        bar_w = rect.width() - label_w - 50
        p.setFont(self.small_font(7.8))
        hover_row = None
        for r, (iso, vals) in enumerate(rows):
            y = rect.top() + r * row_h
            x = rect.left() + label_w
            if self.hover is not None and y <= self.hover.y() < y + row_h:
                hover_row = r
                p.fillRect(QRectF(rect.left(), y, rect.width(), row_h), QColor(255, 255, 255, 12))
            for (code, _, col), v in zip(self.PARTS, vals):
                if not v:
                    continue
                w = bar_w * v / vmax
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawRect(QRectF(x, y + row_h * 0.15, w, row_h * 0.7))
                x += w
            p.setPen(TEXT if iso != config.WORLD else QColor("#ffd166"))
            name = "World" if iso == config.WORLD else self.store.country_name(iso)
            p.drawText(QRectF(rect.left(), y, label_w - 6, row_h), Qt.AlignRight | Qt.AlignVCenter, name)
            p.setPen(MUTED)
            p.drawText(QRectF(x + 4, y, 50, row_h), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{sum(v or 0 for v in vals):.1f}%")
        # legend
        x = rect.left() + label_w
        for _, name, col in self.PARTS:
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRect(QRectF(x, rect.bottom() - 12, 10, 8))
            p.setPen(MUTED)
            p.drawText(QRectF(x + 14, rect.bottom() - legend_h, 140, legend_h), Qt.AlignLeft | Qt.AlignVCenter, name)
            x += 26 + p.fontMetrics().horizontalAdvance(name)
        if hover_row is not None:
            iso, vals = rows[hover_row]
            name = "World" if iso == config.WORLD else self.store.country_name(iso)
            lines = [(name, None)]
            lines += [(f"{label}: {'n/a' if v is None else f'{v:.2f}% of GDP'}", col)
                      for (_, label, col), v in zip(self.PARTS, vals)]
            self.draw_tooltip(p, rect, lines)
