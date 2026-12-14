"""Слои, библиотека принтов, склад тканей, статистика и бланк заказа."""
from PySide6.QtCore import QDate, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .db import DATA_DIR
from .settings import load
from .tech import _text, _writer
from .i18n import tr

NAMES = {"path": tr("Штрих"), "line": tr("Линия"), "rect": tr("Квадрат"), "ellipse": tr("Круг"),
         "image": tr("Принт"), "shape": tr("Форма")}


def _button(text, action, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.clicked.connect(lambda: action())
    return b


class Layers(QWidget):
    def __init__(self, canvas, select_tool):
        super().__init__()
        self.canvas, self.select_tool, self.items = canvas, select_tool, []
        box = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.itemClicked.connect(self.pick)
        box.addWidget(self.list, 1)
        for row in (((tr("Выше"), lambda: self.move(1)), (tr("Ниже"), lambda: self.move(-1))),
                    ((tr("Скрыть / показать"), lambda: self.toggle("hidden")),),
                    ((tr("Замок"), lambda: self.toggle("locked")), (tr("Удалить"), self.delete))):
            line = QHBoxLayout()
            for text, action in row:
                line.addWidget(_button(text, action))
            box.addLayout(line)
        self.bottom = box
        canvas.layers_changed.connect(lambda: QTimer.singleShot(0, self.refresh))

    def refresh(self):
        row = self.list.currentRow()
        self.list.clear()
        self.items = list(reversed(self.canvas.elements()))
        for item in self.items:
            e = item.data(0)
            title = NAMES.get(e["type"]) or tr(e.get("name", "")) or e.get("text", "")
            if e["type"] == "note":
                title = tr('Выноска {}').format(e['text'])
            marks = (tr("  (скрыт)") if e.get("hidden") else "") + (tr("  (замок)") if e.get("locked") else "")
            self.list.addItem(title + marks)
        self.list.setCurrentRow(min(row, self.list.count() - 1))

    def current(self):
        row = self.list.currentRow()
        return self.items[row] if 0 <= row < len(self.items) else None

    def pick(self, *_):
        item = self.current()
        if item:
            self.select_tool()
            self.canvas.scene().clearSelection()
            item.setSelected(True)

    def toggle(self, key):
        if item := self.current():
            before = self.canvas.snapshot()
            self.canvas.replace(item, **{key: not item.data(0).get(key)})
            self.canvas.commit(before)
            self.refresh()

    def move(self, step):
        item = self.current()
        order = self.canvas.elements()
        if item not in order or not 0 <= order.index(item) + step < len(order):
            return
        before = self.canvas.snapshot()
        other = order[order.index(item) + step]
        z, oz = item.zValue(), other.zValue()
        item.setZValue(oz)
        other.setZValue(z)
        row = self.list.currentRow() - step
        self.canvas.commit(before)
        self.refresh()
        self.list.setCurrentRow(row)

    def delete(self):
        if item := self.current():
            before = self.canvas.snapshot()
            self.canvas.scene().removeItem(item)
            self.canvas.commit(before)


class PrintsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Мои принты"))
        self.resize(560, 420)
        self.path = None
        box = QVBoxLayout(self)
        self.list = QListWidget(viewMode=QListWidget.IconMode, iconSize=QSize(100, 100))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        for file in sorted((DATA_DIR / "prints").glob("*.png")):
            item = QListWidgetItem(QIcon(str(file)), "")
            item.setData(Qt.UserRole, str(file))
            self.list.addItem(item)
        self.list.itemDoubleClicked.connect(lambda *_: self.choose())
        box.addWidget(QLabel(tr("Всё, что загружено через «Принт…», остаётся здесь")))
        box.addWidget(self.list)
        line = QHBoxLayout()
        line.addWidget(_button(tr("Добавить на изделие"), self.choose, "primary"))
        line.addWidget(_button(tr("Удалить из библиотеки"), self.remove, "danger"))
        box.addLayout(line)

    def choose(self):
        if item := self.list.currentItem():
            self.path = item.data(Qt.UserRole)
            self.accept()

    def remove(self):
        from pathlib import Path
        if item := self.list.currentItem():
            Path(item.data(Qt.UserRole)).unlink(missing_ok=True)
            self.list.takeItem(self.list.row(item))


def number(text):
    try:
        return max(0.0, float(text.replace(",", ".")))
    except ValueError:
        return 0.0


class StockDialog(QDialog):
    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(tr("Склад тканей"))
        self.resize(560, 420)
        box = QVBoxLayout(self)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Ткань"), tr("Цена за метр"), tr("Остаток, м")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for r in db.all("SELECT * FROM fabrics ORDER BY name"):
            self.add(r["name"], f"{r['price']:g}", f"{r['meters']:g}", r["id"])
        box.addWidget(self.table)
        box.addWidget(QLabel(tr("Красным отмечены ткани, которых меньше 2 м")))
        line = QHBoxLayout()
        line.addWidget(_button(tr("+ Ткань"), lambda: self.add(tr("Новая ткань"), "0", "0")))
        line.addWidget(_button(tr("Удалить строку"), lambda: self.table.removeRow(self.table.currentRow())))
        line.addStretch()
        line.addWidget(_button(tr("Сохранить"), self.accept, "primary"))
        box.addLayout(line)

    def add(self, name, price, meters, fabric_id=None):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, value in enumerate((name, price, meters)):
            cell = QTableWidgetItem(value)
            cell.setData(Qt.UserRole, fabric_id)
            if column == 2 and number(value) < 2:
                cell.setForeground(QColor("#8c2f2f"))
            self.table.setItem(row, column, cell)

    def accept(self):
        self.table.setCurrentItem(None)  # завершает редактирование ячейки
        keep = []
        for row in range(self.table.rowCount()):
            name, price, meters = (self.table.item(row, c).text() for c in range(3))
            fabric_id = self.table.item(row, 0).data(Qt.UserRole)
            values = (name.strip() or tr("Без названия"), number(price), number(meters))
            if fabric_id:
                self.db.run("UPDATE fabrics SET name=?,price=?,meters=? WHERE id=?", *values, fabric_id)
            else:
                fabric_id = self.db.run("INSERT INTO fabrics(name,price,meters) VALUES(?,?,?)", *values)
            keep.append(fabric_id)
        for r in self.db.all("SELECT id FROM fabrics"):
            if r["id"] not in keep:
                self.db.run("DELETE FROM fabrics WHERE id=?", r["id"])
        super().accept()


def show_stats(db, parent):
    rows = db.all("SELECT * FROM orders")
    done = [r for r in rows if r["status"] == "Выдан"]
    active = [r for r in rows if r["status"] != "Выдан"]
    lines = [tr('Всего заказов: {}   (активных: {})').format(len(rows), len(active)),
             tr('Выдано на сумму: {}').format(format(sum(r['price'] for r in done), ',')),
             tr('Предоплат по активным: {}').format(format(sum(r['prepaid'] or 0 for r in active), ',')),
             tr('Ещё должны доплатить: {}').format(format(sum(r['price'] - (r['prepaid'] or 0) for r in active), ',')), ""]
    months = {}
    for r in done:
        key = r["deadline"][:7]
        months[key] = months.get(key, 0) + r["price"]
    if months:
        lines.append(tr("Выданные заказы по месяцу срока:"))
        lines += [f"  {m[5:]}.{m[:4]}: {v:,}" for m, v in sorted(months.items())[-6:]]
    QMessageBox.information(parent, tr("Статистика"), "\n".join(lines))


def order_sheet(path, order, thumb):
    writer = _writer(path)
    p = QPainter(writer)
    _text(p, 0, 0, tr('{}  ·  Бланк заказа № {}').format(load()['brand'], order['id']), 18, True, height=36)
    deadline = QDate.fromString(order["deadline"], Qt.ISODate).toString("dd.MM.yyyy")
    price, paid = order["price"], order["prepaid"] or 0
    y = 55
    for title, value, height in ((tr("Заказчик"), order["client"], 30), (tr("Контакт"), order["contact"], 30),
                                 (tr("Мерки"), order["measures"], 45), (tr("Заказ"), order["request"], 130),
                                 (tr("Срок"), deadline, 30), (tr("Стоимость"), f"{price:,}", 30),
                                 (tr("Предоплата"), f"{paid:,}", 30), (tr("Остаток"), f"{price - paid:,}", 30)):
        _text(p, 0, y, title, 10, True, 150, height)
        _text(p, 160, y, str(value or ""), 10, False, 520, height)
        y += height
    if thumb:
        p.drawImage(QRectF(200, y + 10, 290, 338), QImage.fromData(thumb))
    _text(p, 0, 870, tr("Заказчик: ______________"), width=340)
    _text(p, 370, 870, tr("Исполнитель: ______________"), width=320)
    p.end()
