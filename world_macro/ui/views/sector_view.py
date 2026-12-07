"""Money flowing between spending categories (world aggregate)."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

from ...models.sector_flow import CATEGORIES, GROUP_LABELS, IDX, N, SectorFlowModel
from .base import MUTED, TEXT, ModelView, curve_control, fmt_usd, nice_number, quad_point

TARGET_DOTS = 700
TRAVERSE_SECONDS = 3.0


class SectorFlowView(ModelView):
    key = "sector"
    title = "Money flows between spending categories (world)"
    subtitle = "Dot = money moving from payer to payee · node size = money handled · hover a node"

    def __init__(self, store, settings, parent=None):
        super().__init__(store, settings, parent)
        self.model = SectorFlowModel(store)
        self._pos: list[QPointF] = []
        self._radius: list[float] = []

    def data_changed(self):
        self.model.clear_cache()
        super().data_changed()

    def _layout(self, rect: QRectF, throughput: np.ndarray):
        cx, cy = rect.center().x(), rect.center().y() + 4
        R = min(rect.width() * 0.42, rect.height() * 0.40)
        ring = [i for i in range(N) if CATEGORIES[i][0] not in ("households", "government")]
        pos = [QPointF()] * N
        for k, i in enumerate(ring):
            a = -math.pi / 2 + 2 * math.pi * (k + 0.5) / len(ring)
            pos[i] = QPointF(cx + R * math.cos(a), cy + R * math.sin(a))
        pos[IDX["households"]] = QPointF(cx - R * 0.28, cy)
        pos[IDX["government"]] = QPointF(cx + R * 0.28, cy)
        mx = throughput.max() or 1
        rmin, rmax = max(R * 0.035, 4), max(R * 0.16, 10)
        radius = [rmin + (rmax - rmin) * math.sqrt(v / mx) for v in throughput]
        return pos, radius, R

    def paint_model(self, p, rect):
        fy = self.model.at(self.t)
        if fy is None:
            p.setPen(MUTED)
            p.drawText(rect, Qt.AlignCenter, "World GDP data missing for this year")
            return
        flows = fy.flows
        through = np.maximum(flows.sum(axis=0), flows.sum(axis=1))
        pos, radius, R = self._layout(rect, through)
        self._pos, self._radius = pos, radius

        hovered = None
        if self.hover is not None:
            for i in range(N):
                d = pos[i] - self.hover
                if math.hypot(d.x(), d.y()) <= radius[i] + 4:
                    hovered = i

        # choose edges
        max_edges = int(self.settings["sector_max_edges"])
        idx = np.dstack(np.unravel_index(np.argsort(-flows, axis=None), flows.shape))[0]
        edges = [(int(a), int(b), flows[a, b]) for a, b in idx[:max_edges] if flows[a, b] > 0]
        if hovered is not None:  # always show all of the hovered node's flows
            extra = [(a, b, flows[a, b]) for a in range(N) for b in range(N)
                     if (a == hovered or b == hovered) and flows[a, b] > 0]
            seen = {(a, b) for a, b, _ in edges}
            edges += [e for e in extra if (e[0], e[1]) not in seen]
        if not edges:
            return
        fmax = max(e[2] for e in edges)
        dot_value = nice_number(sum(e[2] for e in edges) / TARGET_DOTS)

        phase_base = self.clock / TRAVERSE_SECONDS
        for a, b, v in sorted(edges, key=lambda e: e[2]):
            active = hovered is None or hovered in (a, b)
            col = QColor(CATEGORIES[a][3])
            p0, p1 = pos[a], pos[b]
            c = curve_control(p0, p1, 0.16)
            path = QPainterPath(p0)
            path.quadTo(c, p1)
            line = QColor(col)
            line.setAlpha(55 if active else 12)
            p.setPen(QPen(line, max(0.6, 7 * v / fmax), Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if not active:
                continue
            n = int(min(max(round(v / dot_value), 1), 60))
            dot = QColor(col)
            dot.setAlpha(230)
            p.setPen(Qt.NoPen)
            p.setBrush(dot)
            seed = (a * 37 + b * 11) % 97 / 97.0
            ds = 1.6 + 1.6 * math.sqrt(v / fmax)
            for k in range(n):
                u = (phase_base + seed + k / n) % 1.0
                p.drawEllipse(quad_point(p0, c, p1, u), ds, ds)

        # nodes
        cx, cy = rect.center().x(), rect.center().y()
        for i, (key, label, group, color) in enumerate(CATEGORIES):
            col = QColor(color)
            dim = hovered is not None and i != hovered and flows[i, hovered] == 0 and flows[hovered, i] == 0
            if dim:
                col.setAlpha(70)
            p.setPen(QPen(QColor(255, 255, 255, 160 if i == hovered else 40), 1.5))
            p.setBrush(col)
            p.drawEllipse(pos[i], radius[i], radius[i])
            # label
            p.setFont(self.small_font(7.8, bold=(i == hovered)))
            p.setPen(TEXT if not dim else MUTED)
            text = f"{label}\n{fmt_usd(through[i])}"
            if key in ("households", "government"):
                tr = QRectF(pos[i].x() - 60, pos[i].y() + radius[i] + 2, 120, 28)
                p.drawText(tr, Qt.AlignHCenter | Qt.AlignTop, text)
            else:
                dx, dy = pos[i].x() - cx, pos[i].y() - cy
                d = math.hypot(dx, dy) or 1
                off = radius[i] + 6
                lx, ly = pos[i].x() + dx / d * off, pos[i].y() + dy / d * off
                w, h = 130, 28
                align = Qt.AlignLeft if dx > 5 else Qt.AlignRight if dx < -5 else Qt.AlignHCenter
                x = lx if dx > 5 else lx - w if dx < -5 else lx - w / 2
                y = ly - h / 2 if abs(dy) < d * 0.7 else (ly if dy > 0 else ly - h)
                p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter, text)

        # legend
        p.setFont(self.small_font(7.8))
        p.setPen(MUTED)
        p.drawText(QRectF(rect.left() + 4, rect.bottom() - 32, rect.width(), 16), Qt.AlignLeft,
                   f"World GDP {fmt_usd(fy.gdp)} · one dot ≈ {fmt_usd(dot_value)} per year")
        x = rect.left() + 4
        for g in ("needs", "addons", "society", "extra"):
            col = next(QColor(c[3]) for c in CATEGORIES if c[2] == g)
            p.setBrush(col)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x + 4, rect.bottom() - 8), 4, 4)
            p.setPen(MUTED)
            p.drawText(QRectF(x + 11, rect.bottom() - 16, 120, 16), Qt.AlignLeft | Qt.AlignVCenter, GROUP_LABELS[g])
            x += 18 + p.fontMetrics().horizontalAdvance(GROUP_LABELS[g])

        if hovered is not None:
            self._tooltip(p, rect, hovered, flows)

    def _tooltip(self, p, rect, i, flows):
        name = CATEGORIES[i][1]
        out_ = sorted(((flows[i, j], j) for j in range(N) if flows[i, j] > 0), reverse=True)[:5]
        in_ = sorted(((flows[j, i], j) for j in range(N) if flows[j, i] > 0), reverse=True)[:5]
        lines = [(f"{name}", None),
                 (f"receives {fmt_usd(flows[:, i].sum())}/yr from:", MUTED)]
        lines += [(f"  {CATEGORIES[j][1]}: {fmt_usd(v)}", QColor(CATEGORIES[j][3])) for v, j in in_]
        lines.append((f"pays {fmt_usd(flows[i].sum())}/yr to:", MUTED))
        lines += [(f"  {CATEGORIES[j][1]}: {fmt_usd(v)}", QColor(CATEGORIES[j][3])) for v, j in out_]
        self.draw_tooltip(p, rect, lines)
