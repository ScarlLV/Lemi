import sys
from pathlib import Path

from PySide6.QtCore import QDate, QProcess, Qt
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QMainWindow,
                               QMessageBox, QStackedWidget, QVBoxLayout, QWidget)

from .db import DATA_DIR, ROOT, Database
from .editor import Editor, button, label
from .extras import StockDialog
from .tour import start_tour
from .settings import SettingsDialog, apply_theme, load
from .library import Collections, Works, confirm
from .orders import Orders
from . import i18n
from .i18n import tr


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Lemi 0.1")
        self.resize(1360, 840)
        db = self.db = Database()
        db.daily_backup()
        self.editor, self.works = Editor(db), Works(db)
        self.collections, self.orders = Collections(db), Orders(db)
        self.pages = [self.editor, self.works, self.collections, self.orders]

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        side = self.sidebar = QFrame(objectName="sidebar")
        side.setFixedWidth(150)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(0, 12, 1, 12)
        nav.addWidget(label("LEMI", "brand"))
        nav.addSpacing(16)
        self.stack = QStackedWidget()
        self.nav = QButtonGroup(self)
        for n, (title, page) in enumerate(zip((tr("Создать"), tr("Работы"), tr("Коллекции"), tr("Заказы")), self.pages)):
            b = button(title, lambda n=n: self.show_page(n), "nav")
            b.setCheckable(True)
            self.nav.addButton(b, n)
            nav.addWidget(b)
            self.stack.addWidget(page)
        nav.addStretch()
        nav.addWidget(button(tr("Настройки"), self.open_settings, "nav"))
        nav.addWidget(button(tr("Обучение"), lambda: start_tour(self), "nav"))
        nav.addWidget(button(tr("Склад тканей"), lambda: StockDialog(self.db, self).exec(), "nav"))
        nav.addWidget(button(tr("Копия базы…"), self.backup, "nav"))
        nav.addWidget(button(tr("Восстановить…"), self.restore, "nav"))
        nav.addWidget(label(tr("v0.1 · офлайн"), "muted"))
        layout.addWidget(side)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.works.open_work.connect(self.open_work)
        self.collections.open_work.connect(self.open_work)
        self.orders.open_work.connect(self.open_work)
        self.works.deleted.connect(self.work_deleted)
        self.collections.changed.connect(self.sync_collection)
        self.works.changed.connect(self.sync_collection)
        self.works.renamed.connect(self.work_renamed)
        self.show_page(0)

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Резервная копия"), "lemi_backup.db", "Lemi (*.db)")
        if path:
            if Path(path).resolve() == (DATA_DIR / "lemi.db").resolve():
                QMessageBox.warning(self, tr("Копия"), tr("Выбери другой файл, это сама база."))
                return
            self.db.backup(path)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Восстановить"), "", "Lemi (*.db)")
        if not path or not confirm(self, tr("Заменить все текущие работы и заказы данными из копии?")):
            return
        if not self.editor.confirm_discard():
            return
        self.db.backup(DATA_DIR / "before_restore.db")
        if not self.db.restore(path):
            QMessageBox.warning(self, tr("Восстановление"), tr("Это не резервная копия Lemi."))
            return
        Database()  # добавит новые столбцы в старую копию
        self.editor.open(None)
        self.show_page(0)

    def open_settings(self):
        if SettingsDialog(self).exec():
            apply_theme()
            if load()["lang"] != i18n.LANG:
                return self.restart()
            self.editor.saver.start(load()["autosave"] * 1000)

    def restart(self):
        """Новый язык применяется после перезапуска."""
        if not self.editor.confirm_discard():
            return
        self.editor.dirty = False
        args = [] if getattr(sys, "frozen", False) else [str(ROOT / "main.py")]
        QProcess.startDetached(sys.executable, args)
        self.close()

    def remind(self):
        """Заказы, срок которых прошёл или наступит в ближайшие три дня."""
        days = load()["remind_days"]
        if not days:
            return
        limit = QDate.currentDate().addDays(days).toString(Qt.ISODate)
        rows = self.db.all("SELECT client, deadline FROM orders WHERE status NOT IN "
                           "('Готов','Выдан') AND deadline <= ? ORDER BY deadline", limit)
        if rows:
            lines = [f"{QDate.fromString(r['deadline'], Qt.ISODate).toString('dd.MM')}  —  {r['client']}"
                     for r in rows[:10]]
            QMessageBox.information(self, tr("Сроки горят"), "\n".join(lines))

    def show_page(self, index):
        self.nav.button(index).setChecked(True)
        page = self.pages[index]
        if page is self.editor:
            self.editor.refresh_collections()
        else:
            page.refresh()
        self.stack.setCurrentIndex(index)

    def open_work(self, work_id):
        if work_id != self.editor.work_id:
            if not self.editor.confirm_discard():
                return
            self.editor.open(work_id)
        self.show_page(0)

    def work_deleted(self, work_id):
        if work_id == self.editor.work_id:
            self.editor.open(None)

    def work_renamed(self, work_id, name):
        if work_id == self.editor.work_id:
            self.editor.name.setText(name)

    def sync_collection(self):
        """Коллекцию открытой работы могли поменять на другой вкладке."""
        if self.editor.work_id:
            row = self.editor.db.one("SELECT collection_id FROM works WHERE id=?", self.editor.work_id)
            self.editor.refresh_collections(row["collection_id"] or -1)

    def closeEvent(self, event):
        if self.editor.confirm_discard():
            event.accept()
        else:
            event.ignore()
