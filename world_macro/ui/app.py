"""Main window: grid of animated models driven by one shared timeline."""
from __future__ import annotations

import html
import math
import sys
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QPalette
from PySide6.QtWidgets import QApplication, QGridLayout, QMainWindow, QMessageBox, QVBoxLayout, QWidget

from .. import config
from ..datastore import DataStore
from ..models import sector_flow
from ..settings import Settings
from .dialogs import DisplayDialog, DownloadDialog, show_text_dialog, sources_html
from .timeline import TimelinePanel
from .views import VIEW_CLASSES


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("World Macro — how money flows")
        self.resize(1500, 950)
        self.settings = Settings()
        self.store = DataStore()
        self.views = [cls(self.store, self.settings) for cls in VIEW_CLASSES]
        self.maximized_view = None

        self.playing = False
        self.t = 2000.0
        self.start, self.end = self.store.year_range()

        central = QWidget()
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(6, 6, 6, 0)
        self.grid.setSpacing(6)
        self.timeline = TimelinePanel(self.settings)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.grid_host, 1)
        lay.addWidget(self.timeline)
        self.setCentralWidget(central)

        for v in self.views:
            v.maximize_requested.connect(self.toggle_maximize)
        self.timeline.seek.connect(self.seek)
        self.timeline.play_toggled.connect(self.set_playing)
        self.timeline.speed_changed.connect(self._set_speed)
        self.timeline.loop_year_changed.connect(self._set_loop)

        self._build_menus()
        self.layout_grid()
        self.refresh_data()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self._last = time.monotonic()
        self.timer.start(int(1000 / int(self.settings["fps"])))

        if not self.store.has_data:
            QTimer.singleShot(300, self.first_run)

    # ------------------------------------------------------------------ menus
    def _build_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&Settings")
        self._add(m, "Download / refresh data…", self.open_download, "Ctrl+D")
        self._add(m, "Playback && display…", self.open_display, "Ctrl+,")
        self._add(m, "Data sources…", self.open_sources)
        self._add(m, "Open data folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.DATA_DIR))))
        m.addSeparator()
        self._add(m, "Quit", self.close, "Ctrl+Q")
        v = mb.addMenu("&View")
        self._add(v, "Play / pause", lambda: self.timeline.set_playing(not self.playing), "Space")
        self._add(v, "Restore grid", lambda: self.toggle_maximize(None), "Esc")
        h = mb.addMenu("&Help")
        self._add(h, "Methodology…", self.open_methodology)

    def _add(self, menu, text, fn, shortcut=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(shortcut)
        a.triggered.connect(fn)
        menu.addAction(a)
        return a

    # ------------------------------------------------------------------- grid
    def layout_grid(self):
        while self.grid.count():
            self.grid.takeAt(0)
        visible = [v for v in self.views if v.key in self.settings["visible_views"]]
        if self.maximized_view is not None:
            visible = [self.maximized_view]
        cols = max(1, min(int(self.settings["grid_columns"]), len(visible)))
        for v in self.views:
            v.setVisible(v in visible)
        for i, v in enumerate(visible):
            self.grid.addWidget(v, i // cols, i % cols)
        for c in range(4):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        rows = math.ceil(len(visible) / cols)
        for r in range(4):
            self.grid.setRowStretch(r, 1 if r < rows else 0)

    def toggle_maximize(self, view):
        self.maximized_view = None if (view is None or self.maximized_view is view) else view
        self.layout_grid()

    # ------------------------------------------------------------------- time
    def set_playing(self, on):
        self.playing = on
        self._last = time.monotonic()

    def _set_speed(self, s):
        self.settings["seconds_per_year"] = s
        self.settings.save()

    def _set_loop(self, on):
        self.settings["loop_current_year"] = on
        self.settings.save()

    def seek(self, t):
        self.t = min(max(t, self.start), self.end + 0.9999)
        self.broadcast()

    def tick(self):
        now = time.monotonic()
        dt, self._last = now - self._last, now
        if self.playing:
            spy = float(self.settings["seconds_per_year"])
            t = self.t + dt / spy
            if self.settings["loop_current_year"]:
                y = math.floor(self.t)
                if t >= y + 1:
                    t -= 1
            elif t >= self.end + 1:
                t = float(self.start)
            self.t = t
            self.broadcast()

    def broadcast(self):
        clock = self.t * float(self.settings["seconds_per_year"])
        self.timeline.set_time(self.t)
        for v in self.views:
            if v.isVisible():
                v.set_time(self.t, clock)

    # ------------------------------------------------------------------- data
    def refresh_data(self):
        self.store.reload()
        self.start, self.end = self.store.year_range()
        self.timeline.set_data(self.store.coverage(), self.start, self.end, self.store.manifest)
        if not (self.start <= self.t <= self.end + 1):
            self.t = float(self.start)
        for v in self.views:
            v.data_changed()
        self.broadcast()

    def first_run(self):
        r = QMessageBox.question(self, "No data yet",
                                 "No data has been downloaded yet.\nDownload free public data now?")
        if r == QMessageBox.Yes:
            self.open_download(autostart=True)

    def open_download(self, autostart=False):
        d = DownloadDialog(self.settings, self)
        d.data_updated.connect(self.refresh_data)
        if autostart:
            QTimer.singleShot(0, d.start_download)
        d.exec()

    def open_display(self):
        d = DisplayDialog(self.settings, self)
        if d.exec():
            self.timer.setInterval(int(1000 / int(self.settings["fps"])))
            self.layout_grid()
            self.broadcast()

    def open_sources(self):
        show_text_dialog(self, "Data sources", sources_html(self.store.manifest))

    def open_methodology(self):
        doc = html.escape(sector_flow.__doc__ or "")
        show_text_dialog(self, "Methodology",
                         "<h3>Money flows between categories</h3><pre style='white-space:pre-wrap'>"
                         f"{doc}</pre><h3>Timeline</h3><p>All sources are annual. Each annual figure is "
                         "placed at mid-year and values are linearly interpolated between years, so the "
                         "animation moves smoothly through a year. Missing years use the nearest available "
                         "year.</p><h3>Trade</h3><p>Exports reported by each exporter to UN Comtrade "
                         "(all goods, HS TOTAL). Services trade is not included.</p>")


def _dark_palette(app: QApplication):
    app.setStyle("Fusion")
    pal = QPalette()
    for role, col in [
        (QPalette.Window, "#101217"), (QPalette.WindowText, "#d8dce6"), (QPalette.Base, "#181b22"),
        (QPalette.AlternateBase, "#1f232c"), (QPalette.Text, "#d8dce6"), (QPalette.Button, "#232733"),
        (QPalette.ButtonText, "#d8dce6"), (QPalette.Highlight, "#3d8bfd"), (QPalette.HighlightedText, "#ffffff"),
        (QPalette.ToolTipBase, "#232733"), (QPalette.ToolTipText, "#d8dce6"), (QPalette.Link, "#6ea8fe"),
    ]:
        pal.setColor(role, QColor(col))
    app.setPalette(pal)


def main():
    app = QApplication(sys.argv)
    _dark_palette(app)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
