"""Вкладка «Заказы»: очередь клиентов."""
from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QFileDialog, QDateEdit, QDialog, QDialogButtonBox,
                               QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QSpinBox, QTextEdit, QVBoxLayout, QWidget)

from .editor import button, label
from .extras import order_sheet, show_stats
from .library import confirm, current_id
from .i18n import tr

STATUSES = ["В очереди", "В работе", "Примерка", "Готов", "Выдан"]


class OrderDialog(QDialog):
    def __init__(self, db, order, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Заказ"))
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        o = dict(order) if order else {}
        self.client = QLineEdit(o.get("client", ""))
        self.contact = QLineEdit(o.get("contact", ""), placeholderText=tr("телефон, телеграм…"))
        self.request = QTextEdit(acceptRichText=False, plainText=o.get("request", ""))
        self.notes = QTextEdit(acceptRichText=False, plainText=o.get("notes", ""),
                               placeholderText=tr("мерки, ткань, предоплата…"))
        self.measures = QLineEdit(o.get("measures") or "", placeholderText=tr("рост / грудь / талия / бёдра"))
        self.prepaid = QSpinBox(maximum=100_000_000, singleStep=500)
        self.prepaid.setValue(o.get("prepaid") or 0)
        self.deadline = QDateEdit(calendarPopup=True, displayFormat="dd.MM.yyyy")
        self.deadline.setDate(QDate.fromString(o["deadline"], Qt.ISODate) if o
                              else QDate.currentDate().addDays(14))
        self.price = QSpinBox(maximum=100_000_000, singleStep=500)
        self.price.setValue(o.get("price", 0))
        self.status = QComboBox()
        for status in STATUSES:
            self.status.addItem(tr(status), status)
        self.status.setCurrentIndex(self.status.findData(o.get("status", STATUSES[0])))
        self.urgent = QCheckBox(tr("Срочный"), checked=bool(o.get("urgent")))
        self.work = QComboBox()
        self.work.addItem(tr("Нет"), None)
        for r in db.all("SELECT id,name FROM works WHERE deleted=0 OR id=? ORDER BY name",
                        o.get("work_id")):
            self.work.addItem(r["name"], r["id"])
        self.work.setCurrentIndex(max(0, self.work.findData(o.get("work_id"))))
        self.db = db
        names = [r["client"] for r in db.all("SELECT DISTINCT client FROM orders")]
        completer = QCompleter(names, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.activated.connect(self.autofill)
        self.client.setCompleter(completer)
        self.client.editingFinished.connect(lambda: self.autofill(self.client.text()))
        for title, widget in ((tr("Заказчик*"), self.client), (tr("Контакт"), self.contact),
                              (tr("Мерки"), self.measures), (tr("Просьба"), self.request), (tr("Пометки"), self.notes),
                              (tr("Срок"), self.deadline), (tr("Цена"), self.price), (tr("Предоплата"), self.prepaid),
                              (tr("Статус"), self.status), (tr("Эскиз"), self.work), ("", self.urgent)):
            form.addRow(title, widget)
        buttons = QDialogButtonBox()
        buttons.addButton(button(tr("Сохранить"), name="primary"), QDialogButtonBox.AcceptRole)
        buttons.addButton(button(tr("Отмена")), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def autofill(self, name):
        """Контакт и мерки из прошлого заказа этого клиента, если поля пустые."""
        row = self.db.one("SELECT contact, measures FROM orders WHERE client=? ORDER BY id DESC",
                          name.strip())
        if row:
            for field, value in ((self.contact, row["contact"]), (self.measures, row["measures"])):
                if not field.text():
                    field.setText(value or "")

    def accept(self):
        if self.client.text().strip():
            super().accept()
        else:
            self.client.setFocus()
            self.client.setPlaceholderText(tr("Введи имя заказчика"))

    def values(self):
        return (self.client.text().strip(), self.contact.text().strip(),
                self.request.toPlainText(), self.notes.toPlainText(),
                self.deadline.date().toString(Qt.ISODate), self.price.value(),
                self.status.currentData(), int(self.urgent.isChecked()), self.work.currentData(),
                self.measures.text().strip(), self.prepaid.value())


class Orders(QWidget):
    open_work = Signal(int)

    def __init__(self, db):
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(label(tr("Очередь заказов"), "title"))
        top.addStretch()
        self.show_done = QCheckBox(tr("Показывать выданные"))
        self.show_done.toggled.connect(lambda: self.refresh())
        self.search = QLineEdit(placeholderText=tr("Заказчик, просьба…"))
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(lambda: self.refresh())
        self.filter = QComboBox()
        for status in ["Все статусы", *STATUSES]:
            self.filter.addItem(tr(status), status)
        self.filter.currentIndexChanged.connect(lambda: self.refresh())
        top.addWidget(self.search)
        top.addWidget(self.filter)
        top.addWidget(self.show_done)
        top.addWidget(button(tr("+ Новый заказ"), lambda: self.edit(None), "primary"))
        layout.addLayout(top)
        self.summary = label("", "muted")
        layout.addWidget(self.summary)
        self.list = QListWidget()
        self.list.setSpacing(3)
        self.list.setWordWrap(True)
        self.list.itemDoubleClicked.connect(lambda i: self.edit(i.data(Qt.UserRole)))
        layout.addWidget(self.list, 1)
        second = QHBoxLayout()
        second.addWidget(button(tr("Открыть эскиз"), self.sketch))
        second.addWidget(button(tr("Бланк PDF"), self.sheet))
        second.addWidget(button(tr("Статистика"), lambda: show_stats(self.db, self)))
        second.addStretch()
        bar = QHBoxLayout()
        bar.addWidget(button(tr("▲ Выше"), lambda: self.move(-1)))
        bar.addWidget(button(tr("▼ Ниже"), lambda: self.move(1)))
        bar.addWidget(button(tr("Изменить"), self.edit_current))
        bar.addWidget(button(tr("Следующий статус"), self.advance))

        bar.addStretch()
        bar.addWidget(button(tr("Удалить"), self.delete, "danger"))
        layout.addLayout(bar)
        layout.addLayout(second)

    def rows(self):
        needle, status = self.search.text().casefold(), self.filter.currentData()
        rows = []
        for r in self.db.all("SELECT * FROM orders ORDER BY position, id"):
            hidden = r["status"] == "Выдан" and not self.show_done.isChecked() and status != "Выдан"
            text = f"{r['client']} {r['request']} {r['contact']}".casefold()
            if not hidden and needle in text and status in ("Все статусы", r["status"]):
                rows.append(r)
        return rows

    def refresh(self, select=None):
        select = select or current_id(self.list)
        self.list.clear()
        rows = self.rows()
        today = QDate.currentDate().toString(Qt.ISODate)
        for n, r in enumerate(rows, 1):
            date = QDate.fromString(r["deadline"], Qt.ISODate).toString("dd.MM.yyyy")
            late = r["deadline"] < today and r["status"] not in ("Готов", "Выдан")
            flags = (tr("   ·   СРОЧНО") if r["urgent"] else "") + (tr("   ·   ПРОСРОЧЕН") if late else "")
            text = (tr('{}. {}  —  {}{}\n{}\nСрок: {}   Цена: {}   Остаток: {}   {}').format(n, r['client'], tr(r['status']), flags, (r['request'] or '').strip()[:140], date, r['price'], r['price'] - (r['prepaid'] or 0), r['contact'] or ''))
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, r["id"])
            item.setToolTip(r["notes"] or "")
            if late:
                item.setForeground(QColor("#8c2f2f"))
            self.list.addItem(item)
            if r["id"] == select:
                self.list.setCurrentItem(item)
        total = sum(r["price"] for r in rows if r["status"] != "Выдан")
        active = sum(r["status"] != "Выдан" for r in rows)
        self.summary.setText(tr('Активных: {}   ·   на сумму: {}').format(active, total))

    def edit(self, order_id):
        order = self.db.one("SELECT * FROM orders WHERE id=?", order_id)
        dialog = OrderDialog(self.db, order, self)
        if not dialog.exec():
            return
        if order:
            self.db.run("UPDATE orders SET client=?,contact=?,request=?,notes=?,deadline=?,"
                        "price=?,status=?,urgent=?,work_id=?,measures=?,prepaid=? WHERE id=?", *dialog.values(), order_id)
        else:
            order_id = self.db.run(
                "INSERT INTO orders(client,contact,request,notes,deadline,price,status,urgent,"
                "work_id,measures,prepaid,position) VALUES(?,?,?,?,?,?,?,?,?,?,?,"
                "(SELECT COALESCE(MAX(position),0)+1 FROM orders))", *dialog.values())
        self.refresh(order_id)

    def edit_current(self):
        if oid := current_id(self.list):
            self.edit(oid)

    def move(self, step):
        rows, oid = self.rows(), current_id(self.list)
        ids = [r["id"] for r in rows]
        if oid not in ids or not 0 <= ids.index(oid) + step < len(ids):
            return
        a, b = rows[ids.index(oid)], rows[ids.index(oid) + step]
        self.db.run("UPDATE orders SET position=? WHERE id=?", b["position"], a["id"])
        self.db.run("UPDATE orders SET position=? WHERE id=?", a["position"], b["id"])
        self.refresh(oid)

    def advance(self):
        if oid := current_id(self.list):
            status = self.db.one("SELECT status FROM orders WHERE id=?", oid)["status"]
            status = STATUSES[min(STATUSES.index(status) + 1, len(STATUSES) - 1)]
            self.db.run("UPDATE orders SET status=? WHERE id=?", status, oid)
            self.refresh(oid)

    def sketch(self):
        if oid := current_id(self.list):
            work_id = self.db.one("SELECT work_id FROM orders WHERE id=?", oid)["work_id"]
            if work_id:
                self.open_work.emit(work_id)
            else:
                QMessageBox.information(self, tr("Эскиз"), tr("Выбери эскиз в «Изменить»."))

    def sheet(self):
        order = self.db.one("SELECT * FROM orders WHERE id=?", current_id(self.list))
        if not order:
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Бланк"), f"order_{order['id']}.pdf", "PDF (*.pdf)")
        if path:
            work = self.db.one("SELECT thumb FROM works WHERE id=?", order["work_id"])
            order_sheet(path, order, work["thumb"] if work else None)

    def delete(self):
        if (oid := current_id(self.list)) and confirm(self, tr("Удалить заказ?")):
            self.db.run("DELETE FROM orders WHERE id=?", oid)
            self.refresh()
