"""Bilateral merchandise trade between major economies, on a world map."""
from __future__ import annotations

import colorsys
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform

from ... import config
from .base import MUTED, TEXT, ModelView, curve_control, fmt_usd, nice_number, quad_point

LAT_TOP, LAT_BOTTOM = 80.0, -58.0
TARGET_DOTS = 600
TRAVERSE_SECONDS = 3.5


def economy_color(i: int, n: int) -> QColor:
    r, g, b = colorsys.hsv_to_rgb((i / n * 0.85 + 0.02) % 1, 0.55, 0.98)
    return QColor(int(r * 255), int(g * 255), int(b * 255))


class TradeFlowView(ModelView):
    key = "trade"
    title = "Trade between major economies"
    subtitle = "Dots travel exporter → importer (merchandise, UN Comtrade) · node size = GDP · hover a country"

    def __init__(self, store, settings, parent=None):
        super().__init__(store, settings, parent)
        self.colors = {iso: economy_color(i, len(config.ECONOMIES)) for i, iso in enumerate(config.ECONOMY_ISO)}
        self._land_path = None
        self._build_land()

    def data_changed(self):
        self._build_land()
        super().data_changed()

    def _build_land(self):
        geo = self.store.land
        if not geo:
            self._land_path = None
            return
        path = QPainterPath()
        for feat in geo.get("features", []):
            g = feat.get("geometry") or {}
            polys = g.get("coordinates", [])
            if g.get("type") == "Polygon":
                polys = [polys]
            for poly in polys:
                for ring in poly[:1]:  # outer ring only
                    if len(ring) < 3:
                        continue
                    path.moveTo(ring[0][0], -ring[0][1])
                    for x, y in ring[1:]:
                        path.lineTo(x, -y)
                    path.closeSubpath()
        self._land_path = path

    def _projection(self, rect: QRectF) -> QTransform:
        w_deg, h_deg = 360.0, LAT_TOP - LAT_BOTTOM
        s = min(rect.width() / w_deg, rect.height() / h_deg)
        tx = rect.center().x() - s * 10  # centre the map on lon 10E
        ty = rect.center().y() - s * (-(LAT_TOP + LAT_BOTTOM) / 2)
        return QTransform(s, 0, 0, s, tx, ty)

    def paint_model(self, p, rect):
        T = self._projection(rect)
        p.setClipRect(rect)
        if self._land_path is not None:
            p.save()
            p.setTransform(T, True)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#232836"))
            p.drawPath(self._land_path)
            p.restore()
        else:
            p.setPen(QPen(QColor("#22262f"), 1))
            for lon in range(-180, 181, 30):
                p.drawLine(T.map(QPointF(lon, -LAT_TOP)), T.map(QPointF(lon, -LAT_BOTTOM)))
            for lat in range(-60, 81, 30):
                p.drawLine(T.map(QPointF(-180, -lat)), T.map(QPointF(180, -lat)))

        pos = {iso: T.map(QPointF(lon, -lat)) for iso, (lon, lat) in config.ECONOMY_LONLAT.items()}
        gdp = {iso: self.store.value_t("NY.GDP.MKTP.CD", iso, self.t, 0) or 0 for iso in config.ECONOMY_ISO}
        gmax = max(gdp.values()) or 1
        scale = min(rect.width(), rect.height())
        radius = {iso: 3 + scale * 0.05 * math.sqrt(v / gmax) for iso, v in gdp.items()}

        trade = self.store.trade_t(self.t)
        hovered = None
        if self.hover is not None:
            best = 1e9
            for iso, pt in pos.items():
                d = math.hypot(pt.x() - self.hover.x(), pt.y() - self.hover.y())
                if d < max(radius[iso], 8) + 4 and d < best:
                    hovered, best = iso, d

        if not trade:
            p.setPen(MUTED)
            p.drawText(rect, Qt.AlignBottom | Qt.AlignHCenter, "No bilateral trade data downloaded")
        else:
            edges = sorted(trade.items(), key=lambda kv: -kv[1])
            shown = edges[: int(self.settings["trade_max_edges"])]
            if hovered:
                keys = {k for k, _ in shown}
                shown += [(k, v) for k, v in edges if hovered in k and k not in keys]
            fmax = max(v for _, v in shown)
            dot_value = nice_number(sum(v for _, v in shown) / TARGET_DOTS)
            phase = self.clock / TRAVERSE_SECONDS
            for (a, b), v in sorted(shown, key=lambda kv: kv[1]):
                active = hovered is None or hovered in (a, b)
                p0, p1 = pos[a], pos[b]
                c = curve_control(p0, p1, 0.22)
                col = QColor(self.colors[a])
                line = QColor(col)
                line.setAlpha(50 if active else 10)
                path = QPainterPath(p0)
                path.quadTo(c, p1)
                p.setPen(QPen(line, max(0.6, 6 * v / fmax)))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
                if not active:
                    continue
                n = int(min(max(round(v / dot_value), 1), 50))
                col.setAlpha(235)
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                seed = (sum(map(ord, a)) * 7 + sum(map(ord, b))) % 101 / 101.0
                ds = 1.5 + 1.5 * math.sqrt(v / fmax)
                for k in range(n):
                    p.drawEllipse(quad_point(p0, c, p1, (phase + seed + k / n) % 1.0), ds, ds)
            p.setFont(self.small_font(7.8))
            p.setPen(MUTED)
            total = sum(trade.values())
            p.drawText(QRectF(rect.left() + 4, rect.bottom() - 18, rect.width(), 16), Qt.AlignLeft,
                       f"Trade among these {len(config.ECONOMIES)} economies {fmt_usd(total)}/yr "
                       f"· one dot ≈ {fmt_usd(dot_value)}")

        for iso, pt in pos.items():
            col = QColor(self.colors[iso])
            if hovered and iso != hovered and (iso, hovered) not in trade and (hovered, iso) not in trade:
                col.setAlpha(80)
            p.setPen(QPen(QColor(255, 255, 255, 170 if iso == hovered else 50), 1.2))
            p.setBrush(col)
            p.drawEllipse(pt, radius[iso], radius[iso])
            p.setFont(self.small_font(7.5, bold=(iso == hovered)))
            p.setPen(TEXT)
            p.drawText(QRectF(pt.x() - 30, pt.y() + radius[iso] + 1, 60, 14), Qt.AlignHCenter | Qt.AlignTop, iso)

        if hovered:
            exp = sorted(((v, b) for (a, b), v in trade.items() if a == hovered), reverse=True)
            imp = sorted(((v, a) for (a, b), v in trade.items() if b == hovered), reverse=True)
            te, ti = sum(v for v, _ in exp), sum(v for v, _ in imp)
            lines = [(f"{config.ECONOMY_NAME[hovered]}  GDP {fmt_usd(gdp[hovered])}", None),
                     (f"exports to group {fmt_usd(te)} · imports {fmt_usd(ti)}", MUTED),
                     (f"balance {'+' if te >= ti else '-'}{fmt_usd(abs(te - ti))}", MUTED),
                     ("top destinations:", MUTED)]
            lines += [(f"  {config.ECONOMY_NAME[b]}: {fmt_usd(v)}", self.colors[b]) for v, b in exp[:4]]
            lines.append(("top suppliers:", MUTED))
            lines += [(f"  {config.ECONOMY_NAME[a]}: {fmt_usd(v)}", self.colors[a]) for v, a in imp[:4]]
            self.draw_tooltip(p, rect, lines)
