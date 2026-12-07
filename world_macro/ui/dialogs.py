"""Settings dialogs: download/refresh, playback & display, layout, data sources."""
from __future__ import annotations

import json
from datetime import date

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
                               QTextBrowser, QVBoxLayout)

from .. import config
from ..download import Cancelled, Downloader
from .views import VIEW_CLASSES


class DownloadWorker(QThread):
    progress = Signal(float, str)
    finished_ok = Signal(list)

    def __init__(self, start, end, sources):
        super().__init__()
        self.start_year, self.end_year, self.sources = start, end, sources
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        d = Downloader(self.start_year, self.end_year,
                       progress=lambda f, m: self.progress.emit(f, m),
                       is_cancelled=lambda: self._cancel)
        try:
            d.run(self.sources)
        except Cancelled:
            pass
        except Exception as e:  # pragma: no cover - surfaced in the log
            d.errors.append(str(e))
        self.finished_ok.emit(d.errors)


class DownloadDialog(QDialog):
    data_updated = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Download / refresh public data")
        self.resize(560, 420)
        self.settings = settings
        self.worker: DownloadWorker | None = None

        self.start = QSpinBox()
        self.end = QSpinBox()
        for s in (self.start, self.end):
            s.setRange(1990, date.today().year)
        self.start.setValue(int(settings["download_start_year"]))
        self.end.setValue(int(settings["download_end_year"]))
        self.checks = {}
        form = QFormLayout()
        yr = QHBoxLayout()
        yr.addWidget(self.start)
        yr.addWidget(QLabel("to"))
        yr.addWidget(self.end)
        form.addRow("Years", yr)
        for key, meta in config.SOURCES.items():
            cb = QCheckBox(f"{meta['name']}  [{meta['license']}]")
            cb.setChecked(True)
            self.checks[key] = cb
            form.addRow("" if self.checks.__len__() > 1 else "Sources", cb)
        note = QLabel("UN Comtrade's free preview API is rate-limited, so trade data takes ~4 s per year.")
        note.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.btn_start = QPushButton("Download")
        self.btn_cancel = QPushButton("Cancel download")
        self.btn_cancel.setEnabled(False)
        self.btn_close = QPushButton("Close")
        btns = QHBoxLayout()
        btns.addStretch(1)
        for b in (self.btn_start, self.btn_cancel, self.btn_close):
            btns.addWidget(b)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(self.bar)
        lay.addWidget(self.log, 1)
        lay.addLayout(btns)

        self.btn_start.clicked.connect(self.start_download)
        self.btn_cancel.clicked.connect(lambda: self.worker and self.worker.cancel())
        self.btn_close.clicked.connect(self.close)

    def start_download(self):
        s, e = self.start.value(), self.end.value()
        if s > e:
            s, e = e, s
        srcs = [k for k, cb in self.checks.items() if cb.isChecked()]
        if not srcs:
            return
        self.settings["download_start_year"], self.settings["download_end_year"] = s, e
        self.settings.save()
        self.log.clear()
        self.worker = DownloadWorker(s, e, srcs)
        self.worker.progress.connect(self._progress)
        self.worker.finished_ok.connect(self._done)
        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.worker.start()

    def _progress(self, frac, msg):
        if frac >= 0:
            self.bar.setValue(int(frac * 1000))
        self.log.appendPlainText(msg)

    def _done(self, errors):
        self.btn_start.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        for err in errors:
            self.log.appendPlainText("ERROR: " + err)
        self.data_updated.emit()

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(15000)
        super().closeEvent(e)


class DisplayDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Playback & display")
        self.settings = settings
        self.fps = QSpinBox()
        self.fps.setRange(5, 60)
        self.fps.setValue(int(settings["fps"]))
        self.sector_edges = QSpinBox()
        self.sector_edges.setRange(5, 250)
        self.sector_edges.setValue(int(settings["sector_max_edges"]))
        self.trade_edges = QSpinBox()
        self.trade_edges.setRange(5, 240)
        self.trade_edges.setValue(int(settings["trade_max_edges"]))
        self.columns = QSpinBox()
        self.columns.setRange(1, 4)
        self.columns.setValue(int(settings["grid_columns"]))
        self.view_checks = {}
        form = QFormLayout(self)
        form.addRow("Frames per second", self.fps)
        form.addRow("Max flows drawn (categories)", self.sector_edges)
        form.addRow("Max flows drawn (trade)", self.trade_edges)
        form.addRow("Grid columns", self.columns)
        for i, cls in enumerate(VIEW_CLASSES):
            cb = QCheckBox(cls.title)
            cb.setChecked(cls.key in settings["visible_views"])
            self.view_checks[cls.key] = cb
            form.addRow("Models shown" if i == 0 else "", cb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def accept(self):
        s = self.settings
        s["fps"] = self.fps.value()
        s["sector_max_edges"] = self.sector_edges.value()
        s["trade_max_edges"] = self.trade_edges.value()
        s["grid_columns"] = self.columns.value()
        s["visible_views"] = [k for k, cb in self.view_checks.items() if cb.isChecked()] or ["sector"]
        s.save()
        super().accept()


def show_text_dialog(parent, title, html):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.resize(720, 520)
    tb = QTextBrowser()
    tb.setOpenExternalLinks(True)
    tb.setHtml(html)
    lay = QVBoxLayout(d)
    lay.addWidget(tb)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.rejected.connect(d.reject)
    lay.addWidget(bb)
    d.exec()


def sources_html(manifest: dict) -> str:
    rows = []
    for key, meta in config.SOURCES.items():
        m = manifest.get("sources", {}).get(key)
        if m:
            yrs = m.get("years") or []
            span = f"{min(yrs)}–{max(yrs)} ({len(yrs)} years)" if yrs else "n/a"
            status = f"retrieved {m.get('retrieved')}<br>years: {span}<br>{m.get('notes', '')}"
        else:
            status = "<i>not downloaded</i>"
        rows.append(f"<h3>{meta['name']}</h3><p><a href='{meta['url']}'>{meta['url']}</a><br>"
                    f"License: {meta['license']}<br>{status}</p>")
    ind = "".join(f"<li><code>{c}</code> — {l}</li>" for c, l in config.WB_INDICATORS.items())
    return "".join(rows) + f"<h3>World Bank indicators used</h3><ul>{ind}</ul>" \
        f"<p>Data folder: <code>{config.DATA_DIR}</code></p>"
