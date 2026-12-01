"""Desktop UI (PySide6): load collection, pick commander + bracket, build or analyze."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCompleter, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSplitter, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from .carddb import CardDB
from .collection import Collection, parse_text
from .engine import Engine
from .report import analysis_report, build_report


class Worker(QObject):
    done = Signal(object)
    failed = Signal(str)
    log = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(self.log.emit))
        except Exception as e:  # show any error in the UI
            self.failed.emit(str(e))


class Main(QMainWindow):
    _call = Signal(object, object)  # (callback, value) delivered on the GUI thread

    def __init__(self):
        super().__init__()
        self._call.connect(self._dispatch)
        self.setWindowTitle("Commander Builder")
        self.resize(1200, 800)
        self.settings = QSettings("commander-builder", "app")
        self.db: CardDB | None = None
        self.col: Collection | None = None
        self.files: list[str] = [f for f in (self.settings.value("files") or []) if Path(f).exists()]
        self._threads = []
        self.last_deck = ""

        root = QWidget()
        lay = QVBoxLayout(root)

        # collection
        top = QHBoxLayout()
        self.col_label = QLabel("Cargando base de cartas…")
        add = QPushButton("Agregar CSV/TXT de colección…")
        add.clicked.connect(self.add_files)
        clr = QPushButton("Limpiar")
        clr.clicked.connect(self.clear_files)
        top.addWidget(self.col_label, 1)
        top.addWidget(add)
        top.addWidget(clr)
        lay.addLayout(top)
        self.file_list = QListWidget()
        self.file_list.setMaximumHeight(70)
        lay.addWidget(self.file_list)

        # commander + bracket
        row = QHBoxLayout()
        row.addWidget(QLabel("Comandante:"))
        self.cmd = QLineEdit()
        self.cmd.setPlaceholderText("Ej: Korvold, Fae-Cursed King")
        row.addWidget(self.cmd, 2)
        row.addWidget(QLabel("Partner:"))
        self.partner = QLineEdit()
        self.partner.setPlaceholderText("(opcional)")
        row.addWidget(self.partner, 1)
        self.b3 = QRadioButton("Bracket 3")
        self.b4 = QRadioButton("Bracket 4")
        self.b3.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.b3)
        grp.addButton(self.b4)
        row.addWidget(self.b3)
        row.addWidget(self.b4)
        lay.addLayout(row)

        self.tabs = QTabWidget()
        # Mode A
        a = QWidget()
        al = QVBoxLayout(a)
        self.build_btn = QPushButton("Armar mazo con mi colección")
        self.build_btn.clicked.connect(self.build)
        al.addWidget(self.build_btn)
        self.build_out = QTextBrowser()
        al.addWidget(self.build_out)
        exp = QHBoxLayout()
        copy = QPushButton("Copiar lista (Archidekt/Moxfield)")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.last_deck))
        save = QPushButton("Guardar reporte…")
        save.clicked.connect(lambda: self.save(self.build_out))
        exp.addWidget(copy)
        exp.addWidget(save)
        al.addLayout(exp)
        self.tabs.addTab(a, "A · Armar mazo")
        # Mode B
        b = QWidget()
        bl = QVBoxLayout(b)
        sp = QSplitter(Qt.Horizontal)
        self.deck_in = QPlainTextEdit()
        self.deck_in.setPlaceholderText("Pegá acá la lista del mazo (1 Sol Ring…). Si el comandante está en la lista se detecta solo.")
        self.an_out = QTextBrowser()
        sp.addWidget(self.deck_in)
        sp.addWidget(self.an_out)
        sp.setSizes([350, 850])
        bl.addWidget(sp)
        self.an_btn = QPushButton("Analizar mazo")
        self.an_btn.clicked.connect(self.analyze)
        bl.addWidget(self.an_btn)
        self.tabs.addTab(b, "B · Analizar mazo")
        lay.addWidget(self.tabs, 1)

        self.status = QLabel("")
        lay.addWidget(self.status)
        self.setCentralWidget(root)
        self._set_busy(True)
        self.run(lambda log: CardDB.load(log=log), self._db_loaded)

    # ---------------------------------------------------------- helpers
    def run(self, fn, on_done):
        th = QThread()
        w = Worker(fn)
        w.moveToThread(th)
        th.started.connect(w.run)
        w.log.connect(self.status.setText)
        w.done.connect(lambda v: self._call.emit(on_done, v))
        w.failed.connect(lambda m: self._call.emit(self._error, m))
        for s in (w.done, w.failed):
            s.connect(th.quit)
        th.finished.connect(lambda: self._threads.remove((th, w)) if (th, w) in self._threads else None)
        self._threads.append((th, w))
        th.start()

    def _dispatch(self, fn, value):
        fn(value)

    def _error(self, msg):
        QMessageBox.warning(self, "Error", msg)
        self._set_busy(False)

    def _set_busy(self, busy: bool):
        for b in (self.build_btn, self.an_btn):
            b.setEnabled(not busy and self.db is not None)

    def _db_loaded(self, db):
        self.db = db
        names = sorted({c.name for c in db.cards if c.can_be_commander() and c.legal})
        comp = QCompleter(names, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.cmd.setCompleter(comp)
        comp2 = QCompleter(names, self)
        comp2.setCaseSensitivity(Qt.CaseInsensitive)
        comp2.setFilterMode(Qt.MatchContains)
        self.partner.setCompleter(comp2)
        self.reload_collection()
        self.status.setText(f"Base de cartas lista: {len(db.cards)} cartas.")
        self._set_busy(False)

    def reload_collection(self):
        if not self.db:
            return
        self.col = Collection(self.db)
        for f in self.files:
            try:
                self.col.add_file(f)
            except Exception as e:
                QMessageBox.warning(self, "Error al leer", f"{f}\n{e}")
        self.file_list.clear()
        self.file_list.addItems(self.files)
        self.settings.setValue("files", self.files)
        unk = f" · {len(self.col.unknown)} sin reconocer" if self.col.unknown else ""
        self.col_label.setText(f"Colección: {len(self.col)} cartas distintas{unk}")

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Elegí exports de Deckbox / Archidekt / Moxfield", "", "Listas (*.csv *.txt *.tsv);;Todos (*)")
        self.files += [f for f in fs if f not in self.files]
        self.reload_collection()

    def clear_files(self):
        self.files = []
        self.reload_collection()

    def save(self, view):
        f, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", "reporte.md", "Markdown (*.md)")
        if f:
            Path(f).write_text(view.toMarkdown(), encoding="utf-8")

    def _bracket(self):
        return 4 if self.b4.isChecked() else 3

    # ---------------------------------------------------------- actions
    def build(self):
        cmd, prt, b = self.cmd.text().strip(), self.partner.text().strip() or None, self._bracket()
        if not cmd:
            return QMessageBox.information(self, "Falta el comandante", "Escribí el nombre del comandante.")
        self._set_busy(True)
        self.build_out.setMarkdown("Armando…")
        def job(log):
            eng = Engine(self.db, self.col, log=log)
            return eng.build(cmd, b, prt)
        def done(res):
            self.last_deck = res.decklist()
            self.build_out.setMarkdown(build_report(res))
            self._set_busy(False)
        self.run(job, done)

    def analyze(self):
        deck = parse_text(self.deck_in.toPlainText())
        cmd, prt, b = self.cmd.text().strip() or None, self.partner.text().strip() or None, self._bracket()
        if not deck:
            return QMessageBox.information(self, "Falta el mazo", "Pegá la lista del mazo.")
        self._set_busy(True)
        self.an_out.setMarkdown("Analizando…")
        def job(log):
            return Engine(self.db, self.col, log=log).analyze(deck, cmd, b, prt)
        def done(res):
            self.an_out.setMarkdown(analysis_report(res))
            self._set_busy(False)
        self.run(job, done)


def main():
    app = QApplication(sys.argv)
    w = Main()
    w.show()
    sys.exit(app.exec())
