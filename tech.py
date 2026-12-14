"""Мерки, себестоимость и PDF: техкарта изделия и лукбук коллекции."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLabel, QMessageBox, QPushButton)
from .settings import load
from .i18n import tr

SIZES = {"XS (40)": (80, 62, 86), "S (42)": (84, 66, 92), "M (44)": (88, 70, 96),
         "L (46)": (92, 74, 100), "XL (48)": (96, 78, 104), "XXL (50)": (100, 82, 108)}

FIELDS = (("chest", tr("Грудь, см"), 88), ("waist", tr("Талия, см"), 70), ("hips", tr("Бёдра, см"), 96),
          ("length", tr("Длина изделия, см"), 65), ("sleeve", tr("Длина рукава, см"), 0),
          ("meters", tr("Расход ткани, м"), 1.5), ("meter_price", tr("Цена за метр"), 0),
          ("extras", tr("Фурнитура, сумма"), 0), ("hours", tr("Часы работы"), 0),
          ("rate", tr("Ставка за час"), 0), ("markup", tr("Наценка, %"), 50))


def costs(t):
    cost = t.get("meters", 0) * t.get("meter_price", 0) + t.get("extras", 0) \
        + t.get("hours", 0) * t.get("rate", 0)
    return cost, cost * (1 + t.get("markup", 0) / 100)


class TechDialog(QDialog):
    def __init__(self, tech, parent=None, db=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(tr("Мерки и себестоимость"))
        self.setMinimumWidth(360)
        form = QFormLayout(self)
        self.size = QComboBox()
        self.size.addItems(SIZES)
        self.size.setCurrentText(tech.get("size", "M (44)"))
        self.size.textActivated.connect(self.apply_size)
        form.addRow(tr("Размер"), self.size)
        self.boxes = {}
        for key, title, default in FIELDS:
            box = QDoubleSpinBox(maximum=10_000_000, decimals=1)
            box.setValue(tech.get(key, default))
            box.valueChanged.connect(self.update_total)
            self.boxes[key] = box
            form.addRow(title, box)
        self.stock = QComboBox()
        self.stock.addItem(tr("Не выбрана"), None)
        for r in db.all("SELECT * FROM fabrics ORDER BY name") if db else []:
            self.stock.addItem(tr('{}  ({} м)').format(r['name'], format(r['meters'], 'g')), r["id"])
        self.stock.activated.connect(self.use_fabric)
        form.addRow(tr("Ткань со склада"), self.stock)
        write_off = QPushButton(tr("Списать расход со склада"))
        write_off.clicked.connect(self.write_off)
        form.addRow(write_off)
        self.total = QLabel()
        form.addRow(self.total)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.update_total()

    def use_fabric(self, *_):
        if fabric_id := self.stock.currentData():
            row = self.db.one("SELECT price FROM fabrics WHERE id=?", fabric_id)
            self.boxes["meter_price"].setValue(row["price"])

    def write_off(self):
        fabric_id, need = self.stock.currentData(), self.boxes["meters"].value()
        if not fabric_id:
            return
        row = self.db.one("SELECT name, meters FROM fabrics WHERE id=?", fabric_id)
        if need > row["meters"]:
            QMessageBox.warning(self, tr("Склад"), tr('Не хватает: есть {} м.').format(format(row['meters'], 'g')))
            return
        question = tr('Списать {} м ткани «{}»?').format(format(need, 'g'), row['name'])
        if QMessageBox.question(self, "Склад", question) == QMessageBox.Yes:
            self.db.run("UPDATE fabrics SET meters=meters-? WHERE id=?", need, fabric_id)
            self.stock.setItemText(self.stock.currentIndex(),
                                   tr('{}  ({} м)').format(row['name'], format(row['meters'] - need, 'g')))

    def apply_size(self, name):
        for key, value in zip(("chest", "waist", "hips"), SIZES[name]):
            self.boxes[key].setValue(value)

    def values(self):
        return {"size": self.size.currentText(), **{k: b.value() for k, b in self.boxes.items()}}

    def update_total(self):
        cost, price = costs({k: b.value() for k, b in self.boxes.items()})
        self.total.setText(tr('Себестоимость: {}     Цена продажи: {}').format(format(cost, ',.0f'), format(price, ',.0f')))


def _writer(path):
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setResolution(96)
    return writer


def _text(p, x, y, text, size=10, bold=False, width=680, height=30):
    font = QFont("Arial")
    font.setPixelSize(size + 3)
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor("#1c1c1c"))
    p.drawText(QRectF(x, y, width, height), Qt.TextWordWrap, text)


def tech_pdf(path, canvas, name, collection):
    d = canvas.design
    tech = d.get("tech") or {k: v for k, _, v in FIELDS}
    sheet = canvas.export_image()
    writer = _writer(path)
    p = QPainter(writer)
    _text(p, 0, 0, f"{load()['brand']}  ·  {name}", 18, True, height=36)
    _text(p, 0, 36, f"{tr(d['garment'])}  ·  {collection}")
    p.drawImage(QRectF(0, 65, 690, 402), sheet)
    _text(p, 0, 470, tr("Перед"), width=345)
    _text(p, 345, 470, tr("Спинка"), width=345)

    _text(p, 0, 505, tr("Материалы"), 12, True)
    _text(p, 0, 530, tr('Ткань: {}, узор: {}').format(tr(d.get('material', 'Гладкая')), tr(d['pattern'])))
    colors = [(tr("Основа"), d["color"])] + [(t, d.get("parts", {}).get(k)) for t, k in
              ((tr("Рукава"), "sleeves"), (tr("Отделка"), "trim"), (tr("Строчка"), "stitch"))]
    if d["pattern"] != "Однотон":
        colors.append((tr("Узор"), d["pattern_color"]))
    y = 558
    for title, color in colors:
        if color:
            p.fillRect(QRectF(0, y, 18, 18), QColor(color))
            p.drawRect(QRectF(0, y, 18, 18))
            _text(p, 28, y, f"{title}  {color.upper()}", width=300)
            y += 26

    _text(p, 370, 505, tr('Мерки  ·  {}').format(tech.get('size', 'M (44)')), 12, True, width=320)
    for n, (key, title, default) in enumerate(FIELDS):
        _text(p, 370, 532 + n * 22, title, width=220)
        _text(p, 600, 532 + n * 22, f"{tech.get(key, default):g}", width=90)
    cost, price = costs(tech)
    _text(p, 370, 785, tr('Себестоимость: {}\nЦена продажи: {}').format(format(cost, ',.0f'), format(price, ',.0f')), 11, True, 320, 50)
    _text(p, 0, 850, tr("Заметки"), 12, True)
    _text(p, 0, 875, d.get("notes", ""), height=190)
    writer.newPage()
    _text(p, 0, 0, tr("Размерная сетка"), 14, True)
    for n, row in enumerate([(tr("Размер"), tr("Грудь"), tr("Талия"), tr("Бёдра"))]
                            + [(k, *v) for k, v in SIZES.items()]):
        for column, value in enumerate(row):
            p.drawRect(QRectF(column * 170, 40 + n * 30, 170, 30))
            _text(p, column * 170 + 8, 46 + n * 30, str(value), bold=n == 0, width=160)
    _text(p, 0, 290, tr("Пометки для швеи"), 14, True)
    y = 325
    for side, title in (("front", tr("Перед")), ("back", tr("Спинка"))):
        for e in d[side]:
            if e["type"] == "note" and not e.get("hidden"):
                _text(p, 0, y, f"{title}:  {e['text']}")
                y += 28
    p.end()


def lookbook_pdf(path, title, description, works):
    writer = _writer(path)
    p = QPainter(writer)
    for n, row in enumerate(works):
        slot = n % 4
        if slot == 0:
            if n:
                writer.newPage()
            _text(p, 0, 0, title, 20, True, height=40)
            _text(p, 0, 42, description, height=50)
        x, y = (slot % 2) * 355, 100 + (slot // 2) * 465
        image = QImage.fromData(row["image"])
        p.drawImage(QRectF(x, y, 335, 391), image)
        _text(p, x, y + 400, row["name"], 11, True, width=335)
    p.end()
