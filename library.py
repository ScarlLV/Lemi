"""Вкладки «Работы» и «Коллекции»."""
import shutil

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout, QWidget)

from .editor import button, label
from .studio import Moodboard, board_folder
from .tech import lookbook_pdf
from .i18n import tr


def work_grid():
    grid = QListWidget()
    grid.setViewMode(QListWidget.IconMode)
    grid.setResizeMode(QListWidget.Adjust)
    grid.setMovement(QListWidget.Static)
    grid.setIconSize(QSize(180, 210))
    grid.setGridSize(QSize(210, 270))
    grid.setWordWrap(True)
    return grid


def fill_grid(grid, rows):
    grid.clear()
    for row in rows:
        pix = QPixmap()
        pix.loadFromData(row["thumb"])
        pix = pix.scaled(180, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        mark = tr("черновик") if row["draft"] else tr("готово")
        star = "★ " if row["favorite"] else ""
        tags = f"\n{row['tags']}" if row["tags"] else ""
        item = QListWidgetItem(QIcon(pix), f"{star}{row['name']}\n{mark} · {row['updated'][:10]}{tags}")
        item.setData(Qt.UserRole, row["id"])
        item.setTextAlignment(Qt.AlignHCenter)
        grid.addItem(item)


def current_id(widget):
    item = widget.currentItem()
    return item.data(Qt.UserRole) if item else None


def confirm(parent, text):
    return QMessageBox.question(parent, "Подтверждение", text) == QMessageBox.Yes


class Works(QWidget):
    open_work = Signal(int)
    deleted = Signal(int)
    changed = Signal()
    renamed = Signal(int, str)

    def __init__(self, db):
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(label(tr("Мои работы"), "title"))
        top.addStretch()
        self.search = QLineEdit(placeholderText=tr("Название или тег…"))
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self.refresh)
        self.kind = QComboBox()
        self.kind.addItems([tr("Все"), tr("Готовые"), tr("Черновики"), tr("Избранные"), tr("Корзина")])
        self.kind.currentIndexChanged.connect(self.refresh)
        self.order = QComboBox()
        self.order.addItems([tr("Сначала новые"), tr("По названию")])
        self.order.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.order)
        top.addWidget(self.search)
        top.addWidget(self.kind)
        layout.addLayout(top)
        self.grid = work_grid()
        self.grid.itemDoubleClicked.connect(lambda i: self.open_work.emit(i.data(Qt.UserRole)))
        layout.addWidget(self.grid, 1)
        self.empty = label(tr("Здесь появятся сохранённые дизайны"), "muted")
        layout.addWidget(self.empty)
        bar = QHBoxLayout()
        bar.addWidget(button(tr("Открыть"), self.open_current, "primary"))
        bar.addWidget(button(tr("Дублировать"), self.duplicate))
        bar.addWidget(button(tr("Переименовать"), self.rename))
        bar.addWidget(button(tr("★ Избранное"), self.favorite))
        bar.addWidget(button(tr("Теги…"), self.tag))
        bar.addWidget(button(tr("В коллекцию…"), self.move))
        self.restore_button = button(tr("Вернуть из корзины"), self.restore, "primary")
        self.restore_button.hide()
        bar.addWidget(self.restore_button)
        bar.addStretch()
        bar.addWidget(button(tr("Удалить"), self.delete, "danger"))
        layout.addLayout(bar)

    def refresh(self, *_):
        needle = self.search.text().casefold()
        kind = self.kind.currentIndex()
        rows = [r for r in self.db.all("SELECT * FROM works ORDER BY updated DESC, id DESC")
                if needle in f"{r['name']} {r['tags']}".casefold()
                and bool(r["deleted"]) == (kind == 4)
                and (kind in (0, 4) or (r["favorite"] if kind == 3 else r["draft"] == kind - 1))]
        if self.order.currentIndex():
            rows.sort(key=lambda r: r["name"].casefold())
        fill_grid(self.grid, rows)
        self.restore_button.setVisible(kind == 4)
        self.empty.setVisible(not rows)

    def open_current(self):
        if work_id := current_id(self.grid):
            self.open_work.emit(work_id)

    def duplicate(self):
        if work_id := current_id(self.grid):
            self.db.run("INSERT INTO works(name,draft,data,thumb,collection_id) "
                        "SELECT name || ?,draft,data,thumb,collection_id "
                        "FROM works WHERE id=?", tr(" (копия)"), work_id)
            self.refresh()

    def favorite(self):
        if work_id := current_id(self.grid):
            self.db.run("UPDATE works SET favorite = 1 - favorite WHERE id=?", work_id)
            self.refresh()

    def tag(self):
        if work_id := current_id(self.grid):
            old = self.db.one("SELECT tags FROM works WHERE id=?", work_id)["tags"]
            text, ok = QInputDialog.getText(self, tr("Теги"), tr("Через запятую:"), text=old)
            if ok:
                self.db.run("UPDATE works SET tags=? WHERE id=?", text.strip(), work_id)
                self.refresh()

    def rename(self):
        if work_id := current_id(self.grid):
            old = self.db.one("SELECT name FROM works WHERE id=?", work_id)["name"]
            name, ok = QInputDialog.getText(self, tr("Работа"), tr("Название:"), text=old)
            if ok and name.strip():
                self.db.run("UPDATE works SET name=? WHERE id=?", name.strip(), work_id)
                self.renamed.emit(work_id, name.strip())
                self.refresh()

    def move(self):
        if not (work_id := current_id(self.grid)):
            return
        rows = self.db.all("SELECT id,name FROM collections ORDER BY name")
        names = [tr("0. Без коллекции")] + [f"{n}. {r['name']}" for n, r in enumerate(rows, 1)]
        choice, ok = QInputDialog.getItem(self, tr("Коллекция"), tr("Куда положить:"), names, 0, False)
        if ok:
            index = names.index(choice)
            self.db.run("UPDATE works SET collection_id=? WHERE id=?",
                        rows[index - 1]["id"] if index else None, work_id)
            self.changed.emit()

    def delete(self):
        """Первое удаление отправляет в корзину, из корзины удаляет навсегда."""
        if not (work_id := current_id(self.grid)):
            return
        if self.kind.currentIndex() == 4:
            if not confirm(self, tr("Удалить работу навсегда?")):
                return
            self.db.run("DELETE FROM works WHERE id=?", work_id)
        else:
            self.db.run("UPDATE works SET deleted=1 WHERE id=?", work_id)
        self.deleted.emit(work_id)
        self.refresh()

    def restore(self):
        if work_id := current_id(self.grid):
            self.db.run("UPDATE works SET deleted=0 WHERE id=?", work_id)
            self.refresh()


class Collections(QWidget):
    open_work = Signal(int)
    changed = Signal()

    def __init__(self, db):
        super().__init__()
        self.db = db
        layout = QHBoxLayout(self)
        left = QVBoxLayout()
        left.addWidget(label(tr("Коллекции"), "title"))
        self.list = QListWidget()
        self.list.setFixedWidth(250)
        self.list.currentItemChanged.connect(self.show_works)
        left.addWidget(self.list, 1)
        left.addWidget(button(tr("+ Новая коллекция"), self.create, "primary"))
        left.addWidget(button(tr("Переименовать"), self.rename))
        left.addWidget(button(tr("Описание"), self.describe))
        left.addWidget(button(tr("Удалить"), self.delete, "danger"))
        layout.addLayout(left)
        right = QVBoxLayout()
        self.header = label("", "title")
        self.about = label("", "muted")
        self.about.setWordWrap(True)
        right.addWidget(self.header)
        right.addWidget(self.about)
        self.grid = work_grid()
        self.grid.itemDoubleClicked.connect(lambda i: self.open_work.emit(i.data(Qt.UserRole)))
        right.addWidget(self.grid, 1)
        bar = QHBoxLayout()
        bar.addWidget(button(tr("+ Добавить работу"), self.add_work, "primary"))
        bar.addWidget(button(tr("Убрать из коллекции"), self.remove_work))
        bar.addStretch()
        bar.addWidget(button(tr("Мудборд"), self.moodboard))
        bar.addWidget(button(tr("Лукбук PDF"), self.lookbook))
        right.addLayout(bar)
        layout.addLayout(right, 1)

    def refresh(self, select=None):
        select = select or current_id(self.list)
        self.list.blockSignals(True)
        self.list.clear()
        for r in self.db.all("SELECT c.*, COUNT(w.id) n FROM collections c LEFT JOIN works w "
                             "ON w.collection_id=c.id AND w.deleted=0 GROUP BY c.id ORDER BY c.name"):
            item = QListWidgetItem(f"{r['name']}  ({r['n']})")
            item.setData(Qt.UserRole, r["id"])
            self.list.addItem(item)
            if r["id"] == select:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        if not self.list.currentItem() and self.list.count():
            self.list.setCurrentRow(0)
        self.show_works()

    def show_works(self, *_):
        row = self.db.one("SELECT * FROM collections WHERE id=?", current_id(self.list))
        self.header.setText(row["name"] if row else tr("Создай первую коллекцию"))
        self.about.setText(row["description"] if row else "")
        fill_grid(self.grid, self.db.all("SELECT * FROM works WHERE deleted=0 AND collection_id=?", row["id"])
                  if row else [])

    def ask_name(self, current=""):
        name, ok = QInputDialog.getText(self, tr("Коллекция"), tr("Название:"), text=current)
        return name.strip() if ok else ""

    def create(self):
        if name := self.ask_name():
            new_id = self.db.run("INSERT INTO collections(name) VALUES(?)", name)
            self.refresh(new_id)
            self.changed.emit()

    def rename(self):
        cid = current_id(self.list)
        if not cid:
            return
        row = self.db.one("SELECT name FROM collections WHERE id=?", cid)
        if name := self.ask_name(row["name"]):
            self.db.run("UPDATE collections SET name=? WHERE id=?", name, cid)
            self.refresh()
            self.changed.emit()

    def describe(self):
        cid = current_id(self.list)
        if not cid:
            return
        row = self.db.one("SELECT description FROM collections WHERE id=?", cid)
        text, ok = QInputDialog.getMultiLineText(self, tr("Задумка"), tr("Описание:"), row["description"])
        if ok:
            self.db.run("UPDATE collections SET description=? WHERE id=?", text.strip(), cid)
            self.show_works()

    def delete(self):
        cid = current_id(self.list)
        if cid and confirm(self, tr("Удалить коллекцию? Работы останутся в «Работах».")):
            self.db.run("DELETE FROM collections WHERE id=?", cid)
            # номер может достаться новой коллекции, чужие картинки ей не нужны
            shutil.rmtree(board_folder(cid), ignore_errors=True)
            self.refresh()
            self.changed.emit()

    def add_work(self):
        cid = current_id(self.list)
        if not cid:
            return
        rows = self.db.all("SELECT id,name FROM works WHERE deleted=0 AND collection_id IS NOT ? ORDER BY name", cid)
        if not rows:
            QMessageBox.information(self, tr("Коллекция"), tr("Нет других сохранённых работ."))
            return
        names = [f"{n}. {r['name']}" for n, r in enumerate(rows, 1)]
        choice, ok = QInputDialog.getItem(self, tr("Добавить"), tr("Работа:"), names, 0, False)
        if ok:
            self.db.run("UPDATE works SET collection_id=? WHERE id=?",
                        cid, rows[names.index(choice)]["id"])
            self.refresh()
            self.changed.emit()

    def remove_work(self):
        if work_id := current_id(self.grid):
            self.db.run("UPDATE works SET collection_id=NULL WHERE id=?", work_id)
            self.refresh()
            self.changed.emit()

    def moodboard(self):
        row = self.db.one("SELECT * FROM collections WHERE id=?", current_id(self.list))
        if row:
            Moodboard(row["id"], row["name"], self).exec()

    def lookbook(self):
        row = self.db.one("SELECT * FROM collections WHERE id=?", current_id(self.list))
        if not row:
            return
        works = self.db.all("SELECT name, thumb AS image FROM works WHERE deleted=0 AND collection_id=?", row["id"])
        if not works:
            QMessageBox.information(self, tr("Лукбук"), tr("В коллекции пока нет работ."))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Лукбук"), "lookbook.pdf", "PDF (*.pdf)")
        if path:
            lookbook_pdf(path, row["name"], row["description"], works)
